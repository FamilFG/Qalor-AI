import logging
from fastapi import APIRouter, HTTPException, Depends, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from .schemas import ChatRequest, ChatResponse, MacroNutrients
from .nvidia_client import ask_text, ask_vision
from .food_client import get_by_barcode, search_by_name
from .national_foods import build_national_food_context
from .security import verify_api_key
from .prompts import (
    SYSTEM_PROMPT,
    build_product_context,
    build_user_prompt,
    parse_llm_json_response,
    build_system_prompt,
)

logger = logging.getLogger(__name__)
limiter = Limiter(key_func=get_remote_address)

# Все эндпоинты роутера защищены проверкой X-Internal-API-Key
router = APIRouter(dependencies=[Depends(verify_api_key)])


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("20/minute")
async def chat(request: Request, req: ChatRequest):
    """
    Единый эндпоинт для AI ассистента с классификацией намерений (intent detection),
    выдачей чистых цифр КБЖУ, категорий приема пищи и отказоустойчивостью моделей.
    """
    logger.info(f"Chat request received: intent detection for message='{req.message}'")

    # ── Сценарий 1: Фото ────────────────────────────────────────────────────
    if req.image_base64:
        try:
            sys_prompt = build_system_prompt(req.user_profile.model_dump() if req.user_profile else None)
            raw_answer = await ask_vision(
                system_prompt=sys_prompt,
                user_text=req.message or "Что это за еда? Оцени калорийность и БЖУ.",
                image_base64=req.image_base64,
            )
            llm_response = parse_llm_json_response(raw_answer, req.message)
            
            macros = None
            if any([llm_response.calories is not None, llm_response.protein is not None, llm_response.fat is not None, llm_response.carbs is not None]):
                macros = MacroNutrients(
                    calories=llm_response.calories,
                    protein=llm_response.protein,
                    fat=llm_response.fat,
                    carbs=llm_response.carbs
                )

            logger.info(f"Vision response parsed: intent={llm_response.intent}")
            return ChatResponse(
                answer=llm_response.answer,
                intent=llm_response.intent,
                meal_type=llm_response.meal_type,
                estimated_macros=macros,
                product_found=False,
                vision_items=llm_response.vision_items,
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Vision error: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Vision error: {str(e)}")

    # ── Сценарий 2 & 3: Штрихкод или название ───────────────────────────────
    product = None

    if req.product_barcode:
        product = await get_by_barcode(req.product_barcode)

    elif req.product_name:
        product = await search_by_name(req.product_name)

    # ── RAG: Поиск национальных блюд ───────────────────────────────────────
    national_context = build_national_food_context(req.message)
    product_context = build_product_context(product)
    
    combined_context = ""
    if national_context and product_context:
        combined_context = f"{national_context}\n\n{product_context}"
    elif national_context:
        combined_context = national_context
    else:
        combined_context = product_context

    # ── Разделение System Prompt и User Prompt ────────────────────────────────
    user_prompt = build_user_prompt(req.message, combined_context, language=req.language or "auto")
    sys_prompt = build_system_prompt(req.user_profile.model_dump() if req.user_profile else None)
    
    messages = [{"role": "system", "content": sys_prompt}]
    
    # Оптимизация истории: подшиваем последние 6 сообщений чата
    history_window = req.history[-6:] if req.history else []
    for msg in history_window:
        messages.append({"role": msg.role, "content": msg.content})
        
    messages.append({"role": "user", "content": user_prompt})

    try:
        raw_answer = await ask_text(messages)
    except Exception as e:
        logger.error(f"AI text error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"AI error: {str(e)}")

    llm_response = parse_llm_json_response(raw_answer, req.message)
    
    macros = None
    if any([llm_response.calories is not None, llm_response.protein is not None, llm_response.fat is not None, llm_response.carbs is not None]):
        macros = MacroNutrients(
            calories=llm_response.calories,
            protein=llm_response.protein,
            fat=llm_response.fat,
            carbs=llm_response.carbs
        )

    logger.info(f"Text response parsed: intent={llm_response.intent}, macros={macros}")

    return ChatResponse(
        answer=llm_response.answer,
        intent=llm_response.intent,
        meal_type=llm_response.meal_type,
        estimated_macros=macros,
        product_found=product is not None,
        product=product,
        vision_items=llm_response.vision_items,
    )

from fastapi import UploadFile, File, Form
import json
from .schemas import MessageContext, UserProfile
from .nvidia_client import transcribe_audio

@router.post("/voice", response_model=ChatResponse)
@limiter.limit("10/minute")
async def voice_chat(
    request: Request,
    audio: UploadFile = File(...),
    history_json: str = Form("[]"),
    user_profile_json: str = Form("{}"),
    language: str = Form("auto")
):
    """
    Эндпоинт для голосового ввода. Транскрибирует аудио и прогоняет через основной ИИ.
    """
    logger.info(f"Voice chat request received: file={audio.filename}")
    
    # 1. Транскрибируем аудио
    audio_bytes = await audio.read()
    transcribed_text = await transcribe_audio(audio_bytes, audio.filename)
    logger.info(f"Transcribed text: '{transcribed_text}'")
    
    # 2. Парсим историю и профиль из Form data (поскольку это multipart request)
    try:
        h_json = history_json.strip() if history_json else "[]"
        p_json = user_profile_json.strip() if user_profile_json else "{}"
        if not h_json: h_json = "[]"
        if not p_json: p_json = "{}"

        history_data = json.loads(h_json)
        profile_data = json.loads(p_json)
        
        history = [MessageContext(**msg) for msg in history_data]
        user_profile = UserProfile(**profile_data) if profile_data else None
    except Exception as e:
        logger.error(f"Failed to parse form data: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON in history_json or user_profile_json")

    # 3. Формируем ChatRequest и переиспользуем основную логику chat()
    chat_req = ChatRequest(
        message=transcribed_text,
        language=language,
        history=history,
        user_profile=user_profile
    )
    
    # Прямой вызов асинхронной функции chat
    return await chat(request, chat_req)
