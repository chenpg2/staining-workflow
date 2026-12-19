"""Synthetic QuPath, Fiji, GeoJSON, and microscopy image builders for tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import tifffile


def make_qupath_csv(path: Path, rows: list[dict], bom: bool = False) -> Path:
    df = pd.DataFrame(rows)
    encoding = "utf-8-sig" if bom else "utf-8"
    df.to_csv(path, index=False, encoding=encoding)
    return path


def make_fiji_csv(path: Path, rows: list[dict]) -> Path:
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False, encoding="utf-8")
    return path


def make_rgb_tile(
    path: Path,
    size: tuple[int, int] = (200, 200),
    bg: tuple[int, int, int] = (235, 210, 220),
    rgba: bool = False,
    um_per_px: float | None = None,
    accent: tuple[int, int, int] = (90, 120, 200),
) -> Path:
    """Create a realistic synthetic 8-bit RGB or RGBA display tile."""
    w, h = size
    mode = "RGBA" if rgba else "RGB"
    fill = (*bg, 255) if rgba else bg
    img = Image.new(mode, (w, h), fill)
    draw = ImageDraw.Draw(img)
    acc = (*accent, 255) if rgba else accent
    # Draw synthetic tissue structures so tiles are visually distinguishable
    draw.ellipse((w * 0.15, h * 0.15, w * 0.85, h * 0.85), outline=acc, width=4)
    draw.ellipse((w * 0.35, h * 0.35, w * 0.65, h * 0.65), fill=acc)

    suffix = path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        arr = np.asarray(img)
        if um_per_px is not None:
            px_per_cm = 10000.0 / float(um_per_px)
            tifffile.imwrite(
                path,
                arr,
                photometric="rgb",
                resolution=(px_per_cm, px_per_cm),
                resolutionunit="CENTIMETER",
            )
        else:
            tifffile.imwrite(path, arr, photometric="rgb")
    else:
        img.save(path)
    return path


def make_raw_16bit_tiff(
    path: Path,
    shape: tuple[int, int] = (128, 128),
    channels: int = 1,
) -> Path:
    """Create a raw 16-bit grayscale or multi-channel TIFF stack (must fail 1A RGB gate)."""
    h, w = shape
    rng = np.random.default_rng(123)
    if channels == 1:
        arr = rng.integers(100, 4000, size=(h, w), dtype=np.uint16)
        tifffile.imwrite(path, arr, photometric="minisblack")
    else:
        arr = rng.integers(100, 4000, size=(channels, h, w), dtype=np.uint16)
        tifffile.imwrite(path, arr, photometric="minisblack")
    return path


def make_geojson_roi(path: Path, coords: Sequence[Sequence[float]], name: str = "Lesion") -> Path:
    """Create a QuPath-compatible GeoJSON FeatureCollection with a Polygon ROI."""
    ring = [[float(x), float(y)] for x, y in coords]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"objectType": "annotation", "name": name},
            }
        ],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
