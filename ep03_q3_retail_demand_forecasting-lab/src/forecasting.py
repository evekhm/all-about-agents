"""Forecasting models, stockout death-spiral simulation, 3-regime showdown & gated Sidecar A.

Implements Episode 03 Q3 mechanics:
  1. Single-variable naive vs. censoring-aware 8-week replenishment loop (same critical fractile
     in both modes, identical recency weights; only censoring filter differs)
  2. Systematic summed-daily-P90 vs. direct 7-day cumulative P90 safety-stock check
  3. 3-regime model showdown across dense, cold-start, and intermittent tail SKUs with honest
     stand-in labels, live RUN_TIMESFM=1 / LLM_MODE=vertex hooks, and 7-day replenishment metrics
  4. Sidecar A promo extraction (`PromoEvent` with strict dates & extra="forbid") with real
     `sent_date` point-in-time leakage guard + placebo timestamp-alignment test
"""

from __future__ import annotations

import math
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from typing import Literal

import lightgbm as lgb
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field


# Illustrative unit-cost assumptions (USD, Dec 2026) used to derive cost per 10,000 SKUs
# transparently rather than hard-coding opaque constants.
PRICING_ASSUMPTIONS_2026 = {
    "cpu_usd_per_core_hour": 0.05,          # Batch CPU worker (LightGBM / Croston-TSB)
    "gpu_usd_per_hour": 0.70,               # Batch T4/L4 worker (TimesFM 2.0 500M)
    "llm_input_usd_per_1m_tokens": 0.50,    # Tier 2 frontier/flash LLM input
    "llm_output_usd_per_1m_tokens": 3.00,   # Tier 2 frontier/flash LLM output
    "llm_tokens_per_sku_in": 600,
    "llm_tokens_per_sku_out": 200,
    "timesfm_est_ms_per_sku_gpu": 15.0,
}


class PromoEvent(BaseModel):
    """Typed structured output extracted from unstructured merchant promo emails (Sidecar A)."""

    model_config = ConfigDict(extra="forbid")

    sku_id: str = Field(min_length=3)
    discount_pct: int = Field(ge=0, le=90)
    sent_date: date
    start_date: date
    end_date: date
    channel: Literal["email_blast", "app_banner", "in_store_endcap", "holiday_flyer", "other"] = "other"


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom == 0.0:
        return 0.0
    return round(float(np.sum(np.abs(y_true - y_pred)) / denom), 4)


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, alpha: float) -> float:
    diff = y_true - y_pred
    loss = np.maximum(alpha * diff, (alpha - 1.0) * diff)
    return round(float(np.mean(loss)), 4)


def newsvendor_cost(y_true: np.ndarray, order_qty: np.ndarray, c_u: float, c_o: float) -> float:
    under = np.maximum(0.0, y_true - order_qty)
    over = np.maximum(0.0, order_qty - y_true)
    return round(float(np.sum(under * c_u + over * c_o)), 2)


def _normal_z(alpha: float) -> float:
    """Inverse standard normal CDF (Acklam's approximation) for Newsvendor safety factors."""
    p = min(max(alpha, 1e-4), 1.0 - 1e-4)
    # Standard Beasley-Springer-Moro / rational approximation accurate to ~1e-6
    from statistics import NormalDist

    return float(NormalDist().inv_cdf(p))


def _add_calendar_and_lag_features(df: pd.DataFrame, target_col: str, include_promo: bool = False) -> pd.DataFrame:
    out = df.sort_values("date").copy()
    out["dow"] = out["date"].dt.day_of_week
    out["month"] = out["date"].dt.month
    out["sin_year"] = np.sin(2 * np.pi * out["day_idx"] / 365.25)
    out["cos_year"] = np.cos(2 * np.pi * out["day_idx"] / 365.25)
    out["lag_7"] = out[target_col].shift(7)
    out["lag_14"] = out[target_col].shift(14)
    out["roll_mean_14"] = out[target_col].shift(7).rolling(14, min_periods=3).mean()
    if include_promo and "extracted_promo_discount" in out.columns:
        out["promo_disc"] = out["extracted_promo_discount"].fillna(0.0)
    return out


FEATURE_COLS_BASE = ["dow", "month", "sin_year", "cos_year", "lag_7", "lag_14", "roll_mean_14"]


