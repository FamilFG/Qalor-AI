import sys
import os
import asyncio

if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8')

# Ensure parent directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dotenv import load_dotenv
load_dotenv()

from ai.nvidia_client import ask_text, gemini_client, ask_text_with_retry
from ai.prompts import build_system_prompt, build_user_prompt, parse_llm_json_response

async def main():
    print("=" * 60)
    print("🤖 Testing QalorAI Multi-Provider AI System (NVIDIA + Gemini)...")
    print("=" * 60)
    
    sys_prompt = build_system_prompt()
    user_prompt = build_user_prompt("1 dene alma yedim seher yemeyinde")
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt}
    ]
    
    # 1. Test ask_text (Normal flow)
    print("\n1. Testing ask_text() normal flow...")
    try:
        raw_res = await ask_text(messages)
        parsed = parse_llm_json_response(raw_res, "1 dene alma yedim seher yemeyinde")
        print(f"✅ Main flow response parsed: intent={parsed.intent}, calories={parsed.calories}, answer='{parsed.answer}'")
    except Exception as e:
        print(f"❌ Main flow error: {e}")
        
    # 2. Test Gemini API directly as fallback
    print("\n2. Testing Gemini API fallback directly...")
    if not gemini_client:
        print("❌ Gemini client not initialized (GEMINI_API_KEY missing or empty).")
    else:
        try:
            raw_gemini = await ask_text_with_retry(messages, "gemini-1.5-flash", custom_client=gemini_client)
            parsed_gemini = parse_llm_json_response(raw_gemini, "1 dene alma yedim seher yemeyinde")
            print(f"✅ Gemini API response parsed: intent={parsed_gemini.intent}, calories={parsed_gemini.calories}, answer='{parsed_gemini.answer}'")
        except Exception as e:
            print(f"❌ Gemini API error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
