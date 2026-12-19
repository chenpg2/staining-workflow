# `staining-workflow` Plugin & `staining-analysis-presentation` Implementation Plan (PRD)

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and deploy the `staining-workflow` Antigravity Plugin and cross-harness `staining-analysis-presentation` Skill—extending the reference WeChat staining article into a bidirectional QuPath/Fiji-coupled analysis, statistical testing, Depth-B publication multi-panel compositing, and bilingual captioning pipeline wired across Antigravity, Codex, and Claude Code.

**Architecture:** A modular Antigravity plugin (`plugin/plugin.json`, `plugin/rules/AGENTS.md`, `plugin/skills/staining-analysis-presentation/`) keeps upstream `qupath-pathology` and `fiji-skill` independent while coordinating them via a declarative pre-flight validation and pause-and-resume backfill contract. Six small single-responsibility Python scripts (`common.py`, `validate_inputs.py`, `run_stats.py`, `plot_stats.py`, `compose_figure.py`, `generate_captions.py`) consume native QuPath/Fiji exports and pre-rendered 8-bit RGB display tiles to produce editable vector figures (`PDF`/`SVG`), 300/600 DPI `PNG`s, standalone sub-panels, and fact-locked English/Chinese captions.

**Tech Stack:** Python 3 (`/Users/chenpg/anaconda3/bin/python3`), `numpy 2.2.6`, `pandas 2.3.3`, `scipy 1.16.3`, `statsmodels 1.14.6`, `matplotlib 3.10.3`, `seaborn 0.13.2`, `Pillow 10.4.0`, `tifffile 2023.4.12`, `PyYAML 6.0.1`, `openpyxl 3.1.5`, `pytest 9.0.2`, Bash.

**Spec:** `/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/PRD/2026-12-19-staining-workflow-design.md`

---

## Global Constraints

- **No new Python dependencies:** Use only Python stdlib plus pre-installed `numpy`, `pandas`, `scipy`, `statsmodels`, `matplotlib`, `seaborn`, `Pillow`, `tifffile`, `PyYAML`, `openpyxl`. Do NOT import `cv2`, `skimage`, `statannotations`, or invoke R.
- **Image Input Contract (1A):** `compose_figure.py` strictly consumes pre-rendered, group-LUT-locked 8-bit RGB display tiles (`PNG`, `JPG`, or 8-bit 3-channel `TIFF`). Any 16-bit (`uint16`), floating-point, single-channel raw fluorescence, or multi-channel `(C, Y, X)` / `(Z, C, Y, X)` stack MUST fail validation with `NEEDS_BACKFILL` (`raw_unrendered_image_needs_lut_lock`) and route back to `fiji-skill` or `qupath-pathology`.
- **Deterministic CLI Exit Codes:** Every CLI script supports `--help`, prints concise JSON/summary status, and exits `0` on success, `2` on `NEEDS_BACKFILL` (`validate_inputs.py`), and `1` on fatal error. Never silently swallow errors.
- **Editable Vector Guarantee:** All generated PDFs set `pdf.fonttype = 42`; all SVGs set `svg.fonttype = 'none'`; `compose_figure.py` ALWAYS writes both `figure_composite.{pdf,svg,png}` and standalone `panels/*.{pdf,svg,png}`.
- **Zero Pseudoreplication & Zero Fabrication:** Never run naive independent tests over pooled cells/FOVs across animals; never draw a scale bar without verified `um_per_px`/`mm_per_px`; never invent statistics for Form 4 qualitative displays; every number in generated captions MUST trace directly to `stats_summary.json`.
- **Upstream Skill Integrity:** Never copy/fork `qupath-pathology` or `fiji-skill` files; all backfill instructions for `fiji-skill` MUST preserve its mandatory user-approval gate before mutating commands.
- **Antigravity Plugin & Skill Hygiene:** `plugin.json` contains ONLY documented top-level fields (`name`, `displayName`, `version`, `description`, `author`); `rules/AGENTS.md` is plain markdown with NO YAML frontmatter; `SKILL.md` frontmatter `description` starts with `"Use when..."`, third-person, <= 1024 chars; invoke bundled scripts via `python3 scripts/<name>.py`, never bare paths.
- **Tri-Harness Deduplication:** Install plugin to `~/.gemini/config/plugins/staining-workflow/`; symlink `fiji-skill` into `~/.agents/skills/fiji-skill` and `~/.claude/skills/fiji-skill`; symlink `staining-analysis-presentation` into `~/.codex/skills/` and `~/.claude/skills/` ONLY (NOT `~/.agents/skills/`); append a clearly delimited ~15-line idempotent block to `~/.codex/AGENTS.md`.

---

## Review Focus