def _fit_lgbm_quantile(
    train_df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    alpha: float,
    seed: int = 42,
    recency_decay: float | None = None,
) -> lgb.LGBMRegressor:
    clean = train_df.dropna(subset=feature_cols + [target_col])
    sample_weight = None
    if recency_decay is not None and len(clean) > 0:
        max_idx = float(clean["day_idx"].max())
        ages = max_idx - clean["day_idx"].to_numpy(dtype=float)
        sample_weight = np.power(recency_decay, ages)
    model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=alpha,
        n_estimators=60,
        learning_rate=0.08,
        num_leaves=15,
        min_child_samples=10,
        random_state=seed,
        verbose=-1,
    )
    model.fit(clean[feature_cols], clean[target_col], sample_weight=sample_weight)
    return model


@dataclass(frozen=True)
class ReplenishmentSummary:
    sku_id: str
    mode: str  # "naive" | "censored_aware"
    critical_fractile: float
    fill_rate: float
    total_newsvendor_cost: float
    weekly_orders: list[float]
    weekly_true_demand: list[float]


def simulate_replenishment_loop(
    sku_df: pd.DataFrame,
    mode: Literal["naive", "censored_aware"],
    weeks: int = 8,
    seed: int = 42,
) -> ReplenishmentSummary:
    """Run an 8-week closed-loop replenishment simulation isolating censoring bias.

    Both `naive` and `censored_aware` forecast the exact same critical fractile `alpha`
    with identical LightGBM hyperparameters. The only difference is censoring handling:
      - `naive` trains on raw `observed_sales` (including stockouts) and feeds censored sales
        into lag features (`lag_7`, `roll_mean_14`).
      - `censored_aware` excludes right-censored 7-day windows from training and masks
        stockout days before computing lag features so censored zeros never poison lags.
    """
    df = sku_df.sort_values("date").reset_index(drop=True).copy()
    sku_id = str(df["sku_id"].iloc[0])
    alpha = float(df["critical_fractile"].iloc[0])
    c_u = float(df["c_u"].iloc[0])
    c_o = float(df["c_o"].iloc[0])

    # Run on the 8-week window immediately preceding the final 28-day Sidecar A promo holdout
    # so flash promos do not confound the closed-loop replenishment trajectory.
    end_idx = len(df) - 28
    split_idx = end_idx - weeks * 7
    history = df.iloc[:split_idx].copy()
    future = df.iloc[split_idx:end_idx].copy()

    weekly_orders: list[float] = []
    weekly_true: list[float] = []
    total_fulfilled = 0.0
    total_demand = 0.0

    for w in range(weeks):
        week_slice = future.iloc[w * 7 : (w + 1) * 7].copy()
        true_7d = float(week_slice["true_demand"].sum())

        work_hist = history.copy()
        if mode == "censored_aware":
            # Mask censored stockout days before computing lag features so stockouts never poison lags
            work_hist["lag_source"] = work_hist["observed_sales"].where(~work_hist["stockout"]).ffill().bfill()
        else:
            work_hist["lag_source"] = work_hist["observed_sales"]

        hist_feat = _add_calendar_and_lag_features(work_hist, "lag_source")
        hist_feat["y_7d"] = work_hist["observed_sales"].rolling(7).sum().shift(-6)
        hist_feat["any_stockout_7d"] = work_hist["stockout"].astype(int).rolling(7).max().shift(-6)

        if mode == "censored_aware":
            train_rows = hist_feat[hist_feat["any_stockout_7d"] == 0]
        else:
            train_rows = hist_feat

        model = _fit_lgbm_quantile(
            train_rows,
            FEATURE_COLS_BASE,
            "y_7d",
            alpha=alpha,
            seed=seed,
        )
        tail_hist = work_hist.tail(21).copy()
        next_row = week_slice.iloc[[0]].copy()
        next_row["lag_source"] = np.nan
        next_feat = _add_calendar_and_lag_features(
            pd.concat([tail_hist, next_row], ignore_index=True),
            "lag_source",
        ).iloc[[-1]]
        order_qty = max(1.0, float(model.predict(next_feat[FEATURE_COLS_BASE])[0]))

        # Closed-loop feedback: observed sales are capped by ordered inventory
        remaining = order_qty
        sim_week = week_slice.copy()
        obs_list: list[int] = []
        so_list: list[bool] = []
        for _, row in sim_week.iterrows():
            td = int(row["true_demand"])
            sold = int(min(td, max(0.0, remaining)))
            remaining = max(0.0, remaining - sold)
            obs_list.append(sold)
            so_list.append(sold < td or remaining == 0.0)
        sim_week["observed_sales"] = obs_list
        sim_week["stockout"] = so_list
        history = pd.concat([history, sim_week], ignore_index=True)

        fulfilled = min(true_7d, order_qty)
        total_fulfilled += fulfilled
        total_demand += true_7d
        weekly_orders.append(round(order_qty, 1))
        weekly_true.append(round(true_7d, 1))

    cost = newsvendor_cost(np.array(weekly_true), np.array(weekly_orders), c_u=c_u, c_o=c_o)
    return ReplenishmentSummary(
        sku_id=sku_id,
        mode=mode,
        critical_fractile=alpha,
        fill_rate=round(total_fulfilled / max(1.0, total_demand), 4),
        total_newsvendor_cost=cost,
        weekly_orders=weekly_orders,
        weekly_true_demand=weekly_true,
    )


