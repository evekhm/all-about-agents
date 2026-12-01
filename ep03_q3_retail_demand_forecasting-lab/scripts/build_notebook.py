"""Generates retail_demand_forecasting_lab.ipynb (valid nbformat v4 for Google Colab & local Jupyter)."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

LAB_ROOT = Path(__file__).resolve().parents[1]
OUT_NB = LAB_ROOT / "retail_demand_forecasting_lab.ipynb"


def build_notebook() -> nbf.NotebookNode:
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }

    cells = [
        nbf.v4.new_markdown_cell(
            "# Episode 03 · Q3 — Retail Demand Forecasting & Honest LLM Scoping\n\n"
            "Companion Colab notebook for **Episode 03 · Question 03** (and empirical Tier 0 proof for **Question 02**).\n\n"
            "You will:\n"
            "1. Generate 2 years of synthetic daily retail demand across **three SKU regimes** (dense, cold-start, intermittent tail) with **partial-day stockout censoring** (`sales = min(demand, on_hand)`).\n"
            "2. **Break it:** Reproduce the stockout **death spiral** and the **summed daily P90** safety-stock inflation trap on Q3's exact Newsvendor SKUs (**Cut Fruit** `P55`, **AA Batteries** `P90`).\n"
            "3. **Fix it:** Exclude right-censored stockout windows and predict direct **7-day cumulative** quantiles.\n"
            "4. **Model Showdown:** Compare `LightGBM`, `TimesFM`, `Croston-TSB`, and a `Text LLM` across all three regimes on WAPE, Pinball Loss, latency, and cost per 10,000 SKUs.\n"
            "5. **Sidecar A (Where the LLM Fits):** Extract structured `PromoEvent` records from unstructured merchant emails and enforce both Q3 gates: `>= 3%` out-of-sample WAPE lift and a timestamp-shuffle leakage test."
        ),
        nbf.v4.new_code_cell(
            "# Setup (works both in Google Colab and locally)\n"
            "import os, sys\n"
            "from pathlib import Path\n\n"
            "if not Path('src/data_gen.py').exists():\n"
            "    !git clone --depth 1 https://github.com/evekhm/all-about-agents.git /content/all-about-agents\n"
            "    os.chdir('/content/all-about-agents/ep03_q3_retail_demand_forecasting-lab')\n"
            "    !pip -q install lightgbm pydantic\n\n"
            "sys.path.insert(0, str(Path.cwd()))\n"
            "import matplotlib.pyplot as plt\n"
            "import pandas as pd\n"
            "from src.data_gen import generate_retail_dataset\n"
            "from src.forecasting import (\n"
            "    compare_summed_daily_vs_cumulative_p90,\n"
            "    evaluate_sidecar_a_promo_gate,\n"
            "    run_three_regime_showdown,\n"
            "    simulate_replenishment_loop,\n"
            ")\n"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 1 · Synthetic Retail Data Across Three SKU Regimes\n\n"
            "Inspect the three regimes (`dense`, `cold_start`, `intermittent`), Q3's exact Newsvendor critical fractiles (`0.55` for Cut Fruit, `0.90` for AA Batteries), and partial-day stockouts (non-zero censored sales alongside zeros)."
        ),
        nbf.v4.new_code_cell(
            "df, promo_emails = generate_retail_dataset(seed=42)\n"
            "print(f'Total rows: {len(df):,} | SKUs: {df[\"sku_id\"].nunique()} | Promo emails: {len(promo_emails)}')\n"
            "display(df.groupby(['regime', 'sku_id', 'sku_name', 'critical_fractile'])['stockout'].agg(['count', 'sum']))\n\n"
            "stockouts = df[df['stockout']]\n"
            "print('Partial-day stockouts (observed_sales > 0):', int((stockouts['observed_sales'] > 0).sum()))\n"
            "print('Full-day stockouts (observed_sales == 0):  ', int((stockouts['observed_sales'] == 0).sum()))"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 2 & 3 · Break It (Stockout Death Spiral) -> Fix It (Censored 7-Day Quantiles)\n\n"
            "Run the 8-week closed-loop replenishment simulation on **AA Batteries** (`c_u = $4.50`, `c_o = $0.50`, `P90`) and **Cut Fruit** (`c_u = $2.20`, `c_o = $1.80`, `P55`), then check the summed-daily-P90 inflation trap."
        ),
        nbf.v4.new_code_cell(
            "for sku_id in ('SKU-BATT-01', 'SKU-FRUIT-01'):\n"
            "    sku_df = df[df['sku_id'] == sku_id]\n"
            "    naive = simulate_replenishment_loop(sku_df, mode='naive', weeks=8, seed=42)\n"
            "    fixed = simulate_replenishment_loop(sku_df, mode='censored_aware', weeks=8, seed=42)\n"
            "    print(f'=== {sku_id} (fractile={fixed.critical_fractile}) ===')\n"
            "    print(f'  Naive:          fill_rate={naive.fill_rate:.1%}, newsvendor_cost=${naive.total_newsvendor_cost:,.2f}')\n"
            "    print(f'  Censored-Aware: fill_rate={fixed.fill_rate:.1%}, newsvendor_cost=${fixed.total_newsvendor_cost:,.2f}')\n\n"
            "batt_df = df[df['sku_id'] == 'SKU-BATT-01']\n"
            "p90_check = compare_summed_daily_vs_cumulative_p90(batt_df, seed=42)\n"
            "print('\\nSummed 7 daily P90 vs Direct 7-day cumulative P90 (AA Batteries):', p90_check)"
        ),
        nbf.v4.new_code_cell(
            "# Plot AA Batteries 8-week order trajectory (Naive death spiral vs Censored-Aware P90)\n"
            "batt_df = df[df['sku_id'] == 'SKU-BATT-01']\n"
            "naive_b = simulate_replenishment_loop(batt_df, mode='naive', weeks=8, seed=42)\n"
            "fixed_b = simulate_replenishment_loop(batt_df, mode='censored_aware', weeks=8, seed=42)\n"
            "weeks = list(range(1, 9))\n"
            "plt.figure(figsize=(8, 4))\n"
            "plt.plot(weeks, fixed_b.weekly_true_demand, 'k--', label='True 7-day demand')\n"
            "plt.plot(weeks, naive_b.weekly_orders, 'r-o', label=f'Naive orders (fill={naive_b.fill_rate:.1%})')\n"
            "plt.plot(weeks, fixed_b.weekly_orders, 'g-s', label=f'Censored-aware P90 (fill={fixed_b.fill_rate:.1%})')\n"
            "plt.title('AA Batteries (P90): Naive Stockout Spiral vs. Censored-Aware 7-Day Quantile')\n"
            "plt.xlabel('Week')\n"
            "plt.ylabel('Units')\n"
            "plt.legend()\n"
            "plt.grid(True, alpha=0.3)\n"
            "plt.show()"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 4 · Model Showdown Across Three SKU Regimes (Backing Up Q2 Tier 0)\n\n"
            "Compare `LightGBM`, `TimesFM` (set `RUN_TIMESFM=1` on Colab to download live weights), `Croston-TSB`, and `Text LLM` across dense, cold-start, and intermittent tail SKUs."
        ),
        nbf.v4.new_code_cell(
            "showdown = run_three_regime_showdown(df, horizon=28, seed=42)\n"
            "display(showdown)"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 5 · Where the LLM Fits: Sidecar A Promo Feature Extraction\n\n"
            "Extract typed `PromoEvent` records from unstructured merchant promo emails, join into LightGBM, and enforce both Q3 Sidecar A gates:\n"
            "1. `>= 3.0%` out-of-sample WAPE lift on promo weeks.\n"
            "2. Timestamp-shuffle leakage test (shuffling promo dates must collapse the lift)."
        ),
        nbf.v4.new_code_cell(
            "print('Sample merchant email:\\n ', promo_emails[0]['text'])\n"
            "gate = evaluate_sidecar_a_promo_gate(df, promo_emails, horizon=28, min_wape_lift_pct=3.0, seed=42)\n"
            "for k, v in gate.items():\n"
            "    print(f'  {k}: {v}')"
        ),
    ]
    nb["cells"] = cells
    return nb


def main() -> None:
    nb = build_notebook()
    with OUT_NB.open("w", encoding="utf-8") as fh:
        nbf.write(nb, fh)
    print(f"Wrote {OUT_NB}")


if __name__ == "__main__":
    main()
