from __future__ import annotations

import requests
from app.config import settings
from app.core.errors import IntegrationError


def publish_instagram_media(
    media_url: str,
    caption: str,
    is_video: bool = False,
) -> str | None:
    """Publish an image or video (Reels) to Instagram via Meta Graph API."""
    if not settings.instagram_access_token or not settings.instagram_user_id:
        raise IntegrationError("instagram", "configuration")

    api_version = getattr(settings, "meta_api_version", "v27.0") or "v27.0"
    base_url = f"https://graph.facebook.com/{api_version}/{settings.instagram_user_id}"

    container_payload: dict[str, str] = {
        "caption": caption,
        "access_token": settings.instagram_access_token,
    }
    if is_video:
        container_payload["media_type"] = "REELS"
        container_payload["video_url"] = media_url
    else:
        container_payload["image_url"] = media_url

    try:
        create_resp = requests.post(f"{base_url}/media", data=container_payload, timeout=45)
        create_resp.raise_for_status()
        creation_id = create_resp.json().get("id")
        if not creation_id:
            raise IntegrationError("instagram", "publish")

        publish_resp = requests.post(
            f"{base_url}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": settings.instagram_access_token,
            },
            timeout=45,
        )
        publish_resp.raise_for_status()
        return publish_resp.json().get("id")
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("instagram", "publish", retryable=True) from exc
