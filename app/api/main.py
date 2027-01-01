import hashlib
import logging
import secrets
import tempfile
import uuid
from datetime import datetime, timezone
from io import TextIOWrapper
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Header, HTTPException, Depends, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select, func, text
from app.db import ensure_schema_current, SessionLocal
from app.models import (Product, Publication, AutomationJob, PerformanceMetric, CollectionRun,
                        Coupon, TrackedLink, LinkClick)
from app.services.tracking import tracking_base_url
from app.core.logging import configure_logging
from app.repositories.offers import OfferRepository
from app.repositories.catalog import MarketplaceRepository, ProductRepository, ChannelRepository
from app.repositories.publications import PublicationRepository
from app.collectors.base import Offer as CollectedOffer
from app.config import settings
from app.services.scoring import score_offer
from app.services.content import build_caption
from app.creatives import generate_offer_card
from app.publishers.telegram import publish_photo
from app.core.errors import IntegrationError
from app.services.shopee_bulk import InvalidShopeeSearchUrl, keyword_from_search_url, queue_best_shopee_offers
from app.services.shopee_csv import MAX_CSV_BYTES, InvalidShopeeCsv, parse_shopee_csv, queue_best_csv_offers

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


class ShopeeBulkRequest(BaseModel):
    search_url: HttpUrl
    max_products: int = Field(default=3, ge=1, le=20)


ALLOWED_COUPON_STORES = {"shopee", "amazon", "mercado_livre"}


class CouponRequest(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    store: str | None = Field(default=None, max_length=30)
    description: str | None = Field(default=None, max_length=500)
    discount_text: str | None = Field(default=None, max_length=120)
    min_spend: float | None = Field(default=None, ge=0)
    expires_at: datetime | None = None
    active: bool = True

    def validate_store(self) -> str | None:
        if self.store in (None, ""):
            return None
        store = self.store.strip().lower()
        if store not in ALLOWED_COUPON_STORES:
            raise HTTPException(status_code=422, detail="Loja inválida. Use shopee, amazon, mercado_livre ou vazio para todas.")
        return store


class CouponUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=80)
    store: str | None = Field(default=None, max_length=30)
    description: str | None = Field(default=None, max_length=500)
    discount_text: str | None = Field(default=None, max_length=120)
    min_spend: float | None = Field(default=None, ge=0)
    expires_at: datetime | None = None
    active: bool | None = None


def _coupon_dict(coupon: Coupon) -> dict:
    return {
        "id": coupon.id,
        "code": coupon.code,
        "store": coupon.store,
        "description": coupon.description,
        "discount_text": coupon.discount_text,
        "min_spend": coupon.min_spend,
        "expires_at": coupon.expires_at.isoformat() if coupon.expires_at else None,
        "active": coupon.active,
        "created_at": coupon.created_at.isoformat() if coupon.created_at else None,
    }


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
    return (
        host == "mercadolivre.com.br"
        or host.endswith(".mercadolivre.com.br")
        or host == "meli.la"
        or host.endswith(".meli.la")
    )


def _is_shopee_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    return (
        host == "shopee.com.br"
        or host.endswith(".shopee.com.br")
        or host == "shope.ee"
        or host.endswith(".shope.ee")
    )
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


@app.post("/dashboard/shopee/bulk-search", dependencies=[Depends(require_admin)])
def shopee_bulk_search(request: ShopeeBulkRequest):
    try:
        keyword = keyword_from_search_url(str(request.search_url))
    except InvalidShopeeSearchUrl as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        with SessionLocal() as db:
            return queue_best_shopee_offers(db, keyword, request.max_products)
    except IntegrationError as exc:
        if exc.provider == "shopee" and not (settings.shopee_app_id and settings.shopee_secret):
            raise HTTPException(status_code=503, detail="Configure SHOPEE_APP_ID e SHOPEE_SECRET para usar esta busca.") from exc
        if exc.provider == "telegram":
            raise HTTPException(status_code=503, detail="Configure TELEGRAM_TOKEN e TELEGRAM_CHAT_ID para enfileirar publicações.") from exc
        raise HTTPException(status_code=502, detail="A consulta da Shopee falhou. Verifique acesso da conta e tente novamente.") from exc


