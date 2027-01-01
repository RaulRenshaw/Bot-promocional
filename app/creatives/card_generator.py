from __future__ import annotations

from io import BytesIO
from pathlib import Path
import textwrap
import uuid

from PIL import Image, ImageDraw, ImageFont
import requests


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["arialbd.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fetch_product_image(image_url: str | None) -> Image.Image | None:
    if not image_url:
        return None
    try:
        resp = requests.get(image_url, timeout=8)
        resp.raise_for_status()
        return Image.open(BytesIO(resp.content)).convert("RGBA")
    except Exception:
        return None


def _format_brl(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def generate_offer_card(
    title: str,
    price: float,
    image_url: str | None = None,
    old_price: float | None = None,
    marketplace: str = "",
    output_dir: str | Path = "generated_cards",
) -> Path:
    """Generate a 1080x1080 promotional offer card and return its file path."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"offer_{uuid.uuid4().hex[:10]}.png"

    width, height = 1080, 1080
    card = Image.new("RGB", (width, height), color=(18, 22, 31))
    draw = ImageDraw.Draw(card)

    # White container for product image
    box_margin = 60
    img_box = (box_margin, 60, width - box_margin, 620)
    draw.rounded_rectangle(img_box, radius=28, fill=(255, 255, 255))

    product_img = _fetch_product_image(image_url)
    if product_img is not None:
        max_w = (img_box[2] - img_box[0]) - 60
        max_h = (img_box[3] - img_box[1]) - 60
        product_img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        px = img_box[0] + ((img_box[2] - img_box[0]) - product_img.width) // 2
        py = img_box[1] + ((img_box[3] - img_box[1]) - product_img.height) // 2
        card.paste(product_img, (px, py), product_img)

    # Discount badge
    if old_price and old_price > price:
        discount_pct = round(((old_price - price) / old_price) * 100)
        if discount_pct > 0:
            badge_font = _load_font(34, bold=True)
            badge_text = f"-{discount_pct}% OFF"
            draw.rounded_rectangle((80, 80, 300, 145), radius=16, fill=(239, 68, 68))
            draw.text((105, 93), badge_text, fill=(255, 255, 255), font=badge_font)

    # Marketplace tag
    y_cursor = 655
    if marketplace:
        tag_font = _load_font(26, bold=True)
        tag_text = marketplace.replace("_", " ").upper()
        draw.text((60, y_cursor), tag_text, fill=(250, 204, 21), font=tag_font)
        y_cursor += 42

    # Title (up to 2 lines)
    title_font = _load_font(42, bold=True)
    wrapped = textwrap.wrap(title.strip(), width=38)[:2]
    for line in wrapped:
        draw.text((60, y_cursor), line, fill=(243, 244, 246), font=title_font)
        y_cursor += 54

    # Old price (strikethrough)
    y_cursor = max(y_cursor + 20, 845)
    if old_price and old_price > price:
        old_font = _load_font(34, bold=False)
        old_text = f"De {_format_brl(old_price)}"
        draw.text((60, y_cursor), old_text, fill=(156, 163, 175), font=old_font)
        bbox = draw.textbbox((60, y_cursor), old_text, font=old_font)
        mid_y = (bbox[1] + bbox[3]) // 2
        draw.line((bbox[0], mid_y, bbox[2], mid_y), fill=(156, 163, 175), width=3)
        y_cursor += 48

    # Current price
    price_font = _load_font(76, bold=True)
    draw.text((60, y_cursor), _format_brl(price), fill=(34, 197, 94), font=price_font)

    card.save(out_path, format="PNG", optimize=True)
    return out_path
