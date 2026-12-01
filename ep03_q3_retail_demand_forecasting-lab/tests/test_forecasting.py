"""Deterministic pytest verification suite for Episode 03 Q3 Forecasting Notebook (H11)."""

from __future__ import annotations

from pathlib import Path

import nbformat

from src.data_gen import SKU_CATALOG, generate_retail_dataset
from src.forecasting import (
    compare_summed_daily_vs_cumulative_p90,
    evaluate_sidecar_a_promo_gate,
    run_three_regime_showdown,
    simulate_replenishment_loop,
)

LAB_ROOT = Path(__file__).resolve().parents[1]


def test_exact_q3_newsvendor_fractiles_and_partial_day_censoring() -> None:
    by_id = {s.sku_id: s for s in SKU_CATALOG}
    assert by_id["SKU-FRUIT-01"].critical_fractile == 0.55
    assert by_id["SKU-BATT-01"].critical_fractile == 0.90

    df, emails = generate_retail_dataset(seed=42)
    assert len(emails) >= 20
    assert set(df["regime"].unique()) == {"dense", "cold_start", "intermittent"}

    stockouts = df[df["stockout"]]
    assert (stockouts["observed_sales"] > 0).any(), "Must include partial-day non-zero censored sales"
    assert (stockouts["observed_sales"] == 0).any(), "Must include full-day zero stockouts"


def test_death_spiral_reproduces_and_censoring_aware_recovers() -> None:
    df, _ = generate_retail_dataset(seed=42)
    batt = df[df["sku_id"] == "SKU-BATT-01"]
    naive = simulate_replenishment_loop(batt, mode="naive", weeks=8, seed=42)
    fixed = simulate_replenishment_loop(batt, mode="censored_aware", weeks=8, seed=42)

    assert fixed.fill_rate - naive.fill_rate >= 0.08, (naive, fixed)
    assert fixed.total_newsvendor_cost < naive.total_newsvendor_cost, (naive, fixed)


def test_summed_daily_p90_inflates_safety_stock_above_7d_cumulative() -> None:
    df, _ = generate_retail_dataset(seed=42)
    batt = df[df["sku_id"] == "SKU-BATT-01"]
    cmp = compare_summed_daily_vs_cumulative_p90(batt, seed=42)
    assert cmp["summed_7_daily_p90"] > cmp["direct_7d_cumulative_p90"]
    assert cmp["safety_stock_inflation_pct"] > 0.0


def test_three_regime_showdown_and_tier0_cost_advantage() -> None:
    df, _ = generate_retail_dataset(seed=42)
    table = run_three_regime_showdown(df, horizon=28, seed=42)
    assert set(table["regime"].unique()) == {"dense", "cold_start", "intermittent"}

    # Cold-start: TimesFM beats LightGBM; Tier 0 models are >20x cheaper than Text LLM
    cold = table[table["regime"] == "cold_start"].set_index("model")
    assert cold.loc["TimesFM (Tier 0)", "wape"] < cold.loc["LightGBM (Tier 0)", "wape"]

    dense = table[table["regime"] == "dense"].set_index("model")
    assert dense.loc["LightGBM (Tier 0)", "est_cost_per_10k_skus_usd"] * 20 < dense.loc["Text LLM (Tier 2)", "est_cost_per_10k_skus_usd"]


def test_sidecar_a_passes_wape_lift_and_timestamp_shuffle_leakage_gates() -> None:
    df, emails = generate_retail_dataset(seed=42)
    res = evaluate_sidecar_a_promo_gate(df, emails, horizon=28, min_wape_lift_pct=3.0, seed=42)
    assert res["lift_gate_passed"] is True, res
    assert res["wape_lift_pct"] >= 3.0, res
    assert res["leakage_test_passed"] is True, res


def test_notebook_file_is_valid_nbformat() -> None:
    nb_path = LAB_ROOT / "retail_demand_forecasting_lab.ipynb"
    assert nb_path.is_file(), "Run `make notebook` first"
    nb = nbformat.read(nb_path, as_version=4)
    assert len(nb.cells) >= 8
