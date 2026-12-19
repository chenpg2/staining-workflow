#!/usr/bin/env python3
"""Fact-locked bilingual (EN/CN) Figure Legend, Results, and Methods generator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import STAIN_RULES, load_manifest, normalize_stain_key, resolve_calibration_mode


def _format_scale_note_en(images: list[dict[str, Any]], manifest: dict[str, Any]) -> str:
    notes = []
    for im in images:
        mode = resolve_calibration_mode(im, manifest)
        if mode == "microscopy" and im.get("bar_length"):
            notes.append(f"scale bar = {im['bar_length']:g} μm")
        elif mode == "macro" and im.get("bar_length"):
            notes.append(f"scale bar = {im['bar_length']:g} mm")
        elif mode == "radiance" and im.get("radiance_min") is not None and im.get("radiance_max") is not None:
            unit = im.get("radiance_unit", "p/s/cm²/sr")
            notes.append(f"shared radiance scale: {im['radiance_min']:.1e}–{im['radiance_max']:.1e} {unit}")
    unique = list(dict.fromkeys(notes))
    return "; ".join(unique) if unique else "calibrated display panels (group-locked LUT)"


def _summarize_n_range(group_summaries: dict[str, dict[str, Any]]) -> str:
    ns = sorted({int(v["n_bio_replicates"]) for v in group_summaries.values() if v.get("n_bio_replicates") is not None})
    if not ns:
        return ""
    if len(ns) == 1:
        return f"n = {ns[0]}"
    return f"n = {ns[0]}–{ns[-1]}"


def generate_captions(
    manifest_path: Path,
    stats_summary_path: Path | None,
    out_dir: Path,
) -> Path:
    """Generate fact-locked English and Chinese captions/results/methods markdown."""
    mpath = Path(manifest_path).resolve()
    manifest = load_manifest(mpath)
    stain_key = normalize_stain_key(manifest.get("stain", ""))
    stain = STAIN_RULES.get(
        stain_key,
        {
            "en_name": manifest.get("stain", "Staining"),
            "cn_name": manifest.get("stain", "组织/细胞染色"),
            "meaning_en": "histological or cellular signal distribution",
            "meaning_cn": "组织或细胞染色表型评估",
        },
    )
    form = str(manifest.get("form", "form2")).lower()
    images = manifest.get("images") or []
    scale_note = _format_scale_note_en(images, manifest)

    stats_summary: dict[str, Any] = {"status": "qualitative_only", "datasets": {}}
    if stats_summary_path is not None and Path(stats_summary_path).exists():
        stats_summary = json.loads(Path(stats_summary_path).read_text(encoding="utf-8"))

    datasets = stats_summary.get("datasets") or {}
    is_qual = form == "form4" or stats_summary.get("status") == "qualitative_only" or not datasets

    odir = Path(out_dir)
    odir.mkdir(parents=True, exist_ok=True)
    out_md = odir / "captions_en_cn.md"

    lines: list[str] = [f"# Publication Captions & Report — {manifest.get('project', 'Staining Analysis')}", ""]

    # --- 1. English Figure Legend ---
    lines.append("## English Figure Legend")
    lines.append("")
    if is_qual:
        lines.append(
            f"**Representative {stain['en_name']} staining and spatial channel visualization.** "
            f"Panels display representative pre-rendered microscopy and/or color-deconvolved views ({scale_note}) "
            f"highlighting {stain['meaning_en']}. Images are presented qualitatively without inferential hypothesis testing."
        )
    else:
        ds_parts_en = []
        for ds_id, ds in datasets.items():
            if ds.get("correlation"):
                c = ds["correlation"]
                r_str = f"{c['r']:.3f}" if c.get("r") is not None else "NA"
                ds_parts_en.append(
                    f"`{ds_id}` (n = {ds.get('n_samples', 0)} samples; {ds.get('primary_test', 'correlation')}; r = {r_str}, {c.get('p_label', '')})"
                )
            elif ds.get("design") == "longitudinal":
                tps = ds.get("timepoints") or []
                auc_pairs = ds.get("pairwise") or []
                auc_txt = ", ".join(f"{p['group1']} vs. {p['group2']}: {p['p_label']}" for p in auc_pairs) if auc_pairs else "descriptive time-course"
                ds_parts_en.append(
                    f"`{ds_id}` (longitudinal across timepoints {tps}; AUC comparisons: {auc_txt})"
                )
            else:
                n_str = _summarize_n_range(ds.get("group_summaries") or {})
                test_name = ds.get("primary_test", "statistical comparison")
                guard = ds.get("pseudoreplication_guard", "sample_level")
                sig_pairs = [p for p in (ds.get("pairwise") or []) if p.get("p_value", 1.0) < 0.05]
                p_txt = ", ".join(f"{p['group1']} vs. {p['group2']}: {p['p_label']}" for p in sig_pairs) if sig_pairs else "all pairwise comparisons non-significant"
                nest_note = f"; statistical inference performed at biological-replicate level ({guard})" if guard != "sample_level" else ""
                ds_parts_en.append(f"`{ds_id}` ({n_str} biological replicates per group; {test_name}{nest_note}; {p_txt})")
        lines.append(
            f"**{stain['en_name']} staining and quantitative analysis.** "
            f"Representative display panels ({scale_note}) illustrate {stain['meaning_en']}. "
            f"Quantitative comparisons summarize " + "; ".join(ds_parts_en) + ". "
            f"Data are presented as mean ± SD with individual biological replicates overlaid (unless noted as violin/median-IQR). "
            f"*P < 0.05, **P < 0.01, ***P < 0.001, ****P < 0.0001."
        )
    lines.append("")

    # --- 2. English Results Draft ---
    lines.append("## English Results Draft")
    lines.append("")
    if is_qual:
        lines.append(
            f"To evaluate {stain['meaning_en']}, we performed {stain['en_name']} staining with spatial channel deconvolution. "
            f"Representative overview, magnified inset, and deconvolved channel views visually document signal localization across tissue compartments."
        )
    else:
        for ds_id, ds in datasets.items():
            if ds.get("correlation"):
                c = ds["correlation"]
                r_str = f"{c['r']:.3f}" if c.get("r") is not None else "NA"
                lines.append(
                    f"For `{ds_id}`, {c['method'].title()} correlation analysis across n = {ds.get('n_samples', 0)} samples yielded r = {r_str} ({c['p_label']})."
                )
            elif ds.get("design") == "longitudinal":
                tps = ds.get("timepoints") or []
                auc_pairs = "; ".join(f"{p['group1']} vs. {p['group2']} ({p['p_label']})" for p in (ds.get("pairwise") or []))
                tp_sig = [t for t in (ds.get("timepoint_comparisons") or []) if t.get("p_value", 1.0) < 0.05]
                tp_desc = "; ".join(f"t={t['timepoint']} {t['group1']} vs. {t['group2']} ({t['p_label']})" for t in tp_sig[:4])
                lines.append(
                    f"Longitudinal {stain['en_name']} analysis for `{ds_id}` across timepoints {tps} yielded AUC comparisons: {auc_pairs or 'descriptive summary'}"
                    + (f", with significant per-timepoint differences at {tp_desc}." if tp_desc else ".")
                )
            else:
                gs = ds.get("group_summaries") or {}
                grp_desc = ", ".join(
                    f"{g} ({v['mean']:.2f} ± {v['sd']:.2f}, n = {v['n_bio_replicates']})"
                    for g, v in gs.items()
                )
                pairs = ds.get("pairwise") or []
                pair_desc = "; ".join(f"{p['group1']} vs. {p['group2']} ({p['p_label']})" for p in pairs)
                lines.append(
                    f"Quantitative {stain['en_name']} analysis for `{ds_id}` showed group values of {grp_desc}. "
                    f"Between-group comparisons using {ds.get('primary_test', 'statistical testing')} yielded: {pair_desc or 'descriptive summary only'}."
                )
    lines.append("")

    # --- 3. Statistical Methods ---
    lines.append("## Statistical Methods")
    lines.append("")
    if is_qual:
        lines.append(
            "Representative brightfield/fluorescence and color-deconvolved panels were prepared using identical group-locked lookup tables (LUTs) "
            "and presented qualitatively without statistical hypothesis testing."
        )
    else:
        lines.append(
            "All quantitative staining metrics were analyzed in Python (SciPy/Statsmodels) using biological replicates as the statistical unit to avoid pseudoreplication. "
            "Normality (Shapiro-Wilk) and variance homogeneity (Levene/Brown-Forsythe) were evaluated prior to test selection."
        )
        for ds_id, ds in datasets.items():
            if ds.get("correlation"):
                n_str = f"n = {ds.get('n_samples', 0)}"
            else:
                n_str = _summarize_n_range(ds.get("group_summaries") or {})
            lines.append(f"- **{ds_id}**: {ds.get('primary_test', '')} ({n_str}; guard: `{ds.get('pseudoreplication_guard', 'sample_level')}`).")
    lines.append("")

    # --- 4. Chinese Group-Meeting Summary ---
    lines.append("## 中文组会汇报摘要")
    lines.append("")
    lines.append(f"- **染色方法与生物学意义**：{stain['cn_name']}（{stain['en_name']}）——{stain['meaning_cn']}。")
    lines.append(f"- **展示范式**：`{form}`（代表图已执行组间统一 LUT 与标尺/校准校验：{scale_note}）。")
    if is_qual:
        lines.append("- **统计说明**：本图为定性/空间通道解卷积展示（Form 4），未附加编造的统计柱状图。")
    else:
        for ds_id, ds in datasets.items():
            if ds.get("correlation"):
                c = ds["correlation"]
                r_str = f"{c['r']:.3f}" if c.get("r") is not None else "NA"
                lines.append(
                    f"- **相关性指标 `{ds_id}`**：样本量 n = {ds.get('n_samples', 0)}，检验方法：{ds.get('primary_test', '')}；结果：r = {r_str}，{c.get('p_label', '')}。"
                )
            elif ds.get("design") == "longitudinal":
                tps = ds.get("timepoints") or []
                p_cn = "；".join(f"{p['group1']} vs {p['group2']}: {p['p_label']} ({p['stars']})" for p in (ds.get("pairwise") or []))
                lines.append(
                    f"- **纵向时间序列指标 `{ds_id}`**：时间点 {tps}，检验方法：{ds.get('primary_test', '')}；AUC 组间检验：{p_cn or '仅描述性汇总'}。"
                )
            else:
                gs = ds.get("group_summaries") or {}
                g_cn = "；".join(
                    f"{g} 均值 {v['mean']:.2f} ± {v['sd']:.2f}（生物学重复 n = {v['n_bio_replicates']}，总观测数 {v['n_observations']}）"
                    for g, v in gs.items()
                )
                p_cn = "；".join(f"{p['group1']} vs {p['group2']}: {p['p_label']} ({p['stars']})" for p in (ds.get("pairwise") or []))
                lines.append(f"- **指标 `{ds_id}`**：{g_cn}。检验方法：{ds.get('primary_test', '')}；检验结果：{p_cn or '仅描述性汇总'}。")
    lines.append("")

    out_md.write_text("\n".join(lines), encoding="utf-8")
    return out_md


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate fact-locked bilingual Figure Legend, Results, and Methods.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--stats", type=Path, default=None, help="Path to stats_summary.json")
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        out_md = generate_captions(args.manifest, args.stats, args.out_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"status": "ok", "captions_file": str(out_md)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
