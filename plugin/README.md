# `staining-workflow` Plugin

Bidirectional biomedical staining analysis and publication presentation suite bridging upstream image-analysis skills (`qupath-pathology`, `fiji-skill`) with downstream statistics, Depth-B multi-panel compositing, and bilingual caption generation (`staining-analysis-presentation`).

Full documentation, architecture, and one-shot Agent self-install instructions: <https://github.com/chenpg2/staining-workflow>

## Architecture

- **`rules/AGENTS.md`**: Always-on lightweight coordination rule aligning proactive upstream exports and reactive downstream backfill callbacks.
- **`skills/staining-analysis-presentation/`**:
  - `SKILL.md`: Workflow, guardrails, and routing.
  - `references/stain-atlas.md`: Expanded 3-scale (Cell / Tissue / In-Vivo) staining encyclopedia.
  - `references/presentation-and-stats.md`: Forms 1–8 top-journal templates (*Nature*, *Cell*, *Eur Heart J*, *Gut*, *Science Advances*) + statistical & pseudoreplication decision tree.
  - `references/handoff-and-backfill.md`: Manifest specification, QuPath/Fiji column adapters, and Groovy/IJ1 backfill recipes.
  - `scripts/`: Pure-Python zero-extra-install pipeline (`validate_inputs.py`, `run_stats.py`, `plot_stats.py`, `compose_figure.py`, `generate_captions.py`).

## Pipeline Order

1. `python3 scripts/validate_inputs.py --manifest staining_manifest.yaml --out-dir out/`
   - Exit `0`: `READY` → proceed.
   - Exit `2`: `NEEDS_BACKFILL` → hand `backfill_tickets.json` back to `qupath-pathology`, `fiji-skill` (honoring Fiji's approval gate), or user metadata; re-validate once resolved.
2. `python3 scripts/run_stats.py --manifest staining_manifest.yaml --out-dir out/stats/`
3. `python3 scripts/plot_stats.py --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/`
4. `python3 scripts/compose_figure.py --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/`
5. `python3 scripts/generate_captions.py --manifest staining_manifest.yaml --stats out/stats/stats_summary.json --out-dir out/figure/`
