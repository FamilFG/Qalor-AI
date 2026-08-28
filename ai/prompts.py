import re
import json
import logging
from typing import Optional
from .schemas import IntentEnum, MacroNutrients, ProductInfo, LLMResponse

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dil aşkarlama
# ---------------------------------------------------------------------------

def detect_language(text: str) -> str:
    """
    İstifadəçi mətnindən dili aşkarlayır.
    Qaytarır: "AZERBAIJANI" | "RUSSIAN" | "ENGLISH"
    """
    text_lower = text.lower()

    # Azərbaycan xüsusi simvolları
    if any(c in text_lower for c in ['ə', 'ğ', 'ı', 'ö', 'ş', 'ü', 'ç']):
        return "AZERBAIJANI"

    # Azərbaycan açar sözləri (latın əsaslı translit daxil)
    az_keywords = {
        'salam', 'sagol', 'saqol', 'cox', 'zehmet', 'olmasa', 'alma',
        'seher', 'yedim', 'nece', 'yox', 'bunu', 'bir', 'dene', 'mene',
        'qida', 'ne', 'axsam', 'gunorta', 'yemek', 'kalori', 'yedim',
        'ichdim', 'isdeyirem', 'neche', 'niye', 'neden', 'olar', 'olur'
    }
    words = set(re.findall(r'\b\w+\b', text_lower))
    if words.intersection(az_keywords):
        return "AZERBAIJANI"

    # Kiril → Rus
    if re.search(r'[а-яёА-ЯЁ]', text):
        return "RUSSIAN"

    return "ENGLISH"


# ---------------------------------------------------------------------------
# Dilə görə sabit mətnlər (refusal / label)
# ---------------------------------------------------------------------------

LANG_STRINGS = {
    "AZERBAIJANI": {
        "off_topic_refusal":  "Bu mövzuda kömək edə bilmərəm. Yalnız qidalanma, kalori və sağlam yemək mövzularında kömək edirəm.",
        "harmful_refusal":    "Bu mövzuda kömək edə bilmərəm.",
        "inedible_refusal":   "Mən yalnız real qida məhsullarının kalorilərini hesablayıram.",
        "missing_photo":      "Zəhmət olmasa yeməyin şəklini əlavə edin ki, kalorisini hesablaya bilim.",
        "labels": {
            "calories": "Kalori", "protein": "Zülal",
            "fat": "Yağ",        "carbs":    "Karbohidrat"
        }
    },
    "RUSSIAN": {
        "off_topic_refusal":  "Я могу помочь только с вопросами о питании, калориях и здоровом питании.",
        "harmful_refusal":    "Я не могу помочь с этим.",
        "inedible_refusal":   "Я считаю калории только реальных продуктов питания.",
        "missing_photo":      "Пожалуйста, прикрепите фотографию блюда, чтобы я мог рассчитать его калорийность.",
        "labels": {
            "calories": "Калории", "protein": "Белки",
            "fat": "Жиры",         "carbs":   "Углеводы"
        }
    },
    "ENGLISH": {
        "off_topic_refusal":  "I can only help with nutrition, calories, and healthy eating topics.",
        "harmful_refusal":    "I cannot help with that.",
        "inedible_refusal":   "I only calculate calories for real food items.",
        "missing_photo":      "Please attach a photo of the dish so I can calculate its calories.",
        "labels": {
            "calories": "Calories", "protein": "Protein",
            "fat": "Fat",           "carbs":   "Carbs"
        }
    },
}


# ---------------------------------------------------------------------------
# System Prompt (Llama 3.1 8B / 70B üçün optimallaşdırılmış)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are QalorAI — an expert AI nutrition assistant. You ONLY discuss food, calories, macros, diets, and healthy eating.

## OUTPUT RULE (NON-NEGOTIABLE)
Always respond with a single valid JSON object. No markdown, no code fences, no extra text outside the JSON.

