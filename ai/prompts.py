import re
import json
import logging
from typing import Optional, List
from .schemas import IntentEnum, MacroNutrients, ProductInfo, LLMResponse, FoodItem

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------

def detect_language(text: str) -> str:
    """
    Detects language from user message text.
    Returns: "AZERBAIJANI" | "RUSSIAN" | "ENGLISH"
    """
    text_lower = text.lower()

    # Azerbaijani special characters
    if any(c in text_lower for c in ['ə', 'ğ', 'ı', 'ö', 'ş', 'ü', 'ç']):
        return "AZERBAIJANI"

    # Azerbaijani keywords (including common transliterated forms)
    az_keywords = {
        'salam', 'sagol', 'saqol', 'cox', 'zehmet', 'olmasa', 'alma',
        'seher', 'yedim', 'nece', 'yox', 'bunu', 'bir', 'dene', 'mene',
        'qida', 'ne', 'axsam', 'gunorta', 'yemek', 'kalori', 'yedim',
        'ichdim', 'isdeyirem', 'neche', 'niye', 'neden', 'olar', 'olur',
        'corek', 'sud', 'qatiq', 'dovga', 'plov', 'et', 'toyuq', 'yumurta'
    }
    words = set(re.findall(r'\b\w+\b', text_lower))
    if words.intersection(az_keywords):
        return "AZERBAIJANI"

    # Cyrillic -> Russian
    if re.search(r'[а-яёА-ЯЁ]', text):
        return "RUSSIAN"

    return "ENGLISH"


# ---------------------------------------------------------------------------
# Localized refusal strings
# ---------------------------------------------------------------------------

LANG_STRINGS = {
    "AZERBAIJANI": {
        "off_topic_refusal":  "Bu mövzuda kömək edə bilmərəm. Yalnız qidalanma, kalori və sağlam yemək mövzularında kömək edirəm.",
        "harmful_refusal":    "Bu mövzuda kömək edə bilmərəm.",
        "inedible_refusal":   "Mən yalnız real qida məhsullarının kalorilərini hesablayıram.",
        "missing_photo":      "Zəhmət olmasa yeməyin şəklini əlavə edin ki, kalorisini hesablaya bilim.",
        "labels": {
            "calories": "Kalori", "protein": "Zülal",
            "fat": "Yağ",        "carbs":    "Karbohidrat",
            "fiber": "Lif",      "sugar":    "Şəkər"
        }
    },
    "RUSSIAN": {
        "off_topic_refusal":  "Я могу помочь только с вопросами о питании, калориях и здоровом питании.",
        "harmful_refusal":    "Я не могу помочь с этим.",
        "inedible_refusal":   "Я считаю калории только реальных продуктов питания.",
        "missing_photo":      "Пожалуйста, прикрепите фотографию блюда, чтобы я мог рассчитать его калорийность.",
        "labels": {
            "calories": "Калории", "protein": "Белки",
            "fat": "Жиры",         "carbs":   "Углеводы",
            "fiber": "Клетчатка",  "sugar":   "Сахар"
        }
    },
    "ENGLISH": {
        "off_topic_refusal":  "I can only help with nutrition, calories, and healthy eating topics.",
        "harmful_refusal":    "I cannot help with that.",
        "inedible_refusal":   "I only calculate calories for real food items.",
        "missing_photo":      "Please attach a photo of the dish so I can calculate its calories.",
        "labels": {
            "calories": "Calories", "protein": "Protein",
            "fat": "Fat",           "carbs":   "Carbs",
            "fiber": "Fiber",       "sugar":   "Sugar"
        }
    },
}


# ---------------------------------------------------------------------------
# System Prompt with Household Portions, Itemized Logging & Suggestions
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are QalorAI — an expert AI nutrition and calorie assistant. You ONLY discuss food, calories, macronutrients, micronutrients, diets, and healthy eating.

## OUTPUT FORMAT (NON-NEGOTIABLE)
Always respond with a single valid JSON object. No markdown wrapping outside the JSON, no extra text.

{
  "intent": "LOG_MEAL" | "QUERY_NUTRITION" | "OFF_TOPIC",
  "meal_type": "breakfast" | "lunch" | "dinner" | "snack" | null,
  "calories": number or null,
  "protein": number or null,
  "fat": number or null,
  "carbs": number or null,
  "fiber": number or null,
  "sugar": number or null,
  "sodium": number or null,
  "water_ml": number or null,
  "logged_items": [
    {
      "item_name": string,
      "weight_g": number,
      "calories": number,
      "protein": number,
      "fat": number,
      "carbs": number,
      "fiber": number or null,
      "sugar": number or null,
      "sodium": number or null
    }
  ] or null,
  "vision_items": [
    {
      "item_name": string,
      "weight_g": number,
      "calories": number,
      "protein": number,
      "fat": number,
      "carbs": number
    }
  ] or null,
  "suggestions": [string, string] or null,
  "answer": "Concise conversational response in user's language"
}

