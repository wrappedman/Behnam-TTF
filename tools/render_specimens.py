#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render Behnam concept specimen sheets (PNG) from the built TTFs (v2).

Shaping is done with HarfBuzz so Persian joining, ZWNJ breaks, mark
positioning (GPOS) and RTL order are the real OpenType behaviour.
Glyph outlines are read back from the compiled TTF with fontTools,
flattened quadratics, and drawn with even/odd contour classification
(outer = ink, hole = paper).
"""
import os
import sys

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from build_samples_v2 import contours_from_ops, _depths  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONCEPTS_DIR = os.path.join(ROOT, "samples", "concepts")
OUT = os.path.join(ROOT, "samples", "specimens")
PAPER = (251, 250, 247)
INK = (23, 24, 28)
GREY = (110, 112, 118)
DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
DEJAVU_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

CONCEPTS = [
    dict(cid="modern", suffix="Modern", family_en="Behnam Modern",
         family_fa="بهنام مُدرن", accent="#0E7C7B",
         params="base Vazirmatn · wght 420 · dots rounded-square x1.12 · x 1.00 · y 1.00"),
    dict(cid="soft", suffix="Soft", family_en="Behnam Soft",
         family_fa="بهنام نرم", accent="#E0704F",
         params="base Estedad Medium · wght 500 · native diamond dots · x 1.02 · y 0.98"),
    dict(cid="classic", suffix="Classic", family_en="Behnam Classic",
         family_fa="بهنام اصیل", accent="#8A6D2F",
         params="base Vazirmatn · wght 360 · dots diamond x1.12 · x 0.96 · y 1.07"),
    dict(cid="minimal", suffix="Minimal", family_en="Behnam Minimal",
         family_fa="بهنام مینیمال", accent="#6C5CE7",
         params="base Vazirmatn · wght 300 · dots square x0.95 · x 1.07 · y 1.00"),
]


class LoadedFont:
    def __init__(self, meta, proof=False):
        self.meta = meta
        self.proof = proof
        path = os.path.join(CONCEPTS_DIR,
                            f"Behnam{meta['suffix']}{'Proof' if proof else ''}.ttf")
        data = open(path, "rb").read()
        self.hb_font = hb.Font(hb.Face(data))
        self.tt = TTFont(path)
        self.upm = self.tt["head"].unitsPerEm
        self._glyph_set = self.tt.getGlyphSet()
        self._cache = {}

    def contours(self, name):
        if name in self._cache:
            return self._cache[name]
        pen = DecomposingRecordingPen(self._glyph_set)
        try:
            self._glyph_set[name].draw(pen)
            contours = [c for c in contours_from_ops(pen.value) if len(c) >= 3]
        except Exception:
            contours = []
        # Classify by winding sign (see builder): overlapping-contour
        # glyphs (h, n, m) must not be treated as holes.
        def sarea(pts):
            return sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                       - pts[(i + 1) % len(pts)][0] * pts[i][1]
                       for i in range(len(pts))) / 2.0
        if contours:
            areas = [sarea(c) for c in contours]
            ref = 1 if sum(a for a in areas if a > 0) >= -sum(a for a in areas if a < 0) else -1
            result = [(pts, (a * ref) > 0) for pts, a in zip(contours, areas)]
        else:
            result = []
        self._cache[name] = result
        return result


def shape(font: LoadedFont, text, direction=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if direction:
        buf.direction = direction
        if direction == "ltr":
            buf.script = "Latn"
    hb.shape(font.hb_font, buf)
    out = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        try:
            name = font.hb_font.get_glyph_name(info.codepoint)
        except Exception:
            name = None
        out.append((info.codepoint, name, pos.x_advance, pos.x_offset,
                    pos.y_offset, buf.direction))
    return out, buf.direction


def text_width(font, text, scale, direction=None):
    items, _ = shape(font, text, direction)
    return sum(adv for _, _, adv, _, _, _ in items) * scale


def draw_glyph(draw, contours, ox, baseline, scale, ink=INK):
    """Nonzero-winding rasterisation: union of outer contours minus
    opposite-winding holes, supersampled for smooth edges. Painting
    holes with the paper colour (the old approach) breaks glyphs whose
    contours overlap (h, n, m, u in Roboto-derived fonts)."""
    if not contours:
        return
    SS = 3
    xs = [x for pts, _ in contours for x, _ in pts]
    ys = [y for pts, _ in contours for _, y in pts]
    if not xs:
        return
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w = int((x1 - x0) * scale * SS) + 2
    h = int((y1 - y0) * scale * SS) + 2
    if w <= 0 or h <= 0:
        return
    from PIL import ImageChops
    outer_m = Image.new("L", (w, h), 0)
    hole_m = Image.new("L", (w, h), 0)
    od, hd = ImageDraw.Draw(outer_m), ImageDraw.Draw(hole_m)
    for pts, outer in contours:
        if len(pts) < 3:
            continue
        poly = [((x - x0) * scale * SS + 1, (y1 - y) * scale * SS + 1)
                for x, y in pts]
        (od if outer else hd).polygon(poly, fill=255)
    mask = ImageChops.subtract(outer_m, hole_m)
    mask = mask.resize((max(1, w // SS), max(1, h // SS)), Image.LANCZOS)
    px = int(round(ox + x0 * scale))
    py = int(round(baseline - y1 * scale))
    draw.bitmap((px, py), mask, fill=ink)


def draw_text(draw, font: LoadedFont, text, x, baseline, scale, align="left",
              ink=INK, direction=None):
    items, direction = shape(font, text, direction)
    total = sum(adv for _, _, adv, _, _, _ in items) * scale
    if direction == "rtl":
        cursor = x if align == "right" else x + total
        for gid, name, adv, xo, yo, _ in reversed(items):
            gx = cursor - adv * scale + xo * scale  # HarfBuzz offsets are absolute-space
            gy = baseline - yo * scale
            if name:
                draw_glyph(draw, font.contours(name), gx, gy, scale, ink)
            cursor -= adv * scale
    else:
        cursor = x if align == "left" else x - total
        for gid, name, adv, xo, yo, _ in items:
            gx = cursor + xo * scale
            gy = baseline - yo * scale
            if name:
                draw_glyph(draw, font.contours(name), gx, gy, scale, ink)
            cursor += adv * scale
    return total


def draw_para(draw, font, segments, right_edge, baseline, scale, ink=INK):
    cursor = right_edge
    for text, dirn in segments:
        w = text_width(font, text, scale, direction=dirn)
        if dirn == "rtl":
            draw_text(draw, font, text, cursor, baseline, scale,
                      align="right", ink=ink, direction="rtl")
        else:
            draw_text(draw, font, text, cursor - w, baseline, scale,
                      align="left", ink=ink, direction="ltr")
        cursor -= w
    return right_edge - cursor


def _font(path, size):
    return ImageFont.truetype(path, size)


def specimen_sheet(meta):
    font = LoadedFont(meta)
    pfont = LoadedFont(meta, proof=True)
    upm = font.upm
    accent = tuple(int(meta["accent"][i:i + 2], 16) for i in (1, 3, 5))
    W = 2300
    margin = 110
    H = 0

    def add(h):
        nonlocal H
        H += h

    add(300); add(205); add(150); add(260); add(140); add(140)
    add(170); add(280); add(150); add(150); add(250); add(220); add(90)
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    right = W - margin
    left = margin

    d.rectangle([0, 0, W, 252], fill=accent)
    d.text((left, 52), meta["family_en"].upper(), fill=(255, 255, 255),
           font=_font(DEJAVU_B, 74))
    d.text((left, 150), meta["params"], fill=(255, 255, 255),
           font=_font(DEJAVU, 40))
    draw_text(d, font, meta["family_fa"], right, 178, 82 / upm,
              align="right", ink=(255, 255, 255))

    y = 300
    draw_text(d, font, "بهنام، قلمی تازه برای فارسی و انگلیسی",
              right, y + 100, 86 / upm, align="right")
    y += 205
    draw_text(d, font, "سلام دنیا! این جمله شکل حروف، فاصله‌ها و نیم‌فاصله‌ها را نشان می‌دهد.",
              right, y + 82, 52 / upm, align="right")
    y += 150
    draw_text(d, font, "در یک روز آفتابی، کتابخانهٔ کوچک محله پر از دانش‌آموزانی بود",
              right, y + 82, 52 / upm, align="right")
    draw_text(d, font, "که برای خواندن داستان‌های تازه و یادگیری زبان آمده بودند.",
              right, y + 172, 52 / upm, align="right")
    y += 260
    d.text((left, y + 6), "NUMBERS", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_para(d, font,
              [("قیمت ", "rtl"), ("۱۲٬۵۰۰", "ltr"), (" تومان — تلفن ", "rtl"),
               ("۰۲۱-۹۱۰۰۹۱۰۰", "ltr"), (" — سال ", "rtl"), ("۱۴۰۴", "ltr")],
              right, y + 92, 52 / upm)
    y += 140
    d.text((left, y + 6), "FA / ARABIC / LATIN - TABULAR", fill=GREY, font=_font(DEJAVU_B, 30))
    draw_text(d, font, "۰۱۲۳۴۵۶۷۸۹", right, y + 95, 64 / upm, align="right",
              direction="ltr")
    draw_text(d, font, "٠١٢٣٤٥٦٧٨٩", right - 700, y + 95, 64 / upm,
              align="right", direction="ltr")
    draw_text(d, font, "0123456789", left + 650, y + 95, 64 / upm,
              align="left", direction="ltr")
    y += 140
    d.text((left, y + 6), "ISOLATED", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, "ا ب پ ت ث ج چ ح خ د ذ ر ز ژ س ش ص ض ط ظ ع غ ف ق ک گ ل م ن ه و ی آ ء",
              right, y + 112, 54 / upm, align="right")
    y += 170
    d.text((left, y + 6), "JOINED", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, "مدرسه کتابخانه دانشجو خرید شیراز ظرف قلم",
              right, y + 100, 50 / upm, align="right")
    draw_text(d, font, "گل لاله موز نان هوا یار اثر چتر پرده",
              right, y + 195, 50 / upm, align="right")
    y += 280
    d.text((left, y + 6), "ENGLISH", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, "The quick brown fox jumps over the lazy dog.",
              left, y + 98, 58 / upm, align="left")
    y += 150
    draw_text(d, font, "ABCDEFGHIJKLM abcdefghijklm NOPQRSTUVWXYZ nopqrstuvwxyz",
              left, y + 95, 50 / upm, align="left")
    y += 150
    d.text((left, y + 4), "SIZES 68 / 30 / 18", fill=GREY, font=_font(DEJAVU_B, 32))
    for dy, px in ((105, 68), (180, 30), (222, 18)):
        draw_para(d, font,
                  [("بهنام ", "rtl"), ("۱۴۰۴", "ltr"), (" Behnam", "ltr")],
                  right, y + dy, px / upm)
    y += 250
    d.rectangle([margin, y + 6, W - margin, y + 186], outline=accent, width=4)
    d.text((left + 30, y + 24), "PROOF EDITION (mock) - Arabic ي ك underlined",
           fill=accent, font=_font(DEJAVU_B, 32))
    draw_text(d, pfont, "اين كتاب و آن يادداشت را خواندم — مي‌خواهم آن را بنويسم.",
              right - 40, y + 140, 52 / pfont.upm, align="right")
    y += 220
    d.text((left, y + 28), "Behnam concept sample v2 - one weight - base: Vazirmatn/Estedad (SIL OFL 1.1), redesigned dots/proportions",
           fill=GREY, font=_font(DEJAVU, 34))
    out = os.path.join(OUT, f"specimen-{meta['cid']}.png")
    img.save(out)
    print("wrote", out, img.size)
    return out


def comparison_sheet():
    W = 2300
    margin = 110
    right = W - margin
    H = 150 + 4 * 330 + 120
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((margin, 42), "BEHNAM - FOUR DIRECTIONS", fill=INK,
           font=_font(DEJAVU_B, 56))
    d.text((margin, 105), "same text, four designs - pick a direction or mix them",
           fill=GREY, font=_font(DEJAVU, 36))
    y = 190
    for i, meta in enumerate(CONCEPTS, 1):
        font = LoadedFont(meta)
        upm = font.upm
        accent = tuple(int(meta["accent"][i:i + 2], 16) for i in (1, 3, 5))
        d.rectangle([margin, y, W - margin, y + 3], fill=accent)
        d.text((margin, y + 22), f"{i}. {meta['family_en']}", fill=accent,
               font=_font(DEJAVU_B, 42))
        draw_text(d, font, "بهنام، قلمی تازه برای فارسی و انگلیسی",
                  right, y + 155, 68 / upm, align="right")
        draw_para(d, font,
                  [("سلام دنیا! قیمت ", "rtl"), ("۱۲٬۵۰۰", "ltr"),
                   (" تومان — ", "rtl"),
                   ("The quick brown fox 1234567890", "ltr")],
                  right, y + 245, 44 / upm)
        y += 330
    d.text((margin, y + 24), "Concept samples only (one weight). Final family: 9 weights, normal + proofing editions, TTF/WOFF/WOFF2.",
           fill=GREY, font=_font(DEJAVU, 34))
    out = os.path.join(OUT, "comparison.png")
    img.save(out)
    print("wrote", out, img.size)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for meta in CONCEPTS:
        if only and meta["cid"] != only and only != "comparison":
            continue
        specimen_sheet(meta)
    if not only or only == "comparison":
        comparison_sheet()


if __name__ == "__main__":
    main()
