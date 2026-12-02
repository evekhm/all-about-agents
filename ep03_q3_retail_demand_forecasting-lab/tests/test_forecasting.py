"""Deterministic multi-seed pytest verification suite for Episode 03 Q3 Forecasting Notebook."""

from __future__ import annotations

from pathlib import Path

import nbformat
import pytest
from pydantic import ValidationError

from src.data_gen import SKU_CATALOG, generate_retail_dataset
from src.forecasting import (
    PromoEvent,
    compare_summed_daily_vs_cumulative_p90,
    evaluate_sidecar_a_promo_gate,
    run_three_regime_showdown,
    simulate_replenishment_loop,
)

LAB_ROOT = Path(__file__).resolve().parents[1]
SEEDS = (42, 1, 7, 123)


def test_exact_q3_newsvendor_fractiles_and_partial_day_censoring() -> None:
    by_id = {s.sku_id: s for s in SKU_CATALOG}
    assert by_id["SKU-FRUIT-01"].critical_fractile == 0.55
    assert by_id["SKU-BATT-01"].critical_fractile == 0.90

    df, emails = generate_retail_dataset(seed=42)
    assert len(emails) >= 32
    assert all("sent_date" in e for e in emails)
    assert set(df["regime"].unique()) == {"dense", "cold_start", "intermittent"}

    stockouts = df[df["stockout"]]
    assert (stockouts["observed_sales"] > 0).any(), "Must include partial-day non-zero censored sales"
    assert (stockouts["observed_sales"] == 0).any(), "Must include full-day zero stockouts"


@pytest.mark.parametrize("seed", SEEDS)
def test_censoring_isolation_improves_fill_rate_and_cost_at_same_fractile(seed: int) -> None:
    df, _ = generate_retail_dataset(seed=seed)
    for sku_id in ("SKU-BATT-01", "SKU-FRUIT-01"):
        sku_df = df[df["sku_id"] == sku_id]
        naive = simulate_replenishment_loop(sku_df, mode="naive", weeks=8, seed=seed)
        fixed = simulate_replenishment_loop(sku_df, mode="censored_aware", weeks=8, seed=seed)

        assert naive.critical_fractile == fixed.critical_fractile
        assert fixed.fill_rate > naive.fill_rate, (seed, sku_id, naive, fixed)
        assert fixed.total_newsvendor_cost < naive.total_newsvendor_cost, (seed, sku_id, naive, fixed)


@pytest.mark.parametrize("seed", SEEDS)
def test_summed_daily_p90_inflates_safety_stock_systematically(seed: int) -> None:
    df, _ = generate_retail_dataset(seed=seed)
    for sku_id in ("SKU-BATT-01", "SKU-FRUIT-01", "SKU-MILK-01", "SKU-PASTA-01"):
        cmp = compare_summed_daily_vs_cumulative_p90(df[df["sku_id"] == sku_id], seed=seed)
        assert cmp["summed_7_daily_p90"] > cmp["direct_7d_cumulative_p90"], (seed, sku_id, cmp)
        assert cmp["safety_stock_inflation_pct"] > 0.0, (seed, sku_id, cmp)
        assert cmp["lgbm_12wk_inflation_pct"] > 0.0, (seed, sku_id, cmp)


