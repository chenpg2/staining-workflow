# Staining Workflow Coordination (`qupath-pathology` / `fiji-skill` ⇄ `staining-analysis-presentation`)

When working on microscopy, histology, pathology, IHC, IF, or in-vivo staining analysis and figure presentation, coordinate upstream quantification and downstream presentation as a bidirectional closed loop rather than isolated steps.

## 1. Proactive Upstream Export Contract
Whenever using `qupath-pathology` or `fiji-skill` to analyze images intended for downstream statistics or publication figures, include these fields and image conventions on the first pass to avoid rework:
- **Biological replicate ID**: Always preserve `bio_replicate_id` (animal, patient, or slide ID) alongside `group` (and `factor_a`/`factor_b` for 2×2 designs) so single-cell or multi-FOV measurements never collapse into pseudoreplication.
- **Normalization denominators**: For fibrosis, steatosis, or lesion area stains (e.g., Masson, Sirius Red, Oil Red O, H&E), export total tissue/organ/ROI area alongside positive area so dual-metric (Form 5) normalization is immediately available.
- **Group-LUT-locked 8-bit RGB display tiles (Image Contract 1A)**: Export representative tiles as 8-bit RGB (`PNG` or 8-bit RGB `TIFF`) using identical Brightness/Contrast (LUT) display ranges across all experimental groups. Never leave raw 16-bit fluorescence or multi-channel stacks for Python auto-contrast.
- **Physical calibration**: Record `um_per_px` (microscopy), `mm_per_px` (macro), or shared `radiance_min`/`radiance_max`/`radiance_unit` (IVIS/NIRF). Never guess scale bars.

## 2. Reactive Downstream-to-Upstream Backfill Loop
When running `staining-analysis-presentation`:
- Run `python3 scripts/validate_inputs.py --manifest <path> --out-dir <dir>` BEFORE statistical plotting or figure compositing.
- If `validate_inputs.py` exits with code `2` (`NEEDS_BACKFILL`), **pause plotting** and read `backfill_tickets.json`:
  - `target_skill: qupath-pathology` → invoke `qupath-pathology` with the ticket's `expected_output_contract` and matching recipe from `references/handoff-and-backfill.md`.
  - `target_skill: fiji-skill` → invoke `fiji-skill` with the matching IJ1 recipe. **Mandatory guardrail**: strictly honor `fiji-skill`'s operating rule—present the exact Fiji workflow/macro proposal and wait for user approval before executing any mutating Fiji command.
  - `target_skill: user_metadata` → ask the user only for the specific missing experimental metadata (group labels, `bio_replicate_id`, or IVIS radiance bounds).
- Once the missing artifact lands, re-run `validate_inputs.py` until status is `READY`, then resume `run_stats.py` → `compose_figure.py` → `generate_captions.py`.
