import sys
from pathlib import Path
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/skills/staining-analysis-presentation/scripts"))

from run_stats import run_statistics
from generate_captions import generate_captions


def test_captions_bind_exact_numbers_and_bilingual_sections(tmp_path):
    csv_path = tmp_path / "sirius.csv"
    pd.DataFrame({
        "group": ["Ctrl"] * 4 + ["Model"] * 4,
        "bio_replicate_id": [f"M{i}" for i in range(8)],
        "collagen_pct": [2.0, 2.5, 2.2, 2.3, 15.0, 16.2, 14.8, 15.6],
    }).to_csv(csv_path, index=False)
    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "liver_fibrosis", "stain": "Sirius Red", "form": "form2",
        "datasets": [{"id": "collagen", "path": str(csv_path), "metric_column": "collagen_pct", "ylabel": "Collagen area (%)"}],
    }))
    stats_dir = tmp_path / "stats"
    summary = run_statistics(mpath, stats_dir)
    out_md = generate_captions(mpath, stats_dir / "stats_summary.json", tmp_path / "out")
    text = out_md.read_text(encoding="utf-8")
    assert "## English Figure Legend" in text
    assert "## English Results Draft" in text
    assert "## Statistical Methods" in text
    assert "## 中文组会汇报摘要" in text
    assert "天狼星红染色" in text
    assert "n = 4" in text
    assert summary["datasets"]["collagen"]["pairwise"][0]["p_label"] in text


def test_captions_form4_qualitative_contains_no_p_values(tmp_path):
    mpath = tmp_path / "m4.yaml"
    mpath.write_text(yaml.safe_dump({"project": "bone_iron", "stain": "Prussian Blue", "form": "form4"}))
    out_md = generate_captions(mpath, None, tmp_path / "out4")
    text = out_md.read_text(encoding="utf-8")
    assert "qualitative" in text.lower()
    assert "普鲁士蓝" in text
    assert "P <" not in text
