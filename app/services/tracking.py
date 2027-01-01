import logging
import secrets
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import IntegrationError
from app.models import TrackedLink

logger = logging.getLogger(__name__)


def tracking_base_url() -> str | None:
    """Public base used for our own click redirect, only when enabled and configured."""
    if not settings.tracking_redirect_enabled:
        return None
    base = (settings.public_base_url or "").strip().rstrip("/")
    if not base.startswith(("https://", "http://")):
        return None
    return base


def resolve_offer_url_for_channel(marketplace: str, affiliate_url: str, channel: str) -> str:
    """Add native per-channel attribution when the store supports it; never break the link."""
    if not affiliate_url:
        return affiliate_url
    if marketplace == "shopee" and settings.shopee_subids_enabled:
        try:
            from app.collectors.shopee import generate_short_link

            tracked = generate_short_link(affiliate_url, [channel])
            if tracked:
                return tracked
        except IntegrationError as exc:
            logger.warning("Shopee subId link generation failed; using original link",
                           extra={"event": "shopee_subid_failed", "context": {"error_code": exc.code}})
    elif marketplace == "amazon" and settings.amazon_subtag_enabled:
        return add_query_param(affiliate_url, "ascsubtag", f"promobot-{channel}")
    return affiliate_url


def add_query_param(url: str, key: str, value: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.setdefault(key, value)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def create_tracked_link(session: Session, *, product_id: int | None, publication_id: int | None,
                        channel: str, target_url: str) -> TrackedLink:
    for _ in range(5):
        token = secrets.token_urlsafe(8)
        if session.scalar(select(TrackedLink.id).where(TrackedLink.token == token)) is None:
            break
    else:
        raise RuntimeError("Could not allocate a unique tracking token")
    link = TrackedLink(token=token, product_id=product_id,
                       publication_id=publication_id, channel=channel, target_url=target_url)
    session.add(link)
    session.flush()
    return link


def public_link(link: TrackedLink) -> str:
    base = tracking_base_url()
    if base:
        return f"{base}/r/{link.token}"
    return link.target_url
