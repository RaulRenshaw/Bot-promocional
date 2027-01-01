from pathlib import Path
import requests
from app.config import settings
from app.core.errors import IntegrationError

_API_URL = "https://api.telegram.org/bot{token}/{method}"
_MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _post(method: str, data: dict, files: dict | None = None) -> dict:
    url = _API_URL.format(token=settings.telegram_token, method=method)
    try:
        if files:
            response = requests.post(url, data=data, files=files, timeout=60)
        else:
            response = requests.post(url, json=data, timeout=45)
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("telegram", "publish", retryable=True) from exc
    return result


def _message_id(result: dict) -> str | None:
    if not isinstance(result, dict) or not result.get("ok"):
        code = result.get("error_code") if isinstance(result, dict) else None
        retryable = code is None or code == 429 or (isinstance(code, int) and code >= 500)
        raise IntegrationError("telegram", "publish", retryable=retryable)
    message = result.get("result") or {}
    return str(message.get("message_id")) if message.get("message_id") is not None else None


def _send_text(caption: str) -> str | None:
    return _message_id(_post("sendMessage", {"chat_id": settings.telegram_chat_id, "text": caption}))


def _send_photo_bytes(photo: bytes, caption: str) -> str | None:
    files = {"photo": ("offer.jpg", photo, "image/jpeg")}
    data = {"chat_id": settings.telegram_chat_id, "caption": caption}
    return _message_id(_post("sendPhoto", data, files=files))


def _download_image(image_url: str) -> bytes | None:
    """Baixa a imagem localmente quando o Telegram não consegue buscá-la pela URL."""
    try:
        response = requests.get(image_url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        response.raise_for_status()
    except requests.RequestException:
        return None
    content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/") or len(response.content) > _MAX_IMAGE_BYTES:
        return None
    return response.content


def publish_photo(image_url: str | None, caption: str) -> str | None:
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise IntegrationError("telegram", "configuration")
    if not image_url:
        return _send_text(caption)
    local_file = Path(image_url) if not str(image_url).startswith(("http://", "https://")) else None
    if local_file is not None and local_file.is_file():
        return _send_photo_bytes(local_file.read_bytes(), caption)
    if local_file is not None:
        return _send_text(caption)

    # 1) caminho normal: Telegram baixa a imagem pela URL.
    result = _post("sendPhoto", {"chat_id": settings.telegram_chat_id, "photo": image_url, "caption": caption})
    if isinstance(result, dict) and result.get("ok"):
        return _message_id(result)
    code = result.get("error_code") if isinstance(result, dict) else None
    if code != 400:
        # 429/5xx/rede: erro original (retentável), sem mascarar.
        return _message_id(result)

    # 2) o Telegram recusou a URL (ex.: "failed to get HTTP URL content"):
    #    baixamos aqui e enviamos os bytes diretamente.
    photo = _download_image(str(image_url))
    if photo is not None:
        return _send_photo_bytes(photo, caption)

    # 3) último recurso: publicar o texto da oferta sem imagem.
    return _send_text(caption)
