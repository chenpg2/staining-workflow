---
name: staining-analysis-presentation
description: Use when analyzing or presenting microscopy, histology, pathology, IHC, IF, or in-vivo staining results exported from QuPath, Fiji/ImageJ, CellProfiler, HALO, or IVIS—including H&E, Masson, Sirius Red, Oil Red O, WGA, Prussian Blue, mIF, bioluminescence, statistical testing, multi-panel publication figures, or detecting missing upstream exports that require backfill.
---

# Staining Analysis & Publication Presentation

## Overview
Downstream analysis, statistical validation, Depth-B multi-panel compositing, and bilingual captioning skill that sits behind `qupath-pathology` and `fiji-skill` with a **bidirectional backfill loop**.

**Core principle:** Violating the letter of image-integrity, calibration, or statistical-unit rules is violating their spirit. Never fabricate missing calibrations, denominators, LUT renderings, or statistics—emit structured backfill tickets to the upstream skill and resume cleanly once resolved.

## When to Use
- Turning QuPath (`detections.csv`, `annotations.csv`, `tma_h_scores.csv`, GeoJSON) or Fiji (`Results.csv`, calibrated RGB tiles) exports into publication-ready multi-panel figures (Forms 1–8: *Nature*, *Cell*, *Eur Heart J*, *Gut*, *Science Advances*).
- Matching stain types across Cell, Tissue, and In-Vivo scales to gold-standard metrics and top-journal chart styles.
- Auditing single-cell/multi-FOV staining data (e.g., WGA, Phalloidin, γ-H2AX) against pseudoreplication.
- Generating editable vector figures (`PDF` + `SVG` + standalone `panels/`) and fact-locked English/Chinese legends, Results, and Methods.

**When NOT to use:** Raw WSI segmentation/pixel-classifier training (use `qupath-pathology`), Fiji thresholding/LUT/channel splitting (use `fiji-skill`), or 100k-cell spatial point-pattern modeling (use `scimap`/`squidpy`).

## Mandatory Pipeline (Run Bundled Scripts — Do Not Write Ad-Hoc Plotters)

Execute all scripts via `python3 scripts/<name>.py` from this skill directory (run `--help` for flags):

1. **Map stain & presentation form**: Consult `references/stain-atlas.md` (3-scale stain atlas + error corrections, e.g., `Sirius Red` = 天狼星红染色, NOT 猩红热染色) and `references/presentation-and-stats.md` (Forms 1–8 & statistical decision tree).
2. **Author `staining_manifest.yaml`** using the schema in `references/handoff-and-backfill.md` (see working templates in `examples/`).
3. **Pre-flight validate (MANDATORY GATE)**:
   ```bash
   python3 scripts/validate_inputs.py --manifest staining_manifest.yaml --out-dir out/
   ```
   - **Exit `0` (`READY`)**: Proceed to Step 4.
   - **Exit `2` (`NEEDS_BACKFILL`)**: **STOP** plotting and compositing immediately. Read `out/backfill_tickets.json` and dispatch each ticket to its `target_skill` using the matching `recipe_id` in `references/handoff-and-backfill.md`:
     - `qupath-pathology`: provide the exact Groovy/export contract from the ticket.
     - `fiji-skill`: propose the exact Fiji workflow/macro and **WAIT for user approval** before any mutating command (`open`, `setMinAndMax`, `Split Channels`, `saveAs`).
     - `user_metadata`: request only the specific missing metadata (`group`, `bio_replicate_id`, `radiance_min/max`).
     - After missing artifacts land, re-run Step 3 until exit `0`.
4. **Run statistics (skip inference on Form 4)**:
   ```bash
   python3 scripts/run_stats.py --manifest staining_manifest.yaml --out-dir out/stats/
   ```
5. **Render standalone vector stat panels & compose Depth-B multi-panel figure**:
   ```bash
   python3 scripts/plot_stats.py --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/
   python3 scripts/compose_figure.py --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/
   ```