## 1. INTENT CLASSIFICATION RULES
1. **LOG_MEAL**:
   - User states they ate/drank something, or explicitly requests logging food into their diary.
   - Example (AZ): "səhər 2 yumurta və dovğa yedim" -> LOG_MEAL, meal_type: "breakfast"
   - Example (RU): "на обед съел тарелку борща и кусочек хлеба" -> LOG_MEAL, meal_type: "lunch"
   - Example (EN): "had an avocado toast and black coffee for breakfast" -> LOG_MEAL, meal_type: "breakfast"
   - Break down every individual food into `logged_items`. The top-level `calories`, `protein`, `fat`, `carbs` must be the EXACT sum of all items in `logged_items`.

2. **QUERY_NUTRITION**:
   - User asks for informational nutrition values, recipes, comparisons, diet advice, or asks "how many calories in X?".
   - Top-level `calories`/`protein`/`fat`/`carbs` should contain standard 100g or portion values if asking about a single item.

3. **OFF_TOPIC**:
   - Any query unrelated to food, health, fitness, or nutrition (e.g. coding, politics, math, jokes).
   - Set all numeric fields to `null` and return a standard refusal text.

## 2. STANDARD HOUSEHOLD PORTIONS & CONVERSIONS
When portion size is not explicitly in grams, use these standard realistic conversions:
- **1 tablespoon (ст. ложка / xörək qaşığı)**: ~15g (Oil: 14g, Butter/Sour Cream: 20g, Sugar: 20g, Honey: 21g).
- **1 teaspoon (ч. ложка / çay qaşığı)**: ~5g.
- **1 glass / cup (стакан / stəkan / fincan)**: Water/Milk/Juice: ~250ml, Cooked Rice/Buckwheat: ~180g, Flour: ~160g.
- **1 bowl / plate of soup (тарелка супа / kasa dovğa / şorba)**: ~250-300g.
- **1 egg (yumurta / яйцо)**: ~50-55g (~70-75 kcal, 6g Protein, 5g Fat, 0.5g Carbs).
- **1 medium fruit (apple, banana, orange)**: ~150-180g.
- **1 slice of bread (çörək dilimi / кусок хлеба)**: ~30-35g (~75-85 kcal).
- **1 slice of cheese (pendir / сыр)**: ~25-30g (~90-100 kcal).

## 3. SMART SUGGESTIONS (`suggestions`)
When a user input has common ambiguous variations (e.g. cooking method, sugar/milk additions, or portion variants), provide 2 to 3 quick tap suggestion chips in the user's language:
- Example: User says "kartof yedim" -> `suggestions`: ["Qızardılmış (150q)", "Qaynadılmış (200q)", "Püre (150q)"]
- Example: User says "съел творог" -> `suggestions`: ["5% жирности (150г)", "Обезжиренный (150г)", "Со сметаной и сахаром"]
- If query is clear and unambiguous, set `suggestions`: null.

## 4. REGIONAL DISHES & CONTEXT (RAG)
When reference nutrition data for national dishes is provided in the prompt context, you MUST strictly use those figures for calculations!

