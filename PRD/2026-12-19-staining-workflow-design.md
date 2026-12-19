# Design Document: `staining-workflow` Plugin & `staining-analysis-presentation` Skill

- **Date**: 2026-12-19
- **Status**: Final Draft — Ready for User Approval (Builder Check Completed)
- **Project Size**: Project (multi-component Antigravity plugin + cross-agent skill + Python analysis/compositing pipeline + tri-harness installation + TDD verification suite)
- **Project Source & PRD Directory**: `/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/`
- **Antigravity Plugin Install Path**: `~/.gemini/config/plugins/staining-workflow/`

---

## 1. Intent & The Why

### Origin & Motivation
This project builds on and expands the WeChat article *《高分文章中，染色结果是如何呈现的》* (原创 · HengQin, 公众号「不如好好学生信吧」, 2025-12-02), which organized common laboratory stains across three scales (cell, tissue/section, in-vivo/real-time) and showcased five top-journal presentation paradigms from *Nature*, *Cell*, *Eur Heart J*, *Gut*, and *Science Advances*.

In real biomedical research workflows, quantitative image analysis happens in specialized upstream tools—chiefly **QuPath** (for WSI, TMA, IHC, H&E, mIF via `qupath-pathology`) and **Fiji/ImageJ** (for microscopy macros, fluorescence, ROI/particle analysis, channel splitting via `fiji-skill`), alongside CellProfiler, HALO, or IVIS exports. Turning raw upstream exports into publication-ready staining figures fails repeatedly in two ways:
1. **Downstream quality gap**: Researchers struggle to pick gold-standard metrics per stain, prevent statistical traps (especially single-cell/multi-FOV pseudoreplication), match top-journal chart/layout styles, composite calibrated microscopy grids with editable vector statistics, and draft fact-accurate bilingual legends/methods.
2. **Broken one-way handoff**: Missing requirements (e.g., forgetting to export total heart area as a Masson normalization denominator, omitting `bio_replicate_id` for nested WGA single-cell cross-sectional areas, missing `um_per_px` calibration for scale bars, passing raw unwindowed 16-bit TIFF stacks instead of LUT-locked RGB display tiles, or lacking color-deconvolved single-channel panels) are only discovered mid-plotting. Downstream must **close the loop** by emitting structured backfill tickets routed back to `qupath-pathology`, `fiji-skill`, or `user_metadata` so the upstream skill generates missing artifacts on demand before plotting resumes.

### What Success Looks Like
A researcher working in **Antigravity**, **Codex**, or **Claude Code** can either hand upstream QuPath/Fiji outputs to `staining-analysis-presentation` or run an end-to-end staining analysis workflow, and have the agent:
1. Proactively export downstream-ready fields and group-LUT-locked 8-bit RGB display tiles during upstream analysis;
2. Run deterministic pre-flight validation against stain-specific and journal-form rules, looping back to `qupath-pathology` or `fiji-skill` via structured backfill tickets whenever anything is missing (while strictly preserving upstream approval guardrails);
3. Compute rigorous, non-pseudoreplicated statistics with assumption checks and transparent reporting;
4. Deliver **Depth B** publication outputs: an aligned composite Multi-Panel Figure (`PDF`, `SVG`, `PNG` 300/600 DPI) **plus** standalone editable vector sub-panels (`panels/`) for Illustrator/Inkscape fine-tuning, **plus** fact-locked English/Chinese Figure Legend, Results draft, and Statistical Methods text.

---

## 2. Approaches Considered & Architecture Decision

Evaluated against verified local harness layout (`qupath-pathology` in `~/.agents/skills/qupath-pathology` + symlink in `~/.claude/skills/`; `fiji-skill` in `~/.codex/skills/fiji-skill` with 9 specialized references and MCP/Macro Bridge approval gates; `~/.codex/AGENTS.md` active for Codex):

