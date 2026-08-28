from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional, List


class IntentEnum(str, Enum):
    LOG_MEAL = "LOG_MEAL"              # User logged a meal or food intake
    QUERY_NUTRITION = "QUERY_NUTRITION"  # User asks a nutrition/diet question
    OFF_TOPIC = "OFF_TOPIC"            # Non-nutrition / off-topic inquiry


class MealTypeEnum(str, Enum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class MacroNutrients(BaseModel):
    calories: Optional[float] = Field(None, description="Calories (kcal)")
    protein: Optional[float] = Field(None, description="Protein (g)")
    fat: Optional[float] = Field(None, description="Fat (g)")
    carbs: Optional[float] = Field(None, description="Carbohydrates (g)")
    fiber: Optional[float] = Field(None, description="Dietary fiber (g)")
    sugar: Optional[float] = Field(None, description="Total sugars (g)")
    sodium: Optional[float] = Field(None, description="Sodium (mg)")
    water_ml: Optional[float] = Field(None, description="Water / liquid volume (ml)")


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
    product_barcode: Optional[str] = None   # Barcode (if scanned)
    product_name: Optional[str] = None      # Product name (if searched)
    image_base64: Optional[str] = None      # Food photo (base64)
    language: Optional[str] = "auto"        # Response language: "az", "ru", "en", "auto"
    history: List[MessageContext] = Field(default_factory=list)
    user_profile: Optional[UserProfile] = None


class FoodItem(BaseModel):
    """Detailed information for individual items within a complex dish or meal."""
    item_name: str = Field(description="Name of the food item or constituent ingredient")
    weight_g: Optional[float] = Field(None, description="Estimated or parsed weight in grams")
    calories: Optional[float] = Field(None, description="Calories for this specific item (kcal)")
    protein: Optional[float] = Field(None, description="Protein (g)")
    fat: Optional[float] = Field(None, description="Fat (g)")
    carbs: Optional[float] = Field(None, description="Carbohydrates (g)")
    fiber: Optional[float] = Field(None, description="Fiber (g)")
    sugar: Optional[float] = Field(None, description="Sugar (g)")
    sodium: Optional[float] = Field(None, description="Sodium (mg)")


# Backward-compatible alias for vision items
VisionItem = FoodItem


class ChatResponse(BaseModel):
    answer: str
    intent: IntentEnum = IntentEnum.QUERY_NUTRITION
    meal_type: Optional[MealTypeEnum] = None
    estimated_macros: Optional[MacroNutrients] = None
    product_found: bool
    product: Optional[ProductInfo] = None
    logged_items: Optional[List[FoodItem]] = None
    vision_items: Optional[List[FoodItem]] = None  # Kept for backward compatibility
    suggestions: Optional[List[str]] = Field(None, description="Quick tap suggestion chips for clarification or follow-up")


class LLMResponse(BaseModel):
    answer: str = Field(description="The conversational text answer in the user's language. Keep it concise.")
    intent: IntentEnum = Field(description="The intent classification.")
    meal_type: Optional[MealTypeEnum] = Field(None, description="Type of meal (if applicable).")
    calories: Optional[float] = Field(None, description="Total calories (kcal)")
    protein: Optional[float] = Field(None, description="Total protein (g)")
    fat: Optional[float] = Field(None, description="Total fat (g)")
    carbs: Optional[float] = Field(None, description="Total carbohydrates (g)")
    fiber: Optional[float] = Field(None, description="Total dietary fiber (g)")
    sugar: Optional[float] = Field(None, description="Total sugars (g)")
    sodium: Optional[float] = Field(None, description="Total sodium (mg)")
    water_ml: Optional[float] = Field(None, description="Total liquid volume (ml)")
    logged_items: Optional[List[FoodItem]] = Field(None, description="Itemized list of foods in the meal.")
    vision_items: Optional[List[FoodItem]] = Field(None, description="List of recognized items from photo.")
    suggestions: Optional[List[str]] = Field(None, description="Quick tap follow-up suggestion chips.")