def compare_summed_daily_vs_cumulative_p90(sku_df: pd.DataFrame, seed: int = 42) -> dict[str, float]:
    """Demonstrates Q3's rule systematically across many weeks.

    Computes both:
      1. Multi-week LightGBM holdout average across the final 12 weeks:
         average sum_{d=0..6} daily_P90(d) vs average direct_7d_P90.
      2. Monte Carlo quantile law (2,000 simulated weeks drawn from the SKU's
         empirical day-of-week demand distributions): sum(daily P90) vs P90(7-day sum).
    """
    df = sku_df.sort_values("date").reset_index(drop=True).copy()
    df["dow"] = df["date"].dt.day_of_week

    # 1. Exact Monte Carlo demonstration of quantiles of sums over 2,000 simulated weeks
    rng = np.random.default_rng(seed)
    n_sim = 2000
    sim_matrix = np.zeros((n_sim, 7), dtype=float)
    for dow in range(7):
        pool = df.loc[df["dow"] == dow, "true_demand"].to_numpy(dtype=float)
        sim_matrix[:, dow] = rng.choice(pool, size=n_sim, replace=True)
    mc_summed_daily = float(np.sum(np.quantile(sim_matrix, 0.90, axis=0)))
    mc_direct_7d = float(np.quantile(np.sum(sim_matrix, axis=1), 0.90))
    mc_inflation_pct = round(((mc_summed_daily - mc_direct_7d) / max(1.0, mc_direct_7d)) * 100.0, 2)

    # 2. Multi-week LightGBM comparison averaged over the final 12 holdout weeks
    feat = _add_calendar_and_lag_features(df, "true_demand")
    feat["y_7d"] = feat["true_demand"].rolling(7).sum().shift(-6)
    holdout_days = 12 * 7
    train = feat.iloc[: -(holdout_days + 7)]
    test = feat.iloc[-holdout_days:]

    daily_p90 = _fit_lgbm_quantile(train, FEATURE_COLS_BASE, "true_demand", alpha=0.90, seed=seed)
    cum_p90 = _fit_lgbm_quantile(train, FEATURE_COLS_BASE, "y_7d", alpha=0.90, seed=seed)

    summed_weeks: list[float] = []
    direct_weeks: list[float] = []
    for w in range(12):
        wk = test.iloc[w * 7 : (w + 1) * 7]
        summed_weeks.append(float(np.sum(daily_p90.predict(wk[FEATURE_COLS_BASE]))))
        direct_weeks.append(float(cum_p90.predict(wk.iloc[[0]][FEATURE_COLS_BASE])[0]))

    model_summed = float(np.mean(summed_weeks))
    model_direct = float(np.mean(direct_weeks))
    model_inflation_pct = round(((model_summed - model_direct) / max(1.0, model_direct)) * 100.0, 2)

    return {
        "simulated_weeks": n_sim,
        "summed_7_daily_p90": round(mc_summed_daily, 1),
        "direct_7d_cumulative_p90": round(mc_direct_7d, 1),
        "safety_stock_inflation_pct": mc_inflation_pct,
        "lgbm_12wk_avg_summed_daily_p90": round(model_summed, 1),
        "lgbm_12wk_avg_direct_7d_p90": round(model_direct, 1),
        "lgbm_12wk_inflation_pct": model_inflation_pct,
    }


