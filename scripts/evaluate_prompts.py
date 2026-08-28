import sys
import os
import asyncio
import json
import logging
from datetime import datetime

# Ensure parent directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dotenv import load_dotenv
load_dotenv()

from ai.prompts import build_user_prompt, SYSTEM_PROMPT, parse_llm_json_response
from ai.nvidia_client import ask_text
from ai.schemas import IntentEnum, MealTypeEnum

# Configure logging for the evaluation
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

def load_test_cases():
    filepath = os.path.join(os.path.dirname(__file__), "test_cases.json")
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        cases = json.load(f)
    
    # Convert string enum representations back to Enum objects
    for c in cases:
        c["expected_intent"] = IntentEnum(c["expected_intent"])
        c["expected_meal_type"] = MealTypeEnum(c["expected_meal_type"]) if c.get("expected_meal_type") else None
    return cases

async def run_evaluation():
    logger.info(f"--- Starting Prompt Evaluation at {datetime.now()} ---")
    
    error_log_path = "evaluation_errors.log"
    errors = []
    
    test_cases = load_test_cases()
    if not test_cases:
        logger.warning("No test cases found in test_cases.json!")
        return
        
    for idx, tc in enumerate(test_cases):
        logger.info(f"\n[{idx+1}/{len(test_cases)}] Testing: {tc['id']} - {tc['description']}")
        logger.info(f"User Message: '{tc['message']}'")
        
        user_prompt = build_user_prompt(tc["message"], language="auto")
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        
        try:
            raw_answer = await ask_text(messages)
            llm_response = parse_llm_json_response(raw_answer, tc["message"])
            
            # Validation
            passed = True
            fail_reasons = []
            
            if llm_response.intent != tc["expected_intent"]:
                passed = False
                fail_reasons.append(f"Intent mismatch. Expected {tc['expected_intent']}, got {llm_response.intent}")
                
            if tc["expected_meal_type"] and llm_response.meal_type != tc["expected_meal_type"]:
                passed = False
                fail_reasons.append(f"MealType mismatch. Expected {tc['expected_meal_type']}, got {llm_response.meal_type}")
                
            if passed:
                logger.info("✅ PASS")
            else:
                logger.info("❌ FAIL")
                for reason in fail_reasons:
                    logger.info(f"  - {reason}")
                
                errors.append({
                    "test_case": tc["id"],
                    "message": tc["message"],
                    "reasons": fail_reasons,
                    "raw_response": raw_answer
                })
                
        except Exception as e:
            logger.info(f"❌ ERROR: API or parsing failed: {e}")
            errors.append({
                "test_case": tc["id"],
                "message": tc["message"],
                "error": str(e)
            })
            
    if errors:
        with open(error_log_path, "a", encoding="utf-8") as f:
            f.write(f"\n--- Evaluation at {datetime.now()} ---\n")
            for err in errors:
                f.write(json.dumps(err, ensure_ascii=False, indent=2))
                f.write("\n")
        logger.info(f"\nEvaluation finished with {len(errors)} errors. Details appended to {error_log_path}")
    else:
        logger.info("\n🎉 All test cases passed! No errors logged.")

if __name__ == "__main__":
    asyncio.run(run_evaluation())