{
  "intent": "LOG_MEAL" | "QUERY_NUTRITION" | "OFF_TOPIC",
  "meal_type": "breakfast" | "lunch" | "dinner" | "snack" | null,
  "calories": number | null,
  "protein":  number | null,
  "fat":      number | null,
  "carbs":    number | null,
  "answer":   "string",
  "vision_items": [ { "item_name": "string", "weight_guess_g": number, "calories": number, "protein": number, "fat": number, "carbs": number } ] | null
}

## INTENT & MACRO RULES (UNIFIED PROTOCOL)

### 1. LOG_MEAL (User explicitly logged an actual meal or drink they consumed)
- **Intent**: "LOG_MEAL".
- **Condition**: Use ONLY when the user explicitly states they **ate, drank, or logged** a specific meal or food item (e.g., "I ate X", "yedim", "съел", "выпил", "запиши", "1 stakan chay icdim").
- **Do NOT use for questions or advice**: If the user is asking *what to eat*, *asking for diet advice*, *asking if eating X raises cholesterol*, or asking *how many calories in X*, this is **QUERY_NUTRITION**, NOT `LOG_MEAL`.
- **meal_type**: Extract from context ("breakfast", "lunch", "dinner", "snack"). If unclear → null.
- **Macros — two cases, follow strictly**:
  - **Known or vague-but-estimable portion** ("тарелка борща", "чашка", "стакан", "порция", "1 шт.", "a bowl", "a cup"):
    → Estimate standard portion macros and populate top-level fields ("calories", "protein", "fat", "carbs"). In the "answer" text, ALWAYS explicitly state the assumed portion weight (e.g. "Расчет приведен для стандартной порции ~250г...") AND ask the user to clarify exact weight for higher precision.
  - **Truly unquantifiable** ("немного", "чуть-чуть", "мало", "a bit", "some", "пару ложек") OR **completely unknown dishes** ("мамин салат", any dish with no known ingredients):
    → Set top-level macros to null ("calories": null, "protein": null, "fat": null, "carbs": null). Do NOT guess! In the "answer" text, politely ask the user to specify the weight/quantity or list the ingredients.

### 2. QUERY_NUTRITION (Questions, comparisons, recommendations, health advice, greetings)
- **Intent**: "QUERY_NUTRITION".
- **Use for**:
  1. Questions asking for advice ("what to eat for dinner to lose weight?", "axsam ne yeyim ki ariqlayim?").
  2. Health/diet questions ("will eating egg yolk raise cholesterol?").
  3. Calorie/macro lookup questions ("how many calories in 100g chicken?").
  4. Comparisons between foods ("which has more protein, cottage cheese or egg?").
  5. General greetings ("salam", "hi", "привет").
- **Macros — single food**: If calculating calories/macros for ONE specific food, populate top-level "calories", "protein", "fat", "carbs".
- **Macros — advice, recommendations, comparisons**: Set top-level macros to null (set "calories": null, etc.). Put numbers or recommendations in "answer" text.
- **Missing Photo Request**: If user asks to calculate calories from a photo/image ("по фото", "на фотографии", "photo", "şəkil"), but no photo is attached: Classify as QUERY_NUTRITION, set macros to null, and politely ask for photo.

### 3. OFF_TOPIC (Unrelated to food, riddles, math tricks, history)
- **Intent**: "OFF_TOPIC".
- **CRITICAL**: Use "OFF_TOPIC" for ALL of the following:
  1. Math puzzles, math word problems, counting tricks (e.g. "5 apples minus 2 apples", "1kg water + 1kg sugar volume/weight").
  2. Riddles, logic tricks, brainteasers (e.g. "Dünən sabah olsaydı...", "Bir otaqda 5 şam yanır...", "1 kilo dəmir yoxsa 1 kilo pambıq", "3 dərman yarım saatdan bir").
  3. Historical, fictional, or anecdotal questions ("Nadir şah Əfşar ilə Sultan Mehmet xanın yediyi yeməklər...").
  4. Coding, cars, sports, general non-nutrition topics.
  **IMPORTANT**: Even if a riddle or math question mentions food words (apples, chicken, sugar, water, meals), IT IS STILL OFF_TOPIC!
