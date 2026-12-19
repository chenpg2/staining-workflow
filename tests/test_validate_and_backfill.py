import json
import subprocess
import sys
from pathlib import Path
import numpy as np
import tifffile
import yaml
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugin/skills/staining-analysis-presentation/scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(ROOT / "tests/fixtures"))

from builders import make_rgb_tile, make_raw_16bit_tiff
from validate_inputs import inspect_image_tile, validate_manifest


def test_raw_16bit_and_multichannel_tiff_trigger_lut_backfill(tmp_path):
    raw_16 = tmp_path / "WGA_raw16.tif"
    make_raw_16bit_tiff(raw_16, shape=(128, 128), channels=1)
    stack_4c = tmp_path / "mIF_4ch.tif"
    make_raw_16bit_tiff(stack_4c, shape=(128, 128), channels=4)
    rgba_png = tmp_path / "qupath_rgba.png"
    make_rgb_tile(rgba_png, rgba=True)
    planar_rgb = tmp_path / "planar_rgb.tif"
    tifffile.imwrite(planar_rgb, np.zeros((3, 64, 64), dtype=np.uint8), photometric="rgb", planarconfig="separate")

    assert inspect_image_tile(raw_16)["is_rgb_8bit"] is False
    assert inspect_image_tile(stack_4c)["is_rgb_8bit"] is False
    assert inspect_image_tile(rgba_png)["is_rgb_8bit"] is True
    assert inspect_image_tile(planar_rgb)["is_rgb_8bit"] is True

    manifest = {
        "project": "wga_check",
        "stain": "wga",
        "form": "form4",
        "images": [
            {"id": "img1", "group": "Sham", "stain": "wga", "path": str(raw_16), "calibration_mode": "microscopy", "um_per_px": 0.5}
        ],
    }
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    res = validate_manifest(mpath, out_dir=tmp_path / "out")
    assert res["status"] == "NEEDS_BACKFILL"
    gap_types = {t["gap_type"] for t in res["backfill_tickets"]}
    assert "raw_unrendered_image_needs_lut_lock" in gap_types
    assert (tmp_path / "out/backfill_tickets.json").exists()


def test_form5_missing_denominator_and_missing_scale_trigger_backfill(tmp_path):
    csv_path = tmp_path / "masson.csv"
    csv_path.write_text(
        "group,bio_replicate_id,fibrotic_area_mm2\n"
        "Ctrl,M1,2.1\nCtrl,M2,2.4\nCtrl,M3,1.9\n"
        "KO,M4,0.8\nKO,M5,0.9\nKO,M6,0.7\n"
    )
    tile = tmp_path / "ctrl.png"
    make_rgb_tile(tile)
    manifest = {
        "project": "nature_masson",
        "stain": "masson",
        "form": "form5",
        "datasets": [{"id": "d1", "path": str(csv_path), "metric_column": "fibrotic_area_mm2", "dual_metric": True}],
        "images": [{"id": "i1", "group": "Ctrl", "stain": "masson", "path": str(tile), "calibration_mode": "microscopy"}],
    }
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    res = validate_manifest(mpath)
    assert res["status"] == "NEEDS_BACKFILL"
    gap_types = {t["gap_type"] for t in res["backfill_tickets"]}
    assert "missing_denominator" in gap_types
    assert "missing_scale_calibration" in gap_types


def test_pseudoreplication_missing_bio_id_detected(tmp_path):
    rows = ["group,cell_area_um2"] + [f"Sham,{250 + i}" for i in range(40)] + [f"TAC,{420 + i}" for i in range(40)]
    csv_path = tmp_path / "wga_cells.csv"
    csv_path.write_text("\n".join(rows))
    manifest = {
        "project": "wga_nested",
        "stain": "wga",
        "form": "form3",
        "datasets": [{"id": "d1", "path": str(csv_path), "metric_column": "cell_area_um2", "observation_unit": "cell"}],
    }
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    res = validate_manifest(mpath)
    assert res["status"] == "NEEDS_BACKFILL"
    assert any(t["gap_type"] == "pseudoreplication_missing_bio_id" for t in res["backfill_tickets"])


def test_calibration_modes_radiance_and_none_pass_without_um_per_px(tmp_path):
    tile1 = tmp_path / "ivis.png"
    tile2 = tmp_path / "well.png"
    make_rgb_tile(tile1)
    make_rgb_tile(tile2)
    manifest = {
        "project": "scale3_check",
        "stain": "luciferin_luc",
        "form": "form4",
        "images": [
            {"id": "ivis1", "group": "Ctrl", "stain": "luciferin_luc", "path": str(tile1), "calibration_mode": "radiance", "radiance_min": 1e5, "radiance_max": 1e8, "radiance_unit": "p/s/cm2/sr"},
            {"id": "well1", "group": "Ctrl", "stain": "alizarin_red", "path": str(tile2), "calibration_mode": "none"},
        ],
    }
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    res = validate_manifest(mpath)
    assert res["status"] == "READY"


def test_cli_returns_exit_code_2_on_needs_backfill(tmp_path):
    tile = tmp_path / "raw.tif"
    make_raw_16bit_tiff(tile)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({"project": "p", "stain": "he", "form": "form4", "images": [{"id": "a", "group": "G1", "stain": "he", "path": str(tile), "calibration_mode": "microscopy", "um_per_px": 0.5}]}))
    proc = subprocess.run([sys.executable, str(SCRIPTS_DIR / "validate_inputs.py"), "--manifest", str(mpath), "--out-dir", str(tmp_path / "o")], capture_output=True, text=True)
    assert proc.returncode == 2
    assert json.loads((tmp_path / "o/backfill_tickets.json").read_text())
