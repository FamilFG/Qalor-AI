import os
import re
import json
import logging
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

NATIONAL_FOODS_FILE = os.path.join(os.path.dirname(__file__), "data", "national_foods.json")
_NATIONAL_FOODS: List[Dict] = []


def _normalize_text(text: str) -> str:
    """
    Normalizes text for fuzzy cross-lingual and transliterated matching:
    Converts special Azerbaijani characters, removes punctuation, and standardizes transliterations.
    """
    if not text:
        return ""
    
    t = text.lower()
    
    # Character substitutions
    char_map = {
        'ə': 'e', 'ğ': 'g', 'ı': 'i', 'ö': 'o', 'ş': 's', 'ü': 'u', 'ç': 'c',
        'ё': 'е', 'й': 'и'
    }
    for k, v in char_map.items():
        t = t.replace(k, v)
        
    # Standardize common phonetic variants
    t = t.replace("kh", "x").replace("sh", "s").replace("ch", "c").replace("gh", "g")
    
    # Remove non-alphanumeric characters (keep spaces)
    t = re.sub(r'[^a-zа-я0-9\s]', ' ', t)
    return " ".join(t.split())


def _get_stem(word: str) -> str:
    """Returns the base root stem for inflection-resilient matching (length >= 4)."""
    w = word.strip()
    if len(w) <= 3:
        return w
    if len(w) == 4:
        return w[:3]
    if len(w) in (5, 6):
        return w[:4]
    return w[:5]


def _load_national_foods():
    global _NATIONAL_FOODS
    if os.path.exists(NATIONAL_FOODS_FILE):
        try:
            with open(NATIONAL_FOODS_FILE, "r", encoding="utf-8") as f:
                _NATIONAL_FOODS = json.load(f)
            logger.info(f"Loaded {len(_NATIONAL_FOODS)} national food items into RAG knowledge base.")
        except Exception as e:
            logger.error(f"Failed to load national foods JSON: {e}")


# Load on module import
_load_national_foods()


def search_national_foods(query: str, min_score: float = 0.5) -> List[Dict]:
    """
    Searches authentic Azerbaijani dishes in the local RAG database using
    exact keywords, substring matching, stem matching, and normalized token-overlap scoring.
    """
    if not query:
        return []
        
    query_raw = query.lower()
    query_norm = _normalize_text(query)
    query_tokens = query_norm.split()
    query_stems = {_get_stem(tok) for tok in query_tokens if len(tok) >= 3}
    
    matched_foods = []
    seen_names = set()
    
    for food in _NATIONAL_FOODS:
        food_id = food.get("name_az")
        if food_id in seen_names:
            continue
            
        score = 0.0
        
        # 1. Exact raw keyword matching (highest priority)
        for kw in food.get("keywords", []):
            kw_raw = kw.lower()
            pattern = r'(?:\b|^)' + re.escape(kw_raw) + r'(?:\b|$)'
            if re.search(pattern, query_raw):
                score = max(score, 1.0)
                break
                
        # 2. Normalized keyword / name matching
        if score < 1.0:
            for kw in food.get("keywords", []):
                kw_norm = _normalize_text(kw)
                if not kw_norm:
                    continue
                if kw_norm in query_norm or (len(kw_norm) > 3 and kw_norm in query_tokens):
                    score = max(score, 0.95)
                    break
                    
        # 3. Stem matching across keywords (e.g. 'долму' -> 'долма', 'dovganin' -> 'dovga')
        if score < 0.95:
            for kw in food.get("keywords", []):
                kw_tokens = _normalize_text(kw).split()
                for kw_tok in kw_tokens:
                    if len(kw_tok) >= 3:
                        kw_stem = _get_stem(kw_tok)
                        if kw_stem in query_stems:
                            score = max(score, 0.85)
                            break
                if score >= 0.85:
                    break

        # 4. Name variations matching (name_az, name_ru, name_en)
        if score < 0.85:
            for name_field in ("name_az", "name_ru", "name_en"):
                name_val = food.get(name_field, "")
                name_norm = _normalize_text(name_val)
                if name_norm and (name_norm in query_norm or any(s in query_stems for s in [_get_stem(t) for t in name_norm.split() if len(t) >= 4])):
                    score = max(score, 0.8)
                    break
                    
        # 5. Token overlap
        if score < 0.8 and query_tokens:
            dish_token_pool = set()
            for kw in food.get("keywords", []):
                dish_token_pool.update(_normalize_text(kw).split())
            dish_token_pool.update(_normalize_text(food.get("name_az", "")).split())
            dish_token_pool.update(_normalize_text(food.get("name_ru", "")).split())
            
            overlap = set(query_tokens).intersection(dish_token_pool)
            if overlap:
                stop_words = {"ve", "va", "ile", "i", "s", "bir", "iki", "q", "g", "and", "with", "a", "ya", "yel"}
                meaningful_overlap = overlap - stop_words
                if meaningful_overlap:
                    score = max(score, 0.6 + (0.1 * len(meaningful_overlap)))
        
        if score >= min_score:
            matched_foods.append((score, food))
            seen_names.add(food_id)
            
    # Sort by relevance score descending
    matched_foods.sort(key=lambda x: x[0], reverse=True)
    return [food for _, food in matched_foods]


def search_national_food(query: str) -> Optional[Dict]:
    """Returns the single top-matching national dish if found."""
    foods = search_national_foods(query)
    return foods[0] if foods else None


def build_national_food_context(query: str) -> str:
    """
    Constructs a formatted RAG context block containing authentic nutrient benchmarks
    for all matched Azerbaijani national dishes.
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
