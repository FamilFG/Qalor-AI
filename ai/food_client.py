import json
import os
import httpx
from typing import Dict, Tuple, Optional
from cachetools import TTLCache
from .schemas import ProductInfo
import logging
from config import settings
try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None

logger = logging.getLogger(__name__)

# Try initializing Redis client if REDIS_URL environment variable is present
redis_client = None
REDIS_URL = getattr(settings, "REDIS_URL", None) or os.getenv("REDIS_URL")

BASE_URL = "https://world.openfoodfacts.org"
FIELDS = "product_name,nutriments,nutriscore_grade,ingredients_text,image_url"
TIMEOUT = 8.0
USER_AGENT = "QalorAI-Backend/1.0 (https://qalorai.az; contact@qalorai.az)"

USDA_BASE_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"

# Global HTTP client instance (managed via lifespan)
_http_client: Optional[httpx.AsyncClient] = None

# Внутренний fallback-кэш в памяти (LRU, 1 час TTL)
cache = TTLCache(maxsize=2000, ttl=3600)


async def init_food_client() -> None:
    """Инициализация глобальных сетевых клиентов при старте FastAPI."""
    global _http_client, redis_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT}
        )
        logger.info("Shared httpx.AsyncClient initialized.")

    if REDIS_URL and aioredis and redis_client is None:
        try:
            redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
            logger.info(f"Redis cache client connected to {REDIS_URL}")
        except Exception as e:
            logger.warning(f"Failed to initialize Redis client ({e}). Falling back to TTLCache.")


async def close_food_client() -> None:
    """Закрытие сетевых ресурсов при завершении работы FastAPI."""
    global _http_client, redis_client
    if _http_client is not None and not _http_client.is_closed:
        await _http_client.aclose()
        _http_client = None
        logger.info("Shared httpx.AsyncClient closed.")

    if redis_client is not None:
        try:
            await redis_client.aclose()
            logger.info("Redis cache client closed.")
        except Exception as e:
            logger.warning(f"Error closing Redis client: {e}")
        redis_client = None


def _get_client() -> httpx.AsyncClient:
    """Получить открытый httpx клиент (авто-создание fallback при вызове вне lifespan)."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT}
        )
    return _http_client


def _safe_float(val) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _extract(raw: dict) -> ProductInfo:
    """Вытащить нужные поля из сырого ответа OpenFoodFacts."""
    n = raw.get("nutriments", {})
    
    cal = n.get("energy-kcal_100g") or n.get("energy-kcal") or n.get("energy-kcal_value")
    if cal is None and n.get("energy_100g") is not None:
        try:
            cal = float(n["energy_100g"]) / 4.184
        except (ValueError, TypeError):
            cal = None

    return ProductInfo(
        name=raw.get("product_name") or "Unknown",
        calories=_safe_float(cal),
        protein=_safe_float(n.get("proteins_100g") or n.get("proteins")),
        fat=_safe_float(n.get("fat_100g") or n.get("fat")),
        carbs=_safe_float(n.get("carbohydrates_100g") or n.get("carbohydrates")),
        sugar=_safe_float(n.get("sugars_100g") or n.get("sugars")),
        nutriscore=(raw.get("nutriscore_grade") or "?").upper(),
        ingredients=(raw.get("ingredients_text") or "")[:400],
    )


async def _get_from_cache(key: str) -> Tuple[bool, Optional[ProductInfo]]:
    """Проверить сначала Redis, потом TTLCache."""
    if redis_client:
        try:
            val = await redis_client.get(key)
            if val is not None:
                if val == "null":
                    return True, None
                return True, ProductInfo.model_validate_json(val)
        except Exception as e:
            logger.warning(f"Redis cache read error for {key}: {e}")

    if key in cache:
        return True, cache[key]

    return False, None


async def _set_to_cache(key: str, product: Optional[ProductInfo]) -> None:
    """Записать в Redis и TTLCache."""
    cache[key] = product
    if redis_client:
        try:
            data_str = product.model_dump_json() if product else "null"
            await redis_client.setex(key, 3600, data_str)
        except Exception as e:
            logger.warning(f"Redis cache write error for {key}: {e}")


async def get_by_barcode(barcode: str) -> ProductInfo | None:
    """Найти продукт по штрихкоду через OpenFoodFacts."""
    cache_key = f"barcode:{barcode}"
    
    hit, cached_product = await _get_from_cache(cache_key)
    if hit:
        return cached_product

    product = None
    try:
        client = _get_client()
        r = await client.get(
            f"{BASE_URL}/api/v2/product/{barcode}.json",
            params={"fields": FIELDS},
        )
        data = r.json()
        if data.get("status") == 1 and data.get("product"):
            product = _extract(data["product"])
    except Exception as e:
        logger.warning(f"Error fetching barcode {barcode}: {e}")

    await _set_to_cache(cache_key, product)
    return product


async def _search_usda_by_name(name: str) -> ProductInfo | None:
    """Fallback: Найти продукт по названию через USDA FoodData Central."""
    try:
        client = _get_client()
        r = await client.get(
            USDA_BASE_URL,
            params={
                "api_key": settings.USDA_API_KEY,
                "query": name,
                "pageSize": 1,
                "requireAllWords": "true"
            },
        )
        data = r.json()
        foods = data.get("foods", [])
        if foods:
            food = foods[0]
            nutrients = food.get("foodNutrients", [])
            
            cal, prot, fat, carb, sugar = None, None, None, None, None
            for nut in nutrients:
                num = str(nut.get("nutrientNumber") or "")
                name_str = (nut.get("nutrientName") or "").lower()
                val = nut.get("value")
                
                if num in ("208", "1008") or "energy" in name_str:
                    if cal is None: cal = val
                elif num in ("203", "1003") or "protein" in name_str:
                    if prot is None: prot = val
                elif num in ("204", "1004") or "lipid" in name_str or "fat" in name_str:
                    if fat is None: fat = val
                elif num in ("205", "1005") or "carbohydrate" in name_str:
                    if carb is None: carb = val
                elif num in ("269", "2000", "1063") or "sugar" in name_str:
                    if sugar is None: sugar = val

            return ProductInfo(
                name=food.get("description", "Unknown USDA Food"),
                calories=_safe_float(cal),
                protein=_safe_float(prot),
                fat=_safe_float(fat),
                carbs=_safe_float(carb),
                sugar=_safe_float(sugar),
                nutriscore=None, # USDA doesn't have nutriscore
                ingredients=(food.get("ingredients") or "")[:400]
            )
    except Exception as e:
        logger.warning(f"USDA search error for {name}: {e}")
    return None


async def search_by_name(name: str) -> ProductInfo | None:
    """Найти продукт по названию: сначала OpenFoodFacts, при неудаче USDA."""
    cache_key = f"name:{name.lower().strip()}"
    
    hit, cached_product = await _get_from_cache(cache_key)
    if hit:
        return cached_product

    product = None
    try:
        client = _get_client()
        r = await client.get(
            f"{BASE_URL}/cgi/search.pl",
            params={
                "search_terms": name,
                "action": "process",
                "json": 1,
                "page_size": 1,
                "fields": FIELDS,
            },
        )
        products = r.json().get("products", [])
        if products:
            product = _extract(products[0])
    except Exception as e:
        logger.warning(f"Error searching OpenFoodFacts by name {name}: {e}")

    # Fallback to USDA if OpenFoodFacts returns nothing
    if not product:
        logger.info(f"OpenFoodFacts missed '{name}', falling back to USDA API.")
        product = await _search_usda_by_name(name)

    await _set_to_cache(cache_key, product)
    return product

