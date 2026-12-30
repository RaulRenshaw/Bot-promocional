import logging
import secrets
import uuid
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Header, HTTPException, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select, func, text
from app.db import ensure_schema_current, SessionLocal
from app.models import Product, Publication, AutomationJob, PerformanceMetric, CollectionRun
from app.core.logging import configure_logging
from app.repositories.offers import OfferRepository
from app.repositories.catalog import MarketplaceRepository, ProductRepository, ChannelRepository
from app.repositories.publications import PublicationRepository
from app.collectors.base import Offer as CollectedOffer
from app.config import settings
from app.services.scoring import score_offer
from app.services.content import build_caption
from app.publishers.telegram import publish_photo
from app.core.errors import IntegrationError

app = FastAPI(title="PromoBot API", version="0.1.0")
logger = logging.getLogger(__name__)


@app.get("/")
def dashboard_page():
    return FileResponse(Path(__file__).resolve().parents[1] / "static" / "dashboard.html")


class ManualOfferRequest(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    price: float = Field(gt=0, le=10_000_000)
    affiliate_url: HttpUrl
    image_url: HttpUrl | None = None


class MetricRequest(BaseModel):
    publication_id: int | None = None
    product_id: int | None = None
    channel: str | None = Field(default=None, max_length=30)
    metric_name: str = Field(min_length=1, max_length=60)
    value: float = Field(ge=0)
    source: str = Field(default="manual", max_length=60)


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    if not settings.admin_api_key:
        if settings.app_env == "production":
            raise HTTPException(status_code=503, detail="Admin authentication is not configured")
        return
    if not x_admin_key or not secrets.compare_digest(x_admin_key, settings.admin_api_key):
        raise HTTPException(status_code=401, detail="Invalid admin API key")


def _is_mercado_livre_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = {
        "mercadolivre.com.br", "www.mercadolivre.com.br", "meli.la",
        "mercadolibre.com", "www.mercadolibre.com",
    }
    return parsed.scheme == "https" and host in allowed

@app.on_event("startup")
def startup():
    configure_logging()
    ensure_schema_current()
    logger.info("PromoBot API started", extra={"event": "api_started"})

@app.get("/health")
def health():
    return {"status": "ok", "environment": settings.app_env}

@app.get("/health/ready")
def readiness():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception as exc:
        logger.exception("Readiness check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

@app.get("/dashboard/summary", dependencies=[Depends(require_admin)])
def summary():
    with SessionLocal() as db:
        return {
            "products": db.scalar(select(func.count()).select_from(Product)) or 0,
            "published": db.scalar(select(func.count()).select_from(Publication).where(Publication.status == "published")) or 0,
            "failed": db.scalar(select(func.count()).select_from(Publication).where(Publication.status == "failed")) or 0,
            "queued": db.scalar(select(func.count()).select_from(Publication).where(Publication.status.in_(["queued", "retry", "processing"]))) or 0,
        }

@app.get("/dashboard/products", dependencies=[Depends(require_admin)])
def products(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0), status: str | None = None, marketplace: str | None = None, q: str | None = None):
    with SessionLocal() as db:
        statement = select(Product)
        if status: statement = statement.where(Product.status == status)
        if marketplace: statement = statement.where(Product.marketplace == marketplace)
        if q: statement = statement.where(Product.title.ilike(f"%{q}%"))
        total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = db.scalars(statement.order_by(Product.created_at.desc()).offset(offset).limit(limit)).all()
        return {"items": [{"id": p.id, "marketplace": p.marketplace, "title": p.title, "price": p.price,
                 "score": p.score, "score_breakdown": p.score_breakdown, "score_reasons": p.score_reasons,
                 "status": p.status, "affiliate_url": p.affiliate_url} for p in rows], "total": total, "limit": limit, "offset": offset}

@app.get("/dashboard/products/{product_id}/price-history", dependencies=[Depends(require_admin)])
def product_price_history(product_id: int, limit: int = 100):
    with SessionLocal() as db:
        rows = OfferRepository.price_history(db, product_id, limit=min(max(limit, 1), 500))
        return [{"price": row.price, "currency": row.currency, "observed_at": row.observed_at} for row in rows]


@app.get("/dashboard/publications", dependencies=[Depends(require_admin)])
def publications(limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), status: str | None = None, channel: str | None = None, q: str | None = None):
    with SessionLocal() as db:
        statement = select(Publication)
        if status: statement = statement.where(Publication.status == status)
        if channel: statement = statement.where(Publication.channel == channel)
        if q: statement = statement.join(Product).where(Product.title.ilike(f"%{q}%"))
        total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = db.scalars(statement.order_by(Publication.created_at.desc()).offset(offset).limit(limit)).all()
        return {"items": [{"id": p.id, "product_id": p.product_id, "title": p.product.title, "channel": p.channel,
                 "status": p.status, "attempts": p.attempts, "error": p.error, "created_at": p.created_at,
                 "external_message_id": p.external_message_id} for p in rows], "total": total, "limit": limit, "offset": offset}


@app.get("/dashboard/collection-runs", dependencies=[Depends(require_admin)])
def collection_runs(limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), marketplace: str | None = None, status: str | None = None, keyword: str | None = None):
    with SessionLocal() as db:
        statement = select(CollectionRun)
        if marketplace: statement = statement.where(CollectionRun.marketplace == marketplace)
        if status: statement = statement.where(CollectionRun.status == status)
        if keyword: statement = statement.where(CollectionRun.keyword.ilike(f"%{keyword}%"))
        total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = db.scalars(statement.order_by(CollectionRun.started_at.desc()).offset(offset).limit(limit)).all()
        return {"items": [{"id": r.id, "marketplace": r.marketplace, "keyword": r.keyword, "status": r.status,
                          "offers_found": r.offers_found, "offers_accepted": r.offers_accepted,
                          "publications_queued": r.publications_queued, "duration_ms": r.duration_ms,
                          "error_code": r.error_code, "started_at": r.started_at} for r in rows], "total": total}


