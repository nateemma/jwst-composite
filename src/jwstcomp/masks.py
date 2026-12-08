"""Segmentation masks. A source is either present or not: label numbers carry no weight."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter


def binary_mask(labels: np.ndarray) -> np.ndarray:
    """True where a segmentation map has any source (label > 0). NaN counts as no source."""
    labels = np.asarray(labels)
    if np.issubdtype(labels.dtype, np.floating):
        return np.nan_to_num(labels, nan=0.0) > 0
    return labels > 0


def feather(mask: np.ndarray, pixels: float = 2.0) -> np.ndarray:
    """Soften mask edges with a Gaussian of ``pixels`` sigma; returns uint8 0–255.

    Pixels well inside a source stay at 255 and pixels far outside stay at 0.
    """
    m = np.asarray(mask, dtype=np.float32)
    if pixels > 0:
        m = gaussian_filter(m, sigma=pixels, mode="constant")
        # keep the interior fully opaque: only the outside edge is softened
        m = np.maximum(m, np.asarray(mask, dtype=np.float32))
    return np.clip(np.round(m * 255.0), 0, 255).astype(np.uint8)


def mask_weight(mask_u8: np.ndarray) -> np.ndarray:
    """uint8 mask → float32 weight in 0–1."""
    return mask_u8.astype(np.float32) / np.float32(255.0)


def drop_segments_outside(labels: np.ndarray, field: np.ndarray, max_outside: float = 0.25) -> np.ndarray:
    """Zero every segment with more than ``max_outside`` of its pixels outside ``field``.

    Used to discard sources detected on non-sky parts of a detector (MIRI coronagraph
    windows): the whole segment goes, including any part that strays into the field.
    Returns a new label array; ``labels`` is not modified.
    """
    lab = np.nan_to_num(np.asarray(labels), nan=0).astype(np.int64, copy=False)
    pos = lab > 0
    if not pos.any():
        return lab
    n = int(lab.max()) + 1
    total = np.bincount(lab[pos], minlength=n)
    outside = np.bincount(lab[pos & ~field], minlength=n)
    drop = outside > max_outside * np.maximum(total, 1)
    drop[0] = False
    return np.where(drop[lab], 0, lab)


RIM_WIDTH = 5        # pixels from the edge of the data that count as its rim
RIM_FRACTION = 0.5   # a segment mostly inside the rim is an edge artefact


def drop_edge_rims(labels: np.ndarray, valid: np.ndarray, width: int = RIM_WIDTH,
                   fraction: float = RIM_FRACTION) -> np.ndarray:
    """Zero segments that lie mostly within ``width`` pixels of the edge of the data.

    Segmentation maps often trace the bright rim along the edge of a tile as thin
    "sources"; where tiles overlap these show as coloured outlines. A real source that
    merely touches the edge keeps most of its pixels inside and is kept.
    """
    from scipy.ndimage import binary_erosion

    lab = np.nan_to_num(np.asarray(labels), nan=0).astype(np.int64, copy=False)
    pos = lab > 0
    if not pos.any():
        return lab
    near = valid & ~binary_erosion(valid, iterations=width, border_value=0)
    n = int(lab.max()) + 1
    total = np.bincount(lab[pos], minlength=n)
    rim = np.bincount(lab[pos & near], minlength=n)
    drop = rim > fraction * np.maximum(total, 1)
    drop[0] = False
    return np.where(drop[lab], 0, lab)