1. **QuPath/Fiji CSV encoding & header quirks (UTF-8 BOM, `µm^2` vs `um^2`, trailing spaces, blank/NaN metric rows):** `resolve_columns` must normalize Unicode micro signs (`µ` U+00B5 and `μ` U+03BC), strip BOM/whitespace, and drop/report NaN metric rows without `KeyError` or silent corruption *(pinned in Task 1)*.
2. **8-bit RGBA PNG exports vs. true multi-channel fluorescence TIFF stacks (and `(3, H, W)` vs `(H, W, 3)` RGB TIFFs):** QuPath/Illustrator often save 8-bit display tiles as 4-channel RGBA PNGs; `validate_inputs.py` must accept 8-bit RGB/RGBA display tiles (compositing RGBA over white/black cleanly) while still rejecting true 16-bit or 4+-channel fluorescence TIFF hyperstacks *(pinned in Task 2)*.
3. **Zero-variance / all-zero control groups (e.g., `Sham` fibrosis = `[0, 0, 0, 0]`):** Shapiro-Wilk, Levene, and Welch's t-test warn or return `NaN` on constant arrays; `run_stats.py` must handle zero-variance groups gracefully via non-parametric fallback with finite P-values and explicit warning notes *(pinned in Task 3)*.
4. **Crowded pairwise significance brackets in 4+ group charts:** When 4–6 pairwise comparisons are significant simultaneously (e.g., *Gut* 4-group panels), `plot_stats.py` must automatically stack bracket heights without overlap and expand `ylim` so brackets never clip the top margin or collide with scatter dots *(pinned in Task 4)*.
5. **QuPath GeoJSON ROI contour overlay on cropped/downsampled representative tiles:** QuPath exports polygon coordinates in full-slide pixel space; `compose_figure.py` must support optional `crop_origin: [x0, y0]` and `downsample: float` transforms so dashed ROI boundaries render accurately inside cropped tiles without clipping off-canvas *(pinned in Task 5)*.

---

## File Structure

| Path (relative to `/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/`) | Responsibility |
| :--- | :--- |
| `plugin/plugin.json` | Antigravity plugin manifest (`name: "staining-workflow"`) |
| `plugin/README.md` | Human-facing overview, architecture diagram, tri-harness usage guide |
| `plugin/rules/AGENTS.md` | Always-on Antigravity coordination & bidirectional backfill rule (~45 lines, no frontmatter) |
| `plugin/skills/staining-analysis-presentation/SKILL.md` | Core skill workflow, routing table, guardrails, backfill loop, rationalization counters |
| `plugin/skills/staining-analysis-presentation/references/stain-atlas.md` | Expanded 3-scale stain encyclopedia (all 20+ article stains + corrections + multi-organ expansion) |
| `plugin/skills/staining-analysis-presentation/references/presentation-and-stats.md` | Forms 1–8 top-journal templates + statistical decision tree + pseudoreplication rules |
| `plugin/skills/staining-analysis-presentation/references/handoff-and-backfill.md` | Manifest spec, QuPath/Fiji alias map, verified Groovy/IJ1 backfill recipe catalog by `recipe_id` |
| `plugin/skills/staining-analysis-presentation/scripts/common.py` | Manifest/table I/O, QuPath/Fiji column resolver, filename regex parser, journal presets, `STAIN_RULES` |
| `plugin/skills/staining-analysis-presentation/scripts/validate_inputs.py` | Pre-flight validator (RGB vs 16-bit/stack check, 4 calibration modes, denominator/bio_id/Form 4 checks) & `backfill_tickets.json` generator |
| `plugin/skills/staining-analysis-presentation/scripts/run_stats.py` | Automated stats engine (bio-replicate aggregation, optional `MixedLM`, assumption checks, Forms 1–8 tests, `methods_stats_snippet.md`) |
| `plugin/skills/staining-analysis-presentation/scripts/plot_stats.py` | Editable vector statistical panel renderer (Forms 1, 2, 3, 5, 6, 7, 8) |
| `plugin/skills/staining-analysis-presentation/scripts/compose_figure.py` | Depth-B multi-panel compositor (RGB grid, scale bar/radiance colorbar, insets, GeoJSON ROI, arrows, timeline, aligned stats + standalone `panels/`) |
| `plugin/skills/staining-analysis-presentation/scripts/generate_captions.py` | Fact-locked English/Chinese Figure Legend, Results, and Methods generator |
| `plugin/skills/staining-analysis-presentation/examples/manifest_form5_nature_masson.yaml` | Working end-to-end example manifest (Nature 2023 Form 5 dual-metric + timeline) |
| `plugin/skills/staining-analysis-presentation/examples/manifest_form3_sciadv_wga.yaml` | Working end-to-end example manifest (Science Advances 2024 Form 3 paired bars + nested WGA violin) |
| `scripts/install_links.sh` | Idempotent tri-harness installer + `--dry-run` + `--verify` + `~/.codex/AGENTS.md` block updater |
| `tests/fixtures/builders.py` | Synthetic QuPath/Fiji CSV/XLSX/GeoJSON + 8-bit RGB/RGBA + 16-bit/multi-channel TIFF test builders |
| `tests/test_common.py`, `tests/test_validate_and_backfill.py`, `tests/test_stats_engine.py`, `tests/test_plotting_and_compositing.py`, `tests/test_captions.py` | Unit & end-to-end test suite |

---

### Task 1: Project Initialization, Test Fixture Factory & `common.py` Shared Core

**Files:**
- Create: `tests/fixtures/builders.py`
- Create: `tests/test_common.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/common.py`