@pytest.mark.parametrize("seed", SEEDS)
def test_three_regime_showdown_honest_labels_and_intermittent_economics(seed: int) -> None:
    df, _ = generate_retail_dataset(seed=seed)
    table = run_three_regime_showdown(df, horizon=28, seed=seed)
    assert set(table["regime"].unique()) == {"dense", "cold_start", "intermittent"}

    # Stand-in rows must be labeled transparently when live env flags are unset
    models = set(table["model"].unique())
    assert "Seasonal-naive (TimesFM stand-in)" in models
    assert "Random-drift (Text LLM stand-in)" in models

    # Dense: LightGBM beats stand-ins on daily WAPE and 7d Newsvendor cost
    dense = table[table["regime"] == "dense"].set_index("model")
    assert dense.loc["LightGBM (Tier 0)", "daily_wape"] < dense.loc["Random-drift (Text LLM stand-in)", "daily_wape"]
    assert dense.loc["LightGBM (Tier 0)", "illustrative_cost_per_10k_skus_usd"] * 20 < dense.loc[
        "Random-drift (Text LLM stand-in)", "illustrative_cost_per_10k_skus_usd"
    ]

    # Intermittent tail: Croston-TSB is orders of magnitude faster/cheaper than LightGBM and Text LLM
    inter = table[table["regime"] == "intermittent"].set_index("model")
    assert inter.loc["Croston-TSB (Tier 0)", "measured_ms_per_sku"] * 10 < inter.loc[
        "LightGBM (Tier 0)", "measured_ms_per_sku"
    ], (seed, inter)
    assert inter.loc["Croston-TSB (Tier 0)", "illustrative_cost_per_10k_skus_usd"] * 100 < inter.loc[
        "Random-drift (Text LLM stand-in)", "illustrative_cost_per_10k_skus_usd"
    ], (seed, inter)


def test_croston_tsb_beats_lightgbm_on_intermittent_across_seeds() -> None:
    """Across 4 seeds (64 intermittent SKU-weeks), Croston-TSB achieves lower mean Newsvendor cost and higher fill."""
    tsb_costs, lgb_costs = [], []
    tsb_fills, lgb_fills = [], []
    for seed in SEEDS:
        df, _ = generate_retail_dataset(seed=seed)
        table = run_three_regime_showdown(df, horizon=28, seed=seed)
        inter = table[table["regime"] == "intermittent"].set_index("model")
        tsb_costs.append(float(inter.loc["Croston-TSB (Tier 0)", "newsvendor_cost_7d_usd"]))
        lgb_costs.append(float(inter.loc["LightGBM (Tier 0)", "newsvendor_cost_7d_usd"]))
        tsb_fills.append(float(inter.loc["Croston-TSB (Tier 0)", "fill_rate_7d"]))
        lgb_fills.append(float(inter.loc["LightGBM (Tier 0)", "fill_rate_7d"]))

    assert sum(tsb_costs) < sum(lgb_costs), (tsb_costs, lgb_costs)
    assert sum(tsb_fills) > sum(lgb_fills), (tsb_fills, lgb_fills)


def test_promo_event_schema_is_strict() -> None:
    with pytest.raises(ValidationError):
        PromoEvent(
            sku_id="SKU-BATT-01",
            discount_pct=25,
            sent_date="2026-01-01",
            start_date="2026-01-15",
            end_date="2026-01-22",
            channel="email_blast",
            unexpected_field="nope",  # type: ignore[call-arg]
        )


@pytest.mark.parametrize("seed", SEEDS)
def test_sidecar_a_passes_lift_point_in_time_leakage_and_placebo_gates(seed: int) -> None:
    df, emails = generate_retail_dataset(seed=seed)
    res = evaluate_sidecar_a_promo_gate(df, emails, horizon=28, min_wape_lift_pct=3.0, seed=seed)
    assert res["lift_gate_passed"] is True, (seed, res)
    assert res["holdout_wape_lift_pct"] >= 3.0, (seed, res)
    assert res["post_cutoff_emails_blocked"] == 4, (seed, res)
    assert res["point_in_time_leakage_guard_passed"] is True, (seed, res)
    assert res["placebo_alignment_passed"] is True, (seed, res)


def test_notebook_file_is_valid_nbformat() -> None:
    nb_path = LAB_ROOT / "retail_demand_forecasting_lab.ipynb"
    assert nb_path.is_file(), "Run `make notebook` first"
    nb = nbformat.read(nb_path, as_version=4)
    assert len(nb.cells) >= 10
