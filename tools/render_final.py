#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the final Behnam specimen sheet (9 weights + Proof demo)
from the compiled TTFs in fonts/, shaped with HarfBuzz."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import render_specimens as R  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
FONTS_DIR = os.path.join(ROOT, "fonts")
PROOF_DIR = os.path.join(FONTS_DIR, "proof")
OUT = os.path.join(ROOT, "samples", "specimens", "final-behnam.png")
ACCENT = (108, 92, 231)
WEIGHTS = [(100, "Thin"), (200, "ExtraLight"), (300, "Light"),
           (400, "Regular"), (500, "Medium"), (600, "SemiBold"),
           (700, "Bold"), (800, "ExtraBold"), (900, "Black")]
FA_HEAD = "بهنام، قلمی تازه برای فارسی و انگلیسی — قیمت ۱۲٬۵۰۰ تومان، سال ۱۴۰۴"
EN_LINE = "The quick brown fox jumps over the lazy dog 0123456789"
PROOF_TEXT = "اين كتاب را خواندم و يادداشت را نوشتم؛ فاطمة و موسىٰ آمدند و نشستند."


def load(style, proof=False):
    R.CONCEPTS_DIR = PROOF_DIR if proof else FONTS_DIR
    return R.LoadedFont(dict(suffix=f"-{style}"), proof=proof)


def main():
    W, margin = 2300, 110
    right = W - margin
    row_h, head_h, proof_h, sizes_h, foot_h = 196, 240, 360, 210, 90
    H = head_h + row_h * len(WEIGHTS) + sizes_h + proof_h + foot_h
    img = Image.new("RGB", (W, H), R.PAPER)
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype(R.DEJAVU_B, 74)
        lab = ImageFont.truetype(R.DEJAVU_B, 30)
        small = ImageFont.truetype(R.DEJAVU, 26)
    except Exception:
        big = lab = small = ImageFont.load_default()

    d.rectangle([0, 0, W, head_h], fill=ACCENT)
    d.text((margin, 42), "BEHNAM", font=big, fill=(255, 255, 255))
    d.text((margin, 140), "Minimal direction · Vazirmatn base · square dots x0.95 · x1.07",
           font=small, fill=(225, 220, 255))
    f0 = load("Regular")
    R.draw_text(d, f0, "بهنام مینیمال", right, head_h - 58, 104 / f0.upm,
                align="right", ink=(255, 255, 255))

    y = head_h
    for wght, style in WEIGHTS:
        f = load(style)
        d.text((margin, y + 8), f"{style} {wght}", font=lab, fill=ACCENT)
        R.draw_para(d, f,
                    [("بهنام، قلمی تازه برای فارسی و انگلیسی — قیمت ", "rtl"),
                     ("۱۲٬۵۰۰", "ltr"), (" تومان، سال ", "rtl"), ("۱۴۰۴", "ltr")],
                    right, y + 96, 58 / f.upm)
        R.draw_text(d, f, EN_LINE, margin, y + 168, 36 / f.upm, align="left",
                    direction="ltr")
        y += row_h
        if (wght, style) != WEIGHTS[-1]:
            d.line([(margin, y - 18), (W - margin, y - 18)], fill=(225, 220, 208), width=2)

    d.text((margin, y + 6), "SIZES", font=lab, fill=ACCENT)
    for dy, px in ((118, 68), (168, 30)):
        R.draw_para(d, f0,
                    [("بهنام ", "rtl"), ("۱۴۰۴", "ltr"), (" Behnam", "ltr")],
                    right, y + dy, px / f0.upm)
    y += sizes_h

    d.rectangle([margin, y + 6, W - margin, y + proof_h - 40], outline=ACCENT, width=4)
    d.text((margin + 24, y + 26), "PROOF EDITION - Arabic ي ك ة ى underlined",
           font=lab, fill=ACCENT)
    pf = load("Regular", proof=True)
    R.draw_text(d, pf, PROOF_TEXT, W - margin - 24, y + proof_h - 104,
                62 / pf.upm, align="right")
    y += proof_h
    d.text((margin, y + 16),
           "Behnam 1.000 (Minimal) - SIL OFL 1.1 - based on Vazirmatn (Saber Rastikerdar)",
           font=small, fill=R.GREY)
    img.save(OUT)
    print("wrote", OUT, img.size)


if __name__ == "__main__":
    main()