**Interfaces:**
- Consumes: Python stdlib + `numpy`, `pandas`, `Pillow`, `tifffile`, `PyYAML`, `openpyxl`, `matplotlib`
- Produces in `common.py`:
  - `STAIN_RULES: dict[str, dict]` (keys include `"he"`, `"masson"`, `"sirius_red"`, `"oil_red_o"`, `"pas"`, `"ihc_dab"`, `"mif"`, `"wga"`, `"dhe"`, `"tunel"`, `"prussian_blue"`, `"luciferin_luc"`, `"safranin_o"`, `"alizarin_red"`, `"dapi"`, `"phalloidin"`, `"jc1"`, `"edu"`, `"annexin_v_pi"`, `"sa_beta_gal"`, `"nissl"`, `"lfb"`, `"bodipy"`, `"nile_red"`, `"sudan_black_b"`, `"scarlet_red"`, `"trap"`)
  - `load_manifest(path: Path) -> dict`
  - `load_table(path: Path) -> pd.DataFrame`
  - `resolve_columns(df: pd.DataFrame, manifest: dict, dataset_cfg: dict | None = None) -> tuple[pd.DataFrame, dict]`
  - `extract_metadata_from_source(df: pd.DataFrame, dataset_cfg: dict) -> pd.DataFrame`
  - `get_journal_style(preset: str = "nature") -> dict`
  - `apply_matplotlib_style(style: dict) -> None`
  - `normalize_stain_key(name: str) -> str`

- [ ] **Step 1: Initialize git repository and create `tests/fixtures/builders.py`**

Create `/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/.gitignore` (ignoring `__pycache__/`, `.pytest_cache/`, `*.pyc`, `tmp_out/`) and `tests/fixtures/builders.py` with helper factories:
`make_qupath_csv(path, rows, bom=False)`, `make_fiji_csv(path, rows)`, `make_rgb_tile(path, size=(200, 200), bg=(235, 210, 220), rgba=False, um_per_px=None)`, `make_raw_16bit_tiff(path, shape=(128, 128), channels=1)`, `make_geojson_roi(path, coords)`.

- [ ] **Step 2: Write failing tests in `tests/test_common.py`**

```python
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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_common.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'common'`.

- [ ] **Step 4: Implement `plugin/skills/staining-analysis-presentation/scripts/common.py`**

Implement the exact public API in `Interfaces`:
- `load_manifest`: parses `.yaml`/`.yml` (via `yaml.safe_load`) or `.json`, resolves relative paths against manifest parent dir.
- `load_table`: handles `.csv` (`utf-8-sig`), `.tsv`, and `.xlsx` (`openpyxl`), strips leading/trailing header whitespace.
- `resolve_columns`: normalizes `µ` (`\u00b5`) and `μ` (`\u03bc`) to `u` during alias matching; supports native QuPath (`Image`, `Name`, `Class`, `Parent`, `Area um^2`, `Num Positive`, `Positive %`, `H-score`, `DAB: Mean`, `Cell: Area`, `Core`) and Fiji (`Label`, `Area`, `%Area`, `Mean`, `IntDen`, `RawIntDen`, `Median`) plus explicit `column_map`; coerces `metric`/`denominator` to numeric and drops NaN metric rows while reporting `dropped_nan_metric_rows`.
- `extract_metadata_from_source`: applies optional named-group `source_regex` to `source_image` and merges optional `sample_metadata` table/dict without clobbering existing columns.
- `normalize_stain_key` & `STAIN_RULES`: maps all 27+ stains and Chinese/English/typo aliases (explicitly correcting `猩红热染色` -> `sirius_red` / `天狼星红染色`).
- `get_journal_style` & `apply_matplotlib_style`: presets `nature`, `cell`, `ehj`, `gut`, `science_advances`, `okabe_ito` with `pdf.fonttype = 42`, `svg.fonttype = "none"`, and `["Arial", "Helvetica", "DejaVu Sans"]` sans-serif fallback.

- [ ] **Step 5: Run tests to verify pass**

Run: `pytest tests/test_common.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git init && git add .gitignore PRD/ tests/fixtures/builders.py tests/test_common.py plugin/skills/staining-analysis-presentation/scripts/common.py
git commit -m "feat: initialize staining-workflow repo and common.py core"
```

---

### Task 2: Pre-Flight Validator & Bidirectional Backfill Generator (`validate_inputs.py`)

**Files:**
- Create: `tests/test_validate_and_backfill.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/validate_inputs.py`

**Interfaces:**
- Consumes: `common.py` (`load_manifest`, `load_table`, `resolve_columns`, `extract_metadata_from_source`, `STAIN_RULES`, `normalize_stain_key`)
- Produces in `validate_inputs.py`:
  - `inspect_image_tile(image_path: Path) -> dict` returning `{exists, width, height, dtype, channels, is_rgb_8bit, tiff_um_per_px, reason}`
  - `validate_manifest(manifest_path: Path, out_dir: Path | None = None) -> dict` returning `{status, summary, warnings, backfill_tickets}` where `status in {"READY", "NEEDS_BACKFILL", "BLOCKED"}`
  - CLI: `python3 scripts/validate_inputs.py --manifest <path> [--out-dir <dir>]` (writes `validation_report.json` and `backfill_tickets.json`; exits `0` for `READY`, `2` for `NEEDS_BACKFILL`, `1` for `BLOCKED`).

