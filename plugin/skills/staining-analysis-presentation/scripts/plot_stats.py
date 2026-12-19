#!/usr/bin/env python3
"""Publication-grade editable vector statistical plotter for Forms 1-8."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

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


def _despine(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(direction="out", length=3.5, width=0.8)


def add_significance_brackets(
    ax: plt.Axes,
    positions: dict[str, float],
    comparisons: list[dict[str, Any]],
    p_style: str = "exact",
    show_ns: bool = False,
    max_brackets: int = 8,
) -> float:
    """Draw non-overlapping significance brackets using point-aware spacing and expand ylim."""
    valid = []
    for comp in comparisons or []:
        g1, g2 = str(comp.get("group1", "")), str(comp.get("group2", ""))
        if g1 not in positions or g2 not in positions:
            continue
        p = comp.get("p_value")
        if p is None or not np.isfinite(p):
            continue
        if not show_ns and p >= 0.05:
            continue
        x1, x2 = sorted([float(positions[g1]), float(positions[g2])])
        label = str(comp.get("p_label", "")) if p_style == "exact" else str(comp.get("stars", "ns"))
        valid.append((x2 - x1, x1, x2, label, float(p)))

    ymin, ymax = ax.get_ylim()
    yrange = max(ymax - ymin, 1e-6)
    if not valid:
        return ymax

    # Pack shortest spans first into vertical tiers, checking BOTH bracket-span and text-width collision
    valid.sort(key=lambda item: (item[0], item[1]))
    valid = valid[:max_brackets]

    fig = ax.figure
    bbox = ax.get_position()
    ax_w_pt = max(bbox.width * fig.get_figwidth() * 72.0, 90.0)
    ax_h_pt = max(bbox.height * fig.get_figheight() * 72.0, 90.0)
    xlim = ax.get_xlim()
    xspan = max(xlim[1] - xlim[0], 1.0)
    fontsize = 6.5 if (p_style == "exact" and len(valid) >= 4) else (7.0 if p_style == "exact" else 8.2)

    tier_spans: list[list[tuple[float, float]]] = []
    placements: list[tuple[int, float, float, str]] = []
    for _span, x1, x2, label, _p in valid:
        mid = 0.5 * (x1 + x2)
        est_text_w_data = ((len(label) * fontsize * 0.68 + 8.0) / ax_w_pt) * xspan
        occ_l = min(x1, mid - 0.5 * est_text_w_data)
        occ_r = max(x2, mid + 0.5 * est_text_w_data)
        placed_tier = None
        for t_idx, spans in enumerate(tier_spans):
            if all(occ_r < s1 or occ_l > s2 for s1, s2 in spans):
                spans.append((occ_l, occ_r))
                placed_tier = t_idx
                break
        if placed_tier is None:
            tier_spans.append([(occ_l, occ_r)])
            placed_tier = len(tier_spans) - 1
        placements.append((placed_tier, x1, x2, label))

    n_tiers = len(tier_spans)
    tier_pt = (fontsize * 2.25 + 4.0) if p_style == "exact" else (fontsize * 1.7 + 3.5)
    tick_pt = 3.2
    text_pad_pt = 1.8
    base_pad_pt = 6.0
    top_pad_pt = 8.0
    needed_pt = base_pad_pt + n_tiers * tier_pt + top_pad_pt

    # Solve exact data-unit step so physical display spacing is always >= tier_pt
    frac = min(needed_pt / ax_h_pt, 0.72)
    if needed_pt / ax_h_pt > 0.68:
        # Gently grow figure height if too many tiers for a short panel
        scale_h = (needed_pt / 0.65) / ax_h_pt
        fig.set_figheight(fig.get_figheight() * min(scale_h, 1.5))
        ax_h_pt = max(ax.get_position().height * fig.get_figheight() * 72.0, 90.0)
        frac = min(needed_pt / ax_h_pt, 0.72)

    total_span = yrange / max(1.0 - frac, 0.25)
    pt_to_data = total_span / ax_h_pt
    step = tier_pt * pt_to_data
    tick_h = tick_pt * pt_to_data
    text_pad = text_pad_pt * pt_to_data
    base_y = ymax + base_pad_pt * pt_to_data
    highest_y = ymax

    for tier, x1, x2, label in placements:
        y = base_y + tier * step
        ax.plot([x1, x1, x2, x2], [y - tick_h, y, y, y - tick_h], color="#111111", lw=0.85, clip_on=False)
        ax.text(
            (x1 + x2) / 2.0,
            y + text_pad,
            label,
            ha="center",
            va="bottom",
            fontsize=fontsize,
            fontweight="bold" if p_style == "stars" else "normal",
            color="#111111",
        )
        highest_y = max(highest_y, y + (fontsize * 1.3 + text_pad_pt) * pt_to_data)

    ax.set_ylim(ymin, highest_y + top_pad_pt * pt_to_data)
    return highest_y


def _default_plot_type(panel_cfg: dict[str, Any], dataset_stats: dict[str, Any], style: dict[str, Any]) -> str:
    if panel_cfg.get("plot_type"):
        return str(panel_cfg["plot_type"]).strip().lower()
    design = str(dataset_stats.get("design", "auto")).lower()
    obs_unit = str(dataset_stats.get("observation_unit", "sample")).lower()
    if design == "longitudinal":
        return "line_longitudinal"
    if design == "correlation":
        return "correlation_scatter"
    if design == "ordinal":
        return "ordinal_strip"
    if obs_unit == "cell":
        return "violin_superplot"
    if dataset_stats.get("mif_composition"):
        return "mif_stacked"
    if panel_cfg.get("matrix_rows"):
        return "bar_matrix"
    if style.get("bar_style") == "open":
        return "bar_open"
    return "bar_filled"


def _compute_x_positions(groups: list[str], paired_blocks: int | None = None) -> np.ndarray:
    if paired_blocks and len(groups) % paired_blocks == 0:
        xs = []
        cur = 0.0
        for i in range(len(groups)):
            if i > 0 and i % paired_blocks == 0:
                cur += 0.55
            xs.append(cur)
            cur += 0.9
        return np.asarray(xs, dtype=float)
    return np.arange(len(groups), dtype=float)


def _plot_bar_variants(
    ax: plt.Axes,
    plot_type: str,
    panel_cfg: dict[str, Any],
    dataset_stats: dict[str, Any],
    style: dict[str, Any],
) -> dict[str, float]:
    groups = list(dataset_stats.get("group_order") or [])
    summaries = dataset_stats.get("group_summaries") or {}
    bio_df = pd.DataFrame(dataset_stats.get("bio_replicate_values") or [])
    paired_blocks = 2 if plot_type == "bar_paired" and len(groups) >= 4 and len(groups) % 2 == 0 else None
    xs = _compute_x_positions(groups, paired_blocks=paired_blocks)
    palette = style["palette"]
    markers = style["markers"]
    rng = np.random.default_rng(17)

    max_data = -float("inf")
    min_data = float("inf")
    for idx, grp in enumerate(groups):
        color = palette[idx % len(palette)]
        marker = markers[idx % len(markers)] if plot_type == "bar_dual" else "o"
        s = summaries.get(grp, {})
        mean_val = float(s.get("mean", 0.0))
        err_val = float(s.get("sd", 0.0) if panel_cfg.get("error_bar", "sd") == "sd" else s.get("sem", 0.0))

        if plot_type == "bar_open":
            ax.bar(xs[idx], mean_val, width=0.58, facecolor="white", edgecolor=color, linewidth=1.3, zorder=2)
            dot_fc, dot_ec = "white", color
        else:
            ax.bar(xs[idx], mean_val, width=0.58, facecolor=color, edgecolor="#111111", linewidth=0.75, alpha=0.85, zorder=2)
            dot_fc, dot_ec = "#111111", "#111111"

        ax.errorbar(xs[idx], mean_val, yerr=err_val, fmt="none", ecolor="#111111" if plot_type != "bar_open" else color, elinewidth=0.9, capsize=3, zorder=3)
        max_data = max(max_data, mean_val + err_val)
        min_data = min(min_data, mean_val - err_val)

        if not bio_df.empty and "group" in bio_df.columns:
            pts = bio_df.loc[bio_df["group"].astype(str) == grp, "metric"].to_numpy(dtype=float)
            jitter = rng.uniform(-0.14, 0.14, size=len(pts))
            ax.scatter(
                xs[idx] + jitter,
                pts,
                s=22,
                marker=marker,
                facecolors=dot_fc,
                edgecolors=dot_ec,
                linewidths=0.85,
                zorder=4,
            )
            if len(pts):
                max_data = max(max_data, float(np.max(pts)))
                min_data = min(min_data, float(np.min(pts)))

    ax.set_xticks(xs)
    if plot_type == "bar_matrix" and panel_cfg.get("matrix_rows"):
        ax.set_xticklabels([""] * len(groups))
        matrix_rows = panel_cfg["matrix_rows"]
        y_offset = -0.10
        for row_idx, (row_label, symbols) in enumerate(matrix_rows.items()):
            ypos = y_offset - row_idx * 0.095
            ax.text(-0.55, ypos, str(row_label), transform=ax.get_xaxis_transform(), ha="right", va="center", fontsize=7.5, fontweight="bold")
            for x_i, sym in zip(xs, symbols):
                ax.text(x_i, ypos, str(sym), transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.0)
    else:
        rot = 25 if any(len(g) > 9 for g in groups) else 0
        ax.set_xticklabels(groups, rotation=rot, ha="right" if rot else "center")

    if not np.isfinite(max_data) or not np.isfinite(min_data):
        bottom_lim, top_lim = 0.0, 1.0
    else:
        span = max(max_data - min(0.0, min_data), abs(max_data), abs(min_data), 1e-6)
        bottom_lim = 0.0 if min_data >= 0 else min_data - span * 0.15
        top_lim = max_data + span * 0.15 if max_data > 0 else max(0.0, max_data + span * 0.15)
        if top_lim <= bottom_lim:
            top_lim = bottom_lim + 1.0
    if bottom_lim < 0:
        ax.axhline(0.0, color="#333333", lw=0.7, zorder=1)
    ax.set_ylim(bottom_lim, top_lim)
    return {g: float(x) for g, x in zip(groups, xs)}


def _plot_violin_superplot(
    ax: plt.Axes,
    panel_cfg: dict[str, Any],
    dataset_stats: dict[str, Any],
    raw_df: pd.DataFrame,
    style: dict[str, Any],
) -> dict[str, float]:
    groups = list(dataset_stats.get("group_order") or [])
    xs = _compute_x_positions(groups, paired_blocks=2 if len(groups) >= 4 and len(groups) % 2 == 0 else None)
    palette = style["palette"]
    bio_df = pd.DataFrame(dataset_stats.get("bio_replicate_values") or [])
    rng = np.random.default_rng(29)

    data_arrays = []
    for grp in groups:
        if not raw_df.empty and "group" in raw_df.columns and "metric" in raw_df.columns:
            vals = raw_df.loc[raw_df["group"].astype(str) == grp, "metric"].dropna().to_numpy(dtype=float)
        elif not bio_df.empty:
            vals = bio_df.loc[bio_df["group"].astype(str) == grp, "metric"].dropna().to_numpy(dtype=float)
        else:
            vals = np.array([0.0])
        data_arrays.append(vals if len(vals) else np.array([0.0]))

    parts = ax.violinplot(data_arrays, positions=xs, widths=0.65, showmeans=False, showmedians=False, showextrema=False)
    max_y = 0.0
    min_y = float("inf")
    for idx, (body, vals, grp) in enumerate(zip(parts["bodies"], data_arrays, groups)):
        color = palette[idx % len(palette)]
        body.set_facecolor(color)
        body.set_edgecolor("#222222")
        body.set_alpha(0.45)
        body.set_linewidth(0.8)

        # Median and quartiles inside violin
        q25, med, q75 = np.percentile(vals, [25, 50, 75])
        ax.hlines([q25, q75], xs[idx] - 0.14, xs[idx] + 0.14, colors="#333333", linestyles="--", lw=0.8, zorder=3)
        ax.hlines(med, xs[idx] - 0.20, xs[idx] + 0.20, colors="#111111", lw=1.4, zorder=4)

        # Translucent individual cells (capped for crisp vector size)
        sample_vals = vals if len(vals) <= 150 else rng.choice(vals, size=150, replace=False)
        ax.scatter(xs[idx] + rng.uniform(-0.12, 0.12, size=len(sample_vals)), sample_vals, s=6, color=color, alpha=0.25, edgecolors="none", zorder=2)

        # Bold biological-replicate SuperPlot means
        if not bio_df.empty:
            means = bio_df.loc[bio_df["group"].astype(str) == grp, "metric"].to_numpy(dtype=float)
            ax.scatter(
                xs[idx] + rng.uniform(-0.08, 0.08, size=len(means)),
                means,
                s=34,
                facecolor=color,
                edgecolor="#111111",
                linewidth=0.9,
                zorder=5,
            )
        max_y = max(max_y, float(np.max(vals)))
        min_y = min(min_y, float(np.min(vals)))

    ax.set_xticks(xs)
    ax.set_xticklabels(groups, rotation=20 if any(len(g) > 9 for g in groups) else 0)
    pad = max((max_y - min_y) * 0.12, 0.2)
    ax.set_ylim(max(0.0, min_y - pad) if min_y >= 0 else min_y - pad, max_y + pad)
    return {g: float(x) for g, x in zip(groups, xs)}


def _plot_longitudinal(ax: plt.Axes, dataset_stats: dict[str, Any], raw_df: pd.DataFrame, style: dict[str, Any]) -> None:
    groups = list(dataset_stats.get("group_order") or pd.unique(raw_df["group"].astype(str)))
    palette = style["palette"]
    markers = style["markers"]
    for idx, grp in enumerate(groups):
        sub = raw_df[raw_df["group"].astype(str) == grp]
        if "bio_replicate_id" in sub.columns:
            sub = sub.groupby(["timepoint", "bio_replicate_id"], as_index=False)["metric"].mean()
        agg = sub.groupby("timepoint")["metric"].agg(["mean", "sem"]).reset_index().sort_values("timepoint")
        t = pd.to_numeric(agg["timepoint"], errors="coerce").to_numpy(dtype=float)
        m = agg["mean"].to_numpy(dtype=float)
        sem = agg["sem"].fillna(0.0).to_numpy(dtype=float)
        color = palette[idx % len(palette)]
        ax.plot(t, m, marker=markers[idx % len(markers)], color=color, lw=1.4, markersize=4.5, label=grp)
        ax.fill_between(t, m - sem, m + sem, color=color, alpha=0.18, edgecolor="none")
    ax.set_xlabel("Time")
    ax.legend(frameon=False, loc="best")


def _plot_ordinal(ax: plt.Axes, plot_type: str, dataset_stats: dict[str, Any], style: dict[str, Any]) -> dict[str, float]:
    groups = list(dataset_stats.get("group_order") or [])
    bio_df = pd.DataFrame(dataset_stats.get("bio_replicate_values") or [])
    xs = np.arange(len(groups), dtype=float)
    palette = style["palette"]
    if plot_type == "ordinal_stacked" and not bio_df.empty:
        scores = sorted(bio_df["metric"].dropna().unique())
        bottoms = np.zeros(len(groups))
        for s_idx, score in enumerate(scores):
            pcts = []
            for grp in groups:
                sub = bio_df.loc[bio_df["group"].astype(str) == grp, "metric"]
                pcts.append(100.0 * float((sub == score).sum()) / max(len(sub), 1))
            ax.bar(xs, pcts, bottom=bottoms, width=0.58, color=palette[s_idx % len(palette)], edgecolor="#111111", lw=0.6, label=f"Grade {score:g}")
            bottoms += np.asarray(pcts)
        ax.set_ylim(0, 112)
        ax.set_ylabel("Samples (%)")
        ax.legend(frameon=False, loc="upper right", ncol=2)
    else:
        rng = np.random.default_rng(31)
        ymax = 1.0
        for idx, grp in enumerate(groups):
            vals = bio_df.loc[bio_df["group"].astype(str) == grp, "metric"].to_numpy(dtype=float) if not bio_df.empty else np.array([0.0])
            ax.scatter(xs[idx] + rng.uniform(-0.14, 0.14, size=len(vals)), vals, s=26, color=palette[idx % len(palette)], edgecolor="#111111", lw=0.7, zorder=4)
            if len(vals):
                q25, med, q75 = np.percentile(vals, [25, 50, 75])
                ax.hlines(med, xs[idx] - 0.22, xs[idx] + 0.22, colors="#111111", lw=1.6, zorder=5)
                ax.vlines(xs[idx], q25, q75, colors="#111111", lw=1.0, zorder=3)
                ymax = max(ymax, float(np.max(vals)))
        ax.set_ylim(-0.3, ymax + 0.8)
    ax.set_xticks(xs)
    ax.set_xticklabels(groups)
    return {g: float(x) for g, x in zip(groups, xs)}


def _plot_form8(ax: plt.Axes, plot_type: str, panel_cfg: dict[str, Any], dataset_stats: dict[str, Any], raw_df: pd.DataFrame, style: dict[str, Any]) -> dict[str, float]:
    palette = style["palette"]
    if plot_type == "correlation_scatter":
        x = pd.to_numeric(raw_df["x"], errors="coerce")
        y = pd.to_numeric(raw_df["y"], errors="coerce")
        valid = pd.DataFrame({"x": x, "y": y}).dropna()
        ax.scatter(valid["x"], valid["y"], s=26, color=palette[0], edgecolor="#111111", lw=0.7)
        if len(valid) >= 2:
            slope, intercept = np.polyfit(valid["x"], valid["y"], 1)
            xs = np.linspace(valid["x"].min(), valid["x"].max(), 50)
            ax.plot(xs, slope * xs + intercept, color=palette[1], lw=1.2, ls="--")
        corr = dataset_stats.get("correlation") or {}
        ax.text(0.05, 0.92, f"r = {corr.get('r', float('nan')):.2f}, {corr.get('p_label', '')}", transform=ax.transAxes, fontsize=7.5, va="top")
        ax.set_xlabel(panel_cfg.get("xlabel", "X"))
        return {}

    if plot_type == "mif_stacked" and dataset_stats.get("mif_composition"):
        samples = dataset_stats["mif_composition"]["samples"]
        groups = list(dataset_stats.get("group_order") or sorted({s["group"] for s in samples}))
        all_phenos = sorted({k for s in samples for k in s["phenotype_pct"].keys()})
        xs = np.arange(len(groups), dtype=float)
        bottoms = np.zeros(len(groups))
        for p_idx, pheno in enumerate(all_phenos):
            vals = []
            for grp in groups:
                g_vals = [s["phenotype_pct"].get(pheno, 0.0) for s in samples if s["group"] == grp]
                vals.append(float(np.mean(g_vals)) if g_vals else 0.0)
            ax.bar(xs, vals, bottom=bottoms, width=0.58, color=palette[p_idx % len(palette)], edgecolor="#111111", lw=0.6, label=pheno)
            bottoms += np.asarray(vals)
        ax.set_xticks(xs)
        ax.set_xticklabels(groups)
        ax.set_ylim(0, 110)
        ax.set_ylabel("Phenotype composition (%)")
        ax.legend(frameon=False, loc="upper right", fontsize=6.5)
        return {g: float(x) for g, x in zip(groups, xs)}

    return _plot_bar_variants(ax, "bar_filled", panel_cfg, dataset_stats, style)


def render_stat_panel(
    panel_cfg: dict[str, Any],
    dataset_stats: dict[str, Any],
    df: pd.DataFrame,
    style: dict[str, Any],
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Render a single statistical panel into an external Axes or a standalone Figure."""
    apply_matplotlib_style(style)
    own_fig = ax is None
    if own_fig:
        figsize = tuple(panel_cfg.get("figsize", (3.2, 2.8)))
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    plot_type = _default_plot_type(panel_cfg, dataset_stats, style)
    p_style = str(panel_cfg.get("p_style") or style.get("p_style", "exact")).lower()
    positions: dict[str, float] = {}

    if plot_type in {"bar_open", "bar_filled", "bar_matrix", "bar_paired", "bar_dual"}:
        positions = _plot_bar_variants(ax, plot_type, panel_cfg, dataset_stats, style)
    elif plot_type == "violin_superplot":
        positions = _plot_violin_superplot(ax, panel_cfg, dataset_stats, df, style)
    elif plot_type == "line_longitudinal":
        _plot_longitudinal(ax, dataset_stats, df, style)
    elif plot_type in {"ordinal_stacked", "ordinal_strip"}:
        positions = _plot_ordinal(ax, plot_type, dataset_stats, style)
    elif plot_type in {"mif_stacked", "correlation_scatter", "heatmap"}:
        positions = _plot_form8(ax, plot_type, panel_cfg, dataset_stats, df, style)
    else:
        positions = _plot_bar_variants(ax, "bar_filled", panel_cfg, dataset_stats, style)

    if positions and dataset_stats.get("pairwise") and plot_type not in {"ordinal_stacked", "mif_stacked"}:
        add_significance_brackets(
            ax,
            positions,
            dataset_stats["pairwise"],
            p_style=p_style,
            show_ns=bool(panel_cfg.get("show_ns", False)),
        )

    if panel_cfg.get("ylabel"):
        ax.set_ylabel(str(panel_cfg["ylabel"]))
    if panel_cfg.get("title"):
        ax.set_title(str(panel_cfg["title"]), pad=6)
    _despine(ax)

    if own_fig:
        fig.tight_layout()
    return fig


