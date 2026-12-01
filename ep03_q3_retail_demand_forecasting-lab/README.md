# Episode 03 · Q3 — Retail Demand Forecasting Notebook (Colab)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/evekhm/all-about-agents/blob/main/ep03_q3_retail_demand_forecasting-lab/retail_demand_forecasting_lab.ipynb)

Hands-on companion to [Episode 03 · Question 03: Production Retail Demand Forecasting and Honest LLM Scoping](../ep03_q3_retail_demand_forecasting.html) (and empirical proof for Tier 0 in [Question 02](../ep03_q2_model_spectrum_economics.html)).

Zero cloud setup required (~60 minutes on CPU or a free Colab runtime).

## What You Build & Measure

1. **Break It — Stockout "Death Spiral" & Summed Daily P90 Trap:** Train a naive LightGBM model treating censored stockout sales (including partial-day stockouts where `sales = min(demand, on_hand)`) as unconstrained demand. Run an 8-week replenishment loop on Q3's exact Newsvendor SKUs — **Cut Fruit** (`c_u = $2.20`, `c_o = $1.80` -> `P55`) and **AA Batteries** (`c_u = $4.50`, `c_o = $0.50` -> `P90`) — and watch fill rate spiral down. Then compare summing 7 daily P90s against a direct **7-day cumulative** P90 forecast.
2. **Fix It — Censored Demand & Direct 7-Day Quantiles:** Exclude right-censored stockout days (`stockout == True`) before training and predict rolling 7-day cumulative quantiles directly at `P55` and `P90`.
3. **Model Showdown Across Three SKU Regimes (Backing Up Q2 Tier 0):** Compare `LightGBM`, `TimesFM`, `Croston-TSB`, and a `Text LLM` (`gemini-4-hydrogen` optional or cached trace) across **dense**, **cold-start**, and **intermittent tail** SKUs on `WAPE`, `Pinball Loss`, latency, and projected cost per 10,000 SKUs.
4. **Where the LLM Fits — Sidecar A Promo Feature Extraction:** Parse unstructured merchant promo emails into strict Pydantic `PromoEvent` records, join into LightGBM, and enforce both Q3 Sidecar A gates: **`>= 3%` out-of-sample WAPE lift** on walk-forward backtests and a **timestamp-shuffle leakage test**.

## Local Quickstart

```bash
cd ep03_q3_retail_demand_forecasting-lab
make venv
make notebook
make test
```
