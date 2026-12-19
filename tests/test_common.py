import sys
from pathlib import Path
import pandas as pd
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "plugin/skills/staining-analysis-presentation/scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from common import (
    STAIN_RULES,
    load_manifest,
    load_table,
    resolve_columns,
    extract_metadata_from_source,
    get_journal_style,
    normalize_stain_key,
)


def test_qupath_bom_and_micro_sign_aliases(tmp_path):
    csv_path = tmp_path / "qupath_annotations.csv"
    csv_path.write_text(
        "\ufeffImage ,Area \u00b5m^2,Positive %,H-score\n"
        "M01_Sham_Masson.svs,1200.5,12.4,145\n"
        "M02_TAC_Masson.svs,1500.0,,190\n",
        encoding="utf-8",
    )
    df = load_table(csv_path)
    resolved, report = resolve_columns(
        df,
        manifest={"stain": "masson"},
        dataset_cfg={"source_tool": "qupath", "metric_column": "Positive %", "denominator_column": "Area um^2"},
    )
    assert "source_image" in resolved.columns
    assert "metric" in resolved.columns
    assert "denominator" in resolved.columns
    assert report["dropped_nan_metric_rows"] == 1
    assert len(resolved) == 1
    assert resolved["denominator"].iloc[0] == pytest.approx(1200.5)


def test_fiji_results_and_regex_metadata_extraction(tmp_path):
    csv_path = tmp_path / "Results.csv"
    csv_path.write_text(
        "Label,Area,%Area,Mean,IntDen\n"
        "A01_HFD_Vehicle_ORO.tif,50000,18.2,110.5,5525000\n"
        "A02_HFD_Drug_ORO.tif,49000,6.1,70.2,3439800\n",
        encoding="utf-8",
    )
    df = load_table(csv_path)
    resolved, _ = resolve_columns(df, manifest={"stain": "oil_red_o"}, dataset_cfg={"source_tool": "fiji", "metric_column": "%Area"})
    enriched = extract_metadata_from_source(
        resolved,
        {"source_regex": r"^(?P<bio_replicate_id>A\d+)_(?P<group>HFD_[^_]+)_"},
    )
    assert list(enriched["bio_replicate_id"]) == ["A01", "A02"]
    assert list(enriched["group"]) == ["HFD_Vehicle", "HFD_Drug"]


def test_stain_aliases_and_sirius_red_correction():
    assert normalize_stain_key("猩红热染色") == "sirius_red"
    assert normalize_stain_key("天狼星红") == "sirius_red"
    assert normalize_stain_key("Sirius Red") == "sirius_red"
    assert STAIN_RULES["sirius_red"]["cn_name"] == "天狼星红染色"
    assert STAIN_RULES["wga"]["default_observation_unit"] == "cell"
    assert STAIN_RULES["luciferin_luc"]["default_calibration_mode"] == "radiance"


def test_journal_style_enforces_editable_vectors():
    style = get_journal_style("nature")
    assert style["rc"]["pdf.fonttype"] == 42
    assert style["rc"]["svg.fonttype"] == "none"
    assert len(style["palette"]) >= 6