def prepare_dataset_frame(
    manifest: dict[str, Any],
    base_dir: Path,
    ds_stats: dict[str, Any],
    ds_id: str,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Load and normalize a dataset DataFrame identically for plot_stats and compose_figure."""
    ds_cfgs = {str(d.get("id", "dataset")): d for d in (manifest.get("datasets") or [])}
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
    return cfg, raw_df


def render_all_stat_panels(
    manifest_path: Path,
    stats_dir: Path,
    out_dir: Path,
    dpi: int = 300,
) -> list[Path]:
    """Render standalone PDF, SVG, and PNG panels for every dataset in stats_summary.json."""
    mpath = Path(manifest_path).resolve()
    manifest = load_manifest(mpath)
    base_dir = Path(manifest["_base_dir"])
    style = get_journal_style(manifest.get("journal_preset", "nature"))
    stats_summary = json.loads((Path(stats_dir) / "stats_summary.json").read_text(encoding="utf-8"))

    panels_dir = Path(out_dir) / "panels"
    panels_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    if stats_summary.get("status") == "qualitative_only":
        return written

    for ds_id, ds_stats in (stats_summary.get("datasets") or {}).items():
        cfg, raw_df = prepare_dataset_frame(manifest, base_dir, ds_stats, ds_id)
        fig = render_stat_panel(cfg, ds_stats, raw_df, style, ax=None)
        for ext in ("pdf", "svg", "png"):
            out_path = panels_dir / f"stat_{ds_id}.{ext}"
            save_kwargs = {"bbox_inches": "tight"}
            if ext == "png":
                save_kwargs["dpi"] = dpi
            fig.savefig(out_path, **save_kwargs)
            written.append(out_path)
        plt.close(fig)

    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render standalone editable vector statistical plots.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--stats-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args(argv)
    try:
        written = render_all_stat_panels(args.manifest, args.stats_dir, args.out_dir, dpi=args.dpi)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"status": "ok", "files_written": len(written)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