| Approach | Summary | Tradeoffs | Verdict |
| :--- | :--- | :--- | :--- |
| **Approach A: Antigravity Plugin Coordination Suite + Cross-Agent Symlinks & Codex Rule** | Package an Antigravity Plugin (`staining-workflow`) containing a concise `rules/AGENTS.md` coordination rule + the core `staining-analysis-presentation` skill. Keep `qupath-pathology` and `fiji-skill` independent single-source-of-truth skills. Expose `fiji-skill` to Antigravity & Claude Code via symlinks, expose `staining-analysis-presentation` to Codex & Claude Code via symlinks (avoiding Antigravity dual-discovery), and append a concise (~15-line) reversible collaboration block to `~/.codex/AGENTS.md`. | **Pros**: Proactive export alignment + reactive backfill callbacks across Antigravity & Codex; zero context bloat (each skill remains progressively disclosed); zero fork/sync drift with upstream skills; single source of truth shared across all 3 harnesses. **Cons**: Thin harness-specific wiring layer (`plugin.json`/`rules/AGENTS.md` for Antigravity; ~15-line block in `~/.codex/AGENTS.md` for Codex). | **Selected by User** |
| **Approach B: Standalone Downstream Skill Only** | Put only `staining-analysis-presentation` in `~/.agents/skills/` with no global coordination rule. | **Pros**: Minimal footprint. **Cons**: No proactive alignment when starting in QuPath/Fiji; higher rework rate because missing columns/LUT-locked tiles are only caught post-hoc. | Not chosen |
| **Approach C: Monolithic Fused Mega-Skill** | Merge QuPath, Fiji, stain atlas, statistics, and compositing into one giant `SKILL.md`. | **Pros**: Single skill name. **Cons**: Context bloat diluting Fiji's 9 references and approval gates; trigger collisions with installed upstream skills; severe maintenance drift. | Rejected |

---

## 3. Goals, Non-Goals, and Anti-Goals

### Goals
1. **Plugin & Tri-Agent Packaging (`staining-workflow`)**:
   - Strict `plugin.json` manifest (checked for zero name collisions against `~/.gemini/config/plugins/`).
   - Concise `rules/AGENTS.md` (plain markdown, no frontmatter, ~40–60 lines) defining proactive upstream export contracts and reactive downstream-to-upstream backfill handoffs.
   - Core skill `skills/staining-analysis-presentation/` (progressive disclosure: lean `SKILL.md`, rich `references/`, runnable `scripts/`, working `examples/`).
   - Direct tri-harness installation + auditable `install_links.sh` script:
     - Antigravity plugin: `~/.gemini/config/plugins/staining-workflow/`
     - Antigravity Fiji access: `~/.agents/skills/fiji-skill -> ~/.codex/skills/fiji-skill`
     - Codex skill + proactive rule: `~/.codex/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation` + clearly delimited ~15-line block appended to `~/.codex/AGENTS.md`
     - Claude Code skills: `~/.claude/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation` and `~/.claude/skills/fiji-skill -> ~/.codex/skills/fiji-skill`
     - **Deduplication rule**: Do NOT place `staining-analysis-presentation` inside `~/.agents/skills/`, preventing duplicate discovery alongside `~/.gemini/config/plugins/staining-workflow/skills/`.
2. **Expanded 3-Scale Staining Knowledge Base (`references/stain-atlas.md`)**:
   - Preserve and verify every stain from the source WeChat article (Appendix A), explicitly correcting known inaccuracies (`Sirius Red` = 天狼星红染色, not "猩红热染色"; Annexin V/PI Q1–Q4 quadrant notation is primarily flow cytometry; BODIPY 493/503 ex vivo cryosection/live-cell vs in-vivo clarification; Sudan IV / Scarlet Red equivalence; Sirius Red polarized-light requirement for Type I/III collagen distinction).
   - Incorporate `WGA` and `Prussian Blue` from the article's case figures and expand across major organ/research domains:
     - **Cell**: DAPI/Hoechst, Phalloidin, JC-1/TMRE, EdU/BrdU, Annexin V/PI, SA-β-gal (senescence), MitoTracker/LysoTracker, γ-H2AX foci, IF colocalization (Pearson's r / Manders' M1/M2).
     - **Tissue/Section**: H&E (architecture, lesion/necrotic core area, histological scores, mitotic count), Masson's Trichrome (dual metric: absolute area + % normalized to total tissue/heart), Sirius Red (brightfield collagen % + polarized Type I/III ratio), PAS & PASM, Oil Red O / Sudan Black B / Scarlet Red / BODIPY 493/503 / Nile Red, IHC-DAB (H-score 0–300, Positive %, AOD/IOD, Allred/IRS), mIF / Multiplex IHC (per-sample phenotype %, cells/mm² density), TUNEL / Cleaved Caspase-3, WGA (nested single-cell cardiomyocyte cross-sectional area), Prussian Blue / Perls (color-deconvolved qualitative + optional iron area), Bone/Cartilage (Safranin O/Fast Green OARSI, Alizarin Red S, Alcian Blue, TRAP N.Oc/BS), Neuro (Nissl/Cresyl Violet, Luxol Fast Blue, NeuN/GFAP/Iba1 IF), Vascular (EVG, α-SMA/CD31).
     - **In-Vivo / Real-Time**: GFP/RFP reporter mice, Bioluminescence (Luciferin-Luc total flux p/s longitudinal), BODIPY, DHE (superoxide/ROS), NIRF/ICG biodistribution.
   - Each stain entry documents: visual appearance, mechanism, biological meaning (caption-ready), gold-standard primary + normalization metrics, recommended presentation form(s), statistical replicate unit, common pitfalls, and upstream QuPath/Fiji extraction fields.
