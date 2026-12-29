from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, Marketplace, Product


class MarketplaceRepository:
    @staticmethod
    def ensure(session: Session, slug: str) -> Marketplace:
        marketplace = session.get(Marketplace, slug)
        if marketplace is None:
            marketplace = Marketplace(slug=slug, name=slug.replace("_", " ").title())
            session.add(marketplace)
            session.flush()
        return marketplace


class ChannelRepository:
    @staticmethod
    def ensure(session: Session, slug: str) -> Channel:
        channel = session.get(Channel, slug)
        if channel is None:
            channel = Channel(slug=slug, name=slug.title())
            session.add(channel)
            session.flush()
        return channel


class ProductRepository:
    @staticmethod
    def get_by_external_id(session: Session, marketplace: str, external_id: str) -> Product | None:
        statement = select(Product).where(
            Product.marketplace == marketplace,
            Product.external_id == external_id,
        )
        return session.scalar(statement)

    @staticmethod
    def add(session: Session, *, marketplace: str, external_id: str, title: str,
            price: float, image_url: str | None, affiliate_url: str, score: int,
            status: str) -> Product:
        product = Product(
            marketplace=marketplace,
            external_id=external_id,
            title=title,
            price=price,
            image_url=image_url,
            affiliate_url=affiliate_url,
            score=score,
            status=status,
        )
        session.add(product)
        session.flush()
        return product
