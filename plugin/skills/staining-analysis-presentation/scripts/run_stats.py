#!/usr/bin/env python3
"""Automated statistical engine with pseudoreplication guard for staining results."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.multicomp import pairwise_tukeyhsd
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.oneway import anova_oneway

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    STAIN_RULES,
    extract_metadata_from_source,
    load_manifest,
    load_table,
    resolve_columns,
    resolve_path,
)


def format_p_value(p: float) -> str:
    """Format P-value in Nature/Science Advances style, aligned with asterisk thresholds."""
    if p is None or not np.isfinite(p):
        return "P = NA"
    if p < 0.0001:
        return "P < 0.0001"
    if p < 0.001:
        return "P < 0.001"
    if p < 0.05:
        if p >= 0.0495:
            return f"P = {p:.4f}"
        return f"P = {p:.3f}"
    return f"P = {p:.2f}"


def p_to_stars(p: float) -> str:
    """Convert P-value to standard asterisk significance notation."""
    if p is None or not np.isfinite(p):
        return "ns"
    if p < 0.0001:
        return "****"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def _summarize_group(vals: np.ndarray, n_obs: int | None = None) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=float)
    arr = arr[np.isfinite(arr)]
    n = int(len(arr))
    mean = float(np.mean(arr)) if n > 0 else float("nan")
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    sem = float(sd / math.sqrt(n)) if n > 1 else 0.0
    q25, med, q75 = (float(x) for x in np.percentile(arr, [25, 50, 75])) if n > 0 else (float("nan"),) * 3
    return {
        "n_bio_replicates": n,
        "n_observations": int(n_obs if n_obs is not None else n),
        "mean": mean,
        "sd": sd,
        "sem": sem,
        "median": med,
        "q25": q25,
        "q75": q75,
        "iqr": float(q75 - q25) if n > 0 else float("nan"),
        "min": float(np.min(arr)) if n > 0 else float("nan"),
        "max": float(np.max(arr)) if n > 0 else float("nan"),
    }


def _check_assumptions(groups_map: dict[str, np.ndarray]) -> dict[str, Any]:
    normality: dict[str, float | None] = {}
    warn_list: list[str] = []
    any_zero_var = False
    small_n = False

    for g, vals in groups_map.items():
        arr = np.asarray(vals, dtype=float)
        arr = arr[np.isfinite(arr)]
        if len(arr) == 0:
            normality[g] = None
            continue
        if len(arr) < 6:
            small_n = True
        if len(arr) < 3 or float(np.ptp(arr)) == 0.0:
            if len(arr) > 0 and float(np.ptp(arr)) == 0.0:
                any_zero_var = True
            normality[g] = None
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            _, p_norm = stats.shapiro(arr)
        normality[g] = float(p_norm) if np.isfinite(p_norm) else None

    if any_zero_var:
        warn_list.append("zero_variance_group_detected")
    if small_n:
        warn_list.append("small_n_normality_low_power")

    # Homogeneity of variance
    levene_p: float | None = None
    valid_arrays = [np.asarray(v, dtype=float) for v in groups_map.values() if len(v) >= 2]
    if len(valid_arrays) >= 2 and not any_zero_var:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            _, lp = stats.levene(*valid_arrays, center="median")
        levene_p = float(lp) if np.isfinite(lp) else None

    all_normal = (
        not any_zero_var
        and all((p is None or p >= 0.05) for p in normality.values())
        and any(p is not None for p in normality.values())
    )
    equal_var = (levene_p is None or levene_p >= 0.05) and not any_zero_var
    return {
        "shapiro_p": normality,
        "levene_p": levene_p,
        "any_zero_variance": any_zero_var,
        "assume_normal": all_normal,
        "assume_equal_var": equal_var,
        "warnings": warn_list,
    }


def _safe_mannwhitney(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) == 0 or len(b) == 0:
        return 1.0
    if float(np.ptp(np.concatenate([a, b]))) == 0.0:
        return 1.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = stats.mannwhitneyu(a, b, alternative="two-sided")
    return float(res.pvalue) if np.isfinite(res.pvalue) else 1.0


def _compare_two_groups(
    g1: str,
    g2: str,
    a: np.ndarray,
    b: np.ndarray,
    assumptions: dict[str, Any],
    paired: bool = False,
    force_nonparametric: bool = False,
) -> tuple[str, dict[str, Any]]:
    use_nonparam = force_nonparametric or assumptions["any_zero_variance"] or not assumptions["assume_normal"]
    if paired:
        diff = a - b
        if len(diff) == 0 or float(np.all(diff == 0)):
            p, stat_val = 1.0, 0.0
            test_name = "Wilcoxon signed-rank test"
        else:
            diff_normal = True
            if len(diff) >= 3 and float(np.ptp(diff)) > 0:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    _, p_dn = stats.shapiro(diff)
                diff_normal = bool(np.isfinite(p_dn) and p_dn >= 0.05)
            elif float(np.ptp(diff)) == 0.0:
                diff_normal = False
            if force_nonparametric or not diff_normal:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    res = stats.wilcoxon(a, b)
                p, stat_val = float(res.pvalue), float(res.statistic)
                test_name = "Wilcoxon signed-rank test"
            else:
                res = stats.ttest_rel(a, b)
                p, stat_val = float(res.pvalue), float(res.statistic)
                test_name = "Paired two-tailed Student's t-test"
        if not np.isfinite(p):
            p = 1.0
            test_name = "Wilcoxon signed-rank test (degenerate differences)"
    else:
        if use_nonparam:
            p = _safe_mannwhitney(a, b)
            stat_val = float("nan")
            test_name = "Two-tailed Mann-Whitney U test"
        elif assumptions["assume_equal_var"]:
            res = stats.ttest_ind(a, b, equal_var=True)
            p, stat_val = float(res.pvalue), float(res.statistic)
            test_name = "Unpaired two-tailed Student's t-test"
        else:
            res = stats.ttest_ind(a, b, equal_var=False)
            p, stat_val = float(res.pvalue), float(res.statistic)
            test_name = "Two-tailed Welch's t-test"

        if not np.isfinite(p):
            p = _safe_mannwhitney(a, b)
            test_name = "Two-tailed Mann-Whitney U test (fallback)"

    comp = {
        "group1": g1,
        "group2": g2,
        "test": test_name,
        "statistic": None if not np.isfinite(stat_val) else stat_val,
        "p_value": float(p),
        "p_label": format_p_value(float(p)),
        "stars": p_to_stars(float(p)),
    }
    return test_name, comp


def _compare_multi_groups(
    group_order: list[str],
    groups_map: dict[str, np.ndarray],
    assumptions: dict[str, Any],
    force_nonparametric: bool = False,
) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    arrays = [groups_map[g] for g in group_order]
    use_nonparam = force_nonparametric or assumptions["any_zero_variance"] or not assumptions["assume_normal"]
    pairwise: list[dict[str, Any]] = []

    if use_nonparam:
        all_concat = np.concatenate(arrays)
        if float(np.ptp(all_concat)) == 0.0:
            kw_stat, kw_p = 0.0, 1.0
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                kw_stat, kw_p = stats.kruskal(*arrays)
            kw_stat = float(kw_stat) if np.isfinite(kw_stat) else 0.0
            kw_p = float(kw_p) if np.isfinite(kw_p) else 1.0
        omnibus = {"test": "Kruskal-Wallis test", "statistic": kw_stat, "p_value": kw_p, "p_label": format_p_value(kw_p)}
        pairs = list(itertools.combinations(group_order, 2))
        raw_ps = [_safe_mannwhitney(groups_map[g1], groups_map[g2]) for g1, g2 in pairs]
        _, adj_ps, _, _ = multipletests(raw_ps, method="holm")
        for (g1, g2), rp, ap in zip(pairs, raw_ps, adj_ps):
            pairwise.append({
                "group1": g1,
                "group2": g2,
                "test": "Mann-Whitney U with Holm adjustment",
                "raw_p_value": float(rp),
                "p_value": float(ap),
                "p_label": format_p_value(float(ap)),
                "stars": p_to_stars(float(ap)),
            })
        return "Kruskal-Wallis test with Holm-adjusted pairwise Mann-Whitney U tests", omnibus, pairwise

    if assumptions["assume_equal_var"]:
        f_stat, f_p = stats.f_oneway(*arrays)
        omnibus = {"test": "One-way ANOVA", "statistic": float(f_stat), "p_value": float(f_p), "p_label": format_p_value(float(f_p))}
        vals_all = np.concatenate(arrays)
        labels_all = np.concatenate([[g] * len(groups_map[g]) for g in group_order])
        tukey = pairwise_tukeyhsd(vals_all, labels_all, alpha=0.05)
        for row in tukey._results_table.data[1:]:
            g1, g2, _meandiff, p_adj = str(row[0]), str(row[1]), float(row[2]), float(row[3])
            pairwise.append({
                "group1": g1,
                "group2": g2,
                "test": "Tukey's HSD",
                "p_value": p_adj,
                "p_label": format_p_value(p_adj),
                "stars": p_to_stars(p_adj),
            })
        return "One-way ANOVA with Tukey's HSD post-hoc test", omnibus, pairwise

    # Unequal variance parametric -> Welch's one-way ANOVA + Welch's pairwise with Holm adjustment
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w_res = anova_oneway(arrays, use_var="unequal")
    f_stat = float(w_res.statistic) if np.isfinite(w_res.statistic) else 0.0
    f_p = float(w_res.pvalue) if np.isfinite(w_res.pvalue) else 1.0
    omnibus = {"test": "Welch's one-way ANOVA", "statistic": f_stat, "p_value": f_p, "p_label": format_p_value(f_p)}
    pairs = list(itertools.combinations(group_order, 2))
    raw_ps = []
    for g1, g2 in pairs:
        res = stats.ttest_ind(groups_map[g1], groups_map[g2], equal_var=False)
        rp = float(res.pvalue) if np.isfinite(res.pvalue) else _safe_mannwhitney(groups_map[g1], groups_map[g2])
        raw_ps.append(rp)
    _, adj_ps, _, _ = multipletests(raw_ps, method="holm")
    for (g1, g2), rp, ap in zip(pairs, raw_ps, adj_ps):
        pairwise.append({
            "group1": g1,
            "group2": g2,
            "test": "Welch's t-test with Holm adjustment",
            "raw_p_value": float(rp),
            "p_value": float(ap),
            "p_label": format_p_value(float(ap)),
            "stars": p_to_stars(float(ap)),
        })
    return "Welch's one-way ANOVA with Holm-adjusted Welch's pairwise t-tests", omnibus, pairwise


def _run_two_way(
    work_df: pd.DataFrame,
    group_order: list[str],
    groups_map: dict[str, np.ndarray],
    assumptions: dict[str, Any],
) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    omnibus: dict[str, Any] = {"test": "Two-way ANOVA"}
    try:
        tmp = work_df[["metric", "factor_a", "factor_b"]].dropna().copy()
        tmp["factor_a"] = tmp["factor_a"].astype(str)
        tmp["factor_b"] = tmp["factor_b"].astype(str)
        model = smf.ols("metric ~ C(factor_a) * C(factor_b)", data=tmp).fit()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            table = sm.stats.anova_lm(model, typ=2)
        omnibus["terms"] = {}
        for term in ("C(factor_a)", "C(factor_b)", "C(factor_a):C(factor_b)"):
            if term in table.index:
                pv = float(table.loc[term, "PR(>F)"])
                fv = float(table.loc[term, "F"])
                omnibus["terms"][term] = {
                    "F": None if not np.isfinite(fv) else fv,
                    "p_value": None if not np.isfinite(pv) else pv,
                    "p_label": format_p_value(pv) if np.isfinite(pv) else "P = NA",
                }
    except Exception as exc:
        omnibus["error"] = str(exc)

    if assumptions["any_zero_variance"] or not assumptions["assume_normal"]:
        _, _, pairwise = _compare_multi_groups(group_order, groups_map, assumptions, force_nonparametric=True)
        return "Two-way ANOVA (with Holm-adjusted Mann-Whitney U post-hoc due to non-normality/zero-variance)", omnibus, pairwise

    pairs = list(itertools.combinations(group_order, 2))
    raw_ps = []
    for g1, g2 in pairs:
        res = stats.ttest_ind(groups_map[g1], groups_map[g2], equal_var=assumptions["assume_equal_var"])
        rp = float(res.pvalue) if np.isfinite(res.pvalue) else _safe_mannwhitney(groups_map[g1], groups_map[g2])
        raw_ps.append(rp)
    _, adj_ps, _, _ = multipletests(raw_ps, method="sidak")
    pairwise = [
        {
            "group1": g1,
            "group2": g2,
            "test": "Sidak-adjusted pairwise post-hoc",
            "raw_p_value": float(rp),
            "p_value": float(ap),
            "p_label": format_p_value(float(ap)),
            "stars": p_to_stars(float(ap)),
        }
        for (g1, g2), rp, ap in zip(pairs, raw_ps, adj_ps)
    ]
    return "Two-way ANOVA with Sidak post-hoc multiple comparisons", omnibus, pairwise


def _analyze_single_metric_df(
    df_raw: pd.DataFrame,
    ds_cfg: dict[str, Any],
    metric_col: str,
    stain_rule: dict[str, Any],
) -> tuple[dict[str, Any], pd.DataFrame]:
    df = df_raw.copy()
    design = str(ds_cfg.get("design", "auto")).strip().lower()
    obs_unit = str(ds_cfg.get("observation_unit") or stain_rule.get("default_observation_unit", "sample")).lower()
    nested_model = str(ds_cfg.get("nested_model", "bio_replicate_mean")).lower()

    # Special case: correlation (Form 8) — runs BEFORE accessing metric_col
    if design == "correlation":
        x = pd.to_numeric(df["x"], errors="coerce")
        y = pd.to_numeric(df["y"], errors="coerce")
        valid = pd.DataFrame({"x": x, "y": y}).dropna()
        method = str(ds_cfg.get("correlation_method", "spearman")).lower()
        warn_list_corr: list[str] = []
        if len(valid) < 2 or float(np.ptp(valid["x"].to_numpy(dtype=float))) == 0.0 or float(np.ptp(valid["y"].to_numpy(dtype=float))) == 0.0:
            r, p = float("nan"), 1.0
            test_name = "Pearson correlation" if method == "pearson" else "Spearman rank correlation"
            warn_list_corr.append("constant_or_insufficient_correlation_input")
        elif method == "pearson":
            r, p = stats.pearsonr(valid["x"], valid["y"])
            test_name = "Pearson correlation"
        else:
            r, p = stats.spearmanr(valid["x"], valid["y"])
            test_name = "Spearman rank correlation"
        result = {
            "design": "correlation",
            "primary_test": test_name,
            "pseudoreplication_guard": "sample_level",
            "n_samples": int(len(valid)),
            "correlation": {"method": method, "r": None if not np.isfinite(r) else float(r), "p_value": float(p), "p_label": format_p_value(float(p))},
            "group_summaries": {},
            "pairwise": [],
            "warnings": warn_list_corr,
        }
        return result, valid

    df["metric"] = pd.to_numeric(df[metric_col], errors="coerce")
    df = df.dropna(subset=["metric"]).reset_index(drop=True)

    # Special case: longitudinal (Form 6)
    if design == "longitudinal" and "timepoint" in df.columns:
        df["group"] = df["group"].astype(str)
        group_order = [str(g) for g in (ds_cfg.get("group_order") or pd.unique(df["group"]))]
        tp_num = pd.to_numeric(df["timepoint"], errors="coerce")
        if tp_num.notna().all():
            df["_tp_sort"] = tp_num.astype(float)
            tp_order = sorted(df["_tp_sort"].unique().tolist())
            tp_col = "_tp_sort"
        else:
            tp_order = sorted(pd.unique(df["timepoint"]).tolist(), key=str)
            tp_col = "timepoint"

        tp_results = []
        for tp in tp_order:
            sub = df[df[tp_col] == tp]
            if "bio_replicate_id" in sub.columns:
                sub = sub.groupby(["group", "bio_replicate_id"], as_index=False)["metric"].mean()
            gmap = {g: sub.loc[sub["group"] == g, "metric"].to_numpy(dtype=float) for g in group_order if (sub["group"] == g).any()}
            if len(gmap) == 2:
                g1, g2 = list(gmap.keys())
                assump = _check_assumptions(gmap)
                _, comp = _compare_two_groups(g1, g2, gmap[g1], gmap[g2], assump)
                tp_results.append({"timepoint": float(tp) if isinstance(tp, (int, float, np.number)) else str(tp), **comp})
            elif len(gmap) >= 3:
                assump = _check_assumptions(gmap)
                _, _omni, pw = _compare_multi_groups(list(gmap.keys()), gmap, assump)
                for c in pw:
                    tp_results.append({"timepoint": float(tp) if isinstance(tp, (int, float, np.number)) else str(tp), **c})

        # Compute per-animal AUC (averaging duplicate measurements per timepoint first!)
        auc_pairwise: list[dict[str, Any]] = []
        auc_summaries: dict[str, Any] = {}
        if "bio_replicate_id" in df.columns and len(group_order) >= 2:
            dedup = df.groupby(["group", "bio_replicate_id", tp_col], as_index=False)["metric"].mean()
            auc_rows = []
            for (g, bid), sub in dedup.groupby(["group", "bio_replicate_id"]):
                sub_s = sub.sort_values(tp_col)
                tvals = pd.to_numeric(sub_s[tp_col], errors="coerce").to_numpy(dtype=float)
                yvals = sub_s["metric"].to_numpy(dtype=float)
                if len(tvals) >= 2 and np.all(np.isfinite(tvals)):
                    auc_val = float(np.trapezoid(yvals, tvals))
                    auc_rows.append({"group": str(g), "bio_replicate_id": str(bid), "auc": auc_val})
            if auc_rows:
                auc_df = pd.DataFrame(auc_rows)
                valid_grps = [g for g in group_order if (auc_df["group"] == g).any()]
                gmap_auc = {g: auc_df.loc[auc_df["group"] == g, "auc"].to_numpy(dtype=float) for g in valid_grps}
                auc_summaries = {g: _summarize_group(gmap_auc[g]) for g in valid_grps}
                assump_auc = _check_assumptions(gmap_auc)
                if len(valid_grps) == 2:
                    _, comp_auc = _compare_two_groups(valid_grps[0], valid_grps[1], gmap_auc[valid_grps[0]], gmap_auc[valid_grps[1]], assump_auc)
                    auc_pairwise = [comp_auc]
                elif len(valid_grps) >= 3:
                    _, _, auc_pairwise = _compare_multi_groups(valid_grps, gmap_auc, assump_auc)
        return {
            "design": "longitudinal",
            "primary_test": "Per-timepoint group comparison and trapezoidal AUC",
            "pseudoreplication_guard": "bio_replicate_id" if "bio_replicate_id" in df.columns else "sample_level",
            "group_order": group_order,
            "timepoints": [float(t) if isinstance(t, (int, float, np.number)) else str(t) for t in tp_order],
            "timepoint_comparisons": tp_results,
            "pairwise": auc_pairwise,
            "group_summaries": auc_summaries,
            "warnings": [],
        }, df

    # Biological replicate nesting / pseudoreplication guard
    df["group"] = df["group"].astype(str)
    requested_order = [str(g) for g in (ds_cfg.get("group_order") or pd.unique(df["group"]))]
    present_set = set(df["group"].unique())
    warn_list: list[str] = []
    group_order = [g for g in requested_order if g in present_set]
    if len(group_order) < len(requested_order):
        warn_list.append("empty_group_in_group_order")
    obs_counts = {g: int((df["group"] == g).sum()) for g in group_order}

    has_bio = "bio_replicate_id" in df.columns and not df["bio_replicate_id"].isna().any()
    is_nested = obs_unit in {"cell", "fov"} or (has_bio and len(df) > df["bio_replicate_id"].nunique())

    agg_cols = ["group", "bio_replicate_id"]
    for fac in ("factor_a", "factor_b"):
        if fac in df.columns:
            agg_cols.append(fac)

    if is_nested and has_bio:
        work_df = df.groupby(agg_cols, as_index=False)["metric"].mean()
        guard_label = "bio_replicate_mean"
    else:
        work_df = df.copy()
        if "bio_replicate_id" not in work_df.columns:
            work_df["bio_replicate_id"] = [f"S{i+1}" for i in range(len(work_df))]
        guard_label = "sample_level"

    groups_map = {g: work_df.loc[work_df["group"] == g, "metric"].to_numpy(dtype=float) for g in group_order}
    group_summaries = {g: _summarize_group(groups_map[g], n_obs=obs_counts.get(g)) for g in group_order}
    assumptions = _check_assumptions(groups_map)
    warn_list.extend(assumptions["warnings"])

    omnibus: dict[str, Any] | None = None
    pairwise: list[dict[str, Any]] = []
    primary_test = ""

    # Optional MixedLM nested inference (only claimed when MixedLM actually executes & succeeds)
    if is_nested and has_bio and nested_model == "mixedlm":
        if len(group_order) == 2:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    md = smf.mixedlm("metric ~ C(group)", df[df["group"].isin(group_order)], groups=df.loc[df["group"].isin(group_order), "bio_replicate_id"])
                    mdf = md.fit(reml=True)
                p_vals = [float(v) for k, v in mdf.pvalues.items() if k.startswith("C(group)")]
                p_val = p_vals[0] if p_vals and np.isfinite(p_vals[0]) else float("nan")
                if np.isfinite(p_val):
                    guard_label = "mixedlm"
                    primary_test = "Linear mixed-effects model (random intercept per biological replicate)"
                    pairwise = [{
                        "group1": group_order[0],
                        "group2": group_order[1],
                        "test": primary_test,
                        "p_value": p_val,
                        "p_label": format_p_value(p_val),
                        "stars": p_to_stars(p_val),
                    }]
                else:
                    raise RuntimeError("MixedLM p-value non-finite")
            except Exception:
                warn_list.append("mixedlm_fallback_to_bio_replicate_mean")
                guard_label = "bio_replicate_mean"
                primary_test, comp = _compare_two_groups(group_order[0], group_order[1], groups_map[group_order[0]], groups_map[group_order[1]], assumptions)
                pairwise = [comp]
        else:
            warn_list.append("mixedlm_fallback_to_bio_replicate_mean")
            guard_label = "bio_replicate_mean"

    if not primary_test:
        if design == "two_way" and "factor_a" in work_df.columns and "factor_b" in work_df.columns and len(group_order) >= 2:
            primary_test, omnibus, pairwise = _run_two_way(work_df, group_order, groups_map, assumptions)
        elif design == "ordinal":
            if len(group_order) == 2:
                primary_test, comp = _compare_two_groups(group_order[0], group_order[1], groups_map[group_order[0]], groups_map[group_order[1]], assumptions, force_nonparametric=True)
                pairwise = [comp]
            elif len(group_order) >= 3:
                primary_test, omnibus, pairwise = _compare_multi_groups(group_order, groups_map, assumptions, force_nonparametric=True)
            else:
                primary_test = "Descriptive summary only (single group)"
        elif design == "paired" and len(group_order) == 2:
            g1, g2 = group_order[0], group_order[1]
            s1 = work_df.loc[work_df["group"] == g1, ["bio_replicate_id", "metric"]].groupby("bio_replicate_id", as_index=False)["metric"].mean()
            s2 = work_df.loc[work_df["group"] == g2, ["bio_replicate_id", "metric"]].groupby("bio_replicate_id", as_index=False)["metric"].mean()
            merged = s1.merge(s2, on="bio_replicate_id", how="inner", suffixes=("_1", "_2"))
            if len(merged) < max(len(s1), len(s2)):
                warn_list.append("unmatched_paired_replicates_excluded")
            primary_test, comp = _compare_two_groups(
                g1, g2,
                merged["metric_1"].to_numpy(dtype=float),
                merged["metric_2"].to_numpy(dtype=float),
                assumptions,
                paired=True,
            )
            pairwise = [comp]
        elif len(group_order) == 2:
            primary_test, comp = _compare_two_groups(group_order[0], group_order[1], groups_map[group_order[0]], groups_map[group_order[1]], assumptions)
            pairwise = [comp]
        elif len(group_order) >= 3:
            primary_test, omnibus, pairwise = _compare_multi_groups(group_order, groups_map, assumptions)
        else:
            primary_test = "Descriptive summary only (single group)"

    return {
        "design": design,
        "observation_unit": obs_unit,
        "pseudoreplication_guard": guard_label,
        "primary_test": primary_test,
        "group_order": group_order,
        "group_summaries": group_summaries,
        "assumptions": {
            "shapiro_p": assumptions["shapiro_p"],
            "levene_p": assumptions["levene_p"],
            "assume_normal": assumptions["assume_normal"],
            "assume_equal_var": assumptions["assume_equal_var"],
        },
        "omnibus": omnibus,
        "pairwise": pairwise,
        "warnings": warn_list,
        "bio_replicate_values": work_df[["group", "bio_replicate_id", "metric"]].to_dict(orient="records"),
    }, work_df


def _aggregate_mif_composition(df: pd.DataFrame, ds_cfg: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aggregate QuPath per-cell detections into per-sample phenotype % and cells/mm2."""
    class_col = "class" if "class" in df.columns else ds_cfg.get("class_column", "Class")
    work = df.copy()
    if "bio_replicate_id" not in work.columns:
        work["bio_replicate_id"] = work["source_image"] if "source_image" in work.columns else "S1"

    # Use ONE consistent global target_class across all samples (never mix per-sample top classes)
    target_class = str(ds_cfg.get("target_class", "")).strip()
    if not target_class and class_col in work.columns and not work[class_col].dropna().empty:
        target_class = str(work[class_col].astype(str).value_counts().index[0])

    rows = []
    composition_rows = []
    for (grp, bid), sub in work.groupby(["group", "bio_replicate_id"]):
        total = len(sub)
        counts = sub[class_col].astype(str).value_counts().to_dict()
        roi_area: float | None = None
        if "roi_area" in sub.columns:
            if "source_image" in sub.columns:
                per_img = sub.groupby("source_image")["roi_area"].first()
                valid_areas = pd.to_numeric(per_img, errors="coerce").dropna()
                roi_area = float(valid_areas.sum()) if not valid_areas.empty else None
            else:
                valid_areas = pd.to_numeric(sub["roi_area"], errors="coerce").dropna()
                roi_area = float(valid_areas.iloc[0]) if not valid_areas.empty else None
        pct_map = {k: 100.0 * v / total for k, v in counts.items()} if total > 0 else {}
        t_cnt = counts.get(target_class, 0)
        pct_val = 100.0 * t_cnt / total if total > 0 else 0.0
        dens_val = (float(t_cnt) / roi_area) if (roi_area and roi_area > 0) else None
        composition_rows.append({
            "group": str(grp),
            "bio_replicate_id": str(bid),
            "total_cells": total,
            "target_class_count": int(t_cnt),
            "roi_area": roi_area,
            "density_cells_per_mm2": dens_val,
            "phenotype_pct": pct_map,
        })
        rows.append({
            "group": str(grp),
            "bio_replicate_id": str(bid),
            "metric": pct_val,
            "density_cells_per_mm2": dens_val if dens_val is not None else float("nan"),
            "total_cells": total,
        })
    return pd.DataFrame(rows), {"target_class": target_class, "samples": composition_rows}


