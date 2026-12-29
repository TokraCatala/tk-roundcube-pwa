#!/usr/bin/env python3
"""Makes the four icons of pwa_app, from your logo or the default envelope.

    make-icons.py OUTPUT_FOLDER [LOGO.png] [--color '#1a5fb4']

Needs Pillow (package python3-pil). License: GPL-3.0-or-later
"""
import argparse
import os

from PIL import Image, ImageDraw

BIG = 1024


def envelope(color):
    """A white envelope, inside the safe zone of the "maskable" icons."""
    img = Image.new('RGBA', (BIG, BIG), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((232, 322, 792, 702), radius=44, fill='white')
    d.line([(262, 362), (512, 548), (762, 362)], fill=color, width=38, joint='curve')
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder')
    ap.add_argument('logo', nargs='?')
    ap.add_argument('--color', default=None, help='background: #1a5fb4, or white with a logo')
    a = ap.parse_args()
    color = a.color or ('#ffffff' if a.logo else '#1a5fb4')

    if a.logo:
        logo = Image.open(a.logo).convert('RGBA')
        # it fits in the circle that every phone shows in full
        scale = 0.74 * BIG / (logo.width ** 2 + logo.height ** 2) ** 0.5
        logo = logo.resize((max(1, round(logo.width * scale)), max(1, round(logo.height * scale))), Image.LANCZOS)
        art = Image.new('RGBA', (BIG, BIG), (0, 0, 0, 0))
        art.alpha_composite(logo, ((BIG - logo.width) // 2, (BIG - logo.height) // 2))
    else:
        art = envelope(color)

    square = Image.new('RGBA', (BIG, BIG), color)
    square.alpha_composite(art)

    mask = Image.new('L', (BIG, BIG), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, BIG - 1, BIG - 1), radius=220, fill=255)
    rounded = square.copy()
    rounded.putalpha(mask)

    os.makedirs(a.folder, exist_ok=True)
    for name, img, size in (('icon-192.png', rounded, 192), ('icon-512.png', rounded, 512),
                            ('maskable-512.png', square, 512), ('apple-180.png', square.convert('RGB'), 180)):
        img.resize((size, size), Image.LANCZOS).save(os.path.join(a.folder, name), optimize=True)
    print('Icons written in', a.folder)


if __name__ == '__main__':
    main()