@app.get("/dashboard/integrations", dependencies=[Depends(require_admin)])
def integration_status():
    configured = {
        "shopee": bool(settings.shopee_app_id and settings.shopee_secret),
        "mercado_livre": bool(settings.meli_affiliate_url_template and "{item_id}" in settings.meli_affiliate_url_template),
        "amazon": bool(settings.amazon_creator_credential_id and settings.amazon_creator_credential_secret and settings.amazon_partner_tag),
        "telegram": bool(settings.telegram_token and settings.telegram_chat_id),
        "whatsapp": bool(settings.whatsapp_access_token and settings.whatsapp_phone_number_id and settings.whatsapp_recipient and settings.whatsapp_template_name and settings.whatsapp_recipient_opted_in),
        "instagram": bool(settings.instagram_access_token and settings.instagram_user_id),
    }
    return [{"provider": name, "status": "configured_unverified" if ready else "not_configured",
             "configured": ready, "verification": "No live platform verification is performed by this endpoint."}
            for name, ready in configured.items()]


@app.get("/dashboard/jobs", dependencies=[Depends(require_admin)])
def jobs(limit: int = Query(default=100, ge=1, le=500)):
    with SessionLocal() as db:
        rows = db.scalars(select(AutomationJob).order_by(AutomationJob.scheduled_at.desc()).limit(limit)).all()
        return [{"id": j.id, "type": j.job_type, "status": j.status, "scheduled_at": j.scheduled_at,
                 "attempts": j.attempts, "error": j.last_error} for j in rows]


@app.get("/dashboard/analytics", dependencies=[Depends(require_admin)])
def analytics():
    with SessionLocal() as db:
        channel_rows = db.execute(select(Publication.channel, Publication.status, func.count()).group_by(Publication.channel, Publication.status)).all()
        metric_rows = db.execute(select(PerformanceMetric.metric_name, func.sum(PerformanceMetric.value), func.count()).group_by(PerformanceMetric.metric_name)).all()
        return {"publications_by_channel_status": [{"channel": c, "status": s, "count": n} for c, s, n in channel_rows],
                "observed_metrics": [{"name": name, "total": total, "observations": count} for name, total, count in metric_rows],
                "attribution_note": "Cliques e conversões aparecem somente quando uma integração ou operador registra dados reais."}


@app.post("/dashboard/analytics/metrics", dependencies=[Depends(require_admin)])
def record_metric(request: MetricRequest):
    with SessionLocal() as db:
        metric = PerformanceMetric(**request.model_dump())
        db.add(metric)
        db.commit()
        return {"id": metric.id, "status": "recorded"}


@app.post("/offers/manual/mercado-livre/publish")
def publish_manual_mercado_livre_offer(
    request: ManualOfferRequest,
    x_manual_post_key: str | None = Header(default=None),
):
    """Publish a user-supplied Mercado Livre affiliate link to configured Telegram."""
    if not settings.manual_post_api_key:
        raise HTTPException(status_code=503, detail="Manual publishing is not configured")
    if not x_manual_post_key or not secrets.compare_digest(x_manual_post_key, settings.manual_post_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")
    affiliate_url = str(request.affiliate_url)
    if not _is_mercado_livre_url(affiliate_url):
        raise HTTPException(status_code=422, detail="Affiliate URL must use a Mercado Livre domain")

    external_id = f"manual-{uuid.uuid4().hex}"
    offer = CollectedOffer(
        marketplace="mercado_livre",
        external_id=external_id,
        title=request.title.strip(),
        price=request.price,
        image_url=str(request.image_url) if request.image_url else None,
        affiliate_url=affiliate_url,
    )
    score = score_offer(offer.title, offer.price, offer.image_url, offer.affiliate_url)

    with SessionLocal() as db:
        MarketplaceRepository.ensure(db, offer.marketplace)
        product = ProductRepository.add(
            db, marketplace=offer.marketplace, external_id=offer.external_id,
            title=offer.title, price=offer.price, image_url=offer.image_url,
            affiliate_url=offer.affiliate_url, score=score, status="manual_pending",
        )
        recorded_offer = OfferRepository.record_observation(db, product, offer)
        ChannelRepository.ensure(db, "telegram")
        try:
            publish_photo(offer.image_url, build_caption(offer))
            PublicationRepository.record(
                db, product_id=product.id, offer_id=recorded_offer.id, channel="telegram",
                status="published", idempotency_key=f"manual:{uuid.uuid4().hex}",
            )
            product.status = "published"
            db.commit()
            return {"status": "published", "product_id": product.id, "score": score}
        except IntegrationError as exc:
            PublicationRepository.record(
                db, product_id=product.id, offer_id=recorded_offer.id, channel="telegram",
                status="failed", error=exc.code, idempotency_key=f"manual:{uuid.uuid4().hex}",
            )
            product.status = "publication_failed"
            db.commit()
            logger.warning(
                "Manual publication failed",
                extra={"event": "publication_failed", "context": {"product_id": product.id, "error_code": exc.code, "retryable": exc.retryable}},
            )
            raise HTTPException(status_code=502, detail="Telegram publication failed") from exc
