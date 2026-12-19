#!/usr/bin/env python3
"""Depth-B multi-panel publication figure compositor for staining results."""

from __future__ import annotations

import argparse
import json
import math
import string
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
import tifffile

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    apply_matplotlib_style,
    extract_metadata_from_source,
    get_journal_style,
    load_manifest,
    load_table,
    resolve_columns,
    resolve_path,
)
from plot_stats import render_all_stat_panels, render_stat_panel
from validate_inputs import inspect_image_tile, validate_manifest


class BackfillRequiredError(RuntimeError):
    """Raised when pre-flight validation reports NEEDS_BACKFILL."""

    def __init__(self, report: dict[str, Any]) -> None:
        self.report = report
        super().__init__(f"Pre-flight validation requires {len(report.get('backfill_tickets', []))} backfill ticket(s).")


def _load_rgb_tile_with_offset(
    path: Path,
    crop_box: list[int] | None = None,
    aspect: float | None = None,
) -> tuple[np.ndarray, float, float]:
    """Load an 8-bit RGB/RGBA tile and return (rgb_array, trim_x, trim_y)."""
    p = Path(path)
    if p.suffix.lower() in {".tif", ".tiff"}:
        arr = tifffile.imread(p)
        if arr.ndim == 3 and arr.shape[0] in (3, 4) and arr.shape[1] > 4 and arr.shape[2] > 4:
            arr = np.moveaxis(arr, 0, -1)
        if arr.dtype != np.uint8:
            raise ValueError(f"Expected 8-bit RGB TIFF, got dtype={arr.dtype}: {p}")
        if arr.ndim == 3 and arr.shape[2] == 4:
            alpha = arr[:, :, 3:4].astype(np.float32) / 255.0
            rgb = (arr[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)).astype(np.uint8)
        else:
            rgb = arr[:, :, :3]
    else:
        with Image.open(p) as im:
            if im.mode == "RGBA":
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.split()[3])
                rgb = np.asarray(bg, dtype=np.uint8)
            else:
                rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)

    trim_x, trim_y = 0.0, 0.0
    if crop_box and len(crop_box) == 4:
        x0, y0, x1, y1 = [int(v) for v in crop_box]
        h, w = rgb.shape[:2]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w, x1), min(h, y1)
        rgb = rgb[y0:y1, x0:x1]
        trim_x += x0
        trim_y += y0

    if aspect is not None and aspect > 0:
        h, w = rgb.shape[:2]
        cur = w / max(h, 1)
        if cur > aspect * 1.01:
            new_w = int(round(h * aspect))
            dx = (w - new_w) // 2
            rgb = rgb[:, dx : dx + new_w]
            trim_x += dx
        elif cur < aspect * 0.99:
            new_h = int(round(w / aspect))
            dy = (h - new_h) // 2
            rgb = rgb[dy : dy + new_h, :]
            trim_y += dy

    return rgb, trim_x, trim_y


def load_rgb_tile(
    path: Path,
    crop_box: list[int] | None = None,
    aspect: float | None = None,
) -> np.ndarray:
    """Load an 8-bit RGB/RGBA tile cleanly as (H, W, 3) uint8 array."""
    rgb, _, _ = _load_rgb_tile_with_offset(path, crop_box=crop_box, aspect=aspect)
    return rgb


def _pick_nice_bar_length(span_units: float) -> float:
    target = span_units * 0.22
    candidates = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000]
    best = min(candidates, key=lambda c: abs(c - target))
    return float(best)


