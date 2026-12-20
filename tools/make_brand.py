#!/usr/bin/env python3
"""Draw the berbel-ha icon and logo: a flat, lowerable slab hood with a light strip."""

import argparse
import logging
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

log = logging.getLogger(__name__)
SS = 4  # supersampling
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
THEMES = {
    "": {"body": (47, 53, 64), "edge": (78, 87, 102), "rod": (98, 106, 120), "text": (47, 53, 64)},
    "dark_": {
        "body": (196, 202, 211),
        "edge": (226, 230, 236),
        "rod": (150, 158, 170),
        "text": (226, 230, 236),
    },
}
LED = (255, 196, 92)


def icon(size: int, t: dict) -> Image.Image:
    s = size * SS
    u = s / 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # Light falling from the hood: a soft cone that fades out downwards.
    cone = Image.new("L", (s, s), 0)
    cd = ImageDraw.Draw(cone)
    top, bottom = 292 * u, 496 * u
    steps = 60
    for i in range(steps):
        y0 = top + (bottom - top) * i / steps
        y1 = top + (bottom - top) * (i + 1) / steps
        f = i / steps
        half = (214 + 30 * f) * u
        cd.rectangle([256 * u - half, y0, 256 * u + half, y1], fill=int(150 * (1 - f) ** 1.3))
    cone = cone.filter(ImageFilter.GaussianBlur(10 * u))
    glow_layer = Image.new("RGBA", (s, s), (*LED, 0))
    glow_layer.putalpha(cone)
    img = Image.alpha_composite(img, glow_layer)

    d = ImageDraw.Draw(img)
    # Ceiling plate and two thin cables: the hood hangs from the ceiling and can be lowered.
    d.rounded_rectangle([150 * u, 30 * u, 362 * u, 50 * u], radius=10 * u, fill=t["rod"])
    for x in (188, 324):
        d.rectangle([(x - 4) * u, 50 * u, (x + 4) * u, 214 * u], fill=t["rod"])

    # Ambient light: a warm glow running all around the body.
    body = [40 * u, 210 * u, 472 * u, 294 * u]
    ring = Image.new("L", (s, s), 0)
    ImageDraw.Draw(ring).rounded_rectangle(
        [body[0] - 6 * u, body[1] - 6 * u, body[2] + 6 * u, body[3] + 6 * u],
        radius=20 * u,
        outline=230,
        width=int(10 * u),
    )
    ring = ring.filter(ImageFilter.GaussianBlur(11 * u))
    ring_layer = Image.new("RGBA", (s, s), (*LED, 0))
    ring_layer.putalpha(ring)
    img = Image.alpha_composite(img, ring_layer)
    d = ImageDraw.Draw(img)

    # The body: wide, flat and rectangular, slightly rounded corners, with a lit edge all around.
    d.rounded_rectangle(body, radius=14 * u, fill=(255, 226, 168))
    d.rounded_rectangle(
        [body[0] + 5 * u, body[1] + 5 * u, body[2] - 5 * u, body[3] - 5 * u],
        radius=10 * u,
        fill=t["body"],
    )

    # Light strip across the middle of the front, with a glow.
    strip = [80 * u, 244 * u, 432 * u, 260 * u]
    halo = Image.new("L", (s, s), 0)
    ImageDraw.Draw(halo).rounded_rectangle(strip, radius=8 * u, fill=200)
    halo = halo.filter(ImageFilter.GaussianBlur(9 * u))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle(body, radius=14 * u, fill=255)
    halo = Image.composite(halo, Image.new("L", (s, s), 0), mask)
    led_layer = Image.new("RGBA", (s, s), (*LED, 0))
    led_layer.putalpha(halo)
    img = Image.alpha_composite(img, led_layer)
    ImageDraw.Draw(img).rounded_rectangle(strip, radius=8 * u, fill=(255, 232, 180))
    return img.resize((size, size), Image.LANCZOS)


def logo(height: int, t: dict) -> Image.Image:
    mark = icon(height, t)
    font = ImageFont.truetype(FONT, int(height * 0.42))
    text = "berbel"
    box = font.getbbox(text)
    gap = int(height * 0.16)
    width = height + gap + box[2] + int(height * 0.06)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    img.alpha_composite(mark, (0, 0))
    d = ImageDraw.Draw(img)
    y = (height - (box[3] - box[1])) // 2 - box[1] + int(height * 0.03)
    d.text((height + gap, y), text, font=font, fill=t["text"])
    return img


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(message)s")
    a.out.mkdir(parents=True, exist_ok=True)
    for prefix, t in THEMES.items():
        for suffix, scale in (("", 1), ("@2x", 2)):
            for name, img in (
                (f"{prefix}icon{suffix}.png", icon(256 * scale, t)),
                (f"{prefix}logo{suffix}.png", logo(128 * scale, t)),
            ):
                img.save(a.out / name, optimize=True)
                log.info("%s %dx%d", name, *img.size)


main()