def croston_tsb_params(series: np.ndarray, alpha_d: float = 0.05, alpha_p: float = 0.05) -> tuple[float, float]:
    """Return estimated (p_hat, d_hat) from Teunter-Syntetos-Babai (TSB)."""
    y = np.asarray(series, dtype=float)
    nz = y[y > 0]
    d_hat = float(np.mean(nz)) if len(nz) > 0 else 0.0
    p_hat = float(np.mean(y > 0)) if len(y) > 0 else 0.0
    for val in y:
        if val > 0:
            p_hat = p_hat + alpha_p * (1.0 - p_hat)
            d_hat = d_hat + alpha_d * (val - d_hat)
        else:
            p_hat = p_hat + alpha_p * (0.0 - p_hat)
    return max(0.0, p_hat), max(0.0, d_hat)


def croston_tsb_forecast(series: np.ndarray, horizon: int, alpha_d: float = 0.05, alpha_p: float = 0.05) -> np.ndarray:
    """Teunter-Syntetos-Babai (TSB) mean rate estimator for intermittent demand."""
    p_hat, d_hat = croston_tsb_params(series, alpha_d=alpha_d, alpha_p=alpha_p)
    return np.full(horizon, max(0.0, p_hat * d_hat), dtype=float)


def croston_tsb_7d_order_qty(series: np.ndarray, alpha: float, seed: int = 42) -> float:
    """7-day lead-time replenishment quantity at critical fractile `alpha` from TSB's compound distribution."""
    p_hat, d_hat = croston_tsb_params(series)
    if p_hat <= 0.0 or d_hat <= 0.0:
        return 0.0
    rng = np.random.default_rng(seed)
    # Exact compound Bernoulli-Poisson 7-day lead-time demand distribution
    occurs = rng.random((2000, 7)) < p_hat
    sizes = rng.poisson(d_hat, size=(2000, 7))
    weekly_totals = np.sum(occurs * sizes, axis=1)
    return float(np.quantile(weekly_totals, alpha))


def _timesfm_or_seasonal_naive(series: np.ndarray, horizon: int) -> tuple[np.ndarray, str]:
    """Run live TimesFM 2.0 500M when RUN_TIMESFM=1; otherwise a transparently labeled seasonal-naive stand-in."""
    if os.environ.get("RUN_TIMESFM") == "1":
        import timesfm  # type: ignore

        tfm = timesfm.TimesFm(
            hparams=timesfm.TimesFmHparams(
                backend="cpu",
                horizon_len=horizon,
                context_len=2048,
                num_layers=50,
                use_positional_embedding=False,
            ),
            checkpoint=timesfm.TimesFmCheckpoint(huggingface_repo_id="google/timesfm-2.0-500m-pytorch"),
        )
        point_fcst, _ = tfm.forecast([series.astype(np.float32)], freq=[0])
        return np.maximum(0.0, point_fcst[0][:horizon]), "TimesFM 2.0 500M (live)"

    y = np.asarray(series, dtype=float)
    if len(y) >= 14:
        last_two_weeks = y[-14:]
        weekly_profile = 0.5 * (last_two_weeks[:7] + last_two_weeks[7:])
        return np.tile(weekly_profile, (horizon // 7) + 1)[:horizon], "Seasonal-naive (TimesFM stand-in)"
    return np.full(horizon, float(np.mean(y)) if len(y) else 0.0), "Seasonal-naive (TimesFM stand-in)"


def _text_llm_or_random_drift(series: np.ndarray, horizon: int, seed: int = 42) -> tuple[np.ndarray, str]:
    """Run live Gemini 4 when LLM_MODE=vertex; otherwise a transparently labeled random-drift stand-in."""
    if os.environ.get("LLM_MODE") == "vertex":
        from google import genai
        from google.genai import types

        class DailyForecastList(BaseModel):
            values: list[float]

        model_name = os.environ.get("AGENT_MODEL", "gemini-4-hydrogen")
        client = genai.Client()
        tail = [round(float(x), 1) for x in series[-28:]]
        prompt = (
            f"Given the last {len(tail)} daily unit sales {tail}, "
            f"forecast the next {horizon} daily unit sales as a JSON list of {horizon} non-negative floats."
        )
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=DailyForecastList,
                temperature=0.0,
            ),
        )
        parsed = DailyForecastList.model_validate_json(resp.text or "{}")
        vals = parsed.values[:horizon]
        if len(vals) < horizon:
            vals.extend([float(np.mean(series[-14:]))] * (horizon - len(vals)))
        return np.maximum(0.0, np.asarray(vals, dtype=float)), f"{model_name} (live Text LLM)"

    rng = np.random.default_rng(seed)
    recent_mean = float(np.mean(series[-14:])) if len(series) >= 14 else float(np.mean(series))
    preds = np.maximum(0.0, recent_mean * rng.uniform(0.75, 1.25, size=horizon))
    return preds, "Random-drift (Text LLM stand-in)"