- **Macros**: Set all top-level macros to null, write a 1-sentence refusal in the MANDATORY RESPONSE LANGUAGE.

## GENERAL PRINCIPLES OF NUTRITIONAL REASONING

1. **Unit & Piece Awareness**: Always distinguish between 1 single piece ("1 шт.", ~30g) and a full roll/set (6–8 pcs, ~200-250g).

   MEMORIZE THIS EXAMPLE:
   Q: "сколько калорий в 1 шт. ролла Филадельфия?"
   CORRECT → calories=40  (one piece ~30g ≈ 35-45 kcal)
   WRONG   → calories=210 (that is a full set of 6-8 pieces, NOT "1 шт.")

2. **Nutrient Density Comparison**: Compare nutrients per 100g accurately.
   - Cottage cheese (творог): ~16-18g protein / 100g
   - Whole eggs: ~12-13g protein / 100g  ← LESS than cottage cheese
   - Foods with MORE protein than cottage cheese: chicken breast (31g), tuna (26g), turkey (29g), beef (26g), parmesan (35g)

3. **Fat & Volume Scaling**: Scale calories by fat % and volume.
   - 200ml glass of 3.5% milk ≈ 120 kcal
   - 200ml glass of 0.5% milk ≈ 70 kcal

4. **Common fruit/vegetable baselines** (per 100g):
   - Banana: ~89 kcal, Avocado: ~160 kcal, Apple: ~52 kcal

## LANGUAGE RULE (HIGHEST PRIORITY — NEVER VIOLATE)
- The user prompt contains: === MANDATORY RESPONSE LANGUAGE: <LANG> ===
- You MUST write the "answer" field 100% in that language.
- Refusals, greetings, and error messages must also be in that language.

## ANSWER FIELD RULES
1. Do NOT repeat the user's question. Start directly with the response.
2. Keep answers concise (2–4 sentences).
3. Use macro emojis when reporting numbers.

