"""Regression tests pinning every Critical and Important finding from Whole-Branch Review."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import tifffile
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugin/skills/staining-analysis-presentation/scripts"
DOCS_DIR = ROOT / "plugin/skills/staining-analysis-presentation/references"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(ROOT / "tests/fixtures"))

from builders import make_geojson_roi, make_rgb_tile
from common import (
    load_table,
    normalize_stain_key,
    resolve_columns,
)
from compose_figure import compose_figure
from generate_captions import generate_captions
from plot_stats import add_significance_brackets, render_all_stat_panels, render_stat_panel
from run_stats import format_p_value, p_to_stars, run_statistics
from validate_inputs import inspect_image_tile, validate_manifest


def test_c1_8bit_minisblack_3ch_and_4ch_stacks_rejected_by_1a_gate(tmp_path):
    stack3 = tmp_path / "fluor_3ch_u8.tif"
    stack4 = tmp_path / "fluor_4ch_u8.tif"
    rgb_planar = tmp_path / "rgb_planar_u8.tif"
    tifffile.imwrite(stack3, np.zeros((3, 64, 64), dtype=np.uint8), photometric="minisblack")
    tifffile.imwrite(stack4, np.zeros((4, 64, 64), dtype=np.uint8), photometric="minisblack")
    tifffile.imwrite(rgb_planar, np.zeros((3, 64, 64), dtype=np.uint8), photometric="rgb", planarconfig="separate")

    assert inspect_image_tile(stack3)["is_rgb_8bit"] is False
    assert inspect_image_tile(stack4)["is_rgb_8bit"] is False
    assert inspect_image_tile(rgb_planar)["is_rgb_8bit"] is True

    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "c1", "stain": "wga", "form": "form4",
        "images": [{"id": "s4", "group": "Ctrl", "stain": "wga", "path": str(stack4), "calibration_mode": "microscopy", "um_per_px": 0.5}],
    }))
    res = validate_manifest(mpath)
    assert res["status"] == "NEEDS_BACKFILL"
    assert any(t["gap_type"] == "raw_unrendered_image_needs_lut_lock" for t in res["backfill_tickets"])


def test_c2_uncalibrated_72dpi_rgb_tiff_does_not_fabricate_scale_bar(tmp_path):
    dpi72 = tmp_path / "print_72dpi.tif"
    arr = np.full((64, 64, 3), 200, dtype=np.uint8)
    tifffile.imwrite(dpi72, arr, photometric="rgb", resolution=(72.0, 72.0), resolutionunit="INCH")
    info = inspect_image_tile(dpi72)
    assert info["is_rgb_8bit"] is True
    assert info["tiff_um_per_px"] is None

    # Explicit ImageJ micron calibration MUST still be parsed
    ij_cal = tmp_path / "ij_calibrated.tif"
    tifffile.imwrite(ij_cal, arr, photometric="rgb", imagej=True, resolution=(2.0, 2.0), metadata={"unit": "um"})
    info_ij = inspect_image_tile(ij_cal)
    assert info_ij["tiff_um_per_px"] == pytest.approx(0.5, rel=1e-3)

    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "c2", "stain": "he", "form": "form4",
        "images": [{"id": "d72", "group": "Ctrl", "stain": "he", "path": str(dpi72), "calibration_mode": "microscopy"}],
    }))
    res = validate_manifest(mpath)
    assert res["status"] == "NEEDS_BACKFILL"
    assert any(t["gap_type"] == "missing_scale_calibration" for t in res["backfill_tickets"])


def test_c3_mixedlm_not_falsely_claimed_on_multigroup_dataset(tmp_path):
    rng = np.random.default_rng(1)
    rows = []
    for grp, mu in [("G1", 10), ("G2", 15), ("G3", 25), ("G4", 30)]:
        for m in range(4):
            for _ in range(15):
                rows.append({"group": grp, "bio_replicate_id": f"{grp}_M{m}", "val": mu + rng.normal(0, 1.5)})
    csv_p = tmp_path / "d.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "c3", "stain": "wga", "form": "form3",
        "datasets": [{"id": "wga4", "path": str(csv_p), "metric_column": "val", "observation_unit": "cell", "nested_model": "mixedlm"}],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    ds = summary["datasets"]["wga4"]
    assert ds["pseudoreplication_guard"] == "bio_replicate_mean"
    assert "mixedlm_fallback_to_bio_replicate_mean" in ds["warnings"]


def test_c4_paired_design_joins_by_bio_replicate_id_and_tests_differences(tmp_path):
    # Shuffled subject order + unmatched subjects M4 and M5
    rows = [
        {"group": "Pre", "bio_replicate_id": "M1", "val": 10.0},
        {"group": "Pre", "bio_replicate_id": "M2", "val": 20.0},
        {"group": "Pre", "bio_replicate_id": "M3", "val": 30.0},
        {"group": "Pre", "bio_replicate_id": "M4", "val": 40.0},
        {"group": "Pre", "bio_replicate_id": "M6", "val": 50.0},
        {"group": "Post", "bio_replicate_id": "M3", "val": 40.2},
        {"group": "Post", "bio_replicate_id": "M1", "val": 19.9},
        {"group": "Post", "bio_replicate_id": "M6", "val": 60.1},
        {"group": "Post", "bio_replicate_id": "M2", "val": 30.0},
        {"group": "Post", "bio_replicate_id": "M5", "val": 99.0},
    ]
    csv_p = tmp_path / "paired.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "c4", "stain": "ihc_dab", "form": "form2",
        "datasets": [{"id": "p1", "path": str(csv_p), "metric_column": "val", "design": "paired", "group_order": ["Pre", "Post"]}],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    ds = summary["datasets"]["p1"]
    assert ds["pairwise"][0]["p_value"] < 0.001
    assert any("unmatched" in w for w in ds["warnings"])


def test_c5_form8_correlation_works_end_to_end_validate_stats_plot_captions(tmp_path):
    csv_p = tmp_path / "corr.csv"
    pd.DataFrame({
        "bio_replicate_id": [f"P{i}" for i in range(1, 11)],
        "cd8_density": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
        "pdl1_hscore": [12, 25, 29, 44, 52, 58, 73, 81, 88, 99],
    }).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "c5", "stain": "mif", "form": "form8",
        "datasets": [{
            "id": "cd8_pdl1", "path": str(csv_p), "design": "correlation",
            "x_column": "cd8_density", "y_column": "pdl1_hscore",
            "xlabel": "CD8 density", "ylabel": "PD-L1 H-score",
        }],
    }))
    val = validate_manifest(mpath)
    assert val["status"] == "READY", val["backfill_tickets"]

    stats_dir = tmp_path / "stats"
    summary = run_statistics(mpath, stats_dir)
    corr = summary["datasets"]["cd8_pdl1"]["correlation"]
    assert corr["r"] > 0.95 and corr["p_value"] < 0.001

    written = render_all_stat_panels(mpath, stats_dir, tmp_path / "plots")
    assert any(p.suffix == ".svg" for p in written)

    cap_md = generate_captions(mpath, stats_dir / "stats_summary.json", tmp_path / "cap")
    txt = cap_md.read_text(encoding="utf-8")
    assert "all pairwise comparisons non-significant" not in txt
    assert "仅描述性汇总" not in txt
    assert f"r = {corr['r']:.2f}" in txt or f"r = {corr['r']:.3f}" in txt
    assert corr["p_label"] in txt


def test_c6_normalize_stain_key_word_boundaries_prevent_dhe_misclassification():
    assert normalize_stain_key("DHE (Superoxide)") == "dhe"
    assert normalize_stain_key("DHE staining") == "dhe"
    assert normalize_stain_key("HER2 IHC") == "ihc_dab"
    assert normalize_stain_key("Cleaved Caspase-3") != "pas"


def test_i1_exact_p_brackets_do_not_overlap_on_small_panel():
    fig, ax = plt.subplots(figsize=(2.7, 2.8))
    ax.bar([0, 1, 2, 3], [10, 25, 12, 35])
    ax.set_ylim(0, 40)
    comps = [
        {"group1": "A", "group2": "B", "p_value": 0.001, "stars": "***", "p_label": "P = 0.001"},
        {"group1": "B", "group2": "C", "p_value": 0.008, "stars": "**", "p_label": "P = 0.008"},
        {"group1": "A", "group2": "C", "p_value": 0.02, "stars": "*", "p_label": "P = 0.020"},
        {"group1": "A", "group2": "D", "p_value": 0.0001, "stars": "****", "p_label": "P < 0.0001"},
        {"group1": "B", "group2": "D", "p_value": 0.004, "stars": "**", "p_label": "P = 0.004"},
        {"group1": "C", "group2": "D", "p_value": 0.0005, "stars": "***", "p_label": "P < 0.001"},
    ]
    add_significance_brackets(ax, {"A": 0, "B": 1, "C": 2, "D": 3}, comps, p_style="exact")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bboxes = [t.get_window_extent(renderer=renderer) for t in ax.texts]
    for i in range(len(bboxes)):
        for j in range(i + 1, len(bboxes)):
            assert not bboxes[i].overlaps(bboxes[j]), f"Label {i} overlaps label {j}"
    # Check no text overlaps any bracket line above it
    for txt, tb in zip(ax.texts, bboxes):
        for line in ax.lines:
            lbb = line.get_window_extent(renderer=renderer)
            if lbb.y0 > tb.y0:
                assert not tb.overlaps(lbb), f"Text '{txt.get_text()}' overlaps bracket above it"
    plt.close(fig)


def test_i2_out_of_bounds_geojson_preserves_tile_limits(tmp_path):
    tile = tmp_path / "t.png"
    make_rgb_tile(tile, size=(200, 200))
    roi = tmp_path / "oob.geojson"
    make_geojson_roi(roi, [[50, 50], [350, 50], [350, 250], [50, 250], [50, 50]])
    from compose_figure import _decorate_tile_axes
    fig, ax = plt.subplots()
    _decorate_tile_axes(ax, {"path": str(tile), "calibration_mode": "none", "roi_geojson": str(roi)}, tmp_path)
    assert ax.get_xlim() == pytest.approx((-0.5, 199.5))
    assert ax.get_ylim() == pytest.approx((199.5, -0.5))
    plt.close(fig)


def test_i3_explicit_observation_unit_sample_does_not_loop_backfill_for_25_rows(tmp_path):
    rows = [{"group": "A", "val": float(i)} for i in range(25)] + [{"group": "B", "val": float(i + 50)} for i in range(25)]
    csv_p = tmp_path / "cohort.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i3", "stain": "he", "form": "form2",
        "datasets": [{"id": "d1", "path": str(csv_p), "metric_column": "val", "observation_unit": "sample"}],
    }))
    res = validate_manifest(mpath)
    assert res["status"] == "READY"


def test_i4_mismatched_or_inverted_radiance_bounds_blocked(tmp_path):
    t1, t2 = tmp_path / "i1.png", tmp_path / "i2.png"
    make_rgb_tile(t1)
    make_rgb_tile(t2)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i4", "stain": "luciferin_luc", "form": "form4",
        "images": [
            {"id": "a", "group": "Ctrl", "stain": "IVIS", "path": str(t1), "calibration_mode": "radiance", "radiance_min": 1e5, "radiance_max": 1e8, "radiance_unit": "p/s/cm2/sr"},
            {"id": "b", "group": "Treat", "stain": "IVIS", "path": str(t2), "calibration_mode": "radiance", "radiance_min": 1e4, "radiance_max": 1e7, "radiance_unit": "p/s/cm2/sr"},
        ],
    }))
    res = validate_manifest(mpath)
    assert res["status"] == "NEEDS_BACKFILL"
    assert any("radiance" in t["gap_type"] for t in res["backfill_tickets"])


def test_i5_stale_backfill_tickets_removed_when_revalidation_passes(tmp_path):
    t1 = tmp_path / "ok.png"
    make_rgb_tile(t1)
    mpath = tmp_path / "m.yaml"
    out_dir = tmp_path / "out"
    mpath.write_text(yaml.safe_dump({"project": "i5", "stain": "he", "form": "form4", "images": [{"id": "a", "group": "G1", "stain": "he", "path": str(t1), "calibration_mode": "microscopy"}]}))
    assert validate_manifest(mpath, out_dir=out_dir)["status"] == "NEEDS_BACKFILL"
    assert (out_dir / "backfill_tickets.json").exists()

    mpath.write_text(yaml.safe_dump({"project": "i5", "stain": "he", "form": "form4", "images": [{"id": "a", "group": "G1", "stain": "he", "path": str(t1), "calibration_mode": "microscopy", "um_per_px": 0.5}]}))
    assert validate_manifest(mpath, out_dir=out_dir)["status"] == "READY"
    assert not (out_dir / "backfill_tickets.json").exists()


def test_i6_explicit_missing_metric_column_does_not_silently_fallback(tmp_path):
    csv_p = tmp_path / "fiji.csv"
    csv_p.write_text("Label,group,bio_replicate_id,Area\nA.tif,Ctrl,M1,100\nB.tif,Treat,M2,200\n")
    df = load_table(csv_p)
    resolved, _ = resolve_columns(df, {"stain": "masson"}, {"metric_column": "typ0_missing_metric"})
    assert "metric" not in resolved.columns


def test_i7_heteroscedastic_multigroup_uses_welch_anova(tmp_path):
    rng = np.random.default_rng(11)
    rows = []
    for grp, mu, sd in [("G1", 10.0, 0.2), ("G2", 20.0, 0.2), ("G3", 50.0, 15.0)]:
        for i in range(10):
            rows.append({"group": grp, "bio_replicate_id": f"{grp}_{i}", "val": mu + rng.normal(0, sd)})
    csv_p = tmp_path / "het.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({"project": "i7", "stain": "he", "form": "form1", "datasets": [{"id": "h1", "path": str(csv_p), "metric_column": "val"}]}))
    summary = run_statistics(mpath, tmp_path / "out")
    assert summary["datasets"]["h1"]["omnibus"]["test"] == "Welch's one-way ANOVA"


def test_i8_mif_composition_global_target_class_and_density_persisted(tmp_path):
    rows = []
    # P1 (Ctrl): 60 CD8+, 40 Tumor; P2 (Ctrl): 40 CD8+, 60 Tumor; P3 (Ctrl): 55 CD8+, 45 Tumor
    # P4..P6 (Treat): 80 CD8+, 20 Tumor
    specs = [("Ctrl", "P1", 60), ("Ctrl", "P2", 40), ("Ctrl", "P3", 55), ("Treat", "P4", 80), ("Treat", "P5", 82), ("Treat", "P6", 78)]
    for grp, pid, cd8_n in specs:
        for _ in range(cd8_n):
            rows.append({"Image": f"{pid}.svs", "group": grp, "bio_replicate_id": pid, "Class": "CD8+", "roi_area_mm2": 2.0})
        for _ in range(100 - cd8_n):
            rows.append({"Image": f"{pid}.svs", "group": grp, "bio_replicate_id": pid, "Class": "Tumor", "roi_area_mm2": 2.0})
    csv_p = tmp_path / "det.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i8", "stain": "mif", "form": "form8",
        "datasets": [{"id": "mif1", "path": str(csv_p), "design": "mif_composition", "class_column": "Class", "roi_area_column": "roi_area_mm2"}],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    ds = summary["datasets"]["mif1"]
    assert ds["mif_composition"]["target_class"] == "CD8+"
    assert ds["group_summaries"]["Ctrl"]["mean"] == pytest.approx(51.67, abs=0.2)
    assert ds["mif_composition"]["samples"][0]["density_cells_per_mm2"] == pytest.approx(30.0)


def test_i9_empty_group_in_group_order_does_not_crash(tmp_path):
    csv_p = tmp_path / "g.csv"
    pd.DataFrame({"group": ["Control"] * 4 + ["KO"] * 4, "bio_replicate_id": [f"M{i}" for i in range(8)], "val": [1, 2, 3, 2, 8, 9, 10, 9]}).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i9", "stain": "masson", "form": "form2",
        "datasets": [{"id": "d1", "path": str(csv_p), "metric_column": "val", "group_order": ["Control", "Cpt1b_iKO"]}],
    }))
    val = validate_manifest(mpath)
    assert val["status"] == "NEEDS_BACKFILL"
    summary = run_statistics(mpath, tmp_path / "out")
    assert "d1" in summary["datasets"]


def test_i10_longitudinal_aggregates_duplicates_sorts_numeric_and_renders_captions(tmp_path):
    rows = []
    for grp, mult in [("Ctrl", 1.0), ("Low", 0.6), ("High", 0.25)]:
        for m in range(3):
            for tp in ["0", "2", "10"]:
                for rep in range(2):  # duplicate technical measurements per timepoint
                    rows.append({"group": grp, "bio_replicate_id": f"{grp}_M{m}", "timepoint": tp, "flux": (10.0 + float(tp) * 5.0 * mult) + rep * 0.1 + m * 0.2})
    csv_p = tmp_path / "long.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i10", "stain": "luciferin_luc", "form": "form6",
        "datasets": [{"id": "flux", "path": str(csv_p), "metric_column": "flux", "design": "longitudinal", "timepoint": "timepoint"}],
    }))
    stats_dir = tmp_path / "stats"
    summary = run_statistics(mpath, stats_dir)
    ds = summary["datasets"]["flux"]
    assert ds["timepoints"] == [0.0, 2.0, 10.0]
    assert len(ds["pairwise"]) == 3  # 3-group AUC pairwise comparisons

    cap_txt = generate_captions(mpath, stats_dir / "stats_summary.json", tmp_path / "cap").read_text(encoding="utf-8")
    assert "group values of ." not in cap_txt
    assert "AUC" in cap_txt or "timepoint" in cap_txt.lower()


def test_i11_bar_ylim_handles_small_and_negative_values():
    from common import get_journal_style
    style = get_journal_style("nature")
    small_stats = {
        "group_order": ["A", "B"],
        "group_summaries": {"A": {"mean": 0.03, "sd": 0.01}, "B": {"mean": 0.07, "sd": 0.01}},
        "bio_replicate_values": [{"group": "A", "metric": 0.02}, {"group": "A", "metric": 0.04}, {"group": "B", "metric": 0.06}, {"group": "B", "metric": 0.08}],
        "pairwise": [],
    }
    fig1 = render_stat_panel({"plot_type": "bar_filled"}, small_stats, pd.DataFrame(), style)
    assert fig1.axes[0].get_ylim()[1] < 0.3
    plt.close(fig1)

    neg_stats = {
        "group_order": ["A", "B"],
        "group_summaries": {"A": {"mean": -2.0, "sd": 0.4}, "B": {"mean": 1.5, "sd": 0.3}},
        "bio_replicate_values": [{"group": "A", "metric": -2.5}, {"group": "A", "metric": -1.5}, {"group": "B", "metric": 1.2}, {"group": "B", "metric": 1.8}],
        "pairwise": [],
    }
    fig2 = render_stat_panel({"plot_type": "bar_filled"}, neg_stats, pd.DataFrame(), style)
    assert fig2.axes[0].get_ylim()[0] < -2.5
    plt.close(fig2)


def test_i12_and_i13_default_calibration_mode_and_duplicate_tiles(tmp_path):
    t1, t2 = tmp_path / "d0.png", tmp_path / "d14.png"
    make_rgb_tile(t1)
    make_rgb_tile(t2)
    mpath = tmp_path / "ivis.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "ivis_default_cal", "stain": "luciferin_luc", "form": "form4",
        # Deliberately omit calibration_mode -> should inherit 'radiance' from STAIN_RULES['luciferin_luc']
        # Deliberately share (stain='IVIS', group='Ctrl') with distinct ids -> both tiles must be drawn!
        "images": [
            {"id": "Ctrl_D0", "group": "Ctrl", "stain": "IVIS", "path": str(t1), "radiance_min": 1e5, "radiance_max": 1e8, "radiance_unit": "p/s/cm2/sr"},
            {"id": "Ctrl_D14", "group": "Ctrl", "stain": "IVIS", "path": str(t2), "radiance_min": 1e5, "radiance_max": 1e8, "radiance_unit": "p/s/cm2/sr"},
        ],
    }))
    assert validate_manifest(mpath)["status"] == "READY"
    res = compose_figure(mpath, None, tmp_path / "out")
    assert res["radiance_colorbar_drawn"] is True
    assert res["images_drawn"] == 2
    cap_txt = generate_captions(mpath, None, tmp_path / "cap").read_text(encoding="utf-8")
    assert "radiance" in cap_txt.lower()


def test_i14_stats_only_composite_normalizes_dual_metric(tmp_path):
    rows = []
    for grp, base in [("Ctrl", 2.0), ("KO", 0.9)]:
        for m in range(4):
            for c in range(10):
                rows.append({"group": grp, "bio_replicate_id": f"{grp}_{m}", "fib": base + 0.05 * c, "heart": 10.0})
    csv_p = tmp_path / "m.csv"
    pd.DataFrame(rows).to_csv(csv_p, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "i14", "stain": "masson", "form": "form5",
        "datasets": [{"id": "fib", "path": str(csv_p), "metric_column": "fib", "denominator_column": "heart", "dual_metric": True, "observation_unit": "cell", "plot_type": "violin_superplot"}],
    }))
    stats_dir = tmp_path / "stats"
    run_statistics(mpath, stats_dir)
    # Inspect the raw_df passed into render_stat_panel for fib_normalized via a spy or figure ylim check:
    # Normalized values are ~9..25%, raw values are ~0.9..2.5. If raw_df isn't normalized, violin draws at ~1..2.5 instead of ~9..25!
    from compose_figure import _prepare_dataset_frame
    manifest = yaml.safe_load(mpath.read_text())
    stats_data = json.loads((stats_dir / "stats_summary.json").read_text())
    cfg, norm_df = _prepare_dataset_frame(manifest, tmp_path, stats_data["datasets"]["fib_normalized"], "fib_normalized")
    assert norm_df["metric"].mean() > 10.0  # normalized % (~16%), NOT raw (~1.6)
    res = compose_figure(mpath, stats_dir, tmp_path / "fig")
    assert res["stat_panels_drawn"] == 2


def test_i15_docs_aliases_p_format_and_installer_safety(tmp_path):
    handoff = (DOCS_DIR / "handoff-and-backfill.md").read_text(encoding="utf-8")
    assert "export_measurement_table" in handoff

    df = pd.DataFrame({"Slice": ["S1"], "Cell: Area": [120.0], "Area um^2": [1000.0]})
    resolved, _ = resolve_columns(df, {"stain": "wga"}, {})
    assert "source_image" in resolved.columns
    assert "metric" in resolved.columns
    assert "denominator" in resolved.columns

    # Re-graded Minor #1: P-value formatting matches asterisk cutoffs
    assert format_p_value(7e-5) == "P < 0.0001"
    assert p_to_stars(7e-5) == "****"
    assert format_p_value(0.0499) != "P = 0.050"
    assert p_to_stars(0.0499) == "*"

    # Re-graded Minor #8: install_links.sh guards PLUGIN_SRC before rm -rf and avoids raw triple-quote interpolation
    sh_txt = (ROOT / "scripts/install_links.sh").read_text(encoding="utf-8")
    assert sh_txt.index("PLUGIN_SRC") < sh_txt.index('rm -rf "${PLUGIN_DST}"')
    assert "os.environ" in sh_txt