def _derive_illustrative_cost_10k(kind: str, measured_ms: float) -> float:
    p = PRICING_ASSUMPTIONS_2026
    if kind in ("lgbm", "tsb"):
        core_hours = (measured_ms / 1000.0) * 10_000.0 / 3600.0
        return round(core_hours * p["cpu_usd_per_core_hour"], 4)
    if kind == "timesfm":
        ms = measured_ms if os.environ.get("RUN_TIMESFM") == "1" else p["timesfm_est_ms_per_sku_gpu"]
        gpu_hours = (ms / 1000.0) * 10_000.0 / 3600.0
        return round(gpu_hours * p["gpu_usd_per_hour"], 4)
    # Text LLM token cost per 10,000 SKUs
    in_cost = (p["llm_tokens_per_sku_in"] * 10_000.0 / 1_000_000.0) * p["llm_input_usd_per_1m_tokens"]
    out_cost = (p["llm_tokens_per_sku_out"] * 10_000.0 / 1_000_000.0) * p["llm_output_usd_per_1m_tokens"]
    return round(in_cost + out_cost, 2)


def run_three_regime_showdown(df: pd.DataFrame, horizon: int = 28, seed: int = 42) -> pd.DataFrame:
    """Head-to-head comparison across dense, cold_start, and intermittent SKU regimes (Q3 + Q2 Tier 0).

    Scores every model on BOTH:
      - Daily point metrics (`wape`, `pinball_p50`)
      - 7-day replenishment decision metrics (`fill_rate_at_fractile`, `newsvendor_cost_usd`)
    so intermittent tail SKUs are evaluated on stockout/overage economics rather than daily WAPE alone.
    """
    records: list[dict] = []
    n_weeks = horizon // 7

    for regime in ("dense", "cold_start", "intermittent"):
        sub = df[df["regime"] == regime]
        y_all, p_lgb, p_tfm, p_tsb, p_llm = [], [], [], [], []
        lat_lgb_ms = lat_tfm_ms = lat_tsb_ms = lat_llm_ms = 0.0
        tfm_label = "Seasonal-naive (TimesFM stand-in)"
        llm_label = "Random-drift (Text LLM stand-in)"

        # Replenishment decision accumulators (7-day lead-time orders at critical fractile)
        repl_acc: dict[str, dict[str, float]] = {
            k: {"fulfilled": 0.0, "demand": 0.0, "cost": 0.0} for k in ("lgbm", "timesfm", "tsb", "llm")
        }

        for _sku_id, g in sub.groupby("sku_id"):
            g = g.sort_values("date").reset_index(drop=True)
            train_g = g.iloc[:-horizon]
            test_g = g.iloc[-horizon:]
            y_true = test_g["true_demand"].to_numpy(dtype=float)
            alpha = float(g["critical_fractile"].iloc[0])
            c_u = float(g["c_u"].iloc[0])
            c_o = float(g["c_o"].iloc[0])
            y_all.append(y_true)
            train_series = train_g["true_demand"].to_numpy(dtype=float)

            # 1. LightGBM (no artificial handicap; falls back to flat sample mean when history < 35 days)
            t0 = time.perf_counter()
            if len(train_g) >= 35:
                feat = _add_calendar_and_lag_features(g, "true_demand")
                tr_f = feat.iloc[:-horizon]
                te_f = feat.iloc[-horizon:]
                m_p50 = _fit_lgbm_quantile(tr_f, FEATURE_COLS_BASE, "true_demand", alpha=0.50, seed=seed)
                pred_l = np.maximum(0.0, m_p50.predict(te_f[FEATURE_COLS_BASE]))
                # For 7-day replenishment order, fit direct 7-day quantile at SKU critical fractile
                feat["y_7d"] = feat["true_demand"].rolling(7).sum().shift(-6)
                m_7d = _fit_lgbm_quantile(feat.iloc[: -(horizon + 7)], FEATURE_COLS_BASE, "y_7d", alpha=alpha, seed=seed)
                orders_l = np.array(
                    [max(0.0, float(m_7d.predict(te_f.iloc[[w * 7]][FEATURE_COLS_BASE])[0])) for w in range(n_weeks)]
                )
            else:
                # Honest short-history fallback: flat sample mean (too few rows for lag features)
                mean_val = float(train_series.mean())
                pred_l = np.full(horizon, mean_val)
                z = _normal_z(alpha)
                std_7d = math.sqrt(7.0) * float(np.std(train_series))
                orders_l = np.full(n_weeks, max(0.0, 7.0 * mean_val + z * std_7d))
            lat_lgb_ms += (time.perf_counter() - t0) * 1000.0
            p_lgb.append(pred_l)

            # 2. TimesFM (or transparently labeled seasonal-naive stand-in)
            t0 = time.perf_counter()
            pred_t, tfm_label = _timesfm_or_seasonal_naive(train_series, horizon)
            lat_tfm_ms += (time.perf_counter() - t0) * 1000.0
            p_tfm.append(pred_t)
            z = _normal_z(alpha)
            resid_std_t = float(np.std(train_series - np.mean(train_series)))
            orders_t = np.array(
                [max(0.0, float(np.sum(pred_t[w * 7 : (w + 1) * 7])) + z * math.sqrt(7.0) * resid_std_t * 0.5) for w in range(n_weeks)]
            )

            # 3. Croston-TSB
            t0 = time.perf_counter()
            pred_c = croston_tsb_forecast(train_series, horizon)
            order_c_val = croston_tsb_7d_order_qty(train_series, alpha=alpha)
            lat_tsb_ms += (time.perf_counter() - t0) * 1000.0
            p_tsb.append(pred_c)
            orders_c = np.full(n_weeks, order_c_val)

            # 4. Text LLM (or transparently labeled random-drift stand-in)
            t0 = time.perf_counter()
            pred_llm, llm_label = _text_llm_or_random_drift(train_series, horizon, seed=seed)
            lat_llm_ms += (time.perf_counter() - t0) * 1000.0
            p_llm.append(pred_llm)
            orders_llm = np.array(
                [max(0.0, float(np.sum(pred_llm[w * 7 : (w + 1) * 7]))) for w in range(n_weeks)]
            )

            # Accumulate 7-day replenishment economics for each model
            true_7d_weeks = np.array([float(np.sum(y_true[w * 7 : (w + 1) * 7])) for w in range(n_weeks)])
            for key, ord_vec in (("lgbm", orders_l), ("timesfm", orders_t), ("tsb", orders_c), ("llm", orders_llm)):
                # Note: on intermittent SKUs, LightGBM P50 daily predictions are near 0;
                # evaluate replenishment on the actual 7-day order quantity at critical fractile.
                repl_acc[key]["fulfilled"] += float(np.sum(np.minimum(true_7d_weeks, ord_vec)))
                repl_acc[key]["demand"] += float(np.sum(true_7d_weeks))
                repl_acc[key]["cost"] += newsvendor_cost(true_7d_weeks, ord_vec, c_u=c_u, c_o=c_o)

        y_cat = np.concatenate(y_all)
        n_skus = max(1, sub["sku_id"].nunique())
        for key, name, preds, avg_ms in (
            ("lgbm", "LightGBM (Tier 0)", np.concatenate(p_lgb), lat_lgb_ms / n_skus),
            ("timesfm", tfm_label, np.concatenate(p_tfm), lat_tfm_ms / n_skus),
            ("tsb", "Croston-TSB (Tier 0)", np.concatenate(p_tsb), lat_tsb_ms / n_skus),
            ("llm", llm_label, np.concatenate(p_llm), lat_llm_ms / n_skus),
        ):
            acc = repl_acc[key]
            records.append(
                {
                    "regime": regime,
                    "model": name,
                    "daily_wape": wape(y_cat, preds),
                    "pinball_p50": pinball_loss(y_cat, preds, alpha=0.50),
                    "fill_rate_7d": round(acc["fulfilled"] / max(1.0, acc["demand"]), 4),
                    "newsvendor_cost_7d_usd": round(acc["cost"], 2),
                    "measured_ms_per_sku": round(avg_ms, 2),
                    "illustrative_cost_per_10k_skus_usd": _derive_illustrative_cost_10k(key, avg_ms),
                }
            )
    return pd.DataFrame(records)


