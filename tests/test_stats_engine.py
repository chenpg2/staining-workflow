import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/skills/staining-analysis-presentation/scripts"))

from run_stats import format_p_value, p_to_stars, run_statistics


def test_nested_wga_prevents_pseudoreplication(tmp_path):
    rng = np.random.default_rng(42)
    rows = []
    for grp, mean in [("Sham", 220.0), ("TAC", 380.0)]:
        for m in range(4):
            bio_id = f"{grp}_M{m+1}"
            animal_shift = rng.normal(0, 12.0)
            for c in range(50):
                rows.append({"group": grp, "bio_replicate_id": bio_id, "cell_area": mean + animal_shift + rng.normal(0, 20.0)})
    csv_path = tmp_path / "wga.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "wga", "stain": "wga", "form": "form3",
        "datasets": [{"id": "wga_area", "path": str(csv_path), "metric_column": "cell_area", "observation_unit": "cell", "nested_model": "bio_replicate_mean"}],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    ds = summary["datasets"]["wga_area"]
    assert ds["group_summaries"]["Sham"]["n_bio_replicates"] == 4
    assert ds["group_summaries"]["Sham"]["n_observations"] == 200
    assert ds["pairwise"][0]["p_value"] < 0.01
    assert ds["pseudoreplication_guard"] == "bio_replicate_mean"


def test_two_way_anova_and_dual_metric_and_zero_variance_guard(tmp_path):
    rows = []
    data = {
        ("Sham", "Vector"): [0.0, 0.0, 0.0, 0.0],
        ("Sham", "Drug"): [0.0, 0.0, 0.0, 0.0],
        ("TAC", "Vector"): [12.1, 13.4, 11.8, 14.0],
        ("TAC", "Drug"): [4.2, 5.1, 3.8, 4.9],
    }
    i = 1
    for (fa, fb), vals in data.items():
        for v in vals:
            rows.append({"group": f"{fa}+{fb}", "factor_a": fa, "factor_b": fb, "bio_replicate_id": f"M{i}", "fibrosis_mm2": v, "heart_mm2": 100.0})
            i += 1
    csv_path = tmp_path / "masson.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "dual", "stain": "masson", "form": "form5",
        "datasets": [
            {"id": "fibrosis", "path": str(csv_path), "metric_column": "fibrosis_mm2", "denominator_column": "heart_mm2", "dual_metric": True, "design": "two_way", "factor_a": "factor_a", "factor_b": "factor_b"}
        ],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    assert "fibrosis" in summary["datasets"]
    assert "fibrosis_normalized" in summary["datasets"]
    ds = summary["datasets"]["fibrosis"]
    assert all(np.isfinite(p["p_value"]) for p in ds["pairwise"])
    assert "zero_variance_group_detected" in ds["warnings"]
    assert (tmp_path / "out/methods_stats_snippet.md").exists()


def test_form4_qualitative_outputs_no_fabricated_stats(tmp_path):
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({"project": "cell_iron", "stain": "prussian_blue", "form": "form4"}))
    summary = run_statistics(mpath, tmp_path / "out")
    assert summary["status"] == "qualitative_only"
    assert summary["datasets"] == {}


def test_form8_qupath_detection_aggregation_and_correlation(tmp_path):
    rows = []
    for s_idx, (grp, cd8_n) in enumerate([("Ctrl", 20), ("Ctrl", 25), ("Ctrl", 22), ("Treat", 60), ("Treat", 65), ("Treat", 58)]):
        img = f"S{s_idx+1}.svs"
        for _ in range(cd8_n):
            rows.append({"Image": img, "group": grp, "bio_replicate_id": f"P{s_idx+1}", "Class": "CD8+", "roi_area_mm2": 2.0})
        for _ in range(100 - cd8_n):
            rows.append({"Image": img, "group": grp, "bio_replicate_id": f"P{s_idx+1}", "Class": "Tumor", "roi_area_mm2": 2.0})
    csv_path = tmp_path / "detections.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "mif", "stain": "mif", "form": "form8",
        "datasets": [{"id": "cd8", "path": str(csv_path), "design": "mif_composition", "class_column": "Class", "target_class": "CD8+", "roi_area_column": "roi_area_mm2"}],
    }))
    summary = run_statistics(mpath, tmp_path / "out")
    ds = summary["datasets"]["cd8"]
    assert ds["group_summaries"]["Treat"]["mean"] == pytest.approx(61.0, abs=0.2)
    assert ds["pairwise"][0]["p_value"] < 0.01
    assert format_p_value(0.0002) == "P < 0.001"
    assert p_to_stars(0.004) == "**"
