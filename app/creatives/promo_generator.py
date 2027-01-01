"""Generate 1080x1350 Instagram feed cards promoting the Telegram channel.

Run as a script to write the cards into a folder:

    python -m app.creatives.promo_generator <output_dir>
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1080, 1350
FONT_DIR = Path("C:/Windows/Fonts")

PROMO_CARDS: list[dict] = [
    {
        "file": "promo-01.jpg",
        "bg": ("#0B1220", "#1E3A8A"),
        "accent": "#38BDF8",
        "badge": "CANAL GRATUITO NO TELEGRAM",
        "headline": ["OFERTAS", "TODO DIA"],
        "sub": ["Achadinhos, promoções e cupons", "selecionados todos os dias para você"],
        "footer": "Link na bio",
    },
    {
        "file": "promo-02.jpg",
        "bg": ("#1C1917", "#C2410C"),
        "accent": "#FBBF24",
        "badge": "PROMO • CUPOM • ACHADINHO",
        "headline": ["SEU PRÓXIMO", "ACHADINHO"],
        "sub": ["Ofertas garimpadas todos os dias", "no canal Ofertas do Void"],
        "footer": "Entre pelo link na bio",
    },
    {
        "file": "promo-03.jpg",
        "bg": ("#2E1065", "#7C3AED"),
        "accent": "#F472B6",
        "badge": "TUDO EM UM SÓ CANAL",
        "headline": ["ENTRA NO", "CANAL"],
        "sub": ["Ofertas, cupons e achadinhos", "direto no seu Telegram"],
        "footer": "Link na bio",
    },
    {
        "file": "promo-04.jpg",
        "bg": ("#042F2E", "#0F766E"),
        "accent": "#FDE047",
        "badge": "OFERTAS DO VOID",
        "headline": ["ECONOMIA", "TODO DIA"],
        "sub": ["As melhores ofertas que eu encontro", "vão direto para o Telegram"],
        "footer": "Link na bio",
    },
]

HANDLE = "@ofertasDoVoid"


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    names = {
        "black": ["seguibl.ttf", "arialbd.ttf"],
        "bold": ["segoeuib.ttf", "arialbd.ttf"],
        "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
        "regular": ["segoeui.ttf", "arial.ttf"],
    }[weight]
    for name in names:
        try:
            return ImageFont.truetype(str(FONT_DIR / name), size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    column = Image.new("RGB", (1, HEIGHT))
    pixels = column.load()
    for y in range(HEIGHT):
        ratio = y / (HEIGHT - 1)
        pixels[0, y] = tuple(round(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
    return column.resize((WIDTH, HEIGHT))


def _centered_text(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill) -> int:
    width = draw.textlength(text, font=font)
    bbox = draw.textbbox((0, 0), text, font=font)
    height = bbox[3] - bbox[1]
    draw.text(((WIDTH - width) / 2, y - bbox[1]), text, font=font, fill=fill)
    return height


def _fit_font(draw: ImageDraw.ImageDraw, text: str, weight: str, max_size: int, max_width: int):
    size = max_size
    while size > 40:
        font = _font(size, weight)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 4
    return _font(size, weight)


def _draw_plane_icon(card: Image.Image, cx: int, cy: int, radius: int, accent_ring: str | None = None) -> None:
    draw = ImageDraw.Draw(card, "RGBA")
    if accent_ring:
        r, g, b = _rgb(accent_ring)
        draw.ellipse((cx - radius - 16, cy - radius - 16, cx + radius + 16, cy + radius + 16), fill=(r, g, b, 70))
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(34, 158, 217, 255))
    # Stylised paper plane pointing to the top-right.
    points = [
        (cx - 0.50 * radius, cy + 0.04 * radius),
        (cx + 0.52 * radius, cy - 0.46 * radius),
        (cx + 0.12 * radius, cy + 0.50 * radius),
        (cx - 0.04 * radius, cy + 0.14 * radius),
    ]
    draw.polygon(points, fill=(255, 255, 255, 255))
    draw.line(
        [(cx - 0.04 * radius, cy + 0.14 * radius), (cx + 0.52 * radius, cy - 0.46 * radius)],
        fill=(34, 158, 217, 255),
        width=max(3, radius // 16),
    )


def generate_channel_promo_card(spec: dict, output_dir: str | Path) -> Path:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / spec["file"]

    top, bottom = (_rgb(spec["bg"][0]), _rgb(spec["bg"][1]))
    accent = _rgb(spec["accent"])
    card = _gradient(top, bottom).convert("RGBA")

    # Soft decorative circles for depth.
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((640, -260, 1380, 480), fill=(*accent, 46))
    gdraw.ellipse((-360, 880, 300, 1540), fill=(*accent, 34))
    gdraw.ellipse((760, 1040, 1180, 1460), fill=(255, 255, 255, 16))
    card = Image.alpha_composite(card, glow)
    draw = ImageDraw.Draw(card)

    # Top badge (pill).
    badge_font = _font(32, "bold")
    badge_w = draw.textlength(spec["badge"], font=badge_font)
    pad_x, pill_h, pill_y = 34, 74, 96
    pill_box = ((WIDTH - badge_w) / 2 - pad_x, pill_y, (WIDTH + badge_w) / 2 + pad_x, pill_y + pill_h)
    pill_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(pill_layer).rounded_rectangle(pill_box, radius=pill_h // 2, fill=(*accent, 44), outline=(*accent, 220), width=3)
    card = Image.alpha_composite(card, pill_layer)
    draw = ImageDraw.Draw(card)
    tb = draw.textbbox((0, 0), spec["badge"], font=badge_font)
    draw.text(((WIDTH - (tb[2] - tb[0])) / 2 - tb[0], pill_y + (pill_h - (tb[3] - tb[1])) / 2 - tb[1]),
              spec["badge"], font=badge_font, fill=(*accent, 255))

    # Telegram icon.
    _draw_plane_icon(card, WIDTH // 2, 300, 86, spec["accent"])
    draw = ImageDraw.Draw(card)

    # Headline.
    lines = spec["headline"]
    y = 450
    for index, line in enumerate(lines):
        font = _fit_font(draw, line, "black", 132, 980)
        color = (255, 255, 255) if index < len(lines) - 1 else accent
        drawn_h = _centered_text(draw, y, line, font, color)
        y += drawn_h + 42

    # Accent underline.
    y += 6
    draw.rounded_rectangle((WIDTH // 2 - 90, y, WIDTH // 2 + 90, y + 10), radius=5, fill=accent)
    y += 56

    # Subtitle.
    for line in spec["sub"]:
        font = _fit_font(draw, line, "semibold", 46, 920)
        color = (226, 232, 240)
        drawn_h = _centered_text(draw, y, line, font, color)
        y += drawn_h + 24

    # Bottom handle card.
    card_box = (90, 1070, WIDTH - 90, 1220)
    bottom_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(bottom_layer).rounded_rectangle(card_box, radius=40, fill=(248, 250, 252, 255))
    card = Image.alpha_composite(card, bottom_layer)
    _draw_plane_icon(card, 185, 1145, 42)
    draw = ImageDraw.Draw(card)
    handle_font = _fit_font(draw, HANDLE, "bold", 58, 640)
    draw.text((262, 1118), HANDLE, font=handle_font, fill=(15, 23, 42), anchor="lm")
    small_font = _font(26, "semibold")
    draw.text((264, 1176), "OFERTAS DO VOID • TELEGRAM", font=small_font, fill=(100, 116, 139), anchor="lm")

    # Footer call to action.
    footer_font = _font(38, "bold")
    _centered_text(draw, 1262, spec["footer"], footer_font, accent)

    card.convert("RGB").save(out_path, format="JPEG", quality=92, optimize=True, progressive=True)
    return out_path


def generate_all(output_dir: str | Path) -> list[Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return [generate_channel_promo_card(spec, output_dir) for spec in PROMO_CARDS]


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "generated_promos"
    for generated in generate_all(target):
        print(generated)