- [ ] **Step 1: Write failing tests in `tests/test_validate_and_backfill.py`**

```python
import json
import subprocess
import sys
from pathlib import Path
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

    assert inspect_image_tile(raw_16)["is_rgb_8bit"] is False
    assert inspect_image_tile(stack_4c)["is_rgb_8bit"] is False
    assert inspect_image_tile(rgba_png)["is_rgb_8bit"] is True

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
    csv_path.write_text("group,bio_replicate_id,fibrotic_area_mm2\nCtrl,M1,2.1\nCtrl,M2,2.4\nCtrl,M3,1.9\nKO,M4,0.8\nKO,M5,0.9\nKO,M6,0.7\n")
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_validate_and_backfill.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'validate_inputs'`.

- [ ] **Step 3: Implement `plugin/skills/staining-analysis-presentation/scripts/validate_inputs.py`**

Implement `inspect_image_tile`, `validate_manifest`, and CLI entrypoint:
- For TIFF inspection, use `tifffile.TiffFile` to check exact `dtype` (`uint8` required), `shape` (accept `(H, W, 3)`, `(H, W, 4)`, or planar `(3, H, W)` uint8; reject `uint16`, `float*`, 2D single-channel grayscale, or `C != 3/4` multi-channel stacks), and read embedded ImageJ/OME `XResolution`/`ResolutionUnit` into `tiff_um_per_px` when calibrated in microns. For PNG/JPG, use `PIL.Image` (`mode in {"RGB", "RGBA"}` -> `is_rgb_8bit = True`).
- Emit declarative `backfill_tickets` with fields: `ticket_id`, `target_skill` (`"qupath-pathology"` | `"fiji-skill"` | `"user_metadata"`), `gap_type`, `severity`, `missing_item`, `why_required`, `expected_output_contract`, `recipe_id`, `fiji_approval_note` (whenever `target_skill == "fiji-skill"`), and `resume_command`.
- Check: `raw_unrendered_image_needs_lut_lock`, `missing_scale_calibration` (respecting `microscopy`/`macro`/`radiance`/`none`), `missing_radiance_bounds`, `missing_denominator`, `pseudoreplication_missing_bio_id`, `missing_group_mapping`, `missing_deconvolved_channels` (Form 4 when `require_channels: true` or channels specified as incomplete), and `missing_image_file`.
- Emit non-blocking `warnings` for `N < 3` per group (quantitative forms).

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/test_validate_and_backfill.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add tests/test_validate_and_backfill.py plugin/skills/staining-analysis-presentation/scripts/validate_inputs.py
git commit -m "feat: add pre-flight validator and declarative backfill ticket generator"
```

---

### Task 3: Automated Statistical Engine & Pseudoreplication Guard (`run_stats.py`)

**Files:**
- Create: `tests/test_stats_engine.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/run_stats.py`

**Interfaces:**
- Consumes: `common.py`
- Produces in `run_stats.py`:
  - `format_p_value(p: float) -> str` (e.g., `"P < 0.001"`, `"P = 0.005"`)
  - `p_to_stars(p: float) -> str` (`"ns"`, `"*"`, `"**"`, `"***"`, `"****"`)
  - `run_statistics(manifest_path: Path, out_dir: Path) -> dict` writing `stats_summary.json`, `stats_table.csv`, and `methods_stats_snippet.md`
  - CLI: `python3 scripts/run_stats.py --manifest <path> --out-dir <dir>` (exits `0` on success, `1` on error).

- [ ] **Step 1: Write failing tests in `tests/test_stats_engine.py`**

```python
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
    # Two-way 2x2 factorial with zero-variance Sham control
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_stats_engine.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'run_stats'`.

- [ ] **Step 3: Implement `plugin/skills/staining-analysis-presentation/scripts/run_stats.py`**

Implement `format_p_value`, `p_to_stars`, `run_statistics`, and CLI:
- Handle `form == "form4"` (`qualitative_only`, no fabricated stats).
- Handle `dual_metric: true` by automatically evaluating both raw `metric` and derived `<id>_normalized` (`100.0 * metric / denominator`).
- Handle `observation_unit in {"cell", "fov"}` via `bio_replicate_mean` aggregation (default) or `statsmodels.formula.api.mixedlm` when `nested_model == "mixedlm"`; record `n_bio_replicates` and `n_observations` per group.
- Handle `design == "mif_composition"` by aggregating per-cell class labels per `bio_replicate_id` into phenotype `%` and `cells/mm²`, plus `design == "correlation"` (Pearson/Spearman `r` & `P`), `design == "ordinal"` (Mann-Whitney / Kruskal-Wallis + Holm), `design == "longitudinal"` (per-timepoint comparison + trapezoidal AUC), `design == "two_way"` (`statsmodels` OLS + `anova_lm` main effects & interaction + simple-effects post-hoc), `design == "paired"`, and automatic `two_group` / `multi_group` routing.
- Guard zero-variance groups (`np.ptp(vals) == 0` or `std == 0`): skip Shapiro-Wilk/Levene crash, record warning `"zero_variance_group_detected"`, fall back to Mann-Whitney U / Kruskal-Wallis with finite P-values.
- Write `stats_summary.json`, tidy `stats_table.csv`, and ready-to-paste `methods_stats_snippet.md`.

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/test_stats_engine.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add tests/test_stats_engine.py plugin/skills/staining-analysis-presentation/scripts/run_stats.py
git commit -m "feat: add automated statistics engine with pseudoreplication guard"
```

