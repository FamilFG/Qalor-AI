import json
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from .schemas import (
    ChatRequest,
    ChatResponse,
    MacroNutrients,
    MessageContext,
    UserProfile,
)
from .nvidia_client import ask_text, ask_vision, ask_text_stream, transcribe_audio
from .food_client import get_by_barcode, search_by_name
from .national_foods import build_national_food_context
from .security import verify_api_key
from .prompts import (
    build_product_context,
    build_user_prompt,
    parse_llm_json_response,
    build_system_prompt,
)

logger = logging.getLogger(__name__)
limiter = Limiter(key_func=get_remote_address)

# All routes in this router require X-Internal-API-Key verification
router = APIRouter(dependencies=[Depends(verify_api_key)])


def _prepare_chat_messages(req: ChatRequest, product=None) -> list[dict]:
    """Helper to assemble RAG context, system prompt, and dialog history messages."""
    national_context = build_national_food_context(req.message)
    product_context = build_product_context(product)
    
    combined_context = ""
    if national_context and product_context:
        combined_context = f"{national_context}\n\n{product_context}"
    elif national_context:
        combined_context = national_context
    else:
        combined_context = product_context

    user_prompt = build_user_prompt(req.message, combined_context, language=req.language or "auto")
    sys_prompt = build_system_prompt(req.user_profile.model_dump() if req.user_profile else None)
    
    messages = [{"role": "system", "content": sys_prompt}]
    
    # Dialog memory: include last 6 messages
    history_window = req.history[-6:] if req.history else []
    for msg in history_window:
        messages.append({"role": msg.role, "content": msg.content})
        
    messages.append({"role": "user", "content": user_prompt})
    return messages


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("20/minute")
async def chat(request: Request, req: ChatRequest):
    """
    Core AI assistant endpoint with intent detection, itemized meal logging (logged_items),
    micronutrient calculation, and multi-modal photo analysis.
    """
    logger.info(f"Chat request received: intent detection for message='{req.message}'")

    # ── Scenario 1: Photo / Vision ──────────────────────────────────────────
    if req.image_base64:
        try:
            sys_prompt = build_system_prompt(req.user_profile.model_dump() if req.user_profile else None)
            raw_answer = await ask_vision(
                system_prompt=sys_prompt,
                user_text=req.message or "What food is this? Estimate portion weight and macros.",
                image_base64=req.image_base64,
            )
            llm_response = parse_llm_json_response(raw_answer, req.message)
            
            macros = None
            if any([llm_response.calories is not None, llm_response.protein is not None, llm_response.fat is not None, llm_response.carbs is not None]):
                macros = MacroNutrients(
                    calories=llm_response.calories,
                    protein=llm_response.protein,
                    fat=llm_response.fat,
                    carbs=llm_response.carbs,
                    fiber=llm_response.fiber,
                    sugar=llm_response.sugar,
                    sodium=llm_response.sodium,
                    water_ml=llm_response.water_ml,
                )

            logger.info(f"Vision response parsed: intent={llm_response.intent}")
            return ChatResponse(
                answer=llm_response.answer,
                intent=llm_response.intent,
                meal_type=llm_response.meal_type,
                estimated_macros=macros,
                product_found=False,
                logged_items=llm_response.logged_items or llm_response.vision_items,
                vision_items=llm_response.vision_items,
                suggestions=llm_response.suggestions,
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Vision error: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Vision error: {str(e)}")

    # ── Scenario 2: Barcode or Product Search ──────────────────────────────
    product = None
    if req.product_barcode:
        product = await get_by_barcode(req.product_barcode)
    elif req.product_name:
        product = await search_by_name(req.product_name)

    # ── Scenario 3: Text & RAG ─────────────────────────────────────────────
    messages = _prepare_chat_messages(req, product)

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
            carbs=llm_response.carbs,
            fiber=llm_response.fiber,
            sugar=llm_response.sugar,
            sodium=llm_response.sodium,
            water_ml=llm_response.water_ml,
        )

    logger.info(f"Text response parsed: intent={llm_response.intent}, macros={macros}")

    return ChatResponse(
        answer=llm_response.answer,
        intent=llm_response.intent,
        meal_type=llm_response.meal_type,
        estimated_macros=macros,
        product_found=product is not None,
        product=product,
        logged_items=llm_response.logged_items,
        vision_items=llm_response.vision_items,
        suggestions=llm_response.suggestions,
    )


@router.post("/chat/stream")
@limiter.limit("20/minute")
async def chat_stream(request: Request, req: ChatRequest):
    """
    Streaming chat endpoint via Server-Sent Events (SSE).
    Streams raw generation tokens in real-time as `data: <token>\n\n`.
    """
    product = None
    if req.product_barcode:
        product = await get_by_barcode(req.product_barcode)
    elif req.product_name:
        product = await search_by_name(req.product_name)

    messages = _prepare_chat_messages(req, product)

    async def event_generator():
        try:
            async for token in ask_text_stream(messages):
                yield f"data: {json.dumps({'token': token})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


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
    Voice chat endpoint. Transcribes audio via Whisper and processes via the main AI engine.
    """
    logger.info(f"Voice chat request received: file={audio.filename}")
    
    # 1. Transcribe audio
    audio_bytes = await audio.read()
    transcribed_text = await transcribe_audio(audio_bytes, audio.filename)
    logger.info(f"Transcribed text: '{transcribed_text}'")
    
    # 2. Parse history and profile from multipart form data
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

    # 3. Create ChatRequest and process
    chat_req = ChatRequest(
        message=transcribed_text,
        language=language,
        history=history,
        user_profile=user_profile
    )
    
    return await chat(request, chat_req)
