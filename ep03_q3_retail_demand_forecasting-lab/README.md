# Episode 03 · Q3 — Retail Demand Forecasting Notebook (Colab)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/evekhm/all-about-agents/blob/main/ep03_q3_retail_demand_forecasting-lab/retail_demand_forecasting_lab.ipynb)

Hands-on companion to [Episode 03 · Question 03: Production Retail Demand Forecasting and Honest LLM Scoping](../ep03_q3_retail_demand_forecasting.html) (and empirical proof for Tier 0 in [Question 02](../ep03_q2_model_spectrum_economics.html)).

Zero cloud setup required (~15 minutes to read and explore; ~15 seconds of compute on CPU or a free Colab runtime).

## What You Build & Measure

1. **Break It -> Fix It (Single-Variable Censoring Isolation):** Run an 8-week closed-loop replenishment simulation on Q3's exact Newsvendor SKUs — **Cut Fruit** (`c_u = $2.20`, `c_o = $1.80` -> `P55`) and **AA Batteries** (`c_u = $4.50`, `c_o = $0.50` -> `P90`) — using the **exact same critical fractile** in both `naive` and `censored_aware` modes. Observe how demand-correlated partial-day stockouts (`sales = min(demand, on_hand)`) suppress naive orders and raise Newsvendor cost, and how excluding right-censored windows plus masking stockout lags recovers fill rate.
2. **Summed Daily P90 vs. Direct 7-Day Cumulative P90:** Verify Q3's safety-stock inflation rule systematically across 2,000 simulated weeks and a 12-week LightGBM holdout across all four dense SKUs.
3. **3-Regime Model Showdown (Backing Up Q2 Tier 0):** Compare `LightGBM`, `Croston-TSB`, and transparently labeled local stand-ins (`Seasonal-naive (TimesFM stand-in)` and `Random-drift (Text LLM stand-in)`) across **dense**, **cold-start** (49 days total = 21 train + 28 holdout), and **intermittent tail** (~80% zero days) SKUs on BOTH daily WAPE and 7-day replenishment Newsvendor cost. Set `RUN_TIMESFM=1` for live `google/timesfm-2.0-500m-pytorch` and `LLM_MODE=vertex` for live `gemini-4-hydrogen`.
4. **Where the LLM Fits — Sidecar A Promo Feature Extraction:** Parse timestamped merchant promo emails into strict Pydantic `PromoEvent` records (`datetime.date` fields, `extra="forbid"`, deterministic `regex_stand_in` by default or live Gemini 4 structured output when `LLM_MODE=vertex`), join into LightGBM, and enforce three checks: `>= 3%` out-of-sample WAPE lift, a real `sent_date` point-in-time leakage guard that blocks post-cutoff flash promos, and a placebo timestamp-alignment test.

## Local Quickstart

```bash
cd ep03_q3_retail_demand_forecasting-lab
make venv
make notebook
make test
```
