#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render concept specimen sheets (PNG) from the generated TTFs.

Shaping is done with HarfBuzz (uharfbuzz) so Persian joining, ZWNJ breaks
and RTL order are the real OpenType behaviour; glyph outlines are drawn
from the shapely geometries dumped by design.py (exterior = ink,
interiors = paper, which correctly knocks out counters on a flat sheet).
"""
import os
import pickle
import sys

import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from design import STYLES, UPM  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONCEPTS = os.path.join(ROOT, "samples", "concepts")
CACHE = os.path.join(ROOT, "samples", ".cache")
OUT = os.path.join(ROOT, "samples", "specimens")
PAPER = (251, 250, 247)
INK = (23, 24, 28)
GREY = (110, 112, 118)
DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
DEJAVU_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def load_concept(cid, proof=False):
    suffix = cid if proof is False else cid
    style = next(s for s in STYLES if s.cid == cid)
    fam = style.family_en.split()[1]
    ttf = os.path.join(CONCEPTS, f"Behnam{fam}{'Proof' if proof else ''}.ttf")
    data = open(ttf, "rb").read()
    face = hb.Face(data)
    font = hb.Font(face)
    name = f"geoms_{cid}{'_proof' if proof else ''}.pkl"
    with open(os.path.join(CACHE, name), "rb") as fh:
        geoms = pickle.load(fh)
    # glyph id -> name via fontTools-free path: use hb face glyph names? uharfbuzz
    # Font.get_glyph_name exists in recent versions.
    return style, font, geoms


def shape(font, text, direction=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if direction:
        buf.direction = direction
        if direction == "ltr":
            # Embedded digit/Latin runs: the Arab shaper would return
            # reverse-logical order even for LTR; Latin script shaping
            # keeps logical order for digits and Latin letters.
            buf.script = "Latn"
    hb.shape(font, buf)
    out = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        try:
            name = font.get_glyph_name(info.codepoint)
        except Exception:
            name = None
        out.append((info.codepoint, name, pos.x_advance, pos.x_offset,
                    pos.y_offset, buf.direction))
    return out, buf.direction


def text_width(font, geoms, text, scale, direction=None):
    items, _ = shape(font, text, direction)
    return sum(adv for _, _, adv, _, _, _ in items) * scale


def draw_glyph(draw, geom, ox, baseline, scale, ink=INK):
    if geom is None or geom.is_empty:
        return
    parts = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    for part in parts:
        ext = [(ox + x * scale, baseline - y * scale)
               for x, y in part.exterior.coords]
        if len(ext) >= 3:
            draw.polygon(ext, fill=ink)
        for ring in part.interiors:
            pts = [(ox + x * scale, baseline - y * scale)
                   for x, y in ring.coords]
            if len(pts) >= 3:
                draw.polygon(pts, fill=PAPER)


def draw_text(draw, font, geoms, text, x, baseline, scale, align="left",
              ink=INK, direction=None):
    """Draw one single-direction run. For RTL, x is the RIGHT edge when
    align='right'. Mixed-direction lines must go through draw_para()."""
    items, direction = shape(font, text, direction)
    total = sum(adv for _, _, adv, _, _, _ in items) * scale
    if direction == "rtl":
        # HarfBuzz (uharfbuzz) returns glyphs in LOGICAL order; for RTL the
        # last logical glyph is leftmost on screen, so place reversed.
        cursor = x if align == "right" else x + total
        for gid, name, adv, xo, yo, _ in reversed(items):
            gx = cursor - adv * scale - xo * scale
            gy = baseline - yo * scale
            if name in geoms:
                draw_glyph(draw, geoms[name][1], gx, gy, scale, ink)
            cursor -= adv * scale
    else:
        cursor = x if align == "left" else x - total
        for gid, name, adv, xo, yo, _ in items:
            gx = cursor + xo * scale
            gy = baseline - yo * scale
            if name in geoms:
                draw_glyph(draw, geoms[name][1], gx, gy, scale, ink)
            cursor += adv * scale
    return total


def draw_para(draw, font, geoms, segments, right_edge, baseline, scale,
              ink=INK):
    """RTL paragraph made of single-direction segments [(text, 'rtl'|'ltr')].

    Segments are listed in logical order; each is placed to the LEFT of
    the previous one. This is how embedded Latin/digit runs inside
    Persian text must be laid out (they read left-to-right)."""
    cursor = right_edge
    for text, dirn in segments:
        w = text_width(font, geoms, text, scale, direction=dirn)
        if dirn == "rtl":
            draw_text(draw, font, geoms, text, cursor, baseline, scale,
                      align="right", ink=ink, direction="rtl")
        else:
            draw_text(draw, font, geoms, text, cursor - w, baseline, scale,
                      align="left", ink=ink, direction="ltr")
        cursor -= w
    return right_edge - cursor


def _font(path, size):
    return ImageFont.truetype(path, size)


def specimen_sheet(style, proof_style_note=True):
    cid = style.cid
    _, font, geoms = load_concept(cid)
    _, pfont, pgeoms = load_concept(cid, proof=True)
    accent = tuple(int(style.accent[i:i + 2], 16) for i in (1, 3, 5))
    W = 2300
    margin = 110
    # (kind, ...) rows are laid out sequentially with explicit heights
    rows = []
    H = 0

    def add(h):
        nonlocal H
        rows.append((H, h)); H += h

    add(300)   # header
    add(205)   # headline
    add(150)   # sentence
    add(260)   # paragraph (2 lines)
    add(140)   # numbers fa
    add(140)   # numbers latin/arabic
    add(170)   # alphabet isolated
    add(280)   # joining words (2 lines)
    add(150)   # english
    add(150)   # english alphabet
    add(250)   # sizes
    add(220)   # proof demo
    add(90)    # footer
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    right = W - margin
    left = margin

    # header band
    d.rectangle([0, 0, W, 252], fill=accent)
    d.text((left, 52), style.family_en.upper(), fill=(255, 255, 255),
           font=_font(DEJAVU_B, 74))
    d.text((left, 150), f"stroke {style.stroke}  tooth {style.fa_tooth}  "
                        f"ascender {style.fa_asc}  cap {style.cap}  x-height {style.xh}",
           fill=(255, 255, 255), font=_font(DEJAVU, 40))
    draw_text(d, font, geoms, style.family_fa, right, 178, 82 / UPM,
              align="right", ink=(255, 255, 255))

    y = 300
    # headline
    draw_text(d, font, geoms, "بهنام، قلمی تازه برای فارسی و انگلیسی",
              right, y + 100, 86 / UPM, align="right")
    y += 205
    draw_text(d, font, geoms, "سلام دنیا! این جمله شکل حروف، فاصله‌ها و نیم‌فاصله‌ها را نشان می‌دهد.",
              right, y + 82, 52 / UPM, align="right")
    y += 150
    draw_text(d, font, geoms, "در یک روز آفتابی، کتابخانهٔ کوچک محله پر از دانش‌آموزانی بود",
              right, y + 82, 52 / UPM, align="right")
    draw_text(d, font, geoms, "که برای خواندن داستان‌های تازه و یادگیری زبان آمده بودند.",
              right, y + 172, 52 / UPM, align="right")
    y += 260
    d.text((left, y + 6), "NUMBERS", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_para(d, font, geoms,
              [("قیمت ", "rtl"), ("۱۲٬۵۰۰", "ltr"), (" تومان — تلفن ", "rtl"),
               ("۰۲۱-۹۱۰۰۹۱۰۰", "ltr"), (" — سال ", "rtl"), ("۱۴۰۴", "ltr")],
              right, y + 92, 52 / UPM)
    y += 140
    d.text((left, y + 6), "FA / ARABIC / LATIN - TABULAR", fill=GREY, font=_font(DEJAVU_B, 30))
    draw_text(d, font, geoms, "۰۱۲۳۴۵۶۷۸۹", right, y + 95, 64 / UPM, align="right",
              direction="ltr")
    draw_text(d, font, geoms, "٠١٢٣٤٥٦٧٨٩", right - 700, y + 95, 64 / UPM,
              align="right", direction="ltr")
    draw_text(d, font, geoms, "0123456789", left + 650, y + 95, 64 / UPM,
              align="left", direction="ltr")
    y += 140
    d.text((left, y + 6), "ISOLATED", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, geoms, "ا ب پ ت ث ج چ ح خ د ذ ر ز ژ س ش ص ض ط ظ ع غ ف ق ک گ ل م ن ه و ی آ ء",
              right, y + 112, 54 / UPM, align="right")
    y += 170
    d.text((left, y + 6), "JOINED", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, geoms, "مدرسه کتابخانه دانشجو خرید شیراز ظرف قلم",
              right, y + 100, 50 / UPM, align="right")
    draw_text(d, font, geoms, "گل لاله موز نان هوا یار اثر چتر پرده",
              right, y + 195, 50 / UPM, align="right")
    y += 280
    d.text((left, y + 6), "ENGLISH", fill=GREY, font=_font(DEJAVU_B, 34))
    draw_text(d, font, geoms, "The quick brown fox jumps over the lazy dog.",
              left, y + 98, 58 / UPM, align="left")
    y += 150
    draw_text(d, font, geoms, "ABCDEFGHIJKLM abcdefghijklm NOPQRSTUVWXYZ nopqrstuvwxyz",
              left, y + 95, 50 / UPM, align="left")
    y += 150
    d.text((left, y + 4), "SIZES 68 / 30 / 18", fill=GREY, font=_font(DEJAVU_B, 32))
    for dy, px in ((105, 68), (180, 30), (222, 18)):
        draw_para(d, font, geoms,
                  [("بهنام ", "rtl"), ("۱۴۰۴", "ltr"), (" Behnam", "ltr")],
                  right, y + dy, px / UPM)
    y += 250
    # proof demo strip
    d.rectangle([margin, y + 6, W - margin, y + 186], outline=accent, width=4)
    d.text((left + 30, y + 24), "PROOF EDITION (mock) - Arabic ي ك underlined",
           fill=accent, font=_font(DEJAVU_B, 32))
    draw_text(d, pfont, pgeoms, "اين كتاب و آن يادداشت را خواندم — مي‌خواهم آن را بنويسم.",
              right - 40, y + 140, 52 / UPM, align="right")
    y += 220
    d.text((left, y + 28), "Behnam concept sample - regular weight only - shaping via OpenType init/medi/fina",
           fill=GREY, font=_font(DEJAVU, 34))
    out = os.path.join(OUT, f"specimen-{cid}.png")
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
    for i, style in enumerate(STYLES, 1):
        _, font, geoms = load_concept(style.cid)
        accent = tuple(int(style.accent[i:i + 2], 16) for i in (1, 3, 5))
        d.rectangle([margin, y, W - margin, y + 3], fill=accent)
        d.text((margin, y + 22), f"{i}. {style.family_en}",
               fill=accent, font=_font(DEJAVU_B, 42))
        draw_text(d, font, geoms, "بهنام، قلمی تازه برای فارسی و انگلیسی",
                  right, y + 155, 68 / UPM, align="right")
        draw_para(d, font, geoms,
                  [("سلام دنیا! قیمت ", "rtl"), ("۱۲٬۵۰۰", "ltr"),
                   (" تومان — ", "rtl"),
                   ("The quick brown fox 1234567890", "ltr")],
                  right, y + 245, 44 / UPM)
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
    for st in STYLES:
        if only and st.cid != only and only != "comparison":
            continue
        specimen_sheet(st)
    if not only or only == "comparison":
        comparison_sheet()


if __name__ == "__main__":
    main()
