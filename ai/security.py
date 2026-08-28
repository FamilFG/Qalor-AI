import secrets
from fastapi import Header, HTTPException, status
from config import settings


def verify_api_key(x_internal_api_key: str = Header(None, alias="X-Internal-API-Key")):
    """
    Проверка секретного API ключа для защиты от сторонних вызовов.
    Java бэкенд отправляет заголовок: X-Internal-API-Key: <INTERNAL_API_KEY>
    """
    expected_key = settings.INTERNAL_API_KEY

    if not expected_key:
        if settings.ENVIRONMENT.lower() == "development":
            return
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Server configuration error or API key missing",
        )

    if not x_internal_api_key or not secrets.compare_digest(x_internal_api_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Internal-API-Key header",
        )
