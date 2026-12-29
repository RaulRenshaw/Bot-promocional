from app.collectors.base import Offer

class MercadoLivreCollector:
    """Adapter pendente de credenciais e fluxo oficial de afiliados.

    Não converta links comuns em links afiliados por suposição. Implemente aqui
    o mecanismo disponibilizado para sua conta/programa de afiliados.
    """
    def search(self, keyword: str) -> list[Offer]:
        return []
