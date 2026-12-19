# Upstream Handoff Contract & Backfill Recipe Catalog

This document defines the canonical manifest schema, native QuPath/Fiji column adapters, and actionable upstream backfill recipes keyed by every `recipe_id` emitted by `scripts/validate_inputs.py`.

---

## 1. Canonical Manifest Schema (`staining_manifest.yaml` / `.json`)

```yaml
project: my_staining_study
stain: Masson's Trichrome       # Resolved via common.normalize_stain_key (EN/CN supported)
form: form5                     # form1 | form2 | form3 | form4 | form5 | form6 | form7 | form8
journal_preset: nature          # nature | cell | ehj | gut | science_advances | okabe_ito
source_tool: qupath             # qupath | fiji | custom
tile_aspect: 1.0                # Uniform width/height center-crop ratio for image grid
timeline:                       # Optional (Form 5 Nature style)
  unit: days
  events:
    - { t: 0, label: "I-R" }
    - { t: 10, label: "TAM" }
    - { t: 31, label: "Analysis" }
datasets:
  - id: fibrosis
    path: data/masson.csv       # Supports .csv (UTF-8/BOM), .tsv, .xlsx
    source_tool: qupath
    metric_column: fibrotic_area_mm2
    denominator_column: heart_area_mm2
    dual_metric: true           # Auto-computes fibrosis + fibrosis_normalized (100 * metric / denominator)
    observation_unit: sample    # sample | fov | cell
    nested_model: bio_replicate_mean   # bio_replicate_mean | mixedlm
    design: auto                # auto | two_group | paired | multi_group | two_way | ordinal | longitudinal | correlation | mif_composition
    plot_type: bar_dual         # bar_open | bar_filled | bar_matrix | bar_paired | bar_dual | violin_superplot | line_longitudinal | ordinal_strip | ordinal_stacked | mif_stacked | correlation_scatter
    ylabel: "Total fibrotic area (mm²)"
    normalized_ylabel: "Fibrotic area / heart size (%)"
    p_style: exact              # exact | stars
    source_regex: "^(?P<bio_replicate_id>M\\d+)_(?P<group>[^_]+)_"  # Optional metadata extraction from Image/Label
    sample_metadata: data/sample_map.csv                            # Optional join table
images:
  - id: ctrl_1
    group: Control
    stain: Masson
    path: images/ctrl_rgb.png   # MUST be pre-rendered 8-bit RGB/RGBA (Image Contract 1A)
    calibration_mode: macro     # microscopy (um_per_px) | macro (mm_per_px) | radiance (radiance_min/max) | none
    mm_per_px: 0.01
    bar_length: 1.0
    roi_geojson: rois/ctrl.geojson   # Optional QuPath GeoJSON dashed contour
    crop_origin: [1000, 500]         # Full-slide pixel origin if tile was cropped
    downsample: 2.0                  # Full-slide downsample factor of exported tile
    arrows:
      - { xy: [80, 70], xytext: [40, 30], color: "black" }
```

---

## 2. Native Column Alias Adapters (Zero Manual Renaming Required)

`common.py` automatically normalizes UTF-8 BOM, whitespace, and micro symbols (`µ` U+00B5 and `μ` U+03BC → `u`):

| Canonical Column | Native QuPath Aliases | Native Fiji Aliases |
| :--- | :--- | :--- |
| `source_image` | `Image`, `Image Name`, `Core` (TMA) | `Label`, `Slice` |
| `metric` | `Positive %`, `H-score`, `DAB: Mean`, `Area um^2`, `Cell: Area` | `%Area`, `Mean`, `IntDen`, `RawIntDen`, `Area` |
| `denominator` | `Area um^2` (parent tissue annotation), `total_tissue_area` | `Area` (whole-tissue ROI) |
| `bio_replicate_id` | `animal_id`, `mouse_id`, `patient_id`, `sample_id`, `subject_id` | Extracted via `source_regex` from `Label` or `sample_metadata` |
| `class` | `Class`, `Classification` | `phenotype`, `class` |

Other tools (CellProfiler, HALO, IVIS Living Image, Prism) map seamlessly via `column_map: { metric: "Total Flux [p/s]", group: "Cohort", bio_replicate_id: "Mouse" }`.

---

## 3. Bidirectional Backfill Recipe Catalog (Keyed by `recipe_id`)

When `validate_inputs.py` exits with code `2`, inspect `backfill_tickets.json` and dispatch each ticket to its `target_skill` using the matching recipe below.

> **MANDATORY FIJI GUARDRAIL:** Whenever dispatching a ticket with `target_skill: fiji-skill`, you MUST follow `fiji-skill`'s operating rule: propose the exact Fiji workflow, target image(s), parameters, and output paths and **wait for user approval** before running any mutating command (`open`, `setMinAndMax`, `Split Channels`, `saveAs`, etc.).

### `export_measurement_table` — Export Missing Quantitative Table or Metric Column
- **Why triggered**: Referenced CSV/TSV/XLSX file is missing, or the configured `metric_column` / correlation `x_column`/`y_column` is absent from exported headers.
- **QuPath (`qupath-pathology`)**: Open *Measure → Export measurements* (`Annotations`, `Detections`, or `TMA`), ensure `Image` + target metric (`Positive %`, `H-score`, `DAB: Mean`, `Cell: Area`, `Area µm^2`) are exported to CSV/TSV.
- **Fiji (`fiji-skill`) Proposal Pattern** *(present & await approval before running)*:
  ```ijm
  run("Set Measurements...", "area area_fraction mean integrated display redirect=None decimal=3");
  // Measure target ROIs and save Results Table
  saveAs("Results", "/abs/path/to/results.csv");
  ```