_PROMO_RE = re.compile(
    r"\[Sent\s+(\d{4}-\d{2}-\d{2})\].*?\((SKU-[A-Z0-9-]+)\).*?(\d+)%\s+off.*?via\s+([a-z_]+)\s+from\s+(\d{4}-\d{2}-\d{2})\s+through\s+(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)


def extract_promo_events(emails: list[dict[str, str]]) -> tuple[list[PromoEvent], str]:
    """Extract strict `PromoEvent` records from merchant emails (Sidecar A).

    Uses live Gemini 4 structured output (`response_schema=PromoEvent`) when `LLM_MODE=vertex`;
    otherwise uses a deterministic regex stand-in and labels it explicitly.
    """
    if os.environ.get("LLM_MODE") == "vertex":
        from google import genai
        from google.genai import types

        model_name = os.environ.get("AGENT_MODEL", "gemini-4-hydrogen")
        client = genai.Client()
        events: list[PromoEvent] = []
        for item in emails:
            resp = client.models.generate_content(
                model=model_name,
                contents=f"Extract the promotion event from this merchant email:\n{item['text']}",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PromoEvent,
                    temperature=0.0,
                ),
            )
            events.append(PromoEvent.model_validate_json(resp.text or "{}"))
        return events, f"{model_name}_structured_output"

    events = []
    for item in emails:
        m = _PROMO_RE.search(item["text"])
        if m:
            events.append(
                PromoEvent(
                    sent_date=date.fromisoformat(m.group(1)),
                    sku_id=m.group(2),
                    discount_pct=int(m.group(3)),
                    channel=m.group(4).lower(),  # type: ignore[arg-type]
                    start_date=date.fromisoformat(m.group(5)),
                    end_date=date.fromisoformat(m.group(6)),
                )
            )
    return events, "regex_stand_in (set LLM_MODE=vertex for Gemini 4 structured output)"