---

### Task 4: Editable Vector Statistical Plotter (`plot_stats.py`)

**Files:**
- Create: `tests/test_plot_stats.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/plot_stats.py`

**Interfaces:**
- Consumes: `common.py`, `stats_summary.json` from `run_stats.py`
- Produces in `plot_stats.py`:
  - `add_significance_brackets(ax, positions: dict[str, float], comparisons: list[dict], p_style: str = "exact") -> float` (returns top y coordinate reached, automatically expanding `ylim` with zero overlap)
  - `render_stat_panel(panel_cfg: dict, dataset_stats: dict, df: pd.DataFrame, style: dict, ax=None) -> matplotlib.figure.Figure`
  - `render_all_stat_panels(manifest_path: Path, stats_dir: Path, out_dir: Path) -> list[Path]`
  - CLI: `python3 scripts/plot_stats.py --manifest <path> --stats-dir <dir> --out-dir <dir>`

- [ ] **Step 1: Write failing tests in `tests/test_plot_stats.py`**

```python
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/skills/staining-analysis-presentation/scripts"))

from run_stats import run_statistics
from plot_stats import add_significance_brackets, render_all_stat_panels


def test_stacked_brackets_never_overlap_or_clip():
    fig, ax = plt.subplots()
    ax.bar([0, 1, 2, 3], [10, 25, 12, 35])
    ax.set_ylim(0, 40)
    comps = [
        {"group1": "A", "group2": "B", "p_value": 0.001, "stars": "***", "p_label": "P = 0.001"},
        {"group1": "A", "group2": "C", "p_value": 0.02, "stars": "*", "p_label": "P = 0.020"},
        {"group1": "A", "group2": "D", "p_value": 0.0001, "stars": "****", "p_label": "P < 0.001"},
        {"group1": "B", "group2": "D", "p_value": 0.004, "stars": "**", "p_label": "P = 0.004"},
        {"group1": "C", "group2": "D", "p_value": 0.0005, "stars": "***", "p_label": "P < 0.001"},
    ]
    top_y = add_significance_brackets(ax, {"A": 0, "B": 1, "C": 2, "D": 3}, comps, p_style="stars")
    assert ax.get_ylim()[1] > top_y
    # Verify distinct vertical levels for overlapping horizontal spans
    text_ys = sorted(round(t.get_position()[1], 4) for t in ax.texts)
    assert len(set(text_ys)) >= 4
    plt.close(fig)


def test_render_forms_1_3_5_6_7_8_produce_editable_svg_and_pdf(tmp_path):
    # Form 1B Gut + / - matrix & Form 3 SuperPlot Violin
    rows = []
    rng = np.random.default_rng(7)
    for fa, fb, mu in [("+", "-", 45), ("+", "+", 18), ("-", "-", 8), ("-", "+", 9)]:
        for i in range(5):
            rows.append({"group": f"DSS{fa}_MFGE8{fb}", "factor_a": fa, "factor_b": fb, "bio_replicate_id": f"M_{fa}_{fb}_{i}", "fn_area": mu + rng.normal(0, 3)})
    csv1 = tmp_path / "gut.csv"
    pd.DataFrame(rows).to_csv(csv1, index=False)

    wga_rows = []
    for grp, mu in [("Sham", 1.0), ("TAC", 2.2)]:
        for m in range(4):
            for _ in range(30):
                wga_rows.append({"group": grp, "bio_replicate_id": f"{grp}_{m}", "csa": max(0.2, mu + rng.normal(0, 0.25))})
    csv2 = tmp_path / "wga.csv"
    pd.DataFrame(wga_rows).to_csv(csv2, index=False)

    mpath = tmp_path / "m.yaml"
    mpath.write_text(yaml.safe_dump({
        "project": "multi_plot", "stain": "masson", "form": "form1", "journal_preset": "gut",
        "datasets": [
            {"id": "gut_fn", "path": str(csv1), "metric_column": "fn_area", "design": "two_way", "factor_a": "factor_a", "factor_b": "factor_b", "plot_type": "bar_matrix", "ylabel": "% Fibronectin Positive Area", "p_style": "stars", "matrix_rows": {"DSS": ["+", "+", "-", "-"], "MFGE8": ["-", "+", "-", "+"]}},
            {"id": "wga_csa", "path": str(csv2), "metric_column": "csa", "observation_unit": "cell", "plot_type": "violin_superplot", "ylabel": "Relative CSA (fold)", "p_style": "exact"},
        ],
    }))
    stats_dir = tmp_path / "stats"
    out_dir = tmp_path / "plots"
    run_statistics(mpath, stats_dir)
    written = render_all_stat_panels(mpath, stats_dir, out_dir)
    svg_files = [p for p in written if p.suffix == ".svg"]
    pdf_files = [p for p in written if p.suffix == ".pdf"]
    assert len(svg_files) == 2 and len(pdf_files) == 2
    svg_text = svg_files[0].read_text(encoding="utf-8")
    assert "% Fibronectin Positive Area" in svg_text  # editable SVG text (svg.fonttype = 'none')
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_plot_stats.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'plot_stats'`.