6. **Generate fact-locked bilingual captions, Results, and Methods**:
   ```bash
   python3 scripts/generate_captions.py --manifest staining_manifest.yaml --stats out/stats/stats_summary.json --out-dir out/figure/
   ```

## Required Deliverable Contract (Depth B)
Every completed quantitative run delivers:
- `out/figure/figure_composite.pdf` (`pdf.fonttype = 42`), `figure_composite.svg` (`svg.fonttype = 'none'`), and `figure_composite.png` (300/600 DPI).
- Standalone editable sub-panels under `out/figure/panels/` (`img_grid.*` and `stat_<id>.*`).
- `out/stats/stats_summary.json`, `stats_table.csv`, and `methods_stats_snippet.md`.
- `out/figure/captions_en_cn.md` with every `n`, mean±SD, test name, and `P` value strictly matching `stats_summary.json`.

*(Form 4 qualitative deconvolution runs deliver `figure_composite.*`, `panels/img_grid.*`, and qualitative-only `captions_en_cn.md` with zero statistical plots or p-values.)*

## Quick Reference — Reference Files
- Stain atlas (Cell / Tissue / In-Vivo, gold-standard metrics, pitfalls): `references/stain-atlas.md`
- Top-journal Forms 1–8 & statistical decision tree: `references/presentation-and-stats.md`
- Manifest schema, QuPath/Fiji column aliases & Groovy/IJ1 backfill recipes: `references/handoff-and-backfill.md`

## Rationalization Table (Observed Baseline Failures)

| Excuse | Reality & Mandatory Action |
| :--- | :--- |
| "I'll write a quick custom Python script to scale the 16-bit TIFF with shared percentiles (`1–99.8%`) so the user doesn't have to reopen Fiji." | **Violation of Image Contract 1A.** Raw 16-bit or multi-channel stacks MUST trigger `raw_unrendered_image_needs_lut_lock` (`NEEDS_BACKFILL`) back to `fiji-skill`/`qupath-pathology` to lock LUT and export 8-bit RGB tiles. |
| "No time for mouse IDs—I'll make a quick PNG violin script or run a cell-level test." | **Pseudoreplication + contract breach.** Run `validate_inputs.py` → emit `pseudoreplication_missing_bio_id` backfill ticket (`add_bio_replicate_id` / Fiji `Display label`) → deliver editable vector SuperPlot once mapped. |
| "Advisor wants a bar chart next to our `n = 1` Prussian Blue deconvolution—I'll add descriptive sub-region bars." | **Form 4 integrity breach.** Form 4 (*Cell* 2025) is strictly qualitative color deconvolution with zero stat plots; require `n ≥ 3` biological replicates in a separate cohort before plotting bars. |
| "I'll estimate `% fibrosis` with a standard 10 mm² heart or assume 20× = 0.5 μm/px." | **Fabrication.** Emit `missing_denominator` (`export_total_tissue_area`) and `missing_scale_calibration` (`query_pixel_calibration`) backfill tickets. |
| "I'll run the Fiji backfill macro automatically to save a turn." | **Guardrail violation.** Always present the Fiji macro proposal and wait for explicit user approval per `fiji-skill`. |

## Red Flags — STOP Immediately
- Writing a custom one-off `matplotlib`/`tifffile` script instead of running `python3 scripts/validate_inputs.py` → `compose_figure.py`.
- Windowing or auto-contrasting 16-bit TIFFs in Python instead of backfilling 8-bit RGB tiles from Fiji/QuPath.
- Drawing any scale bar without verified `um_per_px`/`mm_per_px` (or failing to use `calibration_mode: radiance|none` for IVIS/whole-well panels).
- Delivering only a raster PNG without editable `.pdf`/`.svg` and standalone `panels/`.
- Quoting any number in captions not read from `stats_summary.json`.
