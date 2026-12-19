import json
import shutil
import subprocess
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "plugin/skills/staining-analysis-presentation"
SCRIPTS_DIR = SKILL_DIR / "scripts"
EXAMPLES_DIR = SKILL_DIR / "examples"
sys.path.insert(0, str(ROOT / "tests/fixtures"))

from builders import make_rgb_tile


def _run_cli(script_name: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_end_to_end_form5_nature_masson_example(tmp_path):
    work = tmp_path / "form5_run"
    (work / "data").mkdir(parents=True)
    (work / "images").mkdir(parents=True)
    manifest_dst = work / "manifest_form5_nature_masson.yaml"
    shutil.copy(EXAMPLES_DIR / "manifest_form5_nature_masson.yaml", manifest_dst)

    pd.DataFrame({
        "group": ["Control"] * 5 + ["Cpt1b_iKO"] * 5,
        "bio_replicate_id": [f"M{i+1}" for i in range(10)],
        "fibrotic_area_mm2": [2.8, 3.1, 2.5, 2.9, 3.2, 1.0, 1.2, 0.9, 1.1, 0.8],
        "heart_area_mm2": [10.2, 10.6, 9.9, 10.4, 10.5, 10.1, 10.3, 9.8, 10.2, 10.0],
    }).to_csv(work / "data/masson_fibrosis.csv", index=False)

    make_rgb_tile(work / "images/control_masson_rgb.png", size=(240, 240), bg=(220, 190, 210), accent=(40, 90, 190))
    make_rgb_tile(work / "images/cpt1b_iko_masson_rgb.png", size=(240, 240), bg=(220, 180, 185), accent=(180, 60, 70))

    out_dir = work / "out"
    r1 = _run_cli("validate_inputs.py", ["--manifest", str(manifest_dst), "--out-dir", str(out_dir)])
    assert r1.returncode == 0, r1.stderr

    r2 = _run_cli("run_stats.py", ["--manifest", str(manifest_dst), "--out-dir", str(out_dir / "stats")])
    assert r2.returncode == 0, r2.stderr

    r3 = _run_cli("plot_stats.py", ["--manifest", str(manifest_dst), "--stats-dir", str(out_dir / "stats"), "--out-dir", str(out_dir / "figure")])
    assert r3.returncode == 0, r3.stderr

    r4 = _run_cli("compose_figure.py", ["--manifest", str(manifest_dst), "--stats-dir", str(out_dir / "stats"), "--out-dir", str(out_dir / "figure")])
    assert r4.returncode == 0, r4.stderr

    r5 = _run_cli("generate_captions.py", ["--manifest", str(manifest_dst), "--stats", str(out_dir / "stats/stats_summary.json"), "--out-dir", str(out_dir / "figure")])
    assert r5.returncode == 0, r5.stderr

    for rel in [
        "figure/figure_composite.pdf",
        "figure/figure_composite.svg",
        "figure/figure_composite.png",
        "figure/panels/img_grid.pdf",
        "figure/panels/stat_fibrosis.svg",
        "figure/panels/stat_fibrosis_normalized.svg",
        "figure/captions_en_cn.md",
    ]:
        assert (out_dir / rel).exists(), f"Missing {rel}"


def test_end_to_end_form3_sciadv_wga_example(tmp_path):
    work = tmp_path / "form3_run"
    (work / "data").mkdir(parents=True)
    (work / "images").mkdir(parents=True)
    manifest_dst = work / "manifest_form3_sciadv_wga.yaml"
    shutil.copy(EXAMPLES_DIR / "manifest_form3_sciadv_wga.yaml", manifest_dst)

    rng = np.random.default_rng(99)
    groups = [("Sham", "Vector", 1.2, 1.0), ("Sham", "PRODH", 1.1, 0.98), ("TAC", "Vector", 10.5, 2.3), ("TAC", "PRODH", 4.4, 1.4)]
    fib_rows = []
    wga_rows = []
    m_counter = 1
    for surg, trt, fib_mu, csa_mu in groups:
        grp = f"{surg}+{trt}"
        for _ in range(4):
            mid = f"M{m_counter:02d}"
            m_counter += 1
            fib_rows.append({"group": grp, "surgery": surg, "treatment": trt, "bio_replicate_id": mid, "%Area": max(0.1, fib_mu + rng.normal(0, 0.5))})
            for _ in range(25):
                wga_rows.append({"group": grp, "surgery": surg, "treatment": trt, "bio_replicate_id": mid, "Area": max(0.3, csa_mu + rng.normal(0, 0.22))})

    pd.DataFrame(fib_rows).to_csv(work / "data/masson_fibrosis_rate.csv", index=False)
    pd.DataFrame(wga_rows).to_csv(work / "data/wga_single_cell_area.csv", index=False)

    for fname in ["sham_vec_wga_rgb.png", "sham_prodh_wga_rgb.png", "tac_vec_wga_rgb.png", "tac_prodh_wga_rgb.png"]:
        make_rgb_tile(work / "images" / fname, size=(200, 200), bg=(15, 10, 20), accent=(210, 40, 60))

    out_dir = work / "out"
    assert _run_cli("validate_inputs.py", ["--manifest", str(manifest_dst), "--out-dir", str(out_dir)]).returncode == 0
    assert _run_cli("run_stats.py", ["--manifest", str(manifest_dst), "--out-dir", str(out_dir / "stats")]).returncode == 0
    assert _run_cli("plot_stats.py", ["--manifest", str(manifest_dst), "--stats-dir", str(out_dir / "stats"), "--out-dir", str(out_dir / "figure")]).returncode == 0
    assert _run_cli("compose_figure.py", ["--manifest", str(manifest_dst), "--stats-dir", str(out_dir / "stats"), "--out-dir", str(out_dir / "figure")]).returncode == 0
    assert _run_cli("generate_captions.py", ["--manifest", str(manifest_dst), "--stats", str(out_dir / "stats/stats_summary.json"), "--out-dir", str(out_dir / "figure")]).returncode == 0

    stats_data = json.loads((out_dir / "stats/stats_summary.json").read_text(encoding="utf-8"))
    assert stats_data["datasets"]["wga_csa"]["group_summaries"]["TAC+Vector"]["n_bio_replicates"] == 4
    assert stats_data["datasets"]["wga_csa"]["group_summaries"]["TAC+Vector"]["n_observations"] == 100
    assert (out_dir / "figure/figure_composite.pdf").exists()
    assert (out_dir / "figure/panels/stat_wga_csa.svg").exists()
    assert (out_dir / "figure/captions_en_cn.md").exists()