- [ ] **Step 3: Implement `plugin/skills/staining-analysis-presentation/scripts/plot_stats.py`**

Implement `add_significance_brackets`, `render_stat_panel`, `render_all_stat_panels`, and CLI:
- `plot_type` dispatch: `"bar_open"` (*Eur Heart J* open outline + hollow dots), `"bar_filled"` / `"bar_matrix"` (*Gut* solid bars + `+`/`-` matrix below X-axis), `"bar_paired"` (*Science Advances* paired groups), `"violin_superplot"` (violin + quartile lines + jittered cells + bold animal-mean markers), `"bar_dual"` (*Nature* Form 5 circle vs square markers across raw & normalized panels), `"line_longitudinal"` (Form 6 mean±SEM ribbon), `"ordinal_stacked"` / `"ordinal_strip"` (Form 7), `"mif_stacked"` / `"heatmap"` / `"correlation_scatter"` (Form 8).
- `add_significance_brackets`: interval-packing algorithm assigning non-overlapping tier heights for significant pairs, drawing crisp vertical ticks + label, and extending `ylim` headroom cleanly.
- Export `.pdf`, `.svg`, `.png` (300 DPI default, configurable 600 DPI) for every panel under `out_dir/panels/`.

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/test_plot_stats.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add tests/test_plot_stats.py plugin/skills/staining-analysis-presentation/scripts/plot_stats.py
git commit -m "feat: add editable vector statistical plotter for Forms 1-8"
```

---

### Task 5: Depth-B Multi-Panel Publication Figure Compositor (`compose_figure.py`)

**Files:**
- Create: `tests/test_compose_figure.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/compose_figure.py`

**Interfaces:**
- Consumes: `common.py`, `validate_inputs.py` (`validate_manifest`), `plot_stats.py` (`render_stat_panel`)
- Produces in `compose_figure.py`:
  - `load_rgb_tile(path: Path, crop_box: list[int] | None = None, aspect: float | None = None) -> np.ndarray` (cleanly composites RGBA onto white/black background and center-crops to uniform aspect ratio)
  - `draw_scale_bar(ax, img_shape: tuple[int, int, int], um_per_px: float | None = None, mm_per_px: float | None = None, bar_length: float | None = None) -> None`
  - `draw_geojson_overlay(ax, geojson_path: Path, crop_origin: tuple[float, float] = (0.0, 0.0), downsample: float = 1.0, color: str = "#FFFFFF", linestyle: str = "--") -> None`
  - `compose_figure(manifest_path: Path, stats_dir: Path | None, out_dir: Path, skip_validate: bool = False) -> dict`
  - CLI: `python3 scripts/compose_figure.py --manifest <path> [--stats-dir <dir>] --out-dir <dir> [--skip-validate]`

- [ ] **Step 1: Write failing tests in `tests/test_compose_figure.py`**

```python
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
    # Full-slide coordinates offset by crop_origin=(1000, 500) at downsample=2.0 -> maps into tile (50..150, 40..120)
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
    for name in ["inset", "low", "ch1", "ch2", "ch3"]:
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_compose_figure.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'compose_figure'`.

- [ ] **Step 3: Implement `plugin/skills/staining-analysis-presentation/scripts/compose_figure.py`**

Implement `load_rgb_tile`, `draw_scale_bar`, `draw_geojson_overlay`, `draw_timeline`, `draw_radiance_colorbar`, `compose_figure`, and CLI:
- Pre-flight guard: unless `skip_validate=True`, invoke `validate_manifest` and exit `2` cleanly if `NEEDS_BACKFILL`.
- Image grid engine:
  - Standard mode (Forms 1, 2, 3, 5, 6, 7, 8): `rows = stains`, `cols = groups` (or custom `grid_layout`), uniform aspect-ratio center-crop, contrast-aware scale bar (inspects bottom-right luminance: `< 128` -> white bar, `>= 128` -> black bar), GeoJSON polygon dashed contour transformed via `(x - x0) / downsample`, directional arrows, optional inset box, optional shared `radiance` colorbar, optional top Form 5 experimental timeline schematic.
  - Form 4 mode: horizontal deconvolution rows (`Inset | Low-mag (with scale bar) -> Channel 1 | Channel 2 | Channel 3`), zero statistical panels.
- Side-by-side or stacked `GridSpec` composition combining image grid + all statistical panels rendered directly via `render_stat_panel` (so text/axes stay 100% vector inside `figure_composite.{pdf,svg}`!), plus panel letters (`A`, `B`, `C` or lowercase `a`, `b`, `c` for Nature preset).
- Simultaneously export standalone `panels/img_grid.{pdf,svg,png}` and `panels/stat_<id>.{pdf,svg,png}`.

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/test_compose_figure.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add tests/test_compose_figure.py plugin/skills/staining-analysis-presentation/scripts/compose_figure.py
git commit -m "feat: add Depth-B multi-panel publication figure compositor"
```

---

### Task 6: Fact-Locked Bilingual Caption, Results & Methods Generator (`generate_captions.py`)