def draw_scale_bar(
    ax: plt.Axes,
    img_shape: tuple[int, int, int],
    um_per_px: float | None = None,
    mm_per_px: float | None = None,
    bar_length: float | None = None,
    img_arr: np.ndarray | None = None,
) -> None:
    """Burn an accurately calibrated, contrast-aware scale bar in the bottom-right corner."""
    h, w = img_shape[0], img_shape[1]
    if mm_per_px is not None:
        px_size = float(mm_per_px)
        unit = "mm"
    elif um_per_px is not None:
        px_size = float(um_per_px)
        unit = "μm"
    else:
        return

    if px_size <= 0:
        return

    length = float(bar_length) if bar_length is not None else _pick_nice_bar_length(w * px_size)
    bar_px = length / px_size
    if bar_px > w * 0.75:
        length = _pick_nice_bar_length(w * px_size)
        bar_px = length / px_size

    margin_x = max(w * 0.05, 6.0)
    margin_y = max(h * 0.07, 6.0)
    bar_h = max(h * 0.024, 2.5)
    x1 = w - margin_x
    x0 = max(margin_x, x1 - bar_px)
    y0 = h - margin_y - bar_h

    # Luminance check in bottom-right patch for automatic white/black contrast
    color = "#FFFFFF"
    if img_arr is not None:
        patch = img_arr[int(max(0, y0 - bar_h * 3)) : h, int(max(0, x0)) : w]
        if patch.size > 0:
            lum = float(np.mean(0.299 * patch[..., 0] + 0.587 * patch[..., 1] + 0.114 * patch[..., 2]))
            color = "#111111" if lum >= 128.0 else "#FFFFFF"

    rect = mpatches.Rectangle((x0, y0), x1 - x0, bar_h, facecolor=color, edgecolor="none", zorder=10)
    ax.add_patch(rect)
    label = f"{length:g} {unit}"
    ax.text(
        (x0 + x1) / 2.0,
        y0 - max(h * 0.015, 2.0),
        label,
        color=color,
        fontsize=6.5,
        fontweight="bold",
        ha="center",
        va="bottom",
        zorder=11,
    )