3. **Top-Journal Presentation Forms & Statistical Engine (`references/presentation-and-stats.md`, `scripts/run_stats.py`)**:
   - **8 Presentation Forms**:
     - **Form 1**: Multi-group bar+scatter (open-outline *Eur Heart J* style & solid filled `+`/`-` treatment-matrix *Gut* style)
     - **Form 2**: Two-group bar+scatter (with dashed lesion/ROI contours on microscopy tiles)
     - **Form 3**: Grouped paired comparisons (e.g., Sham pair vs TAC pair) + Violin/SuperPlot (*Science Advances* style with exact P-values for nested single-cell distributions like WGA)
     - **Form 4**: Qualitative spatial & color-deconvolution layout (low-mag + high-mag inset + separated stain/fluorescence channels + dashed ROI contour, **explicitly no statistics**, *Cell* 2025 style)
     - **Form 5**: Experimental timeline schematic + representative tissue sections + **dual-metric** paired bar charts (absolute area + normalized ratio, *Nature* 2023 style)
     - **Form 6 (Extension)**: Longitudinal / time-course line + mean±SEM/SD ribbon (IVIS bioluminescence / serial endpoints)
     - **Form 7 (Extension)**: Ordinal / semi-quantitative scoring (stacked proportion bar or strip+median for H&E/OARSI/IHC grades)
     - **Form 8 (Extension)**: Cohort/sample-level multiplex & correlation summary (aggregating QuPath `detections.csv` class labels into per-sample phenotype `%` / `cells/mm²`, stacked composition bar, marker heatmap, Pearson/Spearman correlation scatter, or plotting externally computed `scimap`/`squidpy` spatial summary metrics).
   - **Statistical Decision & Guardrail Engine**:
     - Pseudoreplication detection & handling: distinguishes biological replicate (`bio_replicate_id`, e.g., animal/patient/slide) from technical observations (cells/FOVs). Defaults to biological-replicate aggregation for standard tests OR `statsmodels.MixedLM` linear mixed-effects modeling when nested cell-level inference is requested, visualized as SuperPlots / Violin+animal-means. Never runs naive independent tests across pooled cells from multiple animals.
     - Assumption checks: Shapiro-Wilk normality + Levene homogeneity (with small-N power warning when N < 6), routing cleanly across unpaired/Welch/paired t-test, Mann-Whitney/Wilcoxon, One-way ANOVA (+ Tukey/Dunnett/Sidak), Welch ANOVA (+ Games-Howell), Kruskal-Wallis (+ Dunn with BH/Holm), and Two-way ANOVA (main effects + interaction P-value + simple-effects post-hoc).
     - Exact P-value (`P < 0.001`, `P = 0.005`) or star (`*`, `**`, `***`, `****`, `ns`) modes.