def _build_methods_snippet(summary: dict[str, Any]) -> str:
    if summary["status"] == "qualitative_only":
        return (
            "# Statistical Methods\n\n"
            "Representative microscopy and color-deconvolved panels are presented qualitatively "
            "without inferential hypothesis testing (Form 4).\n"
        )
    lines = ["# Statistical Methods", ""]
    lines.append(
        "Quantitative staining data were analyzed using Python (SciPy and Statsmodels). "
        "Normality and homogeneity of variance were assessed with Shapiro-Wilk and Brown-Forsythe/Levene tests, respectively. "
        "Biological replicates (individual animals, patients, or independent specimens) served as the statistical unit to avoid pseudoreplication."
    )
    lines.append("")
    for ds_id, ds in summary["datasets"].items():
        guard = ds.get("pseudoreplication_guard", "sample_level")
        test_desc = ds.get("primary_test", "descriptive summary")
        ns = sorted({v["n_bio_replicates"] for v in ds.get("group_summaries", {}).values()}) if ds.get("group_summaries") else []
        n_txt = f"n = {'-'.join(map(str, [ns[0], ns[-1]])) if len(ns) > 1 else ns[0]} biological replicates per group" if ns else ""
        lines.append(f"- **{ds_id}**: {test_desc} ({n_txt}; nesting guard: `{guard}`).")
    lines.append("")
    lines.append("Two-sided P < 0.05 was considered statistically significant (*P < 0.05, **P < 0.01, ***P < 0.001, ****P < 0.0001).")
    return "\n".join(lines) + "\n"


