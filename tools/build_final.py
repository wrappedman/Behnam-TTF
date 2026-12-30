#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Behnam — final font build (direction: Minimal).

The Minimal direction was selected from the round-2 samples:
Vazirmatn base instantiated across its wght axis, square dots x0.95,
proportions stretched x1.07 horizontally.

Unlike the samples (which flattened outlines to polygons), this build
preserves the base font's quadratic/cubic control points: glyph ops
are scaled directly, only the dot contours are redrawn parametrically.
GSUB/GPOS are kept; GPOS mark/base anchors are scaled with the glyphs.

Outputs (SIL OFL 1.1):
  fonts/Behnam-{Style}.ttf/.woff2          (9 weights: Thin..Black)
  fonts/proof/Behnam-{Style}Proof.ttF/.woff2
Proof = underline edition: Arabic ي ك ة ى (all contextual forms)
get an underline bar, Dorost-style proofing aid.

Base font is not committed (see README):
  --vazir  .../Vazirmatn[wght].ttf   (rastikerdar/vazirmatn, SIL OFL 1.1)
"""
from __future__ import annotations

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from build_samples_v2 import (  # noqa: E402
    contours_from_ops, _signed_area, _depths, _is_mark_codepoint,
    scale_metrics, scale_gpos_anchors, underline_target_names,
)

from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = os.path.join(os.path.dirname(__file__), "..")
FONTS_DIR = os.path.join(ROOT, "fonts")
PROOF_DIR = os.path.join(FONTS_DIR, "proof")

FX, FY = 1.07, 1.00          # Minimal proportions
DOT_SCALE = 0.95             # Minimal square dots
WEIGHTS = [(100, "Thin"), (200, "ExtraLight"), (300, "Light"),
           (400, "Regular"), (500, "Medium"), (600, "SemiBold"),
           (700, "Bold"), (800, "ExtraBold"), (900, "Black")]
CREDIT = "Vazirmatn by Saber Rastikerdar"


# ---------------------------------------------------------------------------
def contours_ops(ops):
    """Split recording-pen ops into per-contour op lists."""
    contours, cur = [], []
    for op, args in ops:
        if op == "moveTo":
            if cur:
                contours.append(cur)
            cur = [(op, args)]
        else:
            cur.append((op, args))
            if op in ("closePath", "endPath"):
                contours.append(cur)
                cur = []
    if cur:
        contours.append(cur)
    return contours


def sampled(contour_ops_list):
    return contours_from_ops(contour_ops_list)


def scale_ops(ops, fx, fy):
    return [(op, tuple((int(round(x * fx)), int(round(y * fy)))
                       for x, y in args)) for op, args in ops]


def square_dot_ops(cx, cy, s):
    """Square dot, outer (CW, negative-area) winding: BL, TL, TR, BR."""
    h = s * 0.46
    pts = [(cx - h, cy - h), (cx - h, cy + h), (cx + h, cy + h), (cx + h, cy - h)]
    return [("moveTo", (pts[0],))] + [("lineTo", (p,)) for p in pts[1:]] + [("closePath", ())]


def reverse_contour_ops(cops):
    """Reverse a contour's direction, preserving quadratic/cubic segments
    (expanding implied on-curve midpoints between off-curve controls)."""
    segs = []  # (start, [controls], end)
    cur = None
    start = None
    for op, args in cops:
        if op == "moveTo":
            cur = start = args[0]
        elif op == "lineTo":
            segs.append((cur, [], args[0])); cur = args[0]
        elif op == "qCurveTo":
            pts = list(args)
            if len(pts) == 1:
                segs.append((cur, [], pts[0])); cur = pts[0]; continue
            controls, end = pts[:-1], pts[-1]
            prev = cur
            for i, c in enumerate(controls):
                nxt = end if i == len(controls) - 1 else \
                    ((c[0] + controls[i + 1][0]) / 2, (c[1] + controls[i + 1][1]) / 2)
                segs.append((prev, [c], nxt)); prev = nxt
            cur = end
        elif op == "curveTo":
            segs.append((cur, [args[0], args[1]], args[2])); cur = args[2]
    if not segs:
        return cops
    out = [("moveTo", (segs[-1][2],))]
    for st, ctrls, _en in reversed(segs):
        if not ctrls:
            out.append(("lineTo", (st,)))
        elif len(ctrls) == 1:
            out.append(("qCurveTo", (ctrls[0], st)))
        else:
            out.append(("curveTo", (ctrls[1], ctrls[0], st)))
    out.append(("closePath", ()))
    return out


def transform(font):
    """Return {name: (advance, [contour_ops scaled], (x0,x1,y0,y1) bbox)}
    with parametric square dots replacing the base dots."""
    upm = font["head"].unitsPerEm
    glyph_set = font.getGlyphSet()
    hmtx = font["hmtx"]
    cmap_rev = {}
    for cp, name in font.getBestCmap().items():
        cmap_rev.setdefault(name, []).append(cp)
    out = {}
    failed = 0
    for name in font.getGlyphOrder():
        adv = hmtx[name][0]
        pen = DecomposingRecordingPen(glyph_set)
        try:
            glyph_set[name].draw(pen)
        except Exception:
            failed += 1
            out[name] = (int(round(adv * FX)), [], None)
            continue
        cops = contours_ops(pen.value)
        if not cops:
            out[name] = (int(round(adv * FX)), [], None)
            continue
        contours = sampled_all(cops)
        keep = [i for i, c in enumerate(contours) if len(c) >= 3]
        cops = [cops[i] for i in keep]
        contours = [contours[i] for i in keep]
        if not cops:
            out[name] = (int(round(adv * FX)), [], None)
            continue
        _, polys = _depths(contours)
        areas = [_signed_area(c) for c in contours]
        # Outer/hole by FULL containment depth (even = outer). Winding
        # sign alone is unreliable: composite components with negative
        # scale flip contour winding (e.g. dot components in Vazirmatn),
        # which would turn dots into invisible holes under the nonzero
        # rule. Overlapping same-direction outer contours (h/n/m stems)
        # are never fully contained, so they stay outer at depth 0.
        is_outer = []
        for i in range(len(contours)):
            d = 0
            if polys[i] is not None:
                for j in range(len(contours)):
                    if j != i and polys[j] is not None and polys[j].covers(polys[i]):
                        d += 1
            is_outer.append(d % 2 == 0)
        cps = cmap_rev.get(name, [])
        skip = (adv == 0) or any(_is_mark_codepoint(cp) for cp in cps)
        final_ops = []
        for idx, (cops_i, pts, outer) in enumerate(zip(cops, contours, is_outer)):
            replaced = None
            if outer and not skip:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                bw = w * h
                area = abs(areas[idx])
                contains_other = any(
                    j != idx and polys[j] is not None and polys[idx] is not None
                    and polys[idx].contains(polys[j].representative_point())
                    for j in range(len(contours)))
                if (bw > 0 and not contains_other
                        and w < 0.24 * upm and h < 0.24 * upm
                        and 0.48 <= area / bw
                        and 0.5 <= (w / h if h else 9) <= 2.0):
                    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    replaced = square_dot_ops(cx, cy, max(w, h) * DOT_SCALE)
            final_ops.append(replaced if replaced is not None else cops_i)
        # Normalize winding: outers CW (negative area), holes CCW.
        # Source contours usually already comply; flipped composite
        # components are reversed with curves preserved.
        norm_ops = []
        for c_ops, outer in zip(final_ops, is_outer):
            pts = contours_from_ops(c_ops)
            a = _signed_area(pts[0]) if pts and pts[0] else 0.0
            if (outer and a > 0) or (not outer and a < 0):
                c_ops = reverse_contour_ops(c_ops)
            norm_ops.append(c_ops)
        scaled = [scale_ops(c, FX, FY) for c in norm_ops]
        spts = sampled_all(scaled)
        allx = [x for c in spts for x, _ in c]
        ally = [y for c in spts for _, y in c]
        bbox = (min(allx), max(allx), min(ally), max(ally)) if allx else None
        out[name] = (int(round(adv * FX)), scaled, bbox)
    if failed:
        print(f"  warning: {failed} glyphs failed to extract (left empty)")
    return out


def sampled_all(cops_list):
    out = []
    for c in cops_list:
        cs = contours_from_ops(c)
        out.append(cs[0] if cs else [])
    return out


def apply(font, glyphs, underline_targets=()):
    upm = font["head"].unitsPerEm
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    targets = set(underline_targets)
    for name, (adv, contours, bbox) in glyphs.items():
        contours = list(contours)
        if name in targets and bbox is not None:
            x0 = max(0, int(bbox[0] + upm * 0.01))
            x1 = min(adv, int(bbox[1] - upm * 0.01))
            if x1 - x0 < upm * 0.05:
                x0, x1 = 0, adv
            y1 = int(bbox[2] - upm * 0.085)
            y0 = int(y1 - upm * 0.042)
            contours.append([("moveTo", ((x0, y0),)), ("lineTo", ((x0, y1),)),
                             ("lineTo", ((x1, y1),)), ("lineTo", ((x1, y0),)),
                             ("closePath", ())])
        pen = TTGlyphPen(None)
        for cops_i in contours:
            if not cops_i:
                continue
            for op, args in cops_i:
                if op == "moveTo":
                    pen.moveTo(args[0])
                elif op == "lineTo":
                    pen.lineTo(args[0])
                elif op == "qCurveTo":
                    pen.qCurveTo(*args)
                elif op == "curveTo":
                    pen.curveTo(*args)
                elif op == "closePath":
                    pen.closePath()
                elif op == "endPath":
                    pen.endPath()
        g = pen.glyph()
        g.recalcBounds(glyf)
        glyf[name] = g
        lsb = int(round(g.xMin)) if getattr(g, "xMin", None) is not None else 0
        hmtx[name] = (adv, lsb)
    try:
        xs0 = [glyf[n].xMin for n in glyphs if getattr(glyf[n], "numberOfContours", 0) != 0]
        xs1 = [glyf[n].xMax for n in glyphs if getattr(glyf[n], "numberOfContours", 0) != 0]
        ys0 = [glyf[n].yMin for n in glyphs if getattr(glyf[n], "numberOfContours", 0) != 0]
        ys1 = [glyf[n].yMax for n in glyphs if getattr(glyf[n], "numberOfContours", 0) != 0]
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


def set_final_names(font, style, wght, proof):
    nt = font["name"]
    nt.names = []
    fam = "Behnam Proof" if proof else "Behnam"
    full = f"Behnam Proof {style}" if proof else f"Behnam {style}"
    ps = ("BehnamProof-" if proof else "Behnam-") + style
    vals = {
        1: fam,
        2: style,
        4: full,
        6: ps,
        16: fam,
        17: style,
        0: "Copyright 2026 The Behnam Project. Based on "
           f"{CREDIT}, licensed under the SIL Open Font License 1.1. "
           "Dot design, proportions and spacing by the Behnam Project.",
        5: "Version 1.000",
        9: "The Behnam Project",
        11: "https://github.com/wrappedman/Behnam-TTF",
        13: "https://openfontlicense.org",
        14: "This Font Software is licensed under the SIL Open Font License, "
            "Version 1.1. " + ("Proof (underline) edition: Arabic ي ك ة ى are "
                                "underlined for proofreading."
                                if proof else
                                "Derived from Vazirmatn (SIL OFL 1.1) with "
                                "redesigned square dots, stretched proportions "
                                "(x1.07) and respaced advances."),
    }
    for nid, val in vals.items():
        nt.setName(val, nid, 3, 1, 0x409)
        # MacRoman (platform 1) cannot encode e.g. Arabic letters.
        mac_val = val.encode("ascii", "replace").decode("ascii")
        nt.setName(mac_val, nid, 1, 0, 0)
    os2 = font["OS/2"]
    os2.usWeightClass = wght
    os2.achVendID = "BHNM"
    sel = os2.fsSelection & ~((1 << 5) | (1 << 6))  # clear BOLD/REGULAR
    if wght == 400:
        sel |= (1 << 6)
    elif wght == 700:
        sel |= (1 << 5)
    os2.fsSelection = sel
    try:
        font["head"].macStyle = 1 if wght == 700 else 0
    except Exception:
        pass


def proof_targets(font):
    """All glyphs that can render Arabic ي ك ة ى in context: base-cmap
    glyphs, GSUB single-substitution closure, name-root variants
    (.init/.medi/.fina/.long...), plus whatever HarfBuzz actually
    produces for these letters in joining contexts."""
    t = set(underline_target_names(font))
    order = font.getGlyphOrder()
    if "GSUB" in font:
        try:
            maps = []
            for lookup in font["GSUB"].table.LookupList.Lookup:
                if lookup.LookupType == 1:
                    for sub in lookup.SubTable:
                        maps.append(getattr(sub, "mapping", {}))
            changed = True
            while changed:
                changed = False
                for m in maps:
                    for src, dst in m.items():
                        if src in t and dst not in t:
                            t.add(dst); changed = True
        except Exception:
            pass
    def root_expand(s):
        roots = {x.split(".")[0] for x in s}
        return s | {g for g in order if g.split(".")[0] in roots}
    t = root_expand(t)
    try:
        import io
        import uharfbuzz as hb
        buf = io.BytesIO()
        font.save(buf)
        hbfont = hb.Font(hb.Face(buf.getvalue()))
        reach = set()
        targets_cps = ("\u064a", "\u0643", "\u0629", "\u0649")
        words = []
        for c in targets_cps:
            for w in (c, "\u0628" + c, c + "\u0628", "\u0628" + c + "\u0628",
                      "\u0644" + c, c + "\u0644", "\u0627" + c, c + "\u0627",
                      c + "\u0640\u0628", "\u0628\u0640" + c,
                      "\u0627" + c + "\u0640\u0628", "\u0645" + c + "\u0646"):
                words.append(w)
        corpus = " ".join(words)
        byte2char = {}
        _pos = 0
        for _ch in corpus:
            byte2char[_pos] = _ch
            _pos += len(_ch.encode("utf-8"))
        b = hb.Buffer()
        b.add_str(corpus)
        b.guess_segment_properties()
        hb.shape(hbfont, b)
        for info in b.glyph_infos:
            if byte2char.get(info.cluster) in targets_cps:
                reach.add(hbfont.get_glyph_name(info.codepoint))
        t |= (reach & set(order))
        t = root_expand(t)
    except Exception as e:
        print("  hb reachable skipped:", e)
    return t & set(order)


def load_instance(vazir_path, wght):
    font = TTFont(vazir_path)
    instantiateVariableFont(font, {"wght": wght}, inplace=True)
    for tag in ("fvar", "gvar", "STAT", "HVAR", "VVAR", "avar"):
        if tag in font:
            del font[tag]
    return font


def build_weight(vazir_path, wght, style):
    print(f"=== Behnam {style} ({wght}) ===")
    font = load_instance(vazir_path, wght)
    glyphs = transform(font)
    targets = proof_targets(font)

    apply(font, glyphs)
    scale_metrics(font, FX, FY)
    scale_gpos_anchors(font, FX, FY)
    set_final_names(font, style, wght, proof=False)
    out_ttf = os.path.join(FONTS_DIR, f"Behnam-{style}.ttf")
    out_woff2 = os.path.join(FONTS_DIR, f"Behnam-{style}.woff2")
    font.save(out_ttf)
    print("wrote", out_ttf)
    font.flavor = "woff2"
    font.save(out_woff2)
    print("wrote", out_woff2)
    font.flavor = None

    pfont = load_instance(vazir_path, wght)
    apply(pfont, glyphs, underline_targets=targets)
    scale_metrics(pfont, FX, FY)
    scale_gpos_anchors(pfont, FX, FY)
    set_final_names(pfont, style, wght, proof=True)
    pfont["hhea"].descent = min(pfont["hhea"].descent,
                                -int(pfont["head"].unitsPerEm * 0.78))
    out_ttf = os.path.join(PROOF_DIR, f"Behnam-{style}Proof.ttf")
    out_woff2 = os.path.join(PROOF_DIR, f"Behnam-{style}Proof.woff2")
    pfont.save(out_ttf)
    print("wrote", out_ttf)
    pfont.flavor = "woff2"
    pfont.save(out_woff2)
    print("wrote", out_woff2)
    pfont.flavor = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vazir", default=os.environ.get(
        "BEHNAM_VAZIRMATN", "/tmp/base/vaz/Vazirmatn[wght].ttf"))
    ap.add_argument("--only", default=None, help="single weight value, e.g. 300")
    args = ap.parse_args()
    os.makedirs(FONTS_DIR, exist_ok=True)
    os.makedirs(PROOF_DIR, exist_ok=True)
    for wght, style in WEIGHTS:
        if args.only and int(args.only) != wght:
            continue
        build_weight(args.vazir, wght, style)


if __name__ == "__main__":
    main()