4. **Bidirectional Handoff & Declarative Backfill Loop (`references/handoff-and-backfill.md`, `scripts/validate_inputs.py`)**:
   - **Native v1 adapters**: First-class column-alias recognition for QuPath (`detections.csv`, `annotations.csv`, `tma_h_scores.csv`, GeoJSON ROI annotations) and Fiji (`Results.csv`), plus flexible manifest `column_map` for CellProfiler, HALO, IVIS Living Image, or Prism CSV/TSV/XLSX exports.
   - **Pre-rendered RGB Image Contract (User Decision 1A)**: `validate_inputs.py` inspects every referenced microscopy tile using `tifffile`/`Pillow`. It requires 8-bit RGB display tiles (`PNG`, `JPG`, or 8-bit 3-channel `TIFF`) whose group-wide Brightness/Contrast (LUT) were locked in QuPath/Fiji. If any tile is raw 16-bit grayscale, floating-point, or a multi-channel `(C, Y, X)` / `(Z, C, Y, X)` stack, `validate_inputs.py` flags `raw_unrendered_image_needs_lut_lock` (`NEEDS_BACKFILL`) and routes back to `fiji-skill` or `qupath-pathology` to apply identical group-wide LUT ranges and export 8-bit RGB tiles.
   - **Modality-Specific Calibration Modes**: Every image panel declares `calibration_mode`:
     - `microscopy` (default for Cell & Tissue): requires `um_per_px` (from manifest or embedded TIFF resolution tags) -> draws accurate `μm` scale bar; missing value triggers `missing_scale_calibration` backfill.
     - `macro`: requires `mm_per_px` -> draws accurate `mm` scale bar (e.g., whole heart/organ gross sections).
     - `radiance`: for Scale-3 IVIS/NIRF in-vivo panels -> requires shared `radiance_min`, `radiance_max`, `radiance_unit` (e.g., `p/s/cm²/sr`) and optional colormap -> renders a shared pseudocolor colorbar instead of a `μm` bar.
     - `none`: for whole-well plate photos (e.g., Crystal Violet / Alizarin Red S 6-well plates) -> omits scale bar cleanly without blocking.
   - **Declarative Pause-and-Resume Backfill Protocol**: `validate_inputs.py` never executes QuPath/Fiji directly; it writes a deterministic `backfill_tickets.json` listing each gap (`target_skill`, `gap_type`, `missing_item`, `why_required`, `expected_output_contract`, `recipe_id` referencing verified QuPath Groovy / Fiji IJ1 patterns in `references/handoff-and-backfill.md`, and `resume_command`). The agent pauses plotting, activates `qupath-pathology` or `fiji-skill` (strictly honoring `fiji-skill`'s user-approval gate before mutating macros), generates the missing artifact, and re-runs `validate_inputs.py` to resume.
5. **Depth B Publication Compositing & Bilingual Captioning (`scripts/plot_stats.py`, `scripts/compose_figure.py`, `scripts/generate_captions.py`)**:
   - Editable vector output guarantee: `pdf.fonttype = 42`, `svg.fonttype = 'none'`, 300/600 DPI PNG previews.
   - `compose_figure.py` aligns microscopy grids (uniform aspect crop, contrast-aware calibrated scale bar or shared radiance colorbar, zoom-box + high-mag inset, dashed ROI polygon overlay from QuPath GeoJSON or manifest coordinates, directional arrows, group/stain headers, channel labels, optional Form 5 experimental timeline schematic) with statistical panels into `figure_composite.{pdf,svg,png}` **AND** exports every sub-panel independently in `panels/` for Illustrator/Inkscape editing.
   - `generate_captions.py` generates bilingual (English journal-ready + Chinese group-meeting) Figure Legend, Results draft, and Statistical Methods strictly populated from `stats_summary.json` and `manifest` metadata (zero unverified or hallucinated numbers).
6. **Testing & Skill TDD Verification**:
   - Comprehensive automated `pytest`/`unittest` suite covering QuPath/Fiji alias ingestion, all backfill gap triggers (including 16-bit raw stack detection, missing denominator, pseudoreplication without `bio_replicate_id`, missing calibration, valid IVIS radiance mode), statistical accuracy across Forms 1–8, vector PDF/SVG/PNG rendering, and caption number fidelity.
   - `writing-skills` TDD cycle (RED baseline scenarios without skill -> GREEN verification with skill -> REFACTOR loophole closure).

### Non-Goals
- Re-implementing WSI segmentation, StarDist/Cellpose detection, Fiji thresholding/filtering, or 16-bit raw image LUT rendering in Python (delegated upstream to `qupath-pathology` and `fiji-skill`).
- Raw 100k-cell spatial point-pattern modeling (`cKDTree`, neighborhood graphs, tissue-compartment infiltration inference — delegated to `scimap`/`squidpy`, while Form 8 plots their summary outputs).
- Interactive HTML review dashboards (Depth C declined by user).
- Copying/forking upstream `qupath-pathology` or `fiji-skill` source files.
- Requiring R, `cv2`, `skimage`, or paid software.

### Anti-Goals (Explicitly Prevented Failure Modes)
- **Silent pseudoreplication**: Running naive tests across pooled cells/FOVs from a few animals.
- **Per-tile auto-contrast or fabricated calibrations**: Auto-stretching fluorescence intensity differently per group, drawing uncalibrated scale bars, or inventing statistics for Form 4 qualitative panels.
- **Hallucinated manuscript numbers**: Captions or Results text disagreeing with `stats_summary.json`.
- **Dead-end crashes on missing exports**: Throwing raw tracebacks instead of emitting structured backfill tickets routed to `qupath-pathology`, `fiji-skill`, or `user_metadata`.
- **Bypassing `fiji-skill` approval gates**: Executing mutating Fiji macros during backfill without user approval.
- **Uneditable bitmap-only figures**: Delivering flattened PNGs without editable vector PDF/SVG and standalone sub-panels.

---

## 4. Technical Architecture & Constraints

### Verified Local Python Stack (Zero New Dependencies Required)
Verified on `/Users/chenpg/anaconda3/bin/python3`:
- `numpy 2.2.6`, `pandas 2.3.3`, `scipy 1.16.3`, `statsmodels 1.14.6`
- `matplotlib 3.10.3`, `seaborn 0.13.2`
- `Pillow 10.4.0`, `tifffile 2023.4.12`
- `PyYAML 6.0.1`, `openpyxl 3.1.5`
- (`cv2` and `skimage` are absent and MUST NOT be imported.)

### Repository & Deployment Layout
```text
/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/
├── PRD/
│   ├── 2026-12-19-staining-workflow-design.md   # This design document
│   └── execution-plan-prd.md                    # Implementation plan saved as PRD
├── scripts/
│   └── install_links.sh                         # Auditable tri-harness install & verification script
├── plugin/                                      # Installed/synced to ~/.gemini/config/plugins/staining-workflow/
│   ├── plugin.json                              # Strict Antigravity plugin manifest
│   ├── README.md                                # Human-facing overview & usage guide
│   ├── rules/
│   │   └── AGENTS.md                            # Always-on Antigravity coordination & backfill rule (~40–60 lines)
│   └── skills/
│       └── staining-analysis-presentation/
│           ├── SKILL.md                         # Concise workflow, guardrails, routing, quick reference
│           ├── references/
│           │   ├── stain-atlas.md               # Expanded 3-scale stain encyclopedia + article error corrections
│           │   ├── presentation-and-stats.md    # 8 top-journal forms + statistical decision tree
│           │   └── handoff-and-backfill.md      # QuPath/Fiji adapters, manifest spec, Groovy/IJ1 backfill recipes
│           ├── scripts/
│           │   ├── common.py                    # Shared I/O, column alias resolver, journal style presets
│           │   ├── validate_inputs.py           # Pre-flight validator, 16-bit/RGB & calibration checker, backfill ticket generator
│           │   ├── run_stats.py                 # Automated stats + pseudoreplication guard + methods snippet
│           │   ├── plot_stats.py                # Standalone editable vector plots (Forms 1,2,3,5,6,7,8)
│           │   ├── compose_figure.py            # Depth-B Multi-Panel compositor (RGB grid + bars/insets/ROIs/timeline/colorbar + stats)
│           │   └── generate_captions.py         # Fact-locked EN/CN Figure Legend & Results generator
│           └── examples/
│               ├── manifest_form5_nature_masson.yaml
│               └── manifest_form3_sciadv_wga.yaml
└── tests/
    ├── test_validate_and_backfill.py
    ├── test_stats_engine.py
    ├── test_plotting_and_compositing.py
    ├── test_captions.py
    └── fixtures/                                # Synthetic QuPath/Fiji CSV/XLSX/GeoJSON/8-bit RGB & 16-bit TIFF generators
```

### Tri-Harness Integration Details
1. **Antigravity**:
   - `~/.gemini/config/plugins/staining-workflow` installed from `plugin/` (verified via `GetAllPlugins` or disk parse check; copy/sync if symlinked plugin roots are skipped by the desktop cache).
   - `~/.agents/skills/fiji-skill -> ~/.codex/skills/fiji-skill`.
   - `staining-analysis-presentation` is NOT placed in `~/.agents/skills/` to prevent duplicate discovery in Antigravity.
2. **Codex**:
   - `~/.codex/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation`.
   - Append a ~15-line delimited block (`<!-- STAINING-WORKFLOW:START -->` ... `<!-- STAINING-WORKFLOW:END -->`) to `~/.codex/AGENTS.md` encoding proactive upstream export alignment and reactive backfill routing between `fiji-skill`, `qupath-pathology`, and `staining-analysis-presentation` (preserving all existing sections intact and idempotent across re-runs).
3. **Claude Code**:
   - `~/.claude/skills/staining-analysis-presentation -> ~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation`.
   - `~/.claude/skills/fiji-skill -> ~/.codex/skills/fiji-skill` (alongside existing `~/.claude/skills/qupath-pathology`).

### Bidirectional Workflow Summary
```text
[Upstream: qupath-pathology / fiji-skill]
        │  1. Proactive export (Antigravity plugin AGENTS.md / Codex AGENTS.md):
        │     CSV/XLSX with bio_replicate_id + normalization denominator
        │     + group-LUT-locked 8-bit RGB tiles + calibration (um_per_px / mm_per_px / radiance)
        ▼
[Downstream: staining-analysis-presentation]
        │  2. `python3 scripts/validate_inputs.py --manifest staining_manifest.yaml`
        │
        ├── status == NEEDS_BACKFILL ──► Emit `backfill_tickets.json`
        │                                 - Pause plotting cleanly (exit code 2)
        │                                 - Route to qupath-pathology / fiji-skill (with Fiji approval gate!) / user_metadata
        │                                 - Re-run validate_inputs.py once missing artifact lands
        │
        └── status == READY ──► 3. `run_stats.py` -> stats_summary.json + stats_table.csv + methods_stats_snippet.md
                            ──► 4. `plot_stats.py` -> standalone panels/stat_*.{pdf,svg,png}
                            ──► 5. `compose_figure.py` -> figure_composite.{pdf,svg,png} + standalone panels/img_*.{pdf,svg,png}
                            ──► 6. `generate_captions.py` -> captions_en_cn.md (fact-locked to stats_summary.json)
```

---

## 5. Summary of Decisions

### Explicitly Decided by User
1. Extend the WeChat article *《高分文章中，染色结果是如何呈现的》* into a reusable downstream staining analysis and presentation skill.
2. Position it downstream of `qupath-pathology`, `fiji-skill`, and related image-analysis skills with **bidirectional feedback**.
3. Deliver **Depth B**: automated statistics + editable vector charts + automated multi-panel compositing of representative microscopy grids with calibrated scale bars/annotations + standalone sub-panels + bilingual legends/methods (no Depth C interactive HTML).
4. Adopt **Architecture A**: Antigravity Plugin coordination suite rather than a monolithic fused mega-skill.
5. **Image Input Contract (1A)**: Strictly require pre-rendered, group-LUT-locked 8-bit RGB tiles from QuPath/Fiji; trigger `NEEDS_BACKFILL` on raw 16-bit or multi-channel stacks.
6. **Tri-Harness Direct Installation**: Directly install/wire up Antigravity + Codex + Claude Code symlinks/plugin and append the ~15-line delimited collaboration block to `~/.codex/AGENTS.md`.

### Architectural Calls Made by Assistant (Please Verify While Reading)
1. **Declarative Backfill & Pause/Resume Loop** (Builder Q1): `validate_inputs.py` emits declarative `backfill_tickets.json` referencing verified Groovy/IJ1 recipes in `references/handoff-and-backfill.md`, rather than trying to execute QuPath/Fiji blindly from Python (preserving `fiji-skill`'s mandatory user-approval rule and avoiding brittle unverified auto-execution).
2. **Modality Calibration Modes & v1 Native Adapters** (Builder Q4): Support `microscopy` (`um_per_px`), `macro` (`mm_per_px`), `radiance` (shared IVIS/NIRF colorbar), and `none` (whole-well) calibration modes; v1 native alias adapters cover **QuPath** and **Fiji**, with other tools (CellProfiler/HALO/IVIS/Prism) supported via manifest `column_map`.
3. **Form 8 Spatial Scope** (Builder Q5): Form 8 aggregates sample/cohort summaries (including per-sample phenotype `%` and `cells/mm²` from QuPath `detections.csv`, heatmaps, correlations, and plotting pre-computed spatial summary metrics) while delegating raw 100k-cell spatial point-pattern inference to `scimap`/`squidpy`.
4. **Naming & Layout**: Plugin `staining-workflow`, core skill `staining-analysis-presentation`, repo & PRD under `/Users/chenpg/.gemini/antigravity/scratch/staining-workflow/`, zero-install pure Python scientific stack.
5. **Nested Single-Cell Statistics Default**: Default to biological-replicate aggregation (or optional `statsmodels.MixedLM` nested model) + SuperPlot/Violin+animal-means visualization to guarantee zero silent pseudoreplication.

### Left to the Builder
- Internal helper decomposition and exact CLI flags for `scripts/*.py` (must support `--help`, deterministic JSON outputs, and explicit exit codes: `0` success, `2` needs backfill, `1` error).
- Exact hex color palettes for journal presets (`nature`, `cell`, `ehj`, `gut`, `science_advances`, `okabe_ito`) ensuring colorblind safety and vector editability.
- Synthetic test data/image fixture implementation and TDD pressure-test prompt design.
- Typography sizing/spacing polish (Arial/Helvetica with DejaVu Sans fallback).

---

## Appendix A: Verified Source Inventory from Reference WeChat Article

- **Source**: *高分文章中，染色结果是如何呈现的* — 原创 · HengQin，公众号「不如好好学生信吧」，2025-12-02（URL: `https://mp.weixin.qq.com/s/hHFtwg0epblrSBSKt-ajZA`）

### A.1 Complete 3-Scale Stain Inventory to Preserve (20 Base Entries + 2 Case-Figure Stains)
1. **Cell Scale (5)**:
   - `DAPI` — 蓝色荧光核染色；结合 dsDNA AT 富集区小沟；核定位、分裂期染色体凝缩、核碎裂（早凋）。
   - `Phalloidin-488` — 绿色丝状网络；结合 F-actin（不结合 G-actin）；细胞铺展/迁移、伪足侵袭潜能、应力纤维收缩力。
   - `JC-1` — 红↔绿荧光比率变化；高 Δψm 聚合体（红）vs 低 Δψm 单体（绿）；线粒体膜电位动态，红/绿↓提示早凋或线粒体毒性。
   - `EdU-Click 594` — 红色核内 puncta；胸苷类似物掺入新合成 DNA；S 期增殖指数，与 Ki67 互补。
   - `Annexin V-AF488 + PI` — 膜外绿圈 + 核内红染；Annexin 结合外翻 PS、PI 进入破膜细胞；判定早凋/晚凋/坏死阶段。*(Correction note to include in atlas: Q1–Q4 quadrant convention is primarily flow cytometry; fluorescence microscopy quantifies dual-positive/single-positive cell percentages.)*
2. **Tissue / Section Scale (11 Table Entries + 2 Case-Figure Entries = 13)**:
   - `H&E` — 核蓝-质红-胞外粉；苏木素⇌核酸、伊红⇌蛋白；组织结构完整性、炎症浸润、核分裂像、病灶面积 (`Lesion area`)。
   - `Masson's Trichrome` — 胶原蓝、肌纤维红、核黑蓝；酸性品红+苯胺蓝分级染色；蓝色面积%评估纤维化、肌肉/胶原比值评估再生潜能。
   - `PAS` — 糖原/黏蛋白洋红；过碘酸氧化→醛基与 Schiff 试剂；杯状细胞黏液分泌、肌肉糖原储备/耗竭。
   - `TUNEL-FITC` — 绿色核点；TdT 标记断裂 DNA 3'-OH；阳性核%（凋亡指数），与 cleaved-Casp3 互验。
   - `IHC (DAB)` — 棕褐色沉淀；HRP 催化 DAB 显色；蛋白定位 + 半定量 H-score / 阳性面积%（如 PD-L1、COLI、FN、α-SMA）。
   - `Oil Red O` — 脂滴猩红、核淡蓝；脂溶偶氮染料⇌中性脂质；脂肪变性面积%（NAFLD、动脉斑块脂质面积、肌内脂质）。
   - `Sudan Black B` — 脂滴蓝黑-黑；亲脂重氮染料⇌中性脂质+磷脂；骨髓巨噬细胞脂质沉着、Niemann-Pick 贮积病。
   - `Scarlet Red` — 脂滴鲜红；偶氮染料⇌中性脂质；与苏丹 IV 同源用途（脂肪栓塞、皮下脂肪坏死）。*(Clarify synonymity with Sudan IV in atlas.)*
   - `BODIPY 493/503` — 绿色荧光颗粒（493 Ex / 503 Em）；亲脂性硼-二吡咯甲烷⇌脂滴；活细胞/冷冻切片脂滴动态追踪、多通道成像（棕色脂肪转化）。
   - `Nile Red` — 荧光随极性绿→红（543 Ex / 590 Em）；亲脂吩噁嗪⇌疏水环境；流式 FAT / 高通量药物筛选脂变。
   - `Sirius Red` — 胶原猩红、背景淡黄；强酸性偶氮染料⇌胶原碱性氨基酸；胶原面积%定量，偏振光下区分 I 型（红/黄）与 III 型（绿）胶原。*(Explicit error correction: the source article miswrote Chinese name as "猩红热染色"; correct name is 天狼星红染色.)*
   - `WGA` *(from Form 3 case figure)* — 荧光标记细胞膜糖蛋白；心肌细胞横截面积 (`Relative cross-sectional area`, single-cell nested distribution -> Violin/SuperPlot)。
   - `Prussian Blue` *(from Form 4 case figure)* — 普鲁士蓝（Perls 反应）检出组织铁沉积，核固红复染；常配颜色通道解卷积展示铁/核/红细胞空间分布。
3. **In-Vivo / Real-Time Scale (4)**:
   - `GFP/RFP 报告鼠` — 全身/局部荧光；转基因启动子驱动荧光蛋白；追踪干细胞/癌细胞迁移、时空表达图谱。
   - `Luciferin-Luc` — 生物发光强度 ∝ 细胞数；ATP + O₂ 催化荧光素发光；肿瘤负荷纵向量化、药效/药代活体评价。
   - `BODIPY 493/503` — 绿色脂滴荧光（明确区分于组织冷冻切片的活体/离体实时成像模式）。
   - `DHE（超氧阴离子）` — 红色荧光；氧化生成 ethidium 结合 DNA；ROS 水平、氧化应激与抗氧化药效评价。

### A.2 Exact Top-Journal Case Figures Preserved as Presentation Templates (Forms 1–5)
1. **Form 1 (Multi-group 2×2 Bar+Scatter)**:
   - *Eur Heart J* (2024.08, TRAP1 atherosclerosis): Left 2×2 `Masson` + 2×2 `Sirius Red` grids (or 2×2 `H&E` with white dashed lesion outlines), right open-outline colored bars with overlaid circular data points, error bars, `***` brackets; metrics `%Necrotic core`, `Collagen area (% of plaque area)`, `Lesion area (×10^5 μm^2)`.
   - *Gut* (2024.06, MFGE8 intestinal fibrosis): 6-row (`H&E`, `Masson`, `Sirius Red`, `COLI`, `FN`, `αSMA`) × 4-column (`DSS Control`, `DSS MFGE8`, `NO DSS Control`, `NO DSS MFGE8`) histology grid with directional black arrows + solid-filled 4-group bar+scatter plots with `+`/`-` treatment-matrix X-axis (`DSS` / `MFGE8`) and `*`/`**`/`****` brackets (`% Fibronectin Positive Area`, `% Collagen I Positive Area`, `% Smooth Muscle Actin Positive Area`).
2. **Form 2 (Two-group Bar+Scatter)**:
   - *Apoe*^KO mice (`HFD+Vehicle` vs `HFD+G-TPP`): 2×2 grid (`Oil Red O` top, `H&E` bottom) with white dashed plaque outlines & `100 μm` scale bar + two side-by-side 2-group open-outline bar+dot charts (`Oil Red O area (×10^5 μm^2)`, `Lesion area (×10^5 μm^2)`).
3. **Form 3 (Grouped Pairs + Violin Plot for Single-Cell Distributions)**:
   - *Science Advances* (2024.05, PRODH pressure-overload cardiac remodeling): 4×4 grid (`HE` 1 mm, `Masson` 1 mm, `WGA` 50 μm, `DHE` 50 μm across `Sham`/`TAC` × `AAV9-Vector`/`AAV9-PRODH`) + 2×2 right plot grid combining paired bars (`Fibrosis rate (%)`, `DHE fluorescence intensity (fold of control)`, `GSH/GSSG`) with Violin plot (`Relative cross-sectional area (fold of control)` with median/quartile lines) and exact `P` values (`P < 0.001`, `P = 0.005`).
4. **Form 4 (Qualitative Channel Deconvolution — Explicitly No Statistics)**:
   - *Cell* (2025.09, E0771 bone metastasis Prussian Blue): Horizontal rows (`Normal` vs `Metastatic (E0771)`) showing high-mag inset + low-mag longitudinal section with scale bar + arrow (`→`) + 3 color-deconvolved panels (`Channel 1 (Prussian blue)`, `Channel 2 (nuclear fast red)`, `Channel 3 (red blood cells)`) + green dashed `Tumor region` contour; zero statistical bar plots.
5. **Form 5 (Experimental Timeline + Dual-Metric Absolute & Normalized Bar Charts)**:
   - *Nature* (2023.06, CPT1B/FAO adult mouse heart regeneration): Left panel pairs an experimental timeline schematic (`0`–`10`–`31 Time (days)`, `I-R`, `TAM`, `Analysis`) above Masson heart cross-sections (`Control` vs `Cpt1b^iKO`); right panel displays dual paired bar+dot charts (`Total fibrotic area (mm^2)` alongside `Total fibrotic area normalized to heart size (%)`) with circle vs square per-group markers and `*` brackets.
