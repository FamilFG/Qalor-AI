from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional


class IntentEnum(str, Enum):
    LOG_MEAL = "LOG_MEAL"            # Юзер съел или заносит еду в дневник
    QUERY_NUTRITION = "QUERY_NUTRITION"# Юзер просто интересуется информацией/КБЖУ
    OFF_TOPIC = "OFF_TOPIC"          # Вопрос не о еде или здоровье


class MealTypeEnum(str, Enum):
    BREAKFAST = "breakfast"  # Завтрак
    LUNCH = "lunch"          # Обед
    DINNER = "dinner"        # Ужин
    SNACK = "snack"          # Перекус


class MacroNutrients(BaseModel):
    calories: Optional[float] = Field(None, description="Калории (ккал)")
    protein: Optional[float] = Field(None, description="Белки (г)")
    fat: Optional[float] = Field(None, description="Жиры (г)")
    carbs: Optional[float] = Field(None, description="Углеводы (г)")


class ProductInfo(BaseModel):
    name: str
    calories: Optional[float] = None
    protein: Optional[float] = None
    fat: Optional[float] = None
    carbs: Optional[float] = None
    sugar: Optional[float] = None
    nutriscore: Optional[str] = None
    ingredients: Optional[str] = None


class MessageContext(BaseModel):
    role: str
    content: str

class UserProfile(BaseModel):
    age: Optional[int] = None
    weight_kg: Optional[float] = None
    goal: Optional[str] = None
    allergies: Optional[str] = None
    custom_notes: Optional[str] = None

class ChatRequest(BaseModel):
    message: str
    product_barcode: Optional[str] = None   # штрихкод (если сканировал)
    product_name: Optional[str] = None      # название (если вводил текст)
    image_base64: Optional[str] = None      # фото еды (base64)
    language: Optional[str] = "auto"        # язык ответа: "az", "ru", "en", "auto"
    history: list[MessageContext] = Field(default_factory=list)
    user_profile: Optional[UserProfile] = None


class VisionItem(BaseModel):
    item_name: str
    weight_guess_g: Optional[float] = None
    calories: Optional[float] = None
    protein: Optional[float] = None
    fat: Optional[float] = None
    carbs: Optional[float] = None

class ChatResponse(BaseModel):
    answer: str
    intent: IntentEnum = IntentEnum.QUERY_NUTRITION
    meal_type: Optional[MealTypeEnum] = None
    estimated_macros: Optional[MacroNutrients] = None
    product_found: bool
    product: Optional[ProductInfo] = None
    vision_items: Optional[list[VisionItem]] = None

class LLMResponse(BaseModel):
    answer: str = Field(description="The conversational text answer in the user's language. Keep it concise.")
    intent: IntentEnum = Field(description="The intent classification.")
    meal_type: Optional[MealTypeEnum] = Field(None, description="Type of meal (if applicable).")
    calories: Optional[float] = Field(None, description="Calories (kcal)")
    protein: Optional[float] = Field(None, description="Protein (g)")
    fat: Optional[float] = Field(None, description="Fat (g)")
    carbs: Optional[float] = Field(None, description="Carbohydrates (g)")
    vision_items: Optional[list[VisionItem]] = Field(None, description="List of recognized items if this is a vision/image request.")