@app.post("/dashboard/shopee/bulk-csv", dependencies=[Depends(require_admin)])
async def shopee_bulk_csv(
    request: Request,
    max_products: int = Query(default=10, ge=1, le=20),
    min_score: int = Query(default=35, ge=0, le=100),
):
    with tempfile.TemporaryFile(mode="w+b") as raw_csv:
        total_bytes = 0
        async for chunk in request.stream():
            total_bytes += len(chunk)
            if total_bytes > MAX_CSV_BYTES:
                raise HTTPException(status_code=413, detail="O arquivo CSV pode ter no máximo 250 MB.")
            raw_csv.write(chunk)
        raw_csv.seek(0)
        try:
            with TextIOWrapper(raw_csv, encoding="utf-8-sig", newline="") as csv_stream:
                candidates, report = await run_in_threadpool(parse_shopee_csv, csv_stream, min_score)
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="Salve o CSV como UTF-8 e tente novamente.") from exc
        except InvalidShopeeCsv as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        def persist_import():
            with SessionLocal() as db:
                return queue_best_csv_offers(db, candidates, max_products, min_score)
        result = await run_in_threadpool(persist_import)
    except IntegrationError as exc:
        raise HTTPException(status_code=503, detail="Configure TELEGRAM_TOKEN e TELEGRAM_CHAT_ID para enfileirar as ofertas.") from exc
    return {**report, **result}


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
        click_rows = db.execute(
            select(TrackedLink.channel, func.count(LinkClick.id))
            .join(LinkClick, LinkClick.tracked_link_id == TrackedLink.id)
            .group_by(TrackedLink.channel)
        ).all()
        return {"publications_by_channel_status": [{"channel": c, "status": s, "count": n} for c, s, n in channel_rows],
                "observed_metrics": [{"name": name, "total": total, "observations": count} for name, total, count in metric_rows],
                "clicks_by_channel": [{"channel": c, "clicks": n} for c, n in click_rows],
                "total_clicks": sum(n for _, n in click_rows),
                "attribution_note": "Cliques próprios contam apenas acessos aos links rastreados; vendas e comissões vêm dos relatórios oficiais de cada loja."}


@app.get("/dashboard/coupons", dependencies=[Depends(require_admin)])
def list_coupons():
    with SessionLocal() as db:
        rows = db.scalars(select(Coupon).order_by(Coupon.active.desc(), Coupon.id.desc())).all()
        return {"items": [_coupon_dict(c) for c in rows], "total": len(rows)}


@app.post("/dashboard/coupons", dependencies=[Depends(require_admin)])
def create_coupon(request: CouponRequest):
    store = request.validate_store()
    with SessionLocal() as db:
        coupon = Coupon(
            code=request.code.strip().upper(), store=store,
            description=request.description.strip() if request.description else None,
            discount_text=request.discount_text.strip() if request.discount_text else None,
            min_spend=request.min_spend, expires_at=request.expires_at, active=request.active,
            created_at=datetime.now(timezone.utc),
        )
        db.add(coupon)
        db.commit()
        return _coupon_dict(coupon)


@app.patch("/dashboard/coupons/{coupon_id}", dependencies=[Depends(require_admin)])
def update_coupon(coupon_id: int, request: CouponUpdateRequest):
    changes = request.model_dump(exclude_unset=True)
    with SessionLocal() as db:
        coupon = db.get(Coupon, coupon_id)
        if coupon is None:
            raise HTTPException(status_code=404, detail="Cupom não encontrado")
        if "store" in changes:
            raw = changes.pop("store")
            if raw in (None, ""):
                coupon.store = None
            else:
                store = str(raw).strip().lower()
                if store not in ALLOWED_COUPON_STORES:
                    raise HTTPException(status_code=422, detail="Loja inválida. Use shopee, amazon, mercado_livre ou vazio para todas.")
                coupon.store = store
        if "code" in changes and changes["code"] is not None:
            coupon.code = changes["code"].strip().upper()
        for field in ("description", "discount_text", "min_spend", "expires_at", "active"):
            if field in changes:
                setattr(coupon, field, changes[field])
        db.commit()
        return _coupon_dict(coupon)


@app.delete("/dashboard/coupons/{coupon_id}", dependencies=[Depends(require_admin)])
def delete_coupon(coupon_id: int):
    with SessionLocal() as db:
        coupon = db.get(Coupon, coupon_id)
        if coupon is None:
            raise HTTPException(status_code=404, detail="Cupom não encontrado")
        db.delete(coupon)
        db.commit()
        return {"deleted": True, "id": coupon_id}


@app.get("/dashboard/tracking", dependencies=[Depends(require_admin)])
def tracking_summary():
    with SessionLocal() as db:
        base = tracking_base_url()
        total_links = db.scalar(select(func.count()).select_from(TrackedLink)) or 0
        total_clicks = db.scalar(select(func.count()).select_from(LinkClick)) or 0
        by_channel = db.execute(
            select(TrackedLink.channel, func.count(LinkClick.id))
            .join(LinkClick, LinkClick.tracked_link_id == TrackedLink.id)
            .group_by(TrackedLink.channel)
        ).all()
        by_product = db.execute(
            select(Product.id, Product.title, TrackedLink.channel, func.count(LinkClick.id))
            .join(TrackedLink, TrackedLink.product_id == Product.id)
            .join(LinkClick, LinkClick.tracked_link_id == TrackedLink.id)
            .group_by(Product.id, Product.title, TrackedLink.channel)
            .order_by(func.count(LinkClick.id).desc())
            .limit(25)
        ).all()
        recent = db.execute(
            select(LinkClick.clicked_at, TrackedLink.channel, TrackedLink.token, Product.title, LinkClick.referrer)
            .join(TrackedLink, TrackedLink.id == LinkClick.tracked_link_id)
            .outerjoin(Product, Product.id == TrackedLink.product_id)
            .order_by(LinkClick.clicked_at.desc(), LinkClick.id.desc())
            .limit(50)
        ).all()
        return {
            "redirect_enabled": base is not None,
            "public_base_url": base or "",
            "total_links": total_links,
            "total_clicks": total_clicks,
            "clicks_by_channel": [{"channel": channel, "clicks": clicks} for channel, clicks in by_channel],
            "top_products": [{"product_id": pid, "title": title, "channel": channel, "clicks": clicks}
                             for pid, title, channel, clicks in by_product],
            "recent_clicks": [{"clicked_at": clicked_at.isoformat() if clicked_at else None, "channel": channel,
                               "token": token, "title": title, "referrer": referrer}
                              for clicked_at, channel, token, title, referrer in recent],
        }


