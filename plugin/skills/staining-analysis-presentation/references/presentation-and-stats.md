# Top-Journal Presentation Forms (Forms 1–8) & Statistical Decision Tree

Extended from the 5 top-journal case studies in *《高分文章中，染色结果是如何呈现的》* plus 3 essential biomedical extensions.

---

## Part 1: The 8 Publication Presentation Forms

| Form | Top-Journal Reference Idiom | Visual Layout | Plot Type (`plot_type`) | Typical Stains & Designs |
| :--- | :--- | :--- | :--- | :--- |
| **Form 1A** | *Eur Heart J* (2024.08, TRAP1 atherosclerosis) | Left 2×2 histology grid (`Masson`, `Sirius Red`, or `H&E` with white dashed lesion outlines) + right open-outline colored bars with hollow circular individual points & `***` brackets | `bar_open` (`journal_preset: ehj`) | 4-group 2×2 factorial (genotype × diet); `%Necrotic core`, `Collagen area (% of plaque area)`, `Lesion area (×10⁵ μm²)` |
| **Form 1B** | *Gut* (2024.06, MFGE8 intestinal fibrosis) | Left 6-row × 4-column histology/IHC grid (`H&E`, `Masson`, `Sirius Red`, `COLI`, `FN`, `αSMA`) with black directional arrows + right solid filled bars with `+`/`-` treatment-matrix X-axis | `bar_matrix` (`journal_preset: gut`) | 4-group drug/model matrix (`DSS +/-`, `Drug +/-`); `% Positive Area` |
| **Form 2** | *Apoe* KO 2-group vascular plaque (`HFD+Vehicle` vs `HFD+G-TPP`) | Left 2×2 grid (`Oil Red O` + `H&E` with white dashed plaque outlines & `100 μm` bar) + right 2-group bar+dot plots | `bar_open` or `bar_filled` | 2-group intervention vs. vehicle; `Oil Red O area`, `Lesion area`, `TUNEL+ %` |
| **Form 3** | *Science Advances* (2024.05, PRODH cardiac remodeling) | Left 4×4 grid (`HE` 1 mm, `Masson` 1 mm, `WGA` 50 μm, `DHE` 50 μm across `Sham` pair & `TAC` pair) + right 2×2 grid mixing paired bar charts with **Violin/SuperPlot** & exact `P` values | `bar_paired` + `violin_superplot` (`journal_preset: science_advances`) | Grouped pairs (`Sham`/`TAC` × `Vector`/`Gene`); tissue metrics as bars, single-cell distributions (`WGA` CSA) as Violin+SuperPlot |
| **Form 4** | *Cell* (2025.09, E0771 bone metastasis Prussian Blue) | Horizontal rows (`Normal` vs `Metastatic`): high-mag inset + low-mag overview (with scale bar) + 3 color-deconvolved panels (`Ch1`, `Ch2`, `Ch3`) + dashed ROI contour; **zero statistics** | Qualitative only (`form: form4`) | Prussian Blue iron deconvolution, qualitative spatial localization, multi-channel architecture proofs |
| **Form 5** | *Nature* (2023.06, CPT1B/FAO heart regeneration) | Top experimental timeline (`0` → `10` → `31 days`) above Masson heart sections + right **dual-metric** paired bar charts (`Total fibrotic area (mm²)` + `Fibrotic area normalized to heart size (%)`) with circle vs. square markers | `bar_dual` (`journal_preset: nature`, `dual_metric: true`) | Fibrosis / infarct / steatosis where organ size may confound absolute area |
| **Form 6** *(Ext.)* | IVIS / longitudinal serial biopsy | Representative timepoint tiles with shared `radiance` colorbar + right line plot with mean ± SEM ribbon | `line_longitudinal` (`calibration_mode: radiance`) | `Luciferin-Luc` total flux (`p/s`), `NIRF/ICG`, serial time-course staining |
| **Form 7** *(Ext.)* | Pathology grading (OARSI, NAS, IHC 0–3+) | Representative graded tiles + stacked proportion bar (`ordinal_stacked`) or strip plot with median/IQR (`ordinal_strip`) | `ordinal_strip` or `ordinal_stacked` | `H&E` injury grade, `Safranin O` OARSI score, `Sudan Black B` score |
| **Form 8** *(Ext.)* | Multiplex IF / TMA cohort summary | Representative mIF merged/channel tiles + stacked phenotype composition bar (`mif_stacked`), correlation scatter (`correlation_scatter`), or marker summary bars | `mif_stacked` / `correlation_scatter` | QuPath `detections.csv` aggregated per patient/slide (`%`, `cells/mm²`), marker-clinical correlation |

