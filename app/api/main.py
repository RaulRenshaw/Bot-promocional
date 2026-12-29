import logging

from fastapi import FastAPI
from sqlalchemy import select, func
from app.db import ensure_schema_current, SessionLocal
from app.models import Product, Publication
from app.core.logging import configure_logging
from app.repositories.offers import OfferRepository

app = FastAPI(title="PromoBot API", version="0.1.0")
logger = logging.getLogger(__name__)

@app.on_event("startup")
def startup():
    configure_logging()
    ensure_schema_current()
    logger.info("PromoBot API started", extra={"event": "api_started"})

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/dashboard/summary")
def summary():
    with SessionLocal() as db:
        return {
            "products": db.scalar(select(func.count()).select_from(Product)) or 0,
            "published": db.scalar(select(func.count()).select_from(Publication).where(Publication.status == "published")) or 0,
            "failed": db.scalar(select(func.count()).select_from(Publication).where(Publication.status == "failed")) or 0,
        }

@app.get("/dashboard/products")
def products(limit: int = 50):
    with SessionLocal() as db:
        rows = db.scalars(select(Product).order_by(Product.created_at.desc()).limit(min(max(limit, 1), 200))).all()
        return [{"id": p.id, "marketplace": p.marketplace, "title": p.title, "price": p.price,
                 "score": p.score, "score_breakdown": p.score_breakdown, "score_reasons": p.score_reasons,
                 "status": p.status, "affiliate_url": p.affiliate_url} for p in rows]

@app.get("/dashboard/products/{product_id}/price-history")
def product_price_history(product_id: int, limit: int = 100):
    with SessionLocal() as db:
        rows = OfferRepository.price_history(db, product_id, limit=min(max(limit, 1), 500))
        return [{"price": row.price, "currency": row.currency, "observed_at": row.observed_at} for row in rows]