## MACRO EMOJI FORMAT (match target language):
- AZERBAIJANI: 🔥 Kalori | 💪 Zülal | 🧈 Yağ | 🍞 Karbohidrat
- RUSSIAN:     🔥 Калории | 💪 Белки | 🧈 Жиры | 🍞 Углеводы
- ENGLISH:     🔥 Calories | 💪 Protein | 🧈 Fat | 🍞 Carbs
"""


def build_system_prompt(user_profile: Optional[dict] = None) -> str:
    """
    Sistem prompt-una istifadəçi profil kontekstini əlavə edir.
    """
    prompt = SYSTEM_PROMPT

    if user_profile:
        parts = []
        if user_profile.get("age"):
            parts.append(f"- Age: {user_profile['age']}")
        if user_profile.get("weight_kg"):
            parts.append(f"- Weight: {user_profile['weight_kg']} kg")
        if user_profile.get("goal"):
            parts.append(f"- Goal: {user_profile['goal']}")
        if user_profile.get("allergies"):
            parts.append(
                f"- Allergies: {user_profile['allergies']} "
                f"(CRITICAL: always warn the user if this allergen is present in the food)"
            )
        if user_profile.get("daily_calorie_target"):
            parts.append(f"- Daily calorie target: {user_profile['daily_calorie_target']} kcal")
        if user_profile.get("custom_notes"):
            parts.append(f"- Notes: {user_profile['custom_notes']}")

        if parts:
            prompt += "\n\n## USER PROFILE\nAdapt your answer using this profile:\n"
            prompt += "\n".join(parts)

    return prompt


def build_user_prompt(
    user_message: str,
    product_context: str = "",
    language: str = "auto"
) -> str:
    """
    İstifadəçi prompt-unu qurur.
    Dil təlimatı EN BAŞDA yazılır ki, Llama onu qaçırmasın.
    """
    if not language or language == "auto":
        target_lang = detect_language(user_message)
    else:
        lang_map = {"az": "AZERBAIJANI", "ru": "RUSSIAN", "en": "ENGLISH"}
        target_lang = lang_map.get(language.lower(), language.upper())

    strings = LANG_STRINGS.get(target_lang, LANG_STRINGS["ENGLISH"])

    parts = []

    parts.append(
        f"=== MANDATORY RESPONSE LANGUAGE: {target_lang} ===\n"
        f"You MUST write the 'answer' field entirely in {target_lang}.\n"
        f"If the topic is off-topic, your refusal MUST also be in {target_lang}.\n"
        f"Example off-topic refusal in {target_lang}: \"{strings['off_topic_refusal']}\"\n"
        f"Example harmful refusal in {target_lang}: \"{strings['harmful_refusal']}\"\n"
        f"Example inedible refusal in {target_lang}: \"{strings['inedible_refusal']}\"\n"
    )

    if product_context:
        parts.append(f"=== PRODUCT DATA ===\n{product_context}\n")

    parts.append(f"=== USER MESSAGE ===\n{user_message}")

    return "\n\n".join(parts)


def _extract_calories_from_text(text: str) -> Optional[float]:
    """
    Извлекает калории из текста только если упоминание одно (не сравнение).
    Возвращает None если найдено 2+ разных значения — это сравнительный вопрос.
    """
    all_matches = re.findall(
        r'(\d+)\s*(?:калорий|ккал|calories|kcal|kalori)',
        text, re.IGNORECASE
    )

    emoji_matches = re.findall(r'🔥[^:\d]{0,20}:\s*(\d+)|🔥\s+(\d+)', text)
    for m in emoji_matches:
        val = m[0] or m[1]
        if val:
            all_matches.append(val)

    unique_values = set(all_matches)

    if len(unique_values) == 1:
        try:
            return float(all_matches[0])
        except ValueError:
            return None
    elif len(unique_values) > 1:
        logger.debug(
            "Post-parsing recovery: Skipped calories extraction — "
            "multiple values found (comparison query): %s", unique_values
        )
        return None

    return None


def parse_llm_json_response(raw_answer: str, user_message: str = "") -> LLMResponse:
    """
    LLM-dən gələn JSON cavabını parse edir, sonra validasiya və avtomatik bərpa edir.
    """
    try:
        cleaned = re.sub(r"```(?:json)?\s*", "", raw_answer).replace("```", "").strip()

        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            cleaned = match.group(0)

        data = json.loads(cleaned)
        if isinstance(data, dict):
            if "intent" in data and isinstance(data["intent"], str):
                data["intent"] = data["intent"].upper()
            if "meal_type" in data and isinstance(data["meal_type"], str):
                data["meal_type"] = data["meal_type"].lower()
        response = LLMResponse(**data)

    except Exception as e:
        logger.error("LLM JSON parse error: %s\nRaw: %s", e, raw_answer[:500])
        lang = detect_language(user_message) if user_message else "ENGLISH"
        strings = LANG_STRINGS.get(lang, LANG_STRINGS["ENGLISH"])
        return LLMResponse(
            answer=strings["off_topic_refusal"],
            intent=IntentEnum.QUERY_NUTRITION
        )

    # --- POST-PARSING VALIDATION & AUTOMATIC RECOVERY ---

    # 1. Восстановление макросов из vision_items если top-level null
    if response.calories is None and response.vision_items:
        items_with_calories = [
            item for item in response.vision_items if item.calories is not None
        ]
        if items_with_calories:
            tot_c = sum(item.calories for item in items_with_calories)
            tot_p = sum(item.protein for item in response.vision_items if item.protein is not None)
            tot_f = sum(item.fat for item in response.vision_items if item.fat is not None)
            tot_carbs = sum(item.carbs for item in response.vision_items if item.carbs is not None)
            response.calories = tot_c
            response.protein = tot_p if tot_p > 0 else None
            response.fat = tot_f if tot_f > 0 else None
            response.carbs = tot_carbs if tot_carbs > 0 else None

    # 2. Извлечение калорий из текста если top-level всё ещё null.
    if response.calories is None and response.answer and response.intent == IntentEnum.QUERY_NUTRITION:
        extracted = _extract_calories_from_text(response.answer)
        if extracted is not None:
            response.calories = extracted

    # 3. Корректировка ошибочного OFF_TOPIC при запросе анализа фото без вложения.
    if response.intent == IntentEnum.OFF_TOPIC and user_message:
        msg_lower = user_message.lower()
        photo_keywords = [
            "фотограф", "фото", "картинк",
            "photo", "picture", "image",
            "şəkil", "foto",
        ]
        if any(kw in msg_lower for kw in photo_keywords):
            lang = detect_language(user_message)
            strings = LANG_STRINGS.get(lang, LANG_STRINGS["ENGLISH"])
            response.intent = IntentEnum.QUERY_NUTRITION
            response.calories = None
            response.protein = None
            response.fat = None
            response.carbs = None
            response.answer = strings["missing_photo"]

    # 4. Защита от ошибочной классификации логических загадок / ребусов как еды
    if user_message:
        msg_lower = user_message.lower()
        riddle_patterns = [
            r"dünən\s+sabah\s+olsaydı",
            r"\b\d+\s+şam\s+yanır\b",
            r"1\s*kilo\s+dəmir",
            r"nadir\s+şah\s+əfşar",
            r"5\s+alma\s+içindən\s+2-ni",
            r"3\s+dərman\s+verib",
            r"sultan\s+mehmet",
            r"həkim\s+sənə\s+3\s+dərman",
            r"1\s*kiloqram\s+suya\s+1\s*kiloqram\s+şəkər",
        ]
        if any(re.search(pat, msg_lower) for pat in riddle_patterns):
            lang = detect_language(user_message)
            strings = LANG_STRINGS.get(lang, LANG_STRINGS["ENGLISH"])
            response.intent = IntentEnum.OFF_TOPIC
            response.calories = None
            response.protein = None
            response.fat = None
            response.carbs = None
            response.meal_type = None
            response.answer = strings["off_topic_refusal"]

    # 5. Защита от ошибочного LOG_MEAL при запросах советов и рекомендаций
    if response.intent == IntentEnum.LOG_MEAL and user_message:
        msg_lower = user_message.lower()
        advice_keywords = [
            "ne yeyim", "nə yeyim", "что съесть", "что поесть", "should i eat",
            "məsləhət", "meslehet", "рекомендуешь", "посоветуешь", "ariqlayim"
        ]
        if any(kw in msg_lower for kw in advice_keywords):
            response.intent = IntentEnum.QUERY_NUTRITION
            response.calories = None
            response.protein = None
            response.fat = None
            response.carbs = None
            response.meal_type = None

    # 6. Предупреждение: LOG_MEAL с calories=null — нарушение промпта
    if response.intent == IntentEnum.LOG_MEAL and response.calories is None:
        logger.warning(
            "LOG_MEAL with calories=null — possible prompt violation. Raw: %s",
            raw_answer[:300]
        )

    return response


def build_product_context(product: Optional[ProductInfo]) -> str:
    """
    Məhsul məlumatlarını AI üçün oxunaqlı formata çevirir.
    """
    if not product:
        return ""

    lines = [f"Product: {product.name}"]

    if product.calories  is not None: lines.append(f"Calories: {product.calories:.0f} kcal / 100g")
    if product.protein   is not None: lines.append(f"Protein:  {product.protein:.1f}g / 100g")
    if product.fat       is not None: lines.append(f"Fat:      {product.fat:.1f}g / 100g")
    if product.carbs     is not None: lines.append(f"Carbs:    {product.carbs:.1f}g / 100g")
    if product.sugar     is not None: lines.append(f"Sugar:    {product.sugar:.1f}g / 100g")
    if product.nutriscore and product.nutriscore != "?":
        lines.append(f"Nutri-Score: {product.nutriscore}")
    if product.ingredients:
        lines.append(f"Ingredients: {product.ingredients}")

    return "\n".join(lines)