---

## Part 2: Statistical Decision Tree & Pseudoreplication Rules

### Step 1 — Identify the Biological Statistical Unit (CRITICAL)
- **Rule**: The independent sample size `N` is ALWAYS the **biological replicate** (animal, patient, independent culture well, or independent slide — `bio_replicate_id`), NEVER the count of segmented cells or microscopy fields of view (FOVs).
- **Single-cell / multi-FOV stains** (`WGA`, `Phalloidin`, `γ-H2AX`, `DAPI`, multiple FOVs per slide):
  - `validate_inputs.py` BLOCKS (`NEEDS_BACKFILL`) if `observation_unit: cell|fov` lacks `bio_replicate_id`.
  - `run_stats.py` defaults to `nested_model: bio_replicate_mean` (aggregates cells/FOVs to per-animal means before hypothesis testing) OR supports `nested_model: mixedlm` (linear mixed-effects model with random intercept per `bio_replicate_id`).
  - `plot_stats.py` (`violin_superplot`) displays BOTH the full single-cell distribution (violin + translucent jitter) AND bold biological-replicate mean markers so readers see both variance layers transparently.

### Step 2 — Check Data Distribution & Edge Cases
1. **Qualitative Form 4**: Do NOT run or fabricate statistical tests (`status: qualitative_only`).
2. **Zero-variance group** (e.g., all-zero `Sham` fibrosis `[0, 0, 0, 0]`): Shapiro-Wilk and Welch's t-test break or emit `NaN`; `run_stats.py` flags `zero_variance_group_detected` and routes to non-parametric Mann-Whitney U / Kruskal-Wallis with Holm correction.
3. **Small N caveat (`N < 6` per group)**: Shapiro-Wilk has low power; `run_stats.py` logs `small_n_normality_low_power` so the researcher can verify domain expectations.

### Step 3 — Route by Experimental Design

| Design (`design`) | Parametric Path (Normal + Equal Var) | Heteroscedastic Path (Normal + Unequal Var) | Non-Parametric / Ordinal / Zero-Variance Path |
| :--- | :--- | :--- | :--- |
| **2 independent groups** (`auto` / `two_group`) | Unpaired two-tailed Student's t-test | Two-tailed Welch's t-test | Two-tailed Mann-Whitney U test |
| **2 paired groups** (`paired`) | Paired two-tailed Student's t-test | Paired t-test (check difference normality) | Wilcoxon signed-rank test |
| **≥3 groups, 1 factor** (`auto` / `multi_group`) | One-way ANOVA + Tukey's HSD | Welch's pairwise t-tests + Holm adjustment | Kruskal-Wallis + Holm-adjusted pairwise Mann-Whitney U |
| **2×2 factorial** (`two_way`) | Two-way ANOVA (main effects + interaction `P`) + Sidak post-hoc | Two-way ANOVA + Welch/Sidak post-hoc | Two-way ANOVA omnibus + Holm-adjusted Mann-Whitney U post-hoc |
| **Ordinal scores** (`ordinal`) | *Never treat bounded 0–3/0–6 grades as Gaussian* | — | Mann-Whitney U (2 groups) or Kruskal-Wallis + Holm (≥3 groups) |
| **Longitudinal** (`longitudinal`) | Per-timepoint comparison + per-animal trapezoidal AUC comparison | Per-timepoint Welch + AUC | Per-timepoint Mann-Whitney + AUC Mann-Whitney |
| **Correlation** (`correlation`) | Pearson `r` (when bivariate normal) | — | Spearman rank `ρ` (default, robust to outliers & monotonic trends) |

### Step 4 — P-Value Display & Editable Vector Rules
- **Exact P-values** (`p_style: exact`, preferred by *Science Advances* & *Nature* journals): `P < 0.001`, `P = 0.005`, `P = 0.14`.
- **Significance stars** (`p_style: stars`, common in *Eur Heart J* & *Gut*): `*P < 0.05`, `**P < 0.01`, `***P < 0.001`, `****P < 0.0001`, `ns` (not significant).
- **Vector editability**: Always write `.pdf` (`pdf.fonttype = 42`), `.svg` (`svg.fonttype = 'none'`), and 300/600 DPI `.png`, plus standalone `panels/` sub-figures for final Illustrator/Inkscape assembly.