### `lut_lock_export_rgb` — Convert 16-bit / Multi-Channel Stacks to Group-LUT-Locked 8-bit RGB
- **Why triggered**: Image Contract (1A) rejects raw `uint16`, float, single-channel grayscale, or `(C,Y,X)`/`(Z,C,Y,X)` stacks because per-tile auto-contrast violates scientific image integrity.
- **Fiji (`fiji-skill`) Proposal Pattern**:
  ```ijm
  // Propose exact shared [min, max] across ALL experimental groups and confirm with user first!
  run("Duplicate...", "title=display_copy duplicate");
  setMinAndMax(SHARED_MIN, SHARED_MAX);   // Identical across Sham/Model/Treat
  run("RGB Color");
  saveAs("PNG", "/abs/path/to/group_tile_rgb.png");
  ```
- **QuPath (`qupath-pathology`) Groovy Pattern**:
  Lock identical min/max display ranges per channel in the Brightness/Contrast panel across project images, then export rendered RGB region (`writeRenderedImageRegion(server, regionRequest, "/abs/path/tile_rgb.png")`).

### `query_pixel_calibration` — Retrieve Verified Physical Pixel Scale (`um_per_px` / `mm_per_px`)
- **Why triggered**: Microscopy/macro tile lacks `um_per_px`/`mm_per_px` and has no TIFF micron resolution tags.
- **Fiji (`fiji-skill`) Read-Only Inspection** (non-mutating; allowed before approval):
  ```ijm
  getPixelSize(unit, pw, ph);
  print("unit=" + unit + " pw=" + pw + " ph=" + ph);
  ```
- **QuPath (`qupath-pathology`) Groovy Inspection**:
  ```groovy
  def cal = getCurrentServer().getPixelCalibration()
  println("um_per_px=" + cal.getPixelWidthMicrons())
  ```
- Record the reported number into the manifest's `um_per_px` (or `mm_per_px`) field.

### `export_total_tissue_area` — Backfill Normalization Denominator for Form 5 Dual-Metric
- **Why triggered**: Dual-metric fibrosis/steatosis analysis (e.g., *Nature* 2023 Masson) has positive area (`fibrotic_area_mm2`) without total organ/tissue area (`denominator_column`).
- **QuPath (`qupath-pathology`) Workflow**: Measure parent tissue annotation (`Tissue` pixel classifier or whole-section ROI) and export `Image`, `Fibrotic Area um^2`, and `Total Tissue Area um^2` per slide.
- **Fiji (`fiji-skill`) Proposal Pattern**:
  ```ijm
  run("Set Measurements...", "area area_fraction display redirect=None decimal=3");
  // Measure whole-tissue ROI (denominator) and stain-positive threshold ROI (numerator) on working copy
  ```

### `colour_deconvolution_export` — Export Separated Stain/Fluorescence Channels (Form 4)
- **Why triggered**: Form 4 (*Cell* Prussian Blue style) requires separated single-channel 8-bit RGB panels (`Channel 1`, `Channel 2`, `Channel 3`).
- **Fiji (`fiji-skill`) Proposal Pattern**:
  - Brightfield special stains: `run("Colour Deconvolution", "vectors=[User values] ...");` (or preset vector e.g. `H DAB`, `Masson Trichrome`, `FastRed FastBlue DAB`), convert each separated channel to 8-bit RGB with identical LUT, `saveAs("PNG", ...)`.
  - Fluorescence hyperstacks: `run("Split Channels");`, apply group-shared `setMinAndMax`, convert each channel to `RGB Color`, `saveAs("PNG", ...)`.
- **QuPath (`qupath-pathology`) Workflow**: Configure exact stain vectors (`setColorDeconvolutionStains`), export individual deconvolved channel regions as 8-bit RGB + export tumor/lesion ROI as GeoJSON (`exportObjectsToGeoJson`).

### `export_roi_inset_crop` — Export High-Magnification Inset Tile + GeoJSON Origin Metadata
- **Why triggered**: Panel requests a missing magnified inset or cropped tile.
- **Fiji (`fiji-skill`)**: Duplicate active ROI (`run("Duplicate...", "title=inset");`), lock identical LUT, `run("RGB Color");`, `saveAs("PNG", ...)`, and record ROI bounding box `[x0, y0]` into `crop_origin`.
- **QuPath (`qupath-pathology`)**: Export region at target downsample (`RegionRequest.createInstance(server.getPath(), downsample, x, y, w, h)`) and pass `crop_origin: [x, y]` and `downsample` into the manifest so dashed GeoJSON contours stay pixel-aligned.

### `add_bio_replicate_id` & `add_group_metadata` & `add_radiance_calibration` (`target_skill: user_metadata`)
- **Action**: Ask the user concisely for the missing experimental metadata only (e.g., which `Image`/`Label` prefixes belong to which mouse/patient `bio_replicate_id` and `group`, or the shared IVIS `radiance_min`/`radiance_max`/`radiance_unit`), populate `sample_metadata` / `source_regex` / radiance bounds in the manifest, and re-run `validate_inputs.py`.
