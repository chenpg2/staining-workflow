import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/skills/staining-analysis-presentation/scripts"))
sys.path.insert(0, str(ROOT / "tests/fixtures"))

from builders import make_rgb_tile, make_geojson_roi
from run_stats import run_statistics
from compose_figure import compose_figure


def test_compose_form5_nature_timeline_and_dual_metric_with_geojson(tmp_path):
    img_ctrl = tmp_path / "ctrl.png"
    img_ko = tmp_path / "ko.png"
    make_rgb_tile(img_ctrl, size=(300, 200), bg=(220, 180, 200))
    make_rgb_tile(img_ko, size=(240, 240), bg=(220, 180, 200), rgba=True)
    roi_path = tmp_path / "lesion.geojson"
    make_geojson_roi(roi_path, [[1100, 580], [1300, 580], [1300, 740], [1100, 740], [1100, 580]])

    csv_path = tmp_path / "masson.csv"
    pd.DataFrame({
        "group": ["Control"] * 4 + ["Cpt1b_iKO"] * 4,
        "bio_replicate_id": [f"M{i}" for i in range(8)],
        "fibrotic_mm2": [2.4, 2.8, 2.1, 2.5, 0.9, 1.1, 0.8, 1.0],
        "heart_mm2": [10.0, 10.5, 9.8, 10.2, 10.1, 9.9, 10.3, 10.0],
    }).to_csv(csv_path, index=False)

    manifest = {
        "project": "nature_masson_demo", "stain": "masson", "form": "form5", "journal_preset": "nature",
        "timeline": {"unit": "days", "events": [{"t": 0, "label": "I-R"}, {"t": 10, "label": "TAM"}, {"t": 31, "label": "Analysis"}]},
        "datasets": [{"id": "fibrosis", "path": str(csv_path), "metric_column": "fibrotic_mm2", "denominator_column": "heart_mm2", "dual_metric": True, "ylabel": "Total fibrotic area (mm²)", "normalized_ylabel": "Fibrotic area / heart size (%)"}],
        "images": [
            {"id": "i1", "group": "Control", "stain": "Masson", "path": str(img_ctrl), "calibration_mode": "macro", "mm_per_px": 0.01, "bar_length": 1.0, "roi_geojson": str(roi_path), "crop_origin": [1000, 500], "downsample": 2.0, "arrows": [{"xy": [80, 70], "xytext": [40, 30], "color": "black"}]},
            {"id": "i2", "group": "Cpt1b_iKO", "stain": "Masson", "path": str(img_ko), "calibration_mode": "macro", "mm_per_px": 0.01, "bar_length": 1.0},
        ],
    }
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    stats_dir = tmp_path / "stats"
    out_dir = tmp_path / "fig"
    run_statistics(mpath, stats_dir)
    result = compose_figure(mpath, stats_dir, out_dir)
    assert (out_dir / "figure_composite.pdf").exists()
    assert (out_dir / "figure_composite.svg").exists()
    assert (out_dir / "figure_composite.png").exists()
    assert (out_dir / "panels/img_grid.pdf").exists()
    assert (out_dir / "panels/stat_fibrosis.svg").exists()
    assert (out_dir / "panels/stat_fibrosis_normalized.svg").exists()
    assert result["roi_overlays_drawn"] == 1


def test_compose_form4_deconvolution_and_radiance_colorbar(tmp_path):
    tiles = []
    for name in ["inset", "low", "ch1", "ch2", "ch3", "ivis"]:
        p = tmp_path / f"{name}.png"
        make_rgb_tile(p, size=(160, 160), bg=(20, 20, 30))
        tiles.append(p)
    manifest = {
        "project": "cell_prussian", "stain": "prussian_blue", "form": "form4", "journal_preset": "cell",
        "images": [
            {"id": "normal_low", "row_label": "Normal", "panel_role": "low_mag", "path": str(tiles[1]), "inset_path": str(tiles[0]), "calibration_mode": "microscopy", "um_per_px": 1.0, "bar_length": 50,
             "channels": [{"label": "Channel 1 (Prussian blue)", "path": str(tiles[2])}, {"label": "Channel 2 (Nuclear fast red)", "path": str(tiles[3])}, {"label": "Channel 3 (RBCs)", "path": str(tiles[4])}]},
        ],
    }
    mpath = tmp_path / "m4.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    out_dir = tmp_path / "fig4"
    result = compose_figure(mpath, None, out_dir)
    assert (out_dir / "figure_composite.pdf").exists()
    assert result["stat_panels_drawn"] == 0

    # Also test Scale-3 IVIS radiance colorbar rendering
    m_ivis = tmp_path / "m_ivis.yaml"
    m_ivis.write_text(yaml.safe_dump({
        "project": "ivis_demo", "stain": "luciferin_luc", "form": "form4",
        "images": [
            {"id": "m1", "group": "Ctrl", "stain": "IVIS", "path": str(tiles[5]), "calibration_mode": "radiance", "radiance_min": 1e5, "radiance_max": 1e8, "radiance_unit": "p/s/cm²/sr"},
        ],
    }))
    res_ivis = compose_figure(m_ivis, None, tmp_path / "fig_ivis")
    assert res_ivis["radiance_colorbar_drawn"] is True
    assert (tmp_path / "fig_ivis/figure_composite.svg").exists()
