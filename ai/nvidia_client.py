import os
import base64
import io
import asyncio
import logging
from typing import AsyncGenerator
from PIL import Image
from openai import AsyncOpenAI
from fastapi import HTTPException
from tenacity import retry, stop_after_attempt, wait_fixed

from config import settings

logger = logging.getLogger(__name__)

# Global clients
client = None
if settings.NVIDIA_API_KEY:
    client = AsyncOpenAI(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key=settings.NVIDIA_API_KEY,
        timeout=20.0,
    )
else:
    logger.warning("NVIDIA_API_KEY is not set. API calls will fail.")

gemini_client = None
if settings.GEMINI_API_KEY:
    try:
        gemini_client = AsyncOpenAI(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=settings.GEMINI_API_KEY,
        )
    except Exception as e:
        logger.warning(f"Failed to initialize Gemini client: {e}")

PRIMARY_TEXT_MODEL = settings.NVIDIA_MODEL or "meta/llama-3.2-11b-vision-instruct"
TEXT_MODELS_FALLBACK = [
    PRIMARY_TEXT_MODEL,
    "meta/llama-3.2-11b-vision-instruct",
    "meta/llama-3.2-90b-vision-instruct",
]

PRIMARY_VISION_MODEL = settings.NVIDIA_VISION_MODEL or "meta/llama-3.2-11b-vision-instruct"
VISION_MODELS_FALLBACK = [
    PRIMARY_VISION_MODEL,
    "meta/llama-3.2-11b-vision-instruct",
    "meta/llama-3.2-90b-vision-instruct",
]


def _compress_image_sync(image_base64: str, max_size: int = 1024, quality: int = 85) -> str:
    try:
        clean_base64 = image_base64
        if "," in image_base64:
            clean_base64 = image_base64.split(",")[1]

        image_data = base64.b64decode(clean_base64)
        img = Image.open(io.BytesIO(image_data))

        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")

        img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid or corrupted image_base64 format: {str(e)}")


async def compress_image_base64(image_base64: str, max_size: int = 1024, quality: int = 85) -> str:
    return await asyncio.to_thread(_compress_image_sync, image_base64, max_size, quality)


@retry(stop=stop_after_attempt(3), wait=wait_fixed(0.3), reraise=True)
async def ask_text_with_retry(messages: list[dict], model: str, custom_client=None) -> str:
    target_client = custom_client or client
    if not target_client:
        raise ValueError("Client is not initialized.")
    response = await target_client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=1200,
        temperature=0.5,
    )
    return response.choices[0].message.content


async def ask_text(messages: list[dict]) -> str:
    last_exception = None
    for model in TEXT_MODELS_FALLBACK:
        try:
            return await ask_text_with_retry(messages, model)
        except Exception as e:
            last_exception = e
            logger.warning(f"[AI-Client] Text model {model} failed: {e}")

    raise Exception(f"All AI text models failed. Last error: {last_exception}")


async def ask_text_stream(messages: list[dict]) -> AsyncGenerator[str, None]:
    """
    Streams text tokens from the primary AI model for SSE endpoints.
    """
    if not client:
        raise ValueError("AI Client is not initialized.")
        
    for model in TEXT_MODELS_FALLBACK:
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=1200,
                temperature=0.5,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        yield delta
            return
        except Exception as e:
            logger.warning(f"[AI-Client] Streaming model {model} failed: {e}")
            continue

    raise Exception("All AI streaming models failed.")


@retry(stop=stop_after_attempt(3), wait=wait_fixed(0.3), reraise=True)
async def ask_vision_with_retry(messages: list[dict], model: str) -> str:
    if not client:
        raise ValueError("OpenAI Client is not initialized.")
    response = await client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=1200,
        temperature=0.5,
    )
    return response.choices[0].message.content


async def ask_vision(system_prompt: str, user_text: str, image_base64: str) -> str:
    compressed_b64 = await compress_image_base64(image_base64)
    last_exception = None
    
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{compressed_b64}"
                    },
                },
                {
                    "type": "text",
                    "text": user_text,
                },
            ],
        },
    ]

    for model in VISION_MODELS_FALLBACK:
        try:
            return await ask_vision_with_retry(messages, model)
        except Exception as e:
            last_exception = e
            logger.warning(f"[AI-Client] Vision model {model} failed: {e}")

    raise Exception(f"All AI vision models failed. Last error: {last_exception}")


async def transcribe_audio(file_bytes: bytes, filename: str) -> str:
    """
    Transcribes audio to text via NVIDIA / OpenAI Whisper.
    """
    if not client:
        raise ValueError("OpenAI Client is not initialized.")
        
    try:
        audio_file = (filename, file_bytes, "audio/mpeg")
        
        response = await client.audio.transcriptions.create(
            file=audio_file,
            model="openai/whisper-large-v3-turbo"
        )
        return response.text
    except Exception as e:
        logger.error(f"Failed to transcribe audio: {e}")
        raise Exception(f"Transcription failed: {e}")