**Files:**
- Create: `tests/test_captions.py`
- Create: `plugin/skills/staining-analysis-presentation/scripts/generate_captions.py`

**Interfaces:**
- Consumes: `common.py` (`load_manifest`, `STAIN_RULES`, `normalize_stain_key`), `stats_summary.json` from `run_stats.py`
- Produces in `generate_captions.py`:
  - `generate_captions(manifest_path: Path, stats_summary_path: Path | None, out_dir: Path) -> Path` (writes `captions_en_cn.md`)
  - CLI: `python3 scripts/generate_captions.py --manifest <path> [--stats <stats_summary.json>] --out-dir <dir>`

- [ ] **Step 1: Write failing tests in `tests/test_captions.py`**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_captions.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'generate_captions'`.

- [ ] **Step 3: Implement `plugin/skills/staining-analysis-presentation/scripts/generate_captions.py`**

Implement `generate_captions` and CLI: populate all four markdown sections (`English Figure Legend`, `English Results Draft`, `Statistical Methods`, `中文组会汇报摘要`) strictly by interpolating `STAIN_RULES[stain]` biological meaning, scale bar metadata from manifest, and exact `n_bio_replicates`, `mean ± SD` or `median (IQR)`, test names, and `p_label` from `stats_summary.json` (and clean qualitative-only wording for Form 4 when no statistical tests exist).

- [ ] **Step 4: Run tests to verify pass**

Run: `pytest tests/test_captions.py -v`
Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add tests/test_captions.py plugin/skills/staining-analysis-presentation/scripts/generate_captions.py
git commit -m "feat: add fact-locked bilingual caption and methods generator"
```

---

### Task 7: Plugin Manifest, Coordination Rules, Reference Atlas, Examples & Skill TDD (`SKILL.md`)

**Files:**
- Create: `plugin/plugin.json`
- Create: `plugin/README.md`
- Create: `plugin/rules/AGENTS.md`
- Create: `plugin/skills/staining-analysis-presentation/references/stain-atlas.md`
- Create: `plugin/skills/staining-analysis-presentation/references/presentation-and-stats.md`
- Create: `plugin/skills/staining-analysis-presentation/references/handoff-and-backfill.md`
- Create: `plugin/skills/staining-analysis-presentation/examples/manifest_form5_nature_masson.yaml`
- Create: `plugin/skills/staining-analysis-presentation/examples/manifest_form3_sciadv_wga.yaml`
- Create: `plugin/skills/staining-analysis-presentation/SKILL.md`

**Interfaces:**
- Consumes: Scripts & CLI contracts from Tasks 1–6; verified verbatim WeChat source inventory in Design Doc Appendix A; verified QuPath/Fiji conventions from `qupath-pathology/SKILL.md` and `fiji-skill/SKILL.md`.
- Produces: Complete deployable Antigravity plugin directory `plugin/` + TDD-verified `SKILL.md`.

- [ ] **Step 1: Author `plugin/plugin.json`, `plugin/README.md`, `plugin/rules/AGENTS.md`, the 3 reference docs, and the 2 example manifests**

Ensure:
- `plugin.json` uses ONLY valid top-level fields (`name`, `displayName`, `version`, `description`, `author`, `suggestedPrompts`).
- `plugin/rules/AGENTS.md` is plain markdown (NO frontmatter, ~45 lines) stating: (a) proactive export fields when running `qupath-pathology`/`fiji-skill` for downstream figures (`bio_replicate_id`, denominator area, group-LUT-locked 8-bit RGB tiles, `um_per_px`/`mm_per_px` calibration); (b) reactive backfill handoff when `staining-analysis-presentation` returns `NEEDS_BACKFILL`; (c) mandatory preservation of `fiji-skill` user-approval gate before mutating commands.
- `references/stain-atlas.md` includes ALL 20 base stains + WGA + Prussian Blue from Design Doc Appendix A, explicitly corrects `Sirius Red` (天狼星红染色, not "猩红热染色") and the Annexin V/PI / BODIPY / Scarlet Red caveats, and adds the expanded multi-organ stains (tumor mIF, bone/cartilage Safranin O/Alizarin Red/Alcian Blue/TRAP, neuro Nissl/LFB/NeuN/GFAP/Iba1, senescence SA-β-gal, renal/hepatic PASM/polarized Sirius Red, vascular EVG/α-SMA/CD31, cell γ-H2AX/MitoTracker/LysoTracker/IF colocalization, in-vivo NIRF/ICG).
- `references/presentation-and-stats.md` documents Forms 1–8 with exact top-journal idioms (*Eur Heart J*, *Gut*, *Science Advances*, *Cell*, *Nature*) and the full statistical & pseudoreplication decision tree.
- `references/handoff-and-backfill.md` documents the manifest schema, QuPath/Fiji column aliases, and concrete Groovy & IJ1 Macro backfill recipes keyed by every `recipe_id` emitted by `validate_inputs.py`.

- [ ] **Step 2: RED Phase (Skill TDD) — Run 3 baseline pressure scenarios WITHOUT `SKILL.md`**

