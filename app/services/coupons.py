from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Coupon


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def find_coupon_for_offer(session: Session, store: str, title: str = "") -> Coupon | None:
    """Pick the most specific active, non-expired coupon for a store."""
    now = datetime.now(timezone.utc)
    candidates = session.scalars(
        select(Coupon).where(
            Coupon.active.is_(True),
            or_(Coupon.store == store, Coupon.store.is_(None)),
        )
    ).all()
    valid: list[Coupon] = []
    for coupon in candidates:
        expires = _as_utc(coupon.expires_at)
        if expires is not None and expires <= now:
            continue
        valid.append(coupon)
    if not valid:
        return None

    def sort_key(coupon: Coupon):
        expires = _as_utc(coupon.expires_at)
        return (
            0 if coupon.store == store else 1,
            0 if expires is not None else 1,
            expires or datetime.max.replace(tzinfo=timezone.utc),
            coupon.id,
        )

    valid.sort(key=sort_key)
    return valid[0]
