#!/usr/bin/env python3
"""Pre-flight validator and bidirectional backfill ticket generator."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
import tifffile

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    STAIN_RULES,
    extract_metadata_from_source,
    load_manifest,
    load_table,
    normalize_stain_key,
    resolve_calibration_mode,
    resolve_columns,
    resolve_path,
)

FIJI_APPROVAL_NOTE = (
    "MANDATORY (fiji-skill): Propose the exact Fiji macro/workflow and wait for user approval "
    "before executing any mutating command (open, B&C/LUT, Split Channels, saveAs)."
)


def _extract_tiff_um_per_px(tif: tifffile.TiffFile) -> float | None:
    """Read physical pixel size (um/px) ONLY from explicit microscopy metadata (OME-XML or ImageJ unit).

    Intentionally ignores generic print/screen DPI tags (INCH/CENTIMETER without explicit micron unit).
    """
    unit_to_um = {
        "um": 1.0,
        "micron": 1.0,
        "microns": 1.0,
        "micrometer": 1.0,
        "micrometers": 1.0,
        "nm": 1e-3,
        "mm": 1000.0,
    }
    try:
        # 1. OME-XML PhysicalSizeX
        if tif.ome_metadata:
            root = ET.fromstring(tif.ome_metadata)
            for elem in root.iter():
                if elem.tag.endswith("Pixels"):
                    px_x = elem.attrib.get("PhysicalSizeX")
                    unit_x = str(elem.attrib.get("PhysicalSizeXUnit", "um")).strip().lower().replace("\u00b5", "u").replace("\u03bc", "u")
                    if px_x is not None and unit_x in unit_to_um:
                        val = float(px_x) * unit_to_um[unit_x]
                        if val > 0:
                            return val
    except Exception:
        pass

    try:
        # 2. ImageJ explicit physical unit + XResolution
        ij_meta = tif.imagej_metadata or {}
        unit = str(ij_meta.get("unit", "")).strip().lower().replace("\u00b5", "u").replace("\u03bc", "u")
        if unit not in unit_to_um:
            return None
        page = tif.pages[0]
        xres_tag = page.tags.get("XResolution")
        if xres_tag is None:
            return None
        val = xres_tag.value
        px_per_unit = (val[0] / val[1]) if isinstance(val, tuple) and val[1] else float(val)
        if px_per_unit <= 0:
            return None
        return unit_to_um[unit] / px_per_unit
    except Exception:
        return None


def inspect_image_tile(image_path: Path) -> dict[str, Any]:
    """Inspect a tile to enforce the 1A pre-rendered 8-bit RGB/RGBA image contract."""
    p = Path(image_path)
    if not p.exists():
        return {
            "exists": False,
            "width": None,
            "height": None,
            "dtype": None,
            "channels": None,
            "is_rgb_8bit": False,
            "tiff_um_per_px": None,
            "reason": f"Image file not found: {p}",
        }

    suffix = p.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        try:
            with tifffile.TiffFile(p) as tif:
                series = tif.series[0]
                page0 = tif.pages[0]
                shape = tuple(series.shape)
                dtype = str(series.dtype)
                um_per_px = _extract_tiff_um_per_px(tif)
                is_rgb_photo = page0.photometric == tifffile.PHOTOMETRIC.RGB
                ij_meta = tif.imagej_metadata or {}
                is_fluor_hyperstack = bool(ij_meta.get("hyperstack")) or int(ij_meta.get("channels", 1) or 1) > 1

                if dtype != "uint8" or not is_rgb_photo or is_fluor_hyperstack:
                    return {
                        "exists": True,
                        "width": shape[-1] if len(shape) >= 2 else None,
                        "height": shape[-2] if len(shape) >= 2 else None,
                        "dtype": dtype,
                        "channels": shape[0] if len(shape) == 3 and shape[0] <= 16 else (shape[-1] if len(shape) == 3 else 1),
                        "is_rgb_8bit": False,
                        "tiff_um_per_px": um_per_px,
                        "reason": (
                            f"Raw {dtype} TIFF ({shape}, photometric={page0.photometric.name}) "
                            "requires group-locked LUT rendering to 8-bit RGB in Fiji/QuPath."
                        ),
                    }
                if len(shape) == 3 and shape[2] in (3, 4):
                    return {
                        "exists": True,
                        "width": int(shape[1]),
                        "height": int(shape[0]),
                        "dtype": dtype,
                        "channels": int(shape[2]),
                        "is_rgb_8bit": True,
                        "tiff_um_per_px": um_per_px,
                        "reason": "Valid 8-bit RGB/RGBA TIFF.",
                    }
                if len(shape) == 3 and shape[0] in (3, 4) and shape[1] > 4 and shape[2] > 4:
                    return {
                        "exists": True,
                        "width": int(shape[2]),
                        "height": int(shape[1]),
                        "dtype": dtype,
                        "channels": int(shape[0]),
                        "is_rgb_8bit": True,
                        "tiff_um_per_px": um_per_px,
                        "reason": "Valid planar 8-bit RGB/RGBA TIFF.",
                    }
                return {
                    "exists": True,
                    "width": shape[-1] if len(shape) >= 2 else None,
                    "height": shape[-2] if len(shape) >= 2 else None,
                    "dtype": dtype,
                    "channels": 1 if len(shape) == 2 else int(shape[0]),
                    "is_rgb_8bit": False,
                    "tiff_um_per_px": um_per_px,
                    "reason": f"TIFF shape {shape} is not a pre-rendered 8-bit RGB/RGBA tile.",
                }
        except Exception as exc:
            return {
                "exists": True,
                "width": None,
                "height": None,
                "dtype": "unknown",
                "channels": None,
                "is_rgb_8bit": False,
                "tiff_um_per_px": None,
                "reason": f"Failed to parse TIFF: {exc}",
            }

    try:
        with Image.open(p) as im:
            mode = im.mode
            w, h = im.size
            is_rgb = mode in {"RGB", "RGBA"}
            channels = len(im.getbands())
            return {
                "exists": True,
                "width": int(w),
                "height": int(h),
                "dtype": "uint8" if mode in {"L", "P", "RGB", "RGBA"} else mode,
                "channels": channels,
                "is_rgb_8bit": is_rgb,
                "tiff_um_per_px": None,
                "reason": "Valid 8-bit RGB/RGBA image." if is_rgb else f"Unsupported image mode '{mode}'; export 8-bit RGB from Fiji/QuPath.",
            }
    except Exception as exc:
        return {
            "exists": True,
            "width": None,
            "height": None,
            "dtype": "unknown",
            "channels": None,
            "is_rgb_8bit": False,
            "tiff_um_per_px": None,
            "reason": f"Failed to open image: {exc}",
        }


def _make_ticket(
    counter: int,
    target_skill: str,
    gap_type: str,
    missing_item: str,
    why_required: str,
    expected_output_contract: str,
    recipe_id: str,
    manifest_path: Path,
    severity: str = "blocking",
) -> dict[str, Any]:
    ticket: dict[str, Any] = {
        "ticket_id": f"BF-{counter:03d}",
        "target_skill": target_skill,
        "gap_type": gap_type,
        "severity": severity,
        "missing_item": missing_item,
        "why_required": why_required,
        "expected_output_contract": expected_output_contract,
        "recipe_id": recipe_id,
        "resume_command": f"python3 scripts/validate_inputs.py --manifest {manifest_path}",
    }
    if target_skill == "fiji-skill":
        ticket["fiji_approval_note"] = FIJI_APPROVAL_NOTE
    return ticket


def _preferred_upstream_skill(cfg: dict[str, Any], manifest: dict[str, Any]) -> str:
    tool = str(cfg.get("source_tool") or manifest.get("source_tool") or "").strip().lower()
    if "qupath" in tool:
        return "qupath-pathology"
    if "fiji" in tool or "imagej" in tool:
        return "fiji-skill"
    path_str = str(cfg.get("path", "")).lower()
    if any(k in path_str for k in ("qupath", "tma", "detections", "annotations", ".svs")):
        return "qupath-pathology"
    return "fiji-skill"


def validate_manifest(manifest_path: Path, out_dir: Path | None = None) -> dict[str, Any]:
    """Validate manifest, datasets, and microscopy tiles; emit structured backfill tickets."""
    mpath = Path(manifest_path).resolve()
    manifest = load_manifest(mpath)
    base_dir = Path(manifest["_base_dir"])
    form = str(manifest.get("form", "form2")).strip().lower()
    stain_key = manifest.get("stain_key", "unknown")
    stain_rule = STAIN_RULES.get(stain_key, {})

    tickets: list[dict[str, Any]] = []
    warnings: list[str] = []
    dataset_summaries: dict[str, Any] = {}
    image_summaries: dict[str, Any] = {}

    def add_ticket(**kwargs: Any) -> None:
        tickets.append(_make_ticket(len(tickets) + 1, manifest_path=mpath, **kwargs))

    # --- Validate datasets (if not qualitative-only form4) ---
    datasets = manifest.get("datasets") or []
    for ds in datasets:
        ds_id = str(ds.get("id", "dataset"))
        ds_path = resolve_path(ds["path"], base_dir)
        upstream = _preferred_upstream_skill(ds, manifest)
        if not ds_path.exists():
            add_ticket(
                target_skill=upstream,
                gap_type="missing_dataset_file",
                missing_item=f"Dataset '{ds_id}' file not found: {ds_path}",
                why_required="Quantitative statistics and plotting require the exported measurement table.",
                expected_output_contract=f"Export CSV/TSV/XLSX measurement table to {ds_path}.",
                recipe_id="export_measurement_table",
            )
            continue

        df_raw = load_table(ds_path)
        df, col_report = resolve_columns(df_raw, manifest, ds)
        df = extract_metadata_from_source(df, ds, base_dir=base_dir)
        design = str(ds.get("design", "")).lower()

        if design == "correlation":
            for axis_col in ("x", "y"):
                if axis_col not in df.columns or df[axis_col].dropna().empty:
                    add_ticket(
                        target_skill=upstream,
                        gap_type="missing_metric_column",
                        missing_item=f"Correlation dataset '{ds_id}' is missing numeric '{axis_col}' column.",
                        why_required="Form 8 correlation analysis requires paired numeric x and y columns.",
                        expected_output_contract=f"Specify '{axis_col}_column' in manifest pointing to a numeric column.",
                        recipe_id="export_measurement_table",
                    )
        else:
            if design != "mif_composition" and "metric" not in df.columns:
                add_ticket(
                    target_skill=upstream,
                    gap_type="missing_metric_column",
                    missing_item=f"Dataset '{ds_id}' is missing metric column '{ds.get('metric_column', 'metric')}'.",
                    why_required="Primary quantitative metric could not be resolved from exported headers.",
                    expected_output_contract=f"Include numeric column '{ds.get('metric_column', 'metric')}' (or configure column_map).",
                    recipe_id="export_measurement_table",
                )

            if "group" not in df.columns or df["group"].isna().any():
                add_ticket(
                    target_skill="user_metadata",
                    gap_type="missing_group_mapping",
                    missing_item=f"Dataset '{ds_id}' lacks complete 'group' labels.",
                    why_required="Statistical comparison requires unambiguous experimental group assignments per sample.",
                    expected_output_contract="Provide 'group' column, 'source_regex', or 'sample_metadata' mapping in manifest.",
                    recipe_id="add_group_metadata",
                )
            elif ds.get("group_order"):
                present = set(df["group"].astype(str).unique())
                missing_grps = [str(g) for g in ds["group_order"] if str(g) not in present]
                if missing_grps:
                    add_ticket(
                        target_skill="user_metadata",
                        gap_type="missing_group_mapping",
                        missing_item=f"Dataset '{ds_id}' group_order lists groups absent from CSV: {missing_grps}.",
                        why_required="Every group declared in group_order must match actual group labels in the table.",
                        expected_output_contract=f"Align 'group_order' with CSV group labels {sorted(present)}.",
                        recipe_id="add_group_metadata",
                    )

        dual_metric = bool(ds.get("dual_metric") or (form == "form5" and stain_rule.get("requires_denominator_for_dual")))
        if dual_metric and ("denominator" not in df.columns or df["denominator"].isna().any()):
            add_ticket(
                target_skill=upstream,
                gap_type="missing_denominator",
                missing_item=f"Dataset '{ds_id}' requires total tissue/organ denominator column for dual-metric normalization.",
                why_required=f"{form.upper()} dual-metric reporting (Nature Masson paradigm) requires both absolute area and area normalized to total tissue size.",
                expected_output_contract="Export total tissue/heart/ROI area column and bind via 'denominator_column' in manifest.",
                recipe_id="export_total_tissue_area",
            )

        explicit_obs_unit = ds.get("observation_unit")
        obs_unit = str(explicit_obs_unit or stain_rule.get("default_observation_unit", "sample")).lower()
        has_bio_id = "bio_replicate_id" in df.columns and not df["bio_replicate_id"].isna().any()
        if obs_unit in {"cell", "fov"} and not has_bio_id and design != "correlation":
            add_ticket(
                target_skill="user_metadata" if "source_image" not in df.columns else upstream,
                gap_type="pseudoreplication_missing_bio_id",
                missing_item=f"Dataset '{ds_id}' has observation_unit='{obs_unit}' ({len(df)} rows) without 'bio_replicate_id'.",
                why_required="Preventing pseudoreplication requires nesting cells/FOVs inside biological replicates (animal/patient/slide ID).",
                expected_output_contract="Add 'bio_replicate_id' (e.g., animal_id/mouse_id/slide_id) per row or configure 'source_regex'/'sample_metadata'.",
                recipe_id="add_bio_replicate_id",
            )
        elif "group" in df.columns and not has_bio_id and len(df) > 0 and not explicit_obs_unit:
            max_per_group = int(df.groupby("group").size().max())
            if max_per_group >= 20 and design not in {"mif_composition", "correlation"}:
                add_ticket(
                    target_skill="user_metadata",
                    gap_type="pseudoreplication_missing_bio_id",
                    missing_item=f"Dataset '{ds_id}' has {max_per_group} rows in a single group with no 'bio_replicate_id'.",
                    why_required="Large row counts per group likely represent single cells or multiple FOVs; biological replicate IDs are required to prevent pseudoreplication.",
                    expected_output_contract="Add 'bio_replicate_id' column or explicitly set 'observation_unit: sample' if each row is an independent biological subject.",
                    recipe_id="add_bio_replicate_id",
                )

        if design == "two_way":
            for fac in ("factor_a", "factor_b"):
                if fac not in df.columns or df[fac].isna().any():
                    add_ticket(
                        target_skill="user_metadata",
                        gap_type="missing_factorial_column",
                        missing_item=f"Dataset '{ds_id}' (two_way design) is missing '{fac}'.",
                        why_required="Two-way ANOVA requires both factor_a and factor_b columns.",
                        expected_output_contract=f"Add '{fac}' column or map it via manifest.",
                        recipe_id="add_group_metadata",
                    )

        # Non-blocking small-N warning
        if "group" in df.columns and len(df) > 0:
            if has_bio_id:
                counts = df.groupby("group")["bio_replicate_id"].nunique()
            else:
                counts = df.groupby("group").size()
            low_groups = [str(g) for g, c in counts.items() if c < 3]
            if low_groups and form != "form4":
                warnings.append(
                    f"Dataset '{ds_id}': groups {low_groups} have fewer than 3 biological replicates (N < 3); statistical power is limited."
                )

        dataset_summaries[ds_id] = {
            "path": str(ds_path),
            "rows": len(df),
            "column_map": col_report["column_map"],
            "dropped_nan_metric_rows": col_report["dropped_nan_metric_rows"],
            "has_bio_replicate_id": has_bio_id,
        }

    # --- Validate images (1A RGB gate + 4 calibration modes + Form 4 channels) ---
    images = manifest.get("images") or []
    for idx, img_cfg in enumerate(images):
        img_id = str(img_cfg.get("id", f"img_{idx+1}"))
        img_path = resolve_path(img_cfg["path"], base_dir)
        upstream = _preferred_upstream_skill(img_cfg, manifest)
        info = inspect_image_tile(img_path)
        image_summaries[img_id] = info

        if not info["exists"]:
            add_ticket(
                target_skill=upstream,
                gap_type="missing_image_file",
                missing_item=f"Representative tile '{img_id}' not found: {img_path}",
                why_required="Depth-B multi-panel compositing requires representative RGB tiles for each panel.",
                expected_output_contract=f"Export 8-bit RGB tile to {img_path}.",
                recipe_id="lut_lock_export_rgb",
            )
            continue

        if not info["is_rgb_8bit"]:
            add_ticket(
                target_skill=upstream,
                gap_type="raw_unrendered_image_needs_lut_lock",
                missing_item=f"Image '{img_id}' ({img_path.name}): {info['reason']}",
                why_required="Image Contract (1A) forbids Python per-tile auto-contrast on raw 16-bit or multi-channel stacks; Brightness/Contrast (LUT) must be locked identically across groups in Fiji/QuPath before exporting 8-bit RGB.",
                expected_output_contract=f"Apply identical group-wide LUT/B&C range in {upstream} and export an 8-bit RGB PNG or RGB TIFF.",
                recipe_id="lut_lock_export_rgb",
            )

        # Also validate inset_path and Form 4 deconvolved channels if specified
        if img_cfg.get("inset_path"):
            inset_p = resolve_path(img_cfg["inset_path"], base_dir)
            inset_info = inspect_image_tile(inset_p)
            if not inset_info["exists"]:
                add_ticket(
                    target_skill=upstream,
                    gap_type="missing_inset_image",
                    missing_item=f"High-magnification inset for '{img_id}' not found: {inset_p}",
                    why_required="Panel specifies an inset tile for magnified view.",
                    expected_output_contract=f"Export cropped 8-bit RGB inset tile to {inset_p}.",
                    recipe_id="export_roi_inset_crop",
                )
            elif not inset_info["is_rgb_8bit"]:
                add_ticket(
                    target_skill=upstream,
                    gap_type="raw_unrendered_image_needs_lut_lock",
                    missing_item=f"Inset for '{img_id}' ({inset_p.name}): {inset_info['reason']}",
                    why_required="Inset tile must be an 8-bit group-LUT-locked RGB image.",
                    expected_output_contract="Export 8-bit RGB inset with matching LUT.",
                    recipe_id="lut_lock_export_rgb",
                )

        if form == "form4" and img_cfg.get("require_channels") and not img_cfg.get("channels"):
            add_ticket(
                target_skill=upstream,
                gap_type="missing_deconvolved_channels",
                missing_item=f"Form 4 image '{img_id}' requires color-deconvolved or split single-channel panels.",
                why_required="Form 4 (Cell Prussian Blue paradigm) pairs low-mag/inset views with separated stain/fluorescence channels.",
                expected_output_contract="Run Colour Deconvolution (or Split Channels) in Fiji/QuPath, export 8-bit RGB channel tiles, and list under 'channels' in manifest.",
                recipe_id="colour_deconvolution_export",
            )

        for ch_idx, ch in enumerate(img_cfg.get("channels") or []):
            ch_p = resolve_path(ch["path"], base_dir)
            ch_info = inspect_image_tile(ch_p)
            if not ch_info["exists"]:
                add_ticket(
                    target_skill=upstream,
                    gap_type="missing_deconvolved_channels",
                    missing_item=f"Channel {ch_idx+1} for '{img_id}' not found: {ch_p}",
                    why_required="Form 4 channel-deconvolution row references missing channel file.",
                    expected_output_contract=f"Export deconvolved 8-bit RGB channel tile to {ch_p}.",
                    recipe_id="colour_deconvolution_export",
                )
            elif not ch_info["is_rgb_8bit"]:
                add_ticket(
                    target_skill=upstream,
                    gap_type="raw_unrendered_image_needs_lut_lock",
                    missing_item=f"Channel {ch_idx+1} for '{img_id}' ({ch_p.name}): {ch_info['reason']}",
                    why_required="All channel tiles must be pre-rendered 8-bit RGB images.",
                    expected_output_contract="Export deconvolved channel as 8-bit RGB.",
                    recipe_id="lut_lock_export_rgb",
                )

        # Modality-specific calibration checks
        cal_mode = resolve_calibration_mode(img_cfg, manifest)
        if cal_mode == "microscopy":
            has_um = img_cfg.get("um_per_px") is not None or info.get("tiff_um_per_px") is not None
            if not has_um:
                add_ticket(
                    target_skill=upstream,
                    gap_type="missing_scale_calibration",
                    missing_item=f"Microscopy image '{img_id}' lacks 'um_per_px' calibration (and TIFF has no micron resolution tag).",
                    why_required="Drawing an honest μm scale bar requires verified physical pixel calibration; scale bars are never fabricated.",
                    expected_output_contract="Inspect pixel size via Fiji getPixelSize / QuPath pixelWidthMicrons and set 'um_per_px' in manifest.",
                    recipe_id="query_pixel_calibration",
                )
        elif cal_mode == "macro":
            if img_cfg.get("mm_per_px") is None and img_cfg.get("um_per_px") is None:
                add_ticket(
                    target_skill=upstream,
                    gap_type="missing_scale_calibration",
                    missing_item=f"Macro image '{img_id}' lacks 'mm_per_px' calibration.",
                    why_required="Macro scale bars (mm) require physical pixel size calibration.",
                    expected_output_contract="Provide 'mm_per_px' (or 'um_per_px') in manifest.",
                    recipe_id="query_pixel_calibration",
                )
        elif cal_mode == "radiance":
            rmin, rmax = img_cfg.get("radiance_min"), img_cfg.get("radiance_max")
            if rmin is None or rmax is None or float(rmin) >= float(rmax):
                add_ticket(
                    target_skill="user_metadata",
                    gap_type="missing_radiance_bounds",
                    missing_item=f"In-vivo radiance image '{img_id}' lacks valid shared 'radiance_min < radiance_max'.",
                    why_required="Scale-3 IVIS/NIRF panels must display an honest shared pseudocolor radiance colorbar.",
                    expected_output_contract="Specify shared 'radiance_min', 'radiance_max' (min < max), and 'radiance_unit' (e.g., 'p/s/cm2/sr') in manifest.",
                    recipe_id="add_radiance_calibration",
                )
        elif cal_mode == "none":
            pass
        else:
            warnings.append(f"Image '{img_id}': unrecognized calibration_mode '{cal_mode}'; expected microscopy|macro|radiance|none.")

    # Cross-tile shared radiance consistency check
    rad_specs = []
    for im in images:
        if resolve_calibration_mode(im, manifest) == "radiance":
            rmin, rmax = im.get("radiance_min"), im.get("radiance_max")
            if rmin is not None and rmax is not None and float(rmin) < float(rmax):
                rad_specs.append((float(rmin), float(rmax), str(im.get("radiance_unit", "p/s/cm2/sr")).strip()))
    if len(set(rad_specs)) > 1:
        add_ticket(
            target_skill="user_metadata",
            gap_type="mismatched_radiance_bounds",
            missing_item=f"Radiance tiles declare inconsistent bounds/units across panels: {sorted(set(rad_specs))}.",
            why_required="Comparative IVIS/NIRF panels must share identical radiance display bounds and units to prevent visual intensity distortion.",
            expected_output_contract="Re-export IVIS/NIRF RGB tiles using one identical (radiance_min, radiance_max, radiance_unit) and update manifest.",
            recipe_id="add_radiance_calibration",
        )

    status = "NEEDS_BACKFILL" if tickets else "READY"
    report = {
        "status": status,
        "manifest": str(mpath),
        "project": manifest.get("project", "untitled"),
        "stain_key": stain_key,
        "form": form,
        "summary": {
            "datasets_checked": len(datasets),
            "images_checked": len(images),
            "blocking_gaps": len(tickets),
            "warnings": len(warnings),
        },
        "datasets": dataset_summaries,
        "images": image_summaries,
        "warnings": warnings,
        "backfill_tickets": tickets,
    }

    if out_dir is not None:
        odir = Path(out_dir)
        odir.mkdir(parents=True, exist_ok=True)
        (odir / "validation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        tickets_file = odir / "backfill_tickets.json"
        if tickets:
            tickets_file.write_text(json.dumps(tickets, indent=2, ensure_ascii=False), encoding="utf-8")
        elif tickets_file.exists():
            tickets_file.unlink()

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-flight validator and bidirectional backfill ticket generator.")
    parser.add_argument("--manifest", required=True, type=Path, help="Path to staining_manifest.yaml or .json")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to write validation_report.json and backfill_tickets.json")
    args = parser.parse_args(argv)

    try:
        report = validate_manifest(args.manifest, out_dir=args.out_dir)
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps({"status": report["status"], "summary": report["summary"], "backfill_tickets": len(report["backfill_tickets"])}, ensure_ascii=False))
    if report["status"] == "READY":
        return 0
    if report["status"] == "NEEDS_BACKFILL":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
