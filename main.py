import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from ai.router import router as ai_router
from ai.food_client import init_food_client, close_food_client, redis_client
from config import settings

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from ai import food_client

logger = logging.getLogger(__name__)


def get_real_ip(request: Request) -> str:
    """Извлечение реального IP клиента при работе за Nginx / Java backend proxy."""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    return get_remote_address(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Инициализируем сетевые клиенты и соединения кэша
    await food_client.init_food_client()
    yield
    # Shutdown: Освобождаем ресурсы
    await food_client.close_food_client()


limiter = Limiter(key_func=get_real_ip)

app = FastAPI(title="QalorAI — AI Service", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter

app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.parse_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router, prefix="/ai", tags=["AI"])
app.include_router(ai_router, tags=["AI-Direct"])


@app.get("/health", tags=["Health"])
@app.get("/health/liveness", tags=["Health"])
async def liveness():
    """Liveness probe для Docker / Kubernetes: проверяет, что сервис запущен."""
    return {"status": "healthy", "service": "QalorAI"}


@app.get("/health/readiness", tags=["Health"])
async def readiness():
    """Readiness probe: глубинная проверка доступности кэша и настроек."""
    checks = {
        "nvidia_api_key_set": bool(settings.NVIDIA_API_KEY),
        "redis_connected": False,
    }

    if food_client.redis_client:
        try:
            await food_client.redis_client.ping()
            checks["redis_connected"] = True
        except Exception as e:
            logger.warning(f"Redis readiness check ping error: {e}")
            checks["redis_connected"] = False

    is_ready = checks["nvidia_api_key_set"]
    status_code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(
        status_code=status_code,
        content={"status": "ready" if is_ready else "not_ready", "checks": checks}
    )