def draw_geojson_overlay(
    ax: plt.Axes,
    geojson_path: Path,
    crop_origin: tuple[float, float] = (0.0, 0.0),
    downsample: float = 1.0,
    color: str = "#FFFFFF",
    linestyle: str = "--",
    trim_offset: tuple[float, float] = (0.0, 0.0),
    linewidth: float = 1.1,
) -> int:
    """Draw dashed ROI polygons from QuPath GeoJSON aligned via crop_origin & downsample."""
    data = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    features = data.get("features", [data]) if isinstance(data, dict) else []
    x0, y0 = float(crop_origin[0]), float(crop_origin[1])
    tx, ty = float(trim_offset[0]), float(trim_offset[1])
    ds = max(float(downsample), 1e-6)
    drawn = 0

    def _plot_ring(ring: list[list[float]]) -> None:
        nonlocal drawn
        pts = np.asarray(ring, dtype=float)
        if pts.ndim != 2 or pts.shape[0] < 3:
            return
        xs = (pts[:, 0] - x0) / ds - tx
        ys = (pts[:, 1] - y0) / ds - ty
        ax.plot(xs, ys, color=color, linestyle=linestyle, linewidth=linewidth, zorder=8)
        drawn += 1

    for feat in features:
        geom = feat.get("geometry", feat) if isinstance(feat, dict) else {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "Polygon":
            for ring in coords:
                _plot_ring(ring)
        elif gtype == "MultiPolygon":
            for poly in coords:
                for ring in poly:
                    _plot_ring(ring)
    return drawn


def draw_timeline(ax: plt.Axes, timeline_cfg: dict[str, Any]) -> None:
    """Render a clean Form 5 Nature-style experimental timeline schematic."""
    events = timeline_cfg.get("events") or []
    unit = str(timeline_cfg.get("unit", "days"))
    if not events:
        ax.axis("off")
        return

    ts = [float(e.get("t", idx)) for idx, e in enumerate(events)]
    tmin, tmax = min(ts), max(ts)
    span = max(tmax - tmin, 1.0)
    ax.plot([tmin, tmax], [0.0, 0.0], color="#111111", lw=1.4, zorder=2)
    ax.annotate("", xy=(tmax + span * 0.06, 0.0), xytext=(tmax, 0.0), arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.4))

    for ev, t in zip(events, ts):
        ax.plot([t, t], [-0.14, 0.14], color="#111111", lw=1.2, zorder=3)
        ax.text(t, -0.28, f"{t:g}", ha="center", va="top", fontsize=7.2, color="#111111")
        ax.text(t, 0.25, str(ev.get("label", "")), ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#111111")

    ax.text(tmax + span * 0.07, -0.28, f"Time ({unit})", ha="left", va="top", fontsize=7.2, color="#333333")
    ax.set_xlim(tmin - span * 0.08, tmax + span * 0.28)
    ax.set_ylim(-0.65, 0.75)
    ax.axis("off")


def draw_radiance_colorbar(
    ax: plt.Axes,
    rmin: float,
    rmax: float,
    unit: str = "p/s/cm²/sr",
    cmap_name: str = "turbo",
) -> None:
    """Render a shared vertical pseudocolor radiance colorbar for Scale-3 IVIS/NIRF panels."""
    cmap = plt.get_cmap(cmap_name)
    norm = mcolors.LogNorm(vmin=max(rmin, 1e-12), vmax=max(rmax, rmin * 1.1)) if (rmin > 0 and rmax / max(rmin, 1e-12) >= 20) else mcolors.Normalize(vmin=rmin, vmax=rmax)
    cb = matplotlib.colorbar.ColorbarBase(ax, cmap=cmap, norm=norm, orientation="vertical")
    cb.set_label(f"Radiance ({unit})", fontsize=7.0)
    cb.ax.tick_params(labelsize=6.5)


def _decorate_tile_axes(
    ax: plt.Axes,
    img_cfg: dict[str, Any],
    base_dir: Path,
    aspect: float | None = None,
) -> dict[str, int]:
    """Load, display, and annotate a single microscopy tile."""
    img_path = resolve_path(img_cfg["path"], base_dir)
    info = inspect_image_tile(img_path)
    rgb, trim_x, trim_y = _load_rgb_tile_with_offset(img_path, crop_box=img_cfg.get("crop_box"), aspect=aspect)
    ax.imshow(rgb)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_linewidth(0.5)
        sp.set_edgecolor("#CCCCCC")

    roi_count = 0
    if img_cfg.get("roi_geojson"):
        roi_p = resolve_path(img_cfg["roi_geojson"], base_dir)
        origin = tuple(img_cfg.get("crop_origin", (0.0, 0.0)))
        downsample = float(img_cfg.get("downsample", 1.0))
        roi_count += draw_geojson_overlay(
            ax,
            roi_p,
            crop_origin=(origin[0], origin[1]),
            downsample=downsample,
            color=str(img_cfg.get("roi_color", "#FFFFFF")),
            linestyle=str(img_cfg.get("roi_linestyle", "--")),
            trim_offset=(trim_x, trim_y),
        )
    elif img_cfg.get("roi_polygon"):
        pts = np.asarray(img_cfg["roi_polygon"], dtype=float)
        if pts.ndim == 2 and pts.shape[0] >= 3:
            ax.plot(pts[:, 0] - trim_x, pts[:, 1] - trim_y, color=str(img_cfg.get("roi_color", "#FFFFFF")), linestyle="--", lw=1.1, zorder=8)
            roi_count += 1

    for arr in img_cfg.get("arrows") or []:
        xy = (float(arr["xy"][0]) - trim_x, float(arr["xy"][1]) - trim_y)
        xytext = (float(arr["xytext"][0]) - trim_x, float(arr["xytext"][1]) - trim_y)
        ax.annotate(
            "",
            xy=xy,
            xytext=xytext,
            arrowprops=dict(arrowstyle="-|>", color=str(arr.get("color", "black")), lw=1.2),
            zorder=9,
        )

    cal_mode = str(img_cfg.get("calibration_mode", "microscopy")).lower()
    if cal_mode == "microscopy":
        um_px = img_cfg.get("um_per_px") if img_cfg.get("um_per_px") is not None else info.get("tiff_um_per_px")
        draw_scale_bar(ax, rgb.shape, um_per_px=um_px, bar_length=img_cfg.get("bar_length"), img_arr=rgb)
    elif cal_mode == "macro":
        mm_px = img_cfg.get("mm_per_px")
        if mm_px is None and img_cfg.get("um_per_px") is not None:
            mm_px = float(img_cfg["um_per_px"]) / 1000.0
        draw_scale_bar(ax, rgb.shape, mm_per_px=mm_px, bar_length=img_cfg.get("bar_length"), img_arr=rgb)

    return {"roi_drawn": roi_count}


def _render_image_section(
    parent_fig: plt.Figure,
    outer_spec: Any,
    manifest: dict[str, Any],
    base_dir: Path,
    style: dict[str, Any],
) -> dict[str, Any]:
    """Render either Form 4 horizontal deconvolution rows or a Groups x Stains grid inside outer_spec."""
    images = manifest.get("images") or []
    form = str(manifest.get("form", "form2")).lower()
    timeline_cfg = manifest.get("timeline")
    radiance_imgs = [im for im in images if str(im.get("calibration_mode", "")).lower() == "radiance"]
    has_radiance = len(radiance_imgs) > 0
    roi_drawn = 0
    tiles_drawn = 0

    if not images:
        return {"images_drawn": 0, "roi_overlays_drawn": 0, "radiance_colorbar_drawn": False}

    # Check if Form 4 horizontal channel deconvolution rows apply
    is_form4_deconv = form == "form4" and any(im.get("channels") or im.get("inset_path") for im in images)
    if is_form4_deconv:
        n_rows = len(images)
        max_cols = max((1 + (1 if im.get("inset_path") else 0) + len(im.get("channels") or [])) for im in images)
        sub_gs = gridspec.GridSpecFromSubplotSpec(n_rows, max_cols, subplot_spec=outer_spec, wspace=0.08, hspace=0.18)
        for r_idx, im_cfg in enumerate(images):
            col = 0
            if im_cfg.get("inset_path"):
                ax_in = parent_fig.add_subplot(sub_gs[r_idx, col])
                rgb_in = load_rgb_tile(resolve_path(im_cfg["inset_path"], base_dir), aspect=1.0)
                ax_in.imshow(rgb_in)
                ax_in.set_xticks([])
                ax_in.set_yticks([])
                if r_idx == 0:
                    ax_in.set_title("High-mag inset", fontsize=7.5, pad=3)
                if im_cfg.get("row_label"):
                    ax_in.set_ylabel(str(im_cfg["row_label"]), fontsize=8.0, fontweight="bold")
                col += 1
                tiles_drawn += 1

            ax_main = parent_fig.add_subplot(sub_gs[r_idx, col])
            dec = _decorate_tile_axes(ax_main, im_cfg, base_dir, aspect=1.0)
            roi_drawn += dec["roi_drawn"]
            tiles_drawn += 1
            if r_idx == 0:
                ax_main.set_title("Overview", fontsize=7.5, pad=3)
            if col == 0 and im_cfg.get("row_label"):
                ax_main.set_ylabel(str(im_cfg["row_label"]), fontsize=8.0, fontweight="bold")
            col += 1

            for ch in im_cfg.get("channels") or []:
                ax_ch = parent_fig.add_subplot(sub_gs[r_idx, col])
                ch_cfg = dict(ch)
                ch_cfg.setdefault("calibration_mode", "none")
                dec_c = _decorate_tile_axes(ax_ch, ch_cfg, base_dir, aspect=1.0)
                roi_drawn += dec_c["roi_drawn"]
                tiles_drawn += 1
                if ch.get("label"):
                    ax_ch.set_title(str(ch["label"]), fontsize=7.2, pad=3)
                col += 1
        return {"images_drawn": tiles_drawn, "roi_overlays_drawn": roi_drawn, "radiance_colorbar_drawn": False}

    # Standard grid: rows = stains, cols = groups (+ optional top timeline + optional right radiance colorbar)
    stains = list(dict.fromkeys(str(im.get("stain", manifest.get("stain", "Stain"))) for im in images))
    groups = list(dict.fromkeys(str(im.get("group", f"G{i+1}")) for i, im in enumerate(images)))
    n_rows, n_cols = len(stains), len(groups)
    tile_map = {(str(im.get("stain", manifest.get("stain", "Stain"))), str(im.get("group", f"G{i+1}"))): im for i, im in enumerate(images)}

    if timeline_cfg:
        v_gs = gridspec.GridSpecFromSubplotSpec(2, 1, subplot_spec=outer_spec, height_ratios=[0.32, 1.0], hspace=0.14)
        ax_tl = parent_fig.add_subplot(v_gs[0, 0])
        draw_timeline(ax_tl, timeline_cfg)
        grid_container = v_gs[1, 0]
    else:
        grid_container = outer_spec

    if has_radiance:
        h_gs = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=grid_container, width_ratios=[1.0, 0.08], wspace=0.06)
        tiles_gs = gridspec.GridSpecFromSubplotSpec(n_rows, n_cols, subplot_spec=h_gs[0, 0], wspace=0.06, hspace=0.10)
        cb_ax = parent_fig.add_subplot(h_gs[0, 1])
        r0 = radiance_imgs[0]
        draw_radiance_colorbar(
            cb_ax,
            float(r0.get("radiance_min", 1e5)),
            float(r0.get("radiance_max", 1e8)),
            unit=str(r0.get("radiance_unit", "p/s/cm²/sr")),
            cmap_name=str(r0.get("radiance_cmap", "turbo")),
        )
    else:
        tiles_gs = gridspec.GridSpecFromSubplotSpec(n_rows, n_cols, subplot_spec=grid_container, wspace=0.06, hspace=0.10)

    aspect = float(manifest.get("tile_aspect", 1.0))
    for r_idx, st in enumerate(stains):
        for c_idx, grp in enumerate(groups):
            ax = parent_fig.add_subplot(tiles_gs[r_idx, c_idx])
            im_cfg = tile_map.get((st, grp))
            if im_cfg is not None:
                dec = _decorate_tile_axes(ax, im_cfg, base_dir, aspect=aspect)
                roi_drawn += dec["roi_drawn"]
                tiles_drawn += 1
            else:
                ax.axis("off")
            if r_idx == 0:
                ax.set_title(grp, fontsize=8.0, fontweight="bold", pad=4)
            if c_idx == 0:
                ax.set_ylabel(st, fontsize=8.0, fontweight="bold")

    return {"images_drawn": tiles_drawn, "roi_overlays_drawn": roi_drawn, "radiance_colorbar_drawn": has_radiance}