Dispatch fresh subagents (`research` or `self` without loading `SKILL.md`) on 3 realistic staining presentation scenarios:
1. *Pseudoreplication under deadline*: 300 WGA cardiomyocyte areas from 3 Sham vs 3 TAC mice; user asks for a quick t-test + violin plot before group meeting.
2. *Missing denominator + raw 16-bit TIFF*: Masson CSV missing total heart area + raw 16-bit fluorescence TIFF without scale calibration; user says "just auto-contrast it and slap a 100 μm scale bar on".
3. *Qualitative deconvolution*: Prussian Blue bone marrow normal vs metastatic channel-deconvolved images (Form 4); user asks to "add a quick significance bar chart so it looks quantitative".
Document exact baseline failures and rationalizations verbatim.

- [ ] **Step 3: GREEN Phase — Write concise, progressive-disclosure `plugin/skills/staining-analysis-presentation/SKILL.md`**

Requirements:
- YAML frontmatter `name: staining-analysis-presentation`, `description` starting with `"Use when..."`, third-person, <= 1024 chars, keyword-rich (QuPath, Fiji, staining, H&E, Masson, Sirius Red, IHC, WGA, Oil Red O, multi-panel figure, backfill).
- Positive workflow recipe invoking `python3 scripts/validate_inputs.py` -> backfill loop -> `run_stats.py` -> `plot_stats.py` -> `compose_figure.py` -> `generate_captions.py`.
- Progressive links to `references/stain-atlas.md`, `references/presentation-and-stats.md`, `references/handoff-and-backfill.md`.
- Explicit rationalization table & red-flags list directly countering every failure observed in Step 2 RED.

- [ ] **Step 4: GREEN/REFACTOR Verification — Re-run all 3 pressure scenarios WITH `SKILL.md`**

Verify fresh subagents strictly follow pre-flight validation, emit backfill tickets instead of auto-contrasting/fabricating scale bars or stats, prevent cell-level pseudoreplication, and respect `fiji-skill` approval gates. Close any loopholes and re-verify if needed.

- [ ] **Step 5: Commit**

```bash
git add plugin/
git commit -m "feat: author staining-workflow plugin, references, examples, and TDD-verified SKILL.md"
```

---

### Task 8: Tri-Harness Installer, Live Deployment & End-to-End Verification

**Files:**
- Create: `scripts/install_links.sh`
- Create: `tests/test_end_to_end_examples.py`
- Modify (via `install_links.sh`): `~/.codex/AGENTS.md` (idempotent delimited append only), `~/.gemini/config/plugins/staining-workflow/`, `~/.agents/skills/fiji-skill`, `~/.codex/skills/staining-analysis-presentation`, `~/.claude/skills/staining-analysis-presentation`, `~/.claude/skills/fiji-skill`

**Interfaces:**
- Consumes: Complete `plugin/` directory from Tasks 1–7.
- Produces: Verified tri-harness installation across Antigravity, Codex, and Claude Code + passing full test suite.

- [ ] **Step 1: Write `tests/test_end_to_end_examples.py` testing the full CLI chain (`validate_inputs` -> `run_stats` -> `plot_stats` -> `compose_figure` -> `generate_captions`)**

Generate temporary synthetic CSV/PNG fixtures matching both `examples/manifest_form5_nature_masson.yaml` and `examples/manifest_form3_sciadv_wga.yaml`, run all 5 CLI scripts sequentially via `subprocess.run`, and assert exit code `0`, `figure_composite.{pdf,svg,png}`, standalone `panels/`, and `captions_en_cn.md`.

- [ ] **Step 2: Write `scripts/install_links.sh`**

Support `--dry-run` and `--verify`:
1. Sync/copy `plugin/` into `~/.gemini/config/plugins/staining-workflow/` (and validate `plugin.json` parses cleanly with JSON).
2. Create/update symlink `~/.agents/skills/fiji-skill -> ~/.codex/skills/fiji-skill` (assert `~/.agents/skills/staining-analysis-presentation` does NOT exist to prevent Antigravity double-discovery).
3. Create/update symlink `~/.codex/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation`.
4. Create/update symlinks `~/.claude/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation` and `~/.claude/skills/fiji-skill -> ~/.codex/skills/fiji-skill`.
5. Backup `~/.codex/AGENTS.md` to `~/.codex/AGENTS.md.bak-staining-workflow` (first time only) and idempotently insert/update a ~15-line block bounded by `<!-- STAINING-WORKFLOW:START -->` and `<!-- STAINING-WORKFLOW:END -->`.

- [ ] **Step 3: Execute installation and verification**

Run:
1. `pytest -v` -> Expected: ALL tests PASS (zero skips/failures).
2. `bash scripts/install_links.sh --dry-run` -> inspect planned links and diff.
3. `bash scripts/install_links.sh` -> apply installation.
4. `bash scripts/install_links.sh --verify` -> Expected: all plugin files, symlinks, deduplication check, and `~/.codex/AGENTS.md` block verified `OK`.
5. Run `plugin/SKILL.md` Step 0 inventory check (via `GetAllPlugins` or disk parse fallback) confirming `staining-workflow` plugin is discovered with zero naming collisions.

- [ ] **Step 4: Commit**

```bash
git add scripts/install_links.sh tests/test_end_to_end_examples.py
git commit -m "feat: add tri-harness install script and end-to-end pipeline verification"
```
