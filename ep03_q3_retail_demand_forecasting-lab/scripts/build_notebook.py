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
            "Companion Colab notebook for **Episode 03 · Question 03** (and empirical Tier 0 proof for **Question 02**). "
            "Runs end-to-end in ~15 seconds of compute on CPU or a free Colab runtime (~15 minutes to read and explore).\n\n"
            "You will:\n"
            "1. Generate 2 years of synthetic daily retail demand across **three SKU regimes** "
            "(dense 730 days, cold-start 49 days = 21 train + 28 holdout, intermittent tail ~80% zeros) "
            "with **demand-correlated partial-day stockout censoring** (`sales = min(demand, on_hand)`).\n"
            "2. **Break it -> Fix it (single-variable censoring isolation):** Run an 8-week closed-loop replenishment "
            "simulation on Q3's exact Newsvendor SKUs (**Cut Fruit** `P55`, **AA Batteries** `P90`) using the "
            "**exact same critical fractile** in both modes so only censoring handling differs.\n"
            "3. **Summed Daily P90 Trap:** Compare summing 7 daily P90 forecasts against a direct **7-day cumulative** "
            "P90 forecast across 2,000 simulated weeks and a 12-week LightGBM holdout.\n"
            "4. **3-Regime Model Showdown:** Compare `LightGBM`, `Croston-TSB`, and transparently labeled stand-ins "
            "(`Seasonal-naive (TimesFM stand-in)` and `Random-drift (Text LLM stand-in)`, with optional live "
            "`RUN_TIMESFM=1` and `LLM_MODE=vertex` hooks) on BOTH daily WAPE and 7-day replenishment Newsvendor cost.\n"
            "5. **Sidecar A (Where the LLM Fits):** Extract strict `PromoEvent` records with `sent_date` timestamps, "
            "verify `>= 3%` out-of-sample WAPE lift, block post-cutoff flash-promo leakage, and run a placebo alignment test."
        ),
        nbf.v4.new_code_cell(
            "# Setup (works both in Google Colab and locally)\n"
            "import os, subprocess, sys\n"
            "from pathlib import Path\n\n"
            "if not Path('src/data_gen.py').exists():\n"
            "    subprocess.check_call(['git', 'clone', '--depth', '1', 'https://github.com/evekhm/all-about-agents.git', '/content/all-about-agents'])\n"
            "    os.chdir('/content/all-about-agents/ep03_q3_retail_demand_forecasting-lab')\n"
            "    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'lightgbm', 'pydantic'])\n"
            "    if os.environ.get('RUN_TIMESFM') == '1':\n"
            "        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'timesfm'])\n"
            "    if os.environ.get('LLM_MODE') == 'vertex':\n"
            "        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'google-genai'])\n\n"
            "sys.path.insert(0, str(Path.cwd()))\n"
            "import matplotlib.pyplot as plt\n"
            "import pandas as pd\n"
            "from src.data_gen import generate_retail_dataset\n"
            "from src.forecasting import (\n"
            "    PRICING_ASSUMPTIONS_2026,\n"
            "    compare_summed_daily_vs_cumulative_p90,\n"
            "    evaluate_sidecar_a_promo_gate,\n"
            "    run_three_regime_showdown,\n"
            "    simulate_replenishment_loop,\n"
            ")\n"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 1 · Synthetic Retail Data Across Three SKU Regimes\n\n"
            "Inspect the three regimes (`dense`, `cold_start`, `intermittent`), Q3's exact Newsvendor critical fractiles "
            "(`0.55` for Cut Fruit, `0.90` for AA Batteries), and demand-correlated partial-day stockouts "
            "(non-zero censored sales alongside full-day zeros)."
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
            "## Section 2 & 3 · Break It (Censoring Bias) -> Fix It (Censoring-Aware 7-Day Quantiles)\n\n"
            "Both `naive` and `censored_aware` forecast the **exact same critical fractile** (`0.90` for AA Batteries, "
            "`0.55` for Cut Fruit) with identical LightGBM hyperparameters. The only difference is censoring handling: "
            "`naive` trains on raw `observed_sales` (including stockouts) and feeds censored days into lag features, "
            "while `censored_aware` excludes right-censored 7-day windows and masks stockout days before computing lags.\n\n"
            "We then verify Q3's summed-daily-P90 safety-stock inflation rule across 2,000 simulated weeks and a 12-week LightGBM holdout."
        ),
        nbf.v4.new_code_cell(
            "for sku_id in ('SKU-BATT-01', 'SKU-FRUIT-01'):\n"
            "    sku_df = df[df['sku_id'] == sku_id]\n"
            "    naive = simulate_replenishment_loop(sku_df, mode='naive', weeks=8, seed=42)\n"
            "    fixed = simulate_replenishment_loop(sku_df, mode='censored_aware', weeks=8, seed=42)\n"
            "    print(f'=== {sku_id} (exact same fractile={fixed.critical_fractile} in both modes) ===')\n"
            "    print(f'  Naive:          fill_rate={naive.fill_rate:.1%}, newsvendor_cost=${naive.total_newsvendor_cost:,.2f}')\n"
            "    print(f'  Censored-Aware: fill_rate={fixed.fill_rate:.1%}, newsvendor_cost=${fixed.total_newsvendor_cost:,.2f}')\n\n"
            "print('\\nSummed 7 daily P90 vs Direct 7-day cumulative P90 across all dense SKUs:')\n"
            "for sku_id in ('SKU-BATT-01', 'SKU-FRUIT-01', 'SKU-MILK-01', 'SKU-PASTA-01'):\n"
            "    p90 = compare_summed_daily_vs_cumulative_p90(df[df['sku_id'] == sku_id], seed=42)\n"
            "    print(f\"  {sku_id}: MC 2k-wk inflation=+{p90['safety_stock_inflation_pct']}% | \"\n"
            "          f\"LightGBM 12-wk avg inflation=+{p90['lgbm_12wk_inflation_pct']}%\")"
        ),
        nbf.v4.new_code_cell(
            "# Plot AA Batteries 8-week order trajectory (same P90 fractile; only censoring differs)\n"
            "batt_df = df[df['sku_id'] == 'SKU-BATT-01']\n"
            "naive_b = simulate_replenishment_loop(batt_df, mode='naive', weeks=8, seed=42)\n"
            "fixed_b = simulate_replenishment_loop(batt_df, mode='censored_aware', weeks=8, seed=42)\n"
            "weeks = list(range(1, 9))\n"
            "plt.figure(figsize=(8, 4))\n"
            "plt.plot(weeks, fixed_b.weekly_true_demand, 'k--', label='True 7-day demand')\n"
            "plt.plot(weeks, naive_b.weekly_orders, 'r-o', label=f'Naive P90 (fill={naive_b.fill_rate:.1%}, cost=${naive_b.total_newsvendor_cost:,.0f})')\n"
            "plt.plot(weeks, fixed_b.weekly_orders, 'g-s', label=f'Censored-aware P90 (fill={fixed_b.fill_rate:.1%}, cost=${fixed_b.total_newsvendor_cost:,.0f})')\n"
            "plt.title('AA Batteries (Both at P90): Naive Censoring Bias vs. Censored-Aware 7-Day Quantile')\n"
            "plt.xlabel('Week')\n"
            "plt.ylabel('Units')\n"
            "plt.legend()\n"
            "plt.grid(True, alpha=0.3)\n"
            "plt.show()"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 4 · Model Showdown Across Three SKU Regimes (Backing Up Q2 Tier 0)\n\n"
            "**Disclosure on stand-ins:** By default (offline/free CPU), `Seasonal-naive (TimesFM stand-in)` and "
            "`Random-drift (Text LLM stand-in)` run locally without downloading weights or calling a cloud API. "
            "Set `RUN_TIMESFM=1` for live `google/timesfm-2.0-500m-pytorch` and `LLM_MODE=vertex` for live `gemini-4-hydrogen`. "
            "The `illustrative_cost_per_10k_skus_usd` column is derived transparently from `PRICING_ASSUMPTIONS_2026`.\n\n"
            "**Why we score BOTH daily WAPE and 7-day Newsvendor cost:** On intermittent tail SKUs (~80% zeros), "
            "daily WAPE rewards predicting near-zero every day (so LightGBM P50 looks artificially strong on `daily_wape`), "
            "whereas Q3 evaluates replenishment on **7-day lead-time fill rate and Newsvendor cost**, where **Croston-TSB** "
            "outperforms LightGBM."
        ),
        nbf.v4.new_code_cell(
            "showdown = run_three_regime_showdown(df, horizon=28, seed=42)\n"
            "display(showdown)\n\n"
            "# Visual check: 7-day Newsvendor cost by regime (lower is better)\n"
            "fig, axes = plt.subplots(1, 3, figsize=(13, 3.6))\n"
            "for ax, regime in zip(axes, ('dense', 'cold_start', 'intermittent')):\n"
            "    sub = showdown[showdown['regime'] == regime]\n"
            "    ax.barh(sub['model'], sub['newsvendor_cost_7d_usd'])\n"
            "    ax.set_title(f'{regime} (7d Newsvendor $)')\n"
            "    ax.set_xlabel('USD (lower is better)')\n"
            "plt.tight_layout()\n"
            "plt.show()"
        ),
        nbf.v4.new_markdown_cell(
            "## Section 5 · Where the LLM Fits: Sidecar A Promo Feature Extraction\n\n"
            "Extract strict `PromoEvent` records (`datetime.date` fields, `extra='forbid'`) from merchant promo emails "
            "(deterministic `regex_stand_in` by default; set `LLM_MODE=vertex` for live Gemini 4 structured output), "
            "join into LightGBM, and enforce three checks:\n"
            "1. **Out-of-sample lift gate:** `>= 3.0%` WAPE lift on the 28-day holdout (and reported separately on promo days).\n"
            "2. **Real point-in-time `sent_date` leakage guard:** Block flash-promo emails sent *after* the forecast cutoff date.\n"
            "3. **Placebo timestamp-alignment test:** Shift valid promo dates onto misaligned days and confirm lift collapses."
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