@app.get("/dashboard/integrations/amazon/test", dependencies=[Depends(require_admin)])
def amazon_integration_test(keyword: str = Query(default="air fryer", min_length=2, max_length=80)):
    """Read-only live check: token + searchItems + affiliate tag presence."""
    from app.collectors.amazon import AmazonCollector
    configured = bool(settings.amazon_creator_credential_id and settings.amazon_creator_credential_secret
                      and settings.amazon_partner_tag)
    result = {"configured": configured, "partner_tag": settings.amazon_partner_tag,
              "marketplace": settings.amazon_marketplace, "version": settings.amazon_creator_version,
              "keyword": keyword}
    if not configured:
        result.update({"ok": False, "detail": "Configure AMAZON_PARTNER_TAG, AMAZON_CREATOR_CREDENTIAL_ID e AMAZON_CREATOR_CREDENTIAL_SECRET."})
        return result
    collector = AmazonCollector()
    try:
        offers = collector.search(keyword)
    except IntegrationError as exc:
        result.update({"ok": False, "error_code": exc.code, "retryable": exc.retryable})
        return result
    tagged = [offer for offer in offers if settings.amazon_partner_tag.lower() in offer.affiliate_url.lower()]
    result.update({
        "ok": bool(offers) and len(tagged) == len(offers),
        "offers_found": len(offers),
        "offers_with_tag": len(tagged),
        "samples": [{"title": o.title[:100], "price": o.price, "url_host": urlparse(o.affiliate_url).hostname}
                    for o in offers[:5]],
    })
    return result


@app.get("/r/{token}")
def redirect_tracked_link(token: str, request: Request):
    """Public click redirect used only when a public base URL is configured."""
    with SessionLocal() as db:
        link = db.scalar(select(TrackedLink).where(TrackedLink.token == token))
        if link is None:
            raise HTTPException(status_code=404, detail="Link não encontrado")
        forwarded = request.headers.get("x-forwarded-for", "")
        client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
        ip_hash = hashlib.sha256((settings.tracking_ip_salt + client_ip).encode()).hexdigest() if client_ip else None
        db.add(LinkClick(
            tracked_link_id=link.id,
            user_agent=(request.headers.get("user-agent") or "")[:500] or None,
            referrer=(request.headers.get("referer") or "")[:500] or None,
            ip_hash=ip_hash,
        ))
        db.commit()
        return RedirectResponse(url=link.target_url, status_code=302)


@app.post("/dashboard/analytics/metrics", dependencies=[Depends(require_admin)])
def record_metric(request: MetricRequest):
    with SessionLocal() as db:
        metric = PerformanceMetric(**request.model_dump())
        db.add(metric)
        db.commit()
        return {"id": metric.id, "status": "recorded"}


def _publish_manual_offer(
    marketplace: str,
    request: ManualOfferRequest,
    x_manual_post_key: str | None,
    url_validator,
    invalid_domain_detail: str,
):
    if not settings.manual_post_api_key:
        raise HTTPException(status_code=503, detail="Manual publishing is not configured")
    if not x_manual_post_key or not secrets.compare_digest(x_manual_post_key, settings.manual_post_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")
    affiliate_url = str(request.affiliate_url)
    if not url_validator(affiliate_url):
        raise HTTPException(status_code=422, detail=invalid_domain_detail)

    external_id = f"manual-{uuid.uuid4().hex}"
    offer = CollectedOffer(
        marketplace=marketplace,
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
            card_path = generate_offer_card(
                title=offer.title,
                price=offer.price,
                image_url=offer.image_url,
                marketplace=offer.marketplace,
            )
            publish_photo(str(card_path), build_caption(offer))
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


@app.post("/offers/manual/mercado-livre/publish")
def publish_manual_mercado_livre_offer(
    request: ManualOfferRequest,
    x_manual_post_key: str | None = Header(default=None),
):
    """Publish a user-supplied Mercado Livre affiliate link to configured Telegram."""
    return _publish_manual_offer(
        "mercado_livre",
        request,
        x_manual_post_key,
        _is_mercado_livre_url,
        "Affiliate URL must use a Mercado Livre domain",
    )


@app.post("/offers/manual/shopee/publish")
def publish_manual_shopee_offer(
    request: ManualOfferRequest,
    x_manual_post_key: str | None = Header(default=None),
):
    """Publish a user-supplied Shopee affiliate link to configured Telegram."""
    return _publish_manual_offer(
        "shopee",
        request,
        x_manual_post_key,
        _is_shopee_url,
        "Affiliate URL must use a Shopee domain",
    )