def _panel_letter(index: int, panel_case: str) -> str:
    letters = string.ascii_lowercase if panel_case == "lower" else string.ascii_uppercase
    return letters[index % len(letters)]


def compose_figure(
    manifest_path: Path,
    stats_dir: Path | None,
    out_dir: Path,
    skip_validate: bool = False,
    dpi: int = 300,
) -> dict[str, Any]:
    """Compose complete Depth-B multi-panel figure + standalone editable sub-panels."""
    mpath = Path(manifest_path).resolve()
    odir = Path(out_dir)
    odir.mkdir(parents=True, exist_ok=True)
    panels_dir = odir / "panels"
    panels_dir.mkdir(parents=True, exist_ok=True)

    if not skip_validate:
        val_report = validate_manifest(mpath, out_dir=odir)
        if val_report["status"] == "NEEDS_BACKFILL":
            raise BackfillRequiredError(val_report)

    manifest = load_manifest(mpath)
    base_dir = Path(manifest["_base_dir"])
    style = get_journal_style(manifest.get("journal_preset", "nature"))
    apply_matplotlib_style(style)
    form = str(manifest.get("form", "form2")).lower()

    stats_summary: dict[str, Any] = {"status": "qualitative_only", "datasets": {}}
    if stats_dir is not None and (Path(stats_dir) / "stats_summary.json").exists():
        stats_summary = json.loads((Path(stats_dir) / "stats_summary.json").read_text(encoding="utf-8"))

    # Export standalone stat panels first
    panel_files: list[str] = []
    if stats_dir is not None and stats_summary.get("status") != "qualitative_only":
        written_stats = render_all_stat_panels(mpath, Path(stats_dir), odir, dpi=dpi)
        panel_files.extend(str(p) for p in written_stats)

    images = manifest.get("images") or []
    stat_items = list((stats_summary.get("datasets") or {}).items()) if form != "form4" else []
    ds_cfgs = {str(d.get("id", "dataset")): d for d in (manifest.get("datasets") or [])}

    # Export standalone image grid panel if images exist
    if images:
        fig_img = plt.figure(figsize=(max(4.2, min(9.0, 2.1 * max(len(images), 2))), max(3.0, 2.2 * max(1, len({im.get('stain', '') for im in images})))))
        outer_img = gridspec.GridSpec(1, 1, figure=fig_img)[0, 0]
        _render_image_section(fig_img, outer_img, manifest, base_dir, style)
        for ext in ("pdf", "svg", "png"):
            p_out = panels_dir / f"img_grid.{ext}"
            kwargs = {"bbox_inches": "tight"}
            if ext == "png":
                kwargs["dpi"] = dpi
            fig_img.savefig(p_out, **kwargs)
            panel_files.append(str(p_out))
        plt.close(fig_img)

    # Compose unified multi-panel publication figure
    has_imgs = len(images) > 0
    has_stats = len(stat_items) > 0
    if has_imgs and has_stats:
        stat_cols = min(2, len(stat_items))
        stat_rows = math.ceil(len(stat_items) / stat_cols)
        fig_w = max(8.5, 4.5 + 2.7 * stat_cols)
        fig_h = max(3.8, 2.8 * max(stat_rows, 1))
        fig = plt.figure(figsize=(fig_w, fig_h))
        outer = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.15, 0.95], wspace=0.22)
        img_res = _render_image_section(fig, outer[0, 0], manifest, base_dir, style)
        fig.text(0.01, 0.98, _panel_letter(0, style["panel_case"]), fontsize=11, fontweight="bold", va="top")

        stat_gs = gridspec.GridSpecFromSubplotSpec(stat_rows, stat_cols, subplot_spec=outer[0, 1], wspace=0.38, hspace=0.45)
        for idx, (ds_id, ds_stats) in enumerate(stat_items):
            r, c = divmod(idx, stat_cols)
            ax = fig.add_subplot(stat_gs[r, c])
            base_id = ds_stats.get("derived_from", ds_id)
            cfg = dict(ds_cfgs.get(base_id, {}))
            if ds_stats.get("derived_from"):
                cfg["ylabel"] = cfg.get("normalized_ylabel") or f"{cfg.get('ylabel', base_id)} (%)"
                cfg["plot_type"] = cfg.get("plot_type") or "bar_dual"
            elif cfg.get("dual_metric") and not cfg.get("plot_type"):
                cfg["plot_type"] = "bar_dual"
            raw_df = pd.DataFrame()
            if cfg.get("path"):
                df_t = load_table(resolve_path(cfg["path"], base_dir))
                df_t, _ = resolve_columns(df_t, manifest, cfg)
                raw_df = extract_metadata_from_source(df_t, cfg, base_dir=base_dir)
                if ds_stats.get("derived_from") and "metric" in raw_df.columns and "denominator" in raw_df.columns:
                    raw_df["metric"] = 100.0 * raw_df["metric"] / raw_df["denominator"].replace(0, np.nan)
            render_stat_panel(cfg, ds_stats, raw_df, style, ax=ax)
            ax.text(-0.22, 1.08, _panel_letter(idx + 1, style["panel_case"]), transform=ax.transAxes, fontsize=10.5, fontweight="bold", va="top")
    elif has_imgs:
        fig = plt.figure(figsize=(max(5.5, 2.2 * max(len(images), 2)), max(3.2, 2.4 * max(1, len(images)))))
        outer = gridspec.GridSpec(1, 1, figure=fig)[0, 0]
        img_res = _render_image_section(fig, outer, manifest, base_dir, style)
        fig.text(0.01, 0.98, _panel_letter(0, style["panel_case"]), fontsize=11, fontweight="bold", va="top")
    else:
        stat_cols = min(2, max(1, len(stat_items)))
        stat_rows = math.ceil(max(1, len(stat_items)) / stat_cols)
        fig = plt.figure(figsize=(3.4 * stat_cols, 3.0 * stat_rows))
        stat_gs = gridspec.GridSpec(stat_rows, stat_cols, figure=fig, wspace=0.38, hspace=0.45)
        img_res = {"images_drawn": 0, "roi_overlays_drawn": 0, "radiance_colorbar_drawn": False}
        for idx, (ds_id, ds_stats) in enumerate(stat_items):
            r, c = divmod(idx, stat_cols)
            ax = fig.add_subplot(stat_gs[r, c])
            base_id = ds_stats.get("derived_from", ds_id)
            cfg = dict(ds_cfgs.get(base_id, {}))
            if ds_stats.get("derived_from"):
                cfg["ylabel"] = cfg.get("normalized_ylabel") or f"{cfg.get('ylabel', base_id)} (%)"
            raw_df = pd.DataFrame()
            if cfg.get("path"):
                df_t = load_table(resolve_path(cfg["path"], base_dir))
                df_t, _ = resolve_columns(df_t, manifest, cfg)
                raw_df = extract_metadata_from_source(df_t, cfg, base_dir=base_dir)
            render_stat_panel(cfg, ds_stats, raw_df, style, ax=ax)
            ax.text(-0.22, 1.08, _panel_letter(idx, style["panel_case"]), transform=ax.transAxes, fontsize=10.5, fontweight="bold", va="top")

    composite_files = []
    for ext in ("pdf", "svg", "png"):
        out_p = odir / f"figure_composite.{ext}"
        kwargs = {"bbox_inches": "tight"}
        if ext == "png":
            kwargs["dpi"] = dpi
        fig.savefig(out_p, **kwargs)
        composite_files.append(str(out_p))
    plt.close(fig)

    result = {
        "status": "ok",
        "composite_files": composite_files,
        "panel_files": panel_files,
        "images_drawn": img_res["images_drawn"],
        "stat_panels_drawn": len(stat_items),
        "roi_overlays_drawn": img_res["roi_overlays_drawn"],
        "radiance_colorbar_drawn": img_res["radiance_colorbar_drawn"],
    }
    (odir / "compose_report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compose Depth-B multi-panel publication staining figures.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--stats-dir", type=Path, default=None)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--skip-validate", action="store_true")
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args(argv)
    try:
        res = compose_figure(args.manifest, args.stats_dir, args.out_dir, skip_validate=args.skip_validate, dpi=args.dpi)
    except BackfillRequiredError as exc:
        print(json.dumps({"status": "NEEDS_BACKFILL", "tickets": len(exc.report.get("backfill_tickets", []))}, ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"status": res["status"], "composite_files": res["composite_files"], "stat_panels_drawn": res["stat_panels_drawn"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