def evaluate_sidecar_a_promo_gate(
    df: pd.DataFrame,
    emails: list[dict[str, str]],
    horizon: int = 28,
    min_wape_lift_pct: float = 3.0,
    seed: int = 42,
) -> dict[str, float | int | bool | str]:
    """Walk-forward backtest + real point-in-time `sent_date` leakage guard + placebo alignment test."""
    events, extraction_mode = extract_promo_events(emails)
    dense = df[df["regime"] == "dense"].copy()

    # Forecast cutoff date = last day of training history (before the 28-day holdout)
    all_dates = sorted(dense["date"].unique())
    cutoff_ts = pd.Timestamp(all_dates[-horizon - 1])
    cutoff_date = cutoff_ts.date()

    # Real point-in-time leakage guard: only emails sent ON OR BEFORE the forecast cutoff are legal
    valid_events = [ev for ev in events if ev.sent_date <= cutoff_date]
    blocked_post_cutoff = [ev for ev in events if ev.sent_date > cutoff_date]

    def _attach(frame: pd.DataFrame, ev_list: list[PromoEvent]) -> pd.DataFrame:
        out = frame.copy()
        out["extracted_promo_discount"] = 0
        for ev in ev_list:
            mask = (
                (out["sku_id"] == ev.sku_id)
                & (out["date"] >= pd.Timestamp(ev.start_date))
                & (out["date"] <= pd.Timestamp(ev.end_date))
            )
            out.loc[mask, "extracted_promo_discount"] = ev.discount_pct
        return out

    def _score(frame: pd.DataFrame, use_promo: bool, promo_days_only: bool = False) -> float:
        y_true_all, y_pred_all = [], []
        cols = FEATURE_COLS_BASE + (["promo_disc"] if use_promo else [])
        for _sku, g in frame.groupby("sku_id"):
            feat = _add_calendar_and_lag_features(g, "true_demand", include_promo=use_promo)
            train_f = feat.iloc[:-horizon]
            test_f = feat.iloc[-horizon:]
            m = _fit_lgbm_quantile(train_f, cols, "true_demand", alpha=0.50, seed=seed)
            preds = np.maximum(0.0, m.predict(test_f[cols]))
            if promo_days_only:
                mask = test_f["extracted_promo_discount"].to_numpy() > 0
                if mask.any():
                    y_true_all.append(test_f["true_demand"].to_numpy(dtype=float)[mask])
                    y_pred_all.append(preds[mask])
            else:
                y_true_all.append(test_f["true_demand"].to_numpy(dtype=float))
                y_pred_all.append(preds)
        return wape(np.concatenate(y_true_all), np.concatenate(y_pred_all))

    pit_frame = _attach(dense, valid_events)
    leaky_frame = _attach(dense, events)  # Includes post-cutoff flash promo emails!

    base_holdout_wape = _score(pit_frame, use_promo=False, promo_days_only=False)
    pit_holdout_wape = _score(pit_frame, use_promo=True, promo_days_only=False)
    leaky_holdout_wape = _score(leaky_frame, use_promo=True, promo_days_only=False)

    base_promo_days_wape = _score(pit_frame, use_promo=False, promo_days_only=True)
    pit_promo_days_wape = _score(pit_frame, use_promo=True, promo_days_only=True)

    holdout_lift_pct = round(((base_holdout_wape - pit_holdout_wape) / max(1e-6, base_holdout_wape)) * 100.0, 2)
    promo_days_lift_pct = round(((base_promo_days_wape - pit_promo_days_wape) / max(1e-6, base_promo_days_wape)) * 100.0, 2)
    leaky_extra_gain_pct = round(((pit_holdout_wape - leaky_holdout_wape) / max(1e-6, base_holdout_wape)) * 100.0, 2)

    # Placebo alignment test: shift valid promo dates per SKU by 45 days (exact half-period
    # between 90-day promo cycles) so shifted dates never overlap real promo windows; lift must collapse.
    placebo = pit_frame.copy()
    for _sku_id, idx in placebo.groupby("sku_id").groups.items():
        vals = placebo.loc[idx, "extracted_promo_discount"].to_numpy()
        placebo.loc[idx, "extracted_promo_discount"] = np.roll(vals, 45)
    placebo_wape = _score(placebo, use_promo=True, promo_days_only=False)
    placebo_lift_pct = round(((base_holdout_wape - placebo_wape) / max(1e-6, base_holdout_wape)) * 100.0, 2)

    return {
        "extraction_mode": extraction_mode,
        "forecast_cutoff_date": cutoff_date.isoformat(),
        "extracted_events_total": len(events),
        "valid_point_in_time_events": len(valid_events),
        "post_cutoff_emails_blocked": len(blocked_post_cutoff),
        "baseline_holdout_wape": base_holdout_wape,
        "sidecar_a_holdout_wape": pit_holdout_wape,
        "holdout_wape_lift_pct": holdout_lift_pct,
        "baseline_promo_days_wape": base_promo_days_wape,
        "sidecar_a_promo_days_wape": pit_promo_days_wape,
        "promo_days_wape_lift_pct": promo_days_lift_pct,
        "leaky_holdout_wape_if_unfiltered": leaky_holdout_wape,
        "blocked_leakage_inflation_pct": leaky_extra_gain_pct,
        "lift_gate_passed": holdout_lift_pct >= min_wape_lift_pct,
        "point_in_time_leakage_guard_passed": len(blocked_post_cutoff) > 0 and leaky_holdout_wape < pit_holdout_wape,
        "placebo_shifted_wape_lift_pct": placebo_lift_pct,
        "placebo_alignment_passed": placebo_lift_pct < min_wape_lift_pct,
    }