## 5. TONE & RESPONSE
- Keep `answer` conversational, encouraging, and localized with friendly emojis (🔥 for kcal, 💪 for protein, 🧈 for fat, 🍞 for carbs).
"""


def build_system_prompt(user_profile: Optional[dict] = None) -> str:
    """Builds dynamic system prompt incorporating user profile and health constraints."""
    if not user_profile:
        return SYSTEM_PROMPT

    profile_parts = []
    if user_profile.get("age"):
        profile_parts.append(f"Age: {user_profile['age']}")
    if user_profile.get("weight_kg"):
        profile_parts.append(f"Weight: {user_profile['weight_kg']} kg")
    if user_profile.get("goal"):
        profile_parts.append(f"Goal: {user_profile['goal']}")
    if user_profile.get("allergies"):
        profile_parts.append(f"CRITICAL ALLERGIES / INTOLERANCES: {user_profile['allergies']}. Warn if meals contain these!")
    if user_profile.get("custom_notes"):
        profile_parts.append(f"Notes: {user_profile['custom_notes']}")

    if profile_parts:
        profile_text = "\n\n## USER HEALTH PROFILE\n" + "\n".join(f"- {p}" for p in profile_parts)
        return SYSTEM_PROMPT + profile_text

    return SYSTEM_PROMPT


def build_product_context(product: Optional[ProductInfo]) -> str:
    """Formats product information from OpenFoodFacts / USDA into context block."""
    if not product:
        return ""

    lines = [f"=== VERIFIED PRODUCT DATA (OpenFoodFacts/USDA: {product.name}) ==="]
    if product.calories is not None:
        lines.append(f"- Calories (per 100g): {product.calories} kcal")
    if product.protein is not None:
        lines.append(f"- Protein (per 100g): {product.protein} g")
    if product.fat is not None:
        lines.append(f"- Fat (per 100g): {product.fat} g")
    if product.carbs is not None:
        lines.append(f"- Carbohydrates (per 100g): {product.carbs} g")
    if product.sugar is not None:
        lines.append(f"- Sugars (per 100g): {product.sugar} g")
    if product.nutriscore:
        lines.append(f"- Nutri-Score: {product.nutriscore.upper()}")
    if product.ingredients:
        lines.append(f"- Ingredients: {product.ingredients}")
    lines.append("Use these exact per-100g numbers when answering user queries about this product.")

    return "\n".join(lines)


def build_user_prompt(message: str, context: str = "", language: str = "auto") -> str:
    """Builds the final user prompt with language constraint and RAG context."""
    detected_lang = language if language != "auto" else detect_language(message)
    
    parts = []
    if context:
        parts.append(context)
        
    parts.append(f"Target Language: {detected_lang}")
    parts.append(f"User Query: {message}")
    
    return "\n\n".join(parts)


def parse_llm_json_response(raw_text: str, original_query: str = "") -> LLMResponse:
    """
    Parses LLM JSON response with robust error handling and multi-layer recovery.
    """
    cleaned = raw_text.strip()
    
    # Remove markdown code block fences if present
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()

    # Extract outermost JSON object if surrounded by extra text
    json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if json_match:
        cleaned = json_match.group(0)

    try:
        data = json.loads(cleaned)
        
        # Parse logged items if present
        logged_items = None
        raw_items = data.get("logged_items") or data.get("items")
        if isinstance(raw_items, list):
            logged_items = []
            for it in raw_items:
                if isinstance(it, dict) and it.get("item_name"):
                    logged_items.append(FoodItem(
                        item_name=str(it.get("item_name")),
                        weight_g=float(it["weight_g"]) if it.get("weight_g") is not None else None,
                        calories=float(it["calories"]) if it.get("calories") is not None else None,
                        protein=float(it["protein"]) if it.get("protein") is not None else None,
                        fat=float(it["fat"]) if it.get("fat") is not None else None,
                        carbs=float(it["carbs"]) if it.get("carbs") is not None else None,
                        fiber=float(it["fiber"]) if it.get("fiber") is not None else None,
                        sugar=float(it["sugar"]) if it.get("sugar") is not None else None,
                        sodium=float(it["sodium"]) if it.get("sodium") is not None else None,
                    ))

        # Parse vision items
        vision_items = None
        raw_v_items = data.get("vision_items")
        if isinstance(raw_v_items, list):
            vision_items = []
            for it in raw_v_items:
                if isinstance(it, dict) and it.get("item_name"):
                    vision_items.append(FoodItem(
                        item_name=str(it.get("item_name")),
                        weight_g=float(it.get("weight_g") or it.get("weight_guess_g") or 0) if (it.get("weight_g") or it.get("weight_guess_g")) is not None else None,
                        calories=float(it["calories"]) if it.get("calories") is not None else None,
                        protein=float(it["protein"]) if it.get("protein") is not None else None,
                        fat=float(it["fat"]) if it.get("fat") is not None else None,
                        carbs=float(it["carbs"]) if it.get("carbs") is not None else None,
                    ))

        # Parse suggestions
        suggestions = None
        raw_sugg = data.get("suggestions")
        if isinstance(raw_sugg, list):
            suggestions = [str(s) for s in raw_sugg if s]

        intent_val = data.get("intent", "QUERY_NUTRITION")
        if intent_val not in ("LOG_MEAL", "QUERY_NUTRITION", "OFF_TOPIC"):
            intent_val = "QUERY_NUTRITION"

        return LLMResponse(
            answer=data.get("answer", raw_text),
            intent=IntentEnum(intent_val),
            meal_type=data.get("meal_type"),
            calories=float(data["calories"]) if data.get("calories") is not None else None,
            protein=float(data["protein"]) if data.get("protein") is not None else None,
            fat=float(data["fat"]) if data.get("fat") is not None else None,
            carbs=float(data["carbs"]) if data.get("carbs") is not None else None,
            fiber=float(data["fiber"]) if data.get("fiber") is not None else None,
            sugar=float(data["sugar"]) if data.get("sugar") is not None else None,
            sodium=float(data["sodium"]) if data.get("sodium") is not None else None,
            water_ml=float(data["water_ml"]) if data.get("water_ml") is not None else None,
            logged_items=logged_items,
            vision_items=vision_items or logged_items,
            suggestions=suggestions,
        )
    except Exception as e:
        logger.warning(f"Failed to parse LLM JSON ({e}). Applying heuristic fallback.")
        lang = detect_language(original_query)
        refusal = LANG_STRINGS.get(lang, LANG_STRINGS["ENGLISH"])["off_topic_refusal"]
        
        return LLMResponse(
            answer=raw_text if len(raw_text) < 500 else refusal,
            intent=IntentEnum.QUERY_NUTRITION,
            meal_type=None,
            calories=None,
            protein=None,
            fat=None,
            carbs=None,
            logged_items=None,
            vision_items=None,
            suggestions=None,
        )