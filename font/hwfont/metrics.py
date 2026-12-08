"""Visual similarity between a font rendering and the original handwriting."""

from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage


def ink_mask(img: Image.Image, thr=160):
    a = np.asarray(img.convert("L"))
    m = a < thr
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return np.zeros((1, 1), bool)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _pad_to(m, H, W, oy, ox):
    out = np.zeros((H, W), bool)
    out[oy:oy + m.shape[0], ox:ox + m.shape[1]] = m
    return out


def compare(hand: Image.Image, font: Image.Image, search=12):
    """Return similarity components; images must share the same px scale."""
    A, B = ink_mask(hand), ink_mask(font)
    H = max(A.shape[0], B.shape[0]) + 2 * search + 4
    W = max(A.shape[1], B.shape[1]) + 2 * search + 4
    # Place A centered; slide B around its centered position (right-aligned scripts:
    # align centers, then search translation to maximise blurred overlap).
    ay, ax = (H - A.shape[0]) // 2, (W - A.shape[1]) // 2
    Am = _pad_to(A, H, W, ay, ax)
    Ab = ndimage.gaussian_filter(Am.astype(float), 3)
    by0, bx0 = (H - B.shape[0]) // 2, (W - B.shape[1]) // 2
    best = (-1, 0, 0)
    for dy in range(-search, search + 1, 2):
        for dx in range(-search, search + 1, 2):
            oy, ox = by0 + dy, bx0 + dx
            if oy < 0 or ox < 0 or oy + B.shape[0] > H or ox + B.shape[1] > W:
                continue
            v = Ab[oy:oy + B.shape[0], ox:ox + B.shape[1]][B].sum()
            if v > best[0]:
                best = (v, oy, ox)
    Bm = _pad_to(B, H, W, best[1], best[2])
    dA = ndimage.distance_transform_edt(~Am)
    dB = ndimage.distance_transform_edt(~Bm)
    chamfer = 0.5 * (dB[Am].mean() + dA[Bm].mean())
    k = np.ones((7, 7), bool)
    Ad, Bd = ndimage.binary_dilation(Am, k), ndimage.binary_dilation(Bm, k)
    iou = (Ad & Bd).sum() / max(1, (Ad | Bd).sum())
    wr = B.shape[1] / max(1, A.shape[1])
    hr = B.shape[0] / max(1, A.shape[0])
    prop = min(wr, 1 / wr) * min(hr, 1 / hr)
    sim = 0.5 * np.exp(-chamfer / 6.0) + 0.3 * iou + 0.2 * prop
    return {"similarity": float(sim), "chamfer_px": float(chamfer), "iou": float(iou),
            "width_ratio": float(wr), "height_ratio": float(hr)}
