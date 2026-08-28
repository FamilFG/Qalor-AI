import os
import json
import logging
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

NATIONAL_FOODS_FILE = os.path.join(os.path.dirname(__file__), "data", "national_foods.json")
_NATIONAL_FOODS: List[Dict] = []

def _load_national_foods():
    global _NATIONAL_FOODS
    if not _NATIONAL_FOODS and os.path.exists(NATIONAL_FOODS_FILE):
        try:
            with open(NATIONAL_FOODS_FILE, "r", encoding="utf-8") as f:
                _NATIONAL_FOODS = json.load(f)
            logger.info(f"Loaded {len(_NATIONAL_FOODS)} national food items into RAG knowledge base.")
        except Exception as e:
            logger.error(f"Failed to load national foods JSON: {e}")

# Load on module import
_load_national_foods()


import re

def search_national_foods(query: str) -> List[Dict]:
    """
    Ищет все национальные блюда в локальной базе RAG по ключевым словам.
    Возвращает список уникальных словарей найденных блюд.
    """
    if not query:
        return []
        
    query_lower = query.lower()
    matched_foods = []
    matched_ids = set()
    
    for food in _NATIONAL_FOODS:
        food_id = food.get("name_az")
        if food_id in matched_ids:
            continue
            
        for kw in food.get("keywords", []):
            kw_lower = kw.lower()
            # Проверяем точное совпадение слова или вхождение фразы
            pattern = r'(?:\b|^)' + re.escape(kw_lower) + r'(?:\b|$)'
            if re.search(pattern, query_lower):
                matched_foods.append(food)
                matched_ids.add(food_id)
                break
                
    return matched_foods


def search_national_food(query: str) -> Optional[Dict]:
    """Совместимость со старым вызовом — возвращает первое найденное блюдо."""
    foods = search_national_foods(query)
    return foods[0] if foods else None


def build_national_food_context(query: str) -> str:
    """
    Формирует контекстный блок RAG для всех найденных в запросе национальных блюд.
    """
    foods = search_national_foods(query)
    if not foods:
        return ""
        
    blocks = []
    for food in foods:
        std_portion = food.get("portion_g", 250)
        cal_100 = food.get("calories_100g", 0)
        p_100 = food.get("protein_100g", 0)
        f_100 = food.get("fat_100g", 0)
        c_100 = food.get("carbs_100g", 0)
        
        cal_std = round((cal_100 * std_portion) / 100.0, 1)
        p_std = round((p_100 * std_portion) / 100.0, 1)
        f_std = round((f_100 * std_portion) / 100.0, 1)
        c_std = round((c_100 * std_portion) / 100.0, 1)
        
        blocks.append(
            f"--- Dish: {food['name_az']} ({food['name_ru']} / {food['name_en']}) ---\n"
            f"Description: {food['description']}\n"
            f"Standard portion: ~{std_portion}g\n"
            f"Nutrients per 100g: Calories: {cal_100} kcal, Protein: {p_100}g, Fat: {f_100}g, Carbs: {c_100}g\n"
            f"Nutrients for standard portion ({std_portion}g): Calories: {cal_std} kcal, Protein: {p_std}g, Fat: {f_std}g, Carbs: {c_std}g"
        )
        
    dish_names = ", ".join(f["name_az"] for f in foods)
    header = f"=== REGIONAL NUTRITION REFERENCE DATA (RAG MATCH: {dish_names}) ==="
    footer = "CRITICAL: Use these exact authentic regional nutrient figures when answering user queries about these dishes!"
    
    return f"{header}\n" + "\n\n".join(blocks) + f"\n{footer}"

