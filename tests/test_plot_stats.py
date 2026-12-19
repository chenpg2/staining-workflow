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
    text_ys = sorted(round(t.get_position()[1], 4) for t in ax.texts)
    assert len(set(text_ys)) >= 4
    plt.close(fig)


def test_render_forms_1_3_5_6_7_8_produce_editable_svg_and_pdf(tmp_path):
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
    assert "% Fibronectin Positive Area" in svg_text
