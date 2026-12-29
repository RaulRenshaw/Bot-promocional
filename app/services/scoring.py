def score_offer(title: str, price: float, image_url: str | None, affiliate_url: str) -> int:
    """Pontuação inicial de qualidade, não uma alegação de desconto real."""
    score = 35
    if title and len(title.strip()) >= 12:
        score += 20
    if price > 0:
        score += 20
    if image_url and image_url.startswith("https://"):
        score += 10
    if affiliate_url and affiliate_url.startswith("https://"):
        score += 15
    return min(score, 100)
