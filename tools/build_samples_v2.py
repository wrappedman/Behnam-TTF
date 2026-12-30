#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Behnam concept samples, round 2 — built on OFL base fonts.

Round 1 (hand-drawn skeletons in the old tools/design.py) produced
unreadable letterforms, so it was abandoned. Round 2 follows the same
route Dorost itself took: start from a professional OFL base
(Vazirmatn / Estedad), then apply systematic redesign parameters per
concept — weight (variable-font instantiation), horizontal/vertical
proportion factors, replacement of the dot shapes (the most visible
identity trait of Persian typefaces), spacing, and the proofing
(underline) editions. GSUB/GPOS of the base are kept intact, so Arabic
joining and mark placement shape correctly everywhere.

Base font files are NOT committed to this repo. Point the script at
local copies (see README "بازسازی نمونه‌ها"):

  --vazir   .../Vazirmatn[wght].ttf     (rastikerdar/vazirmatn, SIL OFL 1.1)
  --estedad .../Estedad-Medium.ttf     (aminabedi68/Estedad, SIL OFL 1.1)

Outputs: samples/concepts/Behnam{Suffix}.ttf/.woff2 and ...Proof variants.

These are concept samples for direction selection, not the final font.
The final family will be drawn/refined glyph-by-glyph under OFL.
"""
from __future__ import annotations

import argparse
import copy
import math
import os
import sys

from shapely.geometry import Point, Polygon
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT_DIR = os.path.join(ROOT, "samples", "concepts")

MARK_RANGES = ((0x0300, 0x036F), (0x064B, 0x0652), (0x0670, 0x0670),
               (0x06D6, 0x06ED), (0x00AD, 0x00AD))


# ---------------------------------------------------------------------------
def _is_mark_codepoint(cp):
    return any(a <= cp <= b for a, b in MARK_RANGES)


def _q_sample(p0, p1, p2, n=7):
    out = []
    for i in range(1, n + 1):
        t = i / n
        out.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return out


def _c_sample(p0, p1, p2, p3, n=9):
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def contours_from_ops(ops):
    contours, cur, last, start = [], [], None, None
    for op, args in ops:
        if op == "moveTo":
            if cur:
                contours.append(cur)
            cur = [args[0]]
            start = last = args[0]
        elif op == "lineTo":
            cur.append(args[0])
            last = args[0]
        elif op == "qCurveTo":
            pts = list(args)
            controls, end = pts[:-1], pts[-1]
            prev = last
            for i, c in enumerate(controls):
                if i == len(controls) - 1:
                    on = end
                else:
                    on = ((c[0] + controls[i + 1][0]) / 2, (c[1] + controls[i + 1][1]) / 2)
                cur.extend(_q_sample(prev, c, on))
                prev = on
            last = end
        elif op == "curveTo":
            cur.extend(_c_sample(last, args[0], args[1], args[2]))
            last = args[2]
        elif op in ("closePath", "endPath"):
            if cur:
                contours.append(cur)
                cur = []
            last = start
    if cur:
        contours.append(cur)
    return contours


def _signed_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _simplify_contour(pts, tol):
    if len(pts) < 5 or tol <= 0:
        return pts
    try:
        poly = Polygon(pts)
        if not poly.is_valid or poly.area == 0:
            return pts
        simp = poly.simplify(tol, preserve_topology=True)
        if simp.is_empty or simp.geom_type != "Polygon":
            return pts
        if simp.area < 0.985 * poly.area:
            return pts
        out = list(simp.exterior.coords)[:-1]
        return out if len(out) >= 3 else pts
    except Exception:
        return pts


def _depths(contours):
    polys = []
    for pts in contours:
        try:
            p = Polygon(pts)
            polys.append(p if p.is_valid and p.area > 0 else None)
        except Exception:
            polys.append(None)
    # Depth = how many other contours strictly contain a point ON this
    # contour (first segment midpoint). Using representative_point() of the
    # filled polygon misclassifies nested contours (e.g. the hole of "o"
    # contains the outer contour's representative point).
    depths = []
    for i, pts in enumerate(contours):
        if polys[i] is None or not pts:
            depths.append(0)
            continue
        if len(pts) > 1:
            pt = Point((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
        else:
            pt = Point(pts[0])
        d = 0
        for j, q in enumerate(polys):
            if j != i and q is not None and q.contains(pt):
                d += 1
        depths.append(d)
    return depths, polys


def dot_points(cx, cy, s, shape):
    if shape == "round":
        return [(cx + s / 2 * math.cos(2 * math.pi * i / 20),
                 cy + s / 2 * math.sin(2 * math.pi * i / 20)) for i in range(20)]
    if shape == "diamond":
        return [(cx, cy + s * 0.62), (cx + s * 0.44, cy),
                (cx, cy - s * 0.62), (cx - s * 0.44, cy)]
    if shape == "square":
        h = s * 0.46
        return [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)]
    # rsquare: square with cut corners
    h, k = s / 2, s * 0.30
    return [(cx - h + k, cy - h), (cx + h - k, cy - h), (cx + h, cy - h + k),
            (cx + h, cy + h - k), (cx + h - k, cy + h), (cx - h + k, cy + h),
            (cx - h, cy + h - k), (cx - h, cy - h + k)]


def transform_glyphs(font, fx, fy, dot_shape, dot_scale):
    """Return {name: (advance, [(points, is_outer), ...])} with dots
    replaced and x/y scaled. Flattening composites."""
    upm = font["head"].unitsPerEm
    tol = upm * 0.001
    glyph_set = font.getGlyphSet()
    hmtx = font["hmtx"]
    cmap_rev = {}
    for cp, name in font.getBestCmap().items():
        cmap_rev.setdefault(name, []).append(cp)
    out = {}
    for name in font.getGlyphOrder():
        adv = hmtx[name][0]
        pen = DecomposingRecordingPen(glyph_set)
        try:
            glyph_set[name].draw(pen)
        except Exception:
            out[name] = (adv, [])
            continue
        contours = contours_from_ops(pen.value)
        contours = [c for c in contours if len(c) >= 3]
        if not contours:
            out[name] = (int(round(adv * fx)), [])
            continue
        contours = [_simplify_contour(c, tol) for c in contours]
        depths, polys = _depths(contours)  # polys still used for dot test
        # Classify by WINDING SIGN, not containment depth: Roboto-style
        # glyphs (h, n, m, u) are built from overlapping same-winding
        # contours, which depth-parity misclassifies as holes. TrueType
        # sources guarantee holes wind opposite to outers.
        areas = [_signed_area(c) for c in contours]
        pos = sum(a for a in areas if a > 0)
        neg = -sum(a for a in areas if a < 0)
        ref_sign = 1 if pos >= neg else -1
        is_outer = [(a * ref_sign) > 0 for a in areas]
        # ---- dot replacement -------------------------------------------
        cps = cmap_rev.get(name, [])
        skip = (adv == 0) or any(_is_mark_codepoint(cp) for cp in cps)
        new_contours = []
        for idx, (pts, outer) in enumerate(zip(contours, is_outer)):
            replaced = None
            if outer and not skip:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                bw_area = w * h
                area = abs(_signed_area(pts))
                contains_other = any(
                    j != idx and polys[j] is not None and polys[idx] is not None
                    and polys[idx].contains(polys[j].representative_point())
                    for j in range(len(contours)))
                if (bw_area > 0 and not contains_other
                        and w < 0.24 * upm and h < 0.24 * upm
                        and 0.48 <= area / bw_area
                        and 0.5 <= (w / h if h else 9) <= 2.0):
                    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    s = max(w, h) * dot_scale
                    replaced = dot_points(cx, cy, s, dot_shape)
            new_contours.append((replaced if replaced is not None else pts, True if replaced is not None else outer))
        # ---- scale ------------------------------------------------------
        scaled = [([(x * fx, y * fy) for x, y in pts], outer)
                  for pts, outer in new_contours]
        out[name] = (int(round(adv * fx)), scaled)
    return out


def scaled_area_check(pts):
    return _signed_area(pts)


def apply_glyphs(font, glyphs, underline_targets=()):
    """Install transformed glyphs into font (glyf+hmtx)."""
    upm = font["head"].unitsPerEm
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for name, (adv, contours) in glyphs.items():
        contours = list(contours)
        if name in underline_targets and contours:
            allx = [x for pts, _ in contours for x, _ in pts]
            ally = [y for pts, _ in contours for _, y in pts]
            x0 = max(0, min(allx) + upm * 0.01)
            x1 = min(adv, max(allx) - upm * 0.01)
            if x1 - x0 < upm * 0.05:
                x0, x1 = 0, adv
            y1 = min(ally) - upm * 0.085
            y0 = y1 - upm * 0.042
            contours.append(([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True))
        if not contours:
            g = TTGlyphPen(None).glyph()
            g.recalcBounds(glyf)
            glyf[name] = g
            hmtx[name] = (adv, 0)
            continue
        pen = TTGlyphPen(None)
        for pts, outer in contours:
            if len(pts) < 3:
                continue
            area = _signed_area(pts)
            if outer and area > 0:
                pts = pts[::-1]
            elif (not outer) and area < 0:
                pts = pts[::-1]
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        g = pen.glyph()
        g.recalcBounds(glyf)
        glyf[name] = g
        lsb = int(round(g.xMin)) if hasattr(g, "xMin") else 0
        hmtx[name] = (adv, lsb)
    # refresh head bounds from the rebuilt glyphs
    try:
        xs0, xs1, ys0, ys1 = [], [], [], []
        for gname in glyphs:
            g = glyf[gname]
            if getattr(g, "xMin", None) is not None and getattr(g, "numberOfContours", 0) != 0:
                xs0.append(g.xMin); xs1.append(g.xMax)
                ys0.append(g.yMin); ys1.append(g.yMax)
        if xs0:
            head = font["head"]
            head.xMin, head.xMax = min(xs0), max(xs1)
            head.yMin, head.yMax = min(ys0), max(ys1)
    except Exception:
        pass
    try:
        font["maxp"].recalc(font)
    except Exception:
        pass


def scale_metrics(font, fx, fy):
    hhea = font["hhea"]
    hhea.ascent = int(round(hhea.ascent * fy)) + 40
    hhea.descent = int(round(hhea.descent * fy)) - 40
    os2 = font["OS/2"]
    for attr in ("sTypoAscender", "usWinAscent"):
        if hasattr(os2, attr):
            setattr(os2, attr, int(round(getattr(os2, attr) * fy)) + 40)
    for attr in ("sTypoDescender", "usWinDescent"):
        if hasattr(os2, attr):
            setattr(os2, attr, int(round(getattr(os2, attr) * fy)) - 40)
    if getattr(os2, "sCapHeight", None):
        os2.sCapHeight = int(round(os2.sCapHeight * fy))
    if getattr(os2, "sxHeight", None):
        os2.sxHeight = int(round(os2.sxHeight * fy))
    font["head"].xMin = int(round(font["head"].xMin * fx))
    font["head"].xMax = int(round(font["head"].xMax * fx))


def scale_gpos_anchors(font, fx, fy):
    if "GPOS" not in font:
        return
    try:
        lookups = font["GPOS"].table.LookupList.Lookup
    except Exception:
        return

    def fix(anch):
        if anch is None:
            return
        if hasattr(anch, "XCoordinate"):
            anch.XCoordinate = int(round(anch.XCoordinate * fx))
        if hasattr(anch, "YCoordinate"):
            anch.YCoordinate = int(round(anch.YCoordinate * fy))
        if getattr(anch, "XOffset", None):
            anch.XOffset = int(round(anch.XOffset * fx))
        if getattr(anch, "YOffset", None):
            anch.YOffset = int(round(anch.YOffset * fy))

    for lookup in lookups:
        if lookup.LookupType not in (4, 5, 6):
            continue
        for sub in lookup.SubTable:
            ma = getattr(sub, "MarkArray", None)
            if ma is not None:
                for r in ma.MarkRecord:
                    fix(r.MarkAnchor)
            ba = getattr(sub, "BaseArray", None)
            if ba is not None:
                for r in ba.BaseRecord:
                    for a in r.BaseAnchor:
                        fix(a)
            la = getattr(sub, "LigatureArray", None)
            if la is not None:
                for r in la.LigatureAttach:
                    for cr in r.ComponentRecord:
                        for a in cr.LigatureAnchor:
                            fix(a)
            m2 = getattr(sub, "Mark2Array", None)
            if m2 is not None:
                for r in m2.Mark2Record:
                    for a in r.Mark2Anchor:
                        fix(a)


def set_names(font, family, ps_name, base_credit):
    name_table = font["name"]
    name_table.names = []
    vals = {
        1: family,
        2: "Regular",
        4: f"{family} Regular",
        6: ps_name,
        16: family,
        17: "Regular",
        0: "Copyright 2026 Behnam Project (concept sample). Based on "
           f"{base_credit}, licensed under SIL OFL 1.1.",
        9: "Behnam Project",
        11: "https://github.com/wrappedman/Behnam-TTF",
        13: "https://openfontlicense.org",
        14: "This Font Software is licensed under the SIL Open Font License, "
            "Version 1.1. This is a concept sample derived from "
            f"{base_credit} (SIL OFL 1.1) with redesigned dots, weight, "
            "proportions and spacing. Not for release.",
        5: "Version 1.000 (concept samples v2)",
    }
    for nid, val in vals.items():
        name_table.setName(val, nid, 3, 1, 0x409)
        name_table.setName(val, nid, 1, 0, 0)
    if font["OS/2"].version >= 3:
        try:
            font["OS/2"].sFamilyClass = 0
        except Exception:
            pass
    try:
        font["OS/2"].achVendID = "BHNM"
    except Exception:
        pass
    font["OS/2"].fsSelection = (font["OS/2"].fsSelection & ~(1 << 6)) | (1 << 6)


def underline_target_names(font):
    """Glyphs (base + contextual forms) for Arabic ي ك ة ى from the cmap
    plus GSUB single-substitution outputs starting from those bases."""
    cmap = font.getBestCmap()
    targets = set()
    bases = set()
    for cp in (0x064A, 0x0643, 0x0629, 0x0649):
        if cp in cmap:
            bases.add(cmap[cp])
    targets |= bases
    for g in font.getGlyphOrder():
        for b in bases:
            if g.startswith(b + "."):
                targets.add(g)
    if "GSUB" in font:
        try:
            for lookup in font["GSUB"].table.LookupList.Lookup:
                if lookup.LookupType != 1:
                    continue
                for sub in lookup.SubTable:
                    mapping = getattr(sub, "mapping", {})
                    for src, dst in mapping.items():
                        if src in bases:
                            targets.add(dst)
        except Exception:
            pass
    return targets


CONCEPTS = [
    dict(cid="modern", suffix="Modern", family="Behnam Modern", base="vazirmatn",
         wght=420, fx=1.0, fy=1.0, dot="rsquare", dotscale=1.12,
         credit="Vazirmatn by Saber Rastikerdar"),
    dict(cid="soft", suffix="Soft", family="Behnam Soft", base="estedad-medium",
         fx=1.02, fy=0.98, dot="round", dotscale=1.20,
         credit="Estedad by Amin Abedi and contributors"),
    dict(cid="classic", suffix="Classic", family="Behnam Classic", base="vazirmatn",
         wght=360, fx=0.96, fy=1.07, dot="diamond", dotscale=1.12,
         credit="Vazirmatn by Saber Rastikerdar"),
    dict(cid="minimal", suffix="Minimal", family="Behnam Minimal", base="vazirmatn",
         wght=300, fx=1.07, fy=1.0, dot="square", dotscale=0.95,
         credit="Vazirmatn by Saber Rastikerdar"),
]


def load_base(cfg, vazir_path, estedad_path):
    if cfg["base"] == "vazirmatn":
        font = TTFont(vazir_path)
        if cfg.get("wght"):
            from fontTools.varLib.instancer import instantiateVariableFont
            instantiateVariableFont(font, {"wght": cfg["wght"]}, inplace=True)
        return font
    return TTFont(estedad_path)


def build_one(cfg, vazir_path, estedad_path, proof, glyphs_cache=None):
    font = load_base(cfg, vazir_path, estedad_path)
    if glyphs_cache is None:
        glyphs_cache = transform_glyphs(font, cfg["fx"], cfg["fy"],
                                        cfg["dot"], cfg["dotscale"])
    targets = underline_target_names(font) if proof else ()
    apply_glyphs(font, glyphs_cache, underline_targets=targets)
    scale_metrics(font, cfg["fx"], cfg["fy"])
    scale_gpos_anchors(font, cfg["fx"], cfg["fy"])
    fam = cfg["family"] + (" Proof" if proof else "")
    ps = "Behnam" + cfg["suffix"] + ("Proof" if proof else "") + "-Regular"
    set_names(font, fam, ps, cfg["credit"])
    # strip any leftover variable-font tables
    for tag in ("fvar", "gvar", "STAT", "HVAR", "VVAR", "avar"):
        if tag in font:
            del font[tag]
    if proof:
        font["hhea"].descent = min(font["hhea"].descent,
                                   -int(font["head"].unitsPerEm * 0.78))
    out_ttf = os.path.join(OUT_DIR, f"Behnam{cfg['suffix']}{'Proof' if proof else ''}.ttf")
    out_woff2 = os.path.join(OUT_DIR, f"Behnam{cfg['suffix']}{'Proof' if proof else ''}.woff2")
    font.save(out_ttf)
    print("wrote", out_ttf)
    font.flavor = "woff2"
    font.save(out_woff2)
    print("wrote", out_woff2)
    font.flavor = None
    return glyphs_cache


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vazir", default=os.environ.get("BEHNAM_VAZIRMATN", "/tmp/base/vaz/Vazirmatn[wght].ttf"))
    ap.add_argument("--estedad", default=os.environ.get("BEHNAM_ESTEDAD", "/tmp/base/estedad/Estedad-Medium.ttf"))
    ap.add_argument("--only", default=None)
    args = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    for cfg in CONCEPTS:
        if args.only and cfg["cid"] != args.only:
            continue
        print("=== Behnam", cfg["suffix"], "===")
        cache = None
        cache = build_one(cfg, args.vazir, args.estedad, proof=False)
        build_one(cfg, args.vazir, args.estedad, proof=True, glyphs_cache=cache)


if __name__ == "__main__":
    main()
