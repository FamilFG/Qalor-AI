import pytest
from ai.schemas import (
    ChatRequest,
    ChatResponse,
    FoodItem,
    MacroNutrients,
    IntentEnum,
    MealTypeEnum,
    LLMResponse,
)
from ai.national_foods import search_national_foods, build_national_food_context
from ai.prompts import parse_llm_json_response, build_user_prompt, build_system_prompt


def test_fuzzy_national_foods_search():
    # 1. Exact match
    res1 = search_national_foods("dovğa")
    assert len(res1) > 0
    assert any("Dovğa" in d["name_az"] for d in res1)

    # 2. Transliterated match without special characters
    res2 = search_national_foods("sheki paxlavasi")
    assert len(res2) > 0
    assert any("Paxlava" in d["name_az"] for d in res2)

    # 3. Cyrillic match
    res3 = search_national_foods("я съел долму и бозбаш")
    assert len(res3) >= 2

    # 4. Multi-dish combined context
    context = build_national_food_context("axşam piti və dovğa içdim")
    assert "REGIONAL NUTRITION REFERENCE DATA" in context
    assert "Piti" in context
    assert "Dovğa" in context


def test_schema_itemized_and_micronutrients():
    macros = MacroNutrients(
        calories=450.0,
        protein=25.0,
        fat=15.0,
        carbs=50.0,
        fiber=8.0,
        sugar=4.0,
        sodium=320.0,
        water_ml=250.0
    )
    assert macros.fiber == 8.0
    assert macros.sodium == 320.0

    items = [
        FoodItem(item_name="Yumurta", weight_g=100.0, calories=140.0, protein=12.0, fat=10.0, carbs=1.0),
        FoodItem(item_name="Avokado tostu", weight_g=120.0, calories=220.0, protein=5.0, fat=12.0, carbs=22.0)
    ]
    
    resp = ChatResponse(
        answer="Naharınız qeydə alındı!",
        intent=IntentEnum.LOG_MEAL,
        meal_type=MealTypeEnum.BREAKFAST,
        estimated_macros=macros,
        product_found=False,
        logged_items=items,
        suggestions=["Çay ilə (şəkərsiz)", "Südlü qəhvə ilə"]
    )
    assert len(resp.logged_items) == 2
    assert resp.suggestions[0] == "Çay ilə (şəkərsiz)"


def test_llm_json_parsing_with_logged_items_and_suggestions():
    raw_json = """
    {
      "intent": "LOG_MEAL",
      "meal_type": "breakfast",
      "calories": 360,
      "protein": 17,
      "fat": 22,
      "carbs": 23,
      "fiber": 5,
      "sugar": 2,
      "sodium": 280,
      "logged_items": [
        {"item_name": "Yumurta (2 ədəd)", "weight_g": 110, "calories": 140, "protein": 12, "fat": 10, "carbs": 1},
        {"item_name": "Avokado tostu", "weight_g": 120, "calories": 220, "protein": 5, "fat": 12, "carbs": 22}
      ],
      "suggestions": ["Şəkərsiz yaşıl çay", "Portağal şirəsi"],
      "answer": "Səhər yeməyiniz uğurla qeydə alındı: 🔥 360 kkal, 💪 17q Zülal."
    }
    """
    parsed = parse_llm_json_response(raw_json, "2 yumurta və avokado tostu yedim")
    assert parsed.intent == IntentEnum.LOG_MEAL
    assert parsed.calories == 360.0
    assert parsed.fiber == 5.0
    assert len(parsed.logged_items) == 2
    assert parsed.logged_items[0].item_name == "Yumurta (2 ədəd)"
    assert len(parsed.suggestions) == 2