def run_statistics(manifest_path: Path, out_dir: Path) -> dict[str, Any]:
    """Run statistical tests for all datasets in manifest and write summary artifacts."""
    mpath = Path(manifest_path).resolve()
    manifest = load_manifest(mpath)
    base_dir = Path(manifest["_base_dir"])
    form = str(manifest.get("form", "form2")).strip().lower()
    stain_rule = STAIN_RULES.get(manifest.get("stain_key", ""), {})

    odir = Path(out_dir)
    odir.mkdir(parents=True, exist_ok=True)

    if form == "form4" or not manifest.get("datasets"):
        summary = {
            "status": "qualitative_only" if form == "form4" else "no_datasets",
            "project": manifest.get("project", "untitled"),
            "stain_key": manifest.get("stain_key", "unknown"),
            "form": form,
            "datasets": {},
        }
        (odir / "stats_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        (odir / "stats_table.csv").write_text("dataset,group1,group2,test,p_value,p_label,stars\n", encoding="utf-8")
        (odir / "methods_stats_snippet.md").write_text(_build_methods_snippet(summary), encoding="utf-8")
        return summary

    results: dict[str, Any] = {}
    csv_rows: list[dict[str, Any]] = []

    for ds in manifest.get("datasets") or []:
        ds_id = str(ds.get("id", "dataset"))
        ds_path = resolve_path(ds["path"], base_dir)
        df_raw = load_table(ds_path)
        df, _ = resolve_columns(df_raw, manifest, ds)
        df = extract_metadata_from_source(df, ds, base_dir=base_dir)
        design = str(ds.get("design", "auto")).lower()

        if design == "mif_composition":
            agg_df, comp_meta = _aggregate_mif_composition(df, ds)
            ds_copy = dict(ds)
            ds_copy["design"] = "auto"
            ds_copy["observation_unit"] = "sample"
            ds_res, _ = _analyze_single_metric_df(agg_df, ds_copy, "metric", stain_rule)
            ds_res["mif_composition"] = comp_meta
            results[ds_id] = ds_res
        else:
            ds_res, _ = _analyze_single_metric_df(df, ds, "metric", stain_rule)
            results[ds_id] = ds_res

            # Dual-metric (Form 5): also compute normalized 100 * metric / denominator
            dual_metric = bool(ds.get("dual_metric") or (form == "form5" and stain_rule.get("requires_denominator_for_dual")))
            if dual_metric and "denominator" in df.columns:
                df_norm = df.copy()
                df_norm["normalized_metric"] = 100.0 * df_norm["metric"] / df_norm["denominator"].replace(0, np.nan)
                norm_id = f"{ds_id}_normalized"
                norm_res, _ = _analyze_single_metric_df(df_norm, ds, "normalized_metric", stain_rule)
                norm_res["derived_from"] = ds_id
                results[norm_id] = norm_res

    for ds_id, ds_res in results.items():
        for comp in ds_res.get("pairwise") or []:
            csv_rows.append({
                "dataset": ds_id,
                "group1": comp.get("group1"),
                "group2": comp.get("group2"),
                "test": comp.get("test"),
                "p_value": comp.get("p_value"),
                "p_label": comp.get("p_label"),
                "stars": comp.get("stars"),
            })

    summary = {
        "status": "ok",
        "project": manifest.get("project", "untitled"),
        "stain_key": manifest.get("stain_key", "unknown"),
        "form": form,
        "datasets": results,
    }
    (odir / "stats_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame(csv_rows, columns=["dataset", "group1", "group2", "test", "p_value", "p_label", "stars"]).to_csv(
        odir / "stats_table.csv", index=False
    )
    (odir / "methods_stats_snippet.md").write_text(_build_methods_snippet(summary), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Automated statistical analysis engine for staining results.")
    parser.add_argument("--manifest", required=True, type=Path, help="Path to staining_manifest.yaml or .json")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output directory for stats_summary.json, stats_table.csv, and methods snippet")
    args = parser.parse_args(argv)
    try:
        summary = run_statistics(args.manifest, args.out_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"status": summary["status"], "datasets": list(summary["datasets"].keys())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
