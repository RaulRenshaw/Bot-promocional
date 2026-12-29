from app.collectors.base import Offer

class AmazonCollector:
    """Adapter pendente de acesso à Product Advertising API e aprovação da conta."""
    def search(self, keyword: str) -> list[Offer]:
        return []
