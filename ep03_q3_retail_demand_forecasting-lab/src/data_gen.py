"""Synthetic retail demand dataset generator matching Episode 03 Q3 mechanics.

Includes:
  - Three SKU regimes: dense (730 days), cold-start (21 days), intermittent tail (~80% zeros)
  - Q3's exact Newsvendor SKUs:
      * Cut Fruit:    c_u = $2.20, c_o = $1.80 -> critical fractile 0.55 (P55)
      * AA Batteries: c_u = $4.50, c_o = $0.50 -> critical fractile 0.90 (P90)
  - Partial-day stockout censoring: `observed_sales = min(true_demand, on_hand)`
    so stockout days carry non-zero censored sales as well as zeros
  - Unstructured merchant promo emails aligned with true promo demand spikes (for Sidecar A)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SkuSpec:
    sku_id: str
    name: str
    regime: str  # "dense" | "cold_start" | "intermittent"
    base_demand: float
    c_u: float  # underage (stockout) cost per unit
    c_o: float  # overage (spoilage/holding) cost per unit
    history_days: int = 730

    @property
    def critical_fractile(self) -> float:
        return round(self.c_u / (self.c_u + self.c_o), 4)


SKU_CATALOG: tuple[SkuSpec, ...] = (
    # Q3 worked Newsvendor SKUs (dense regime)
    SkuSpec("SKU-FRUIT-01", "Cut Fruit Bowl", "dense", base_demand=42.0, c_u=2.20, c_o=1.80),
    SkuSpec("SKU-BATT-01", "AA Batteries 8-Pack", "dense", base_demand=30.0, c_u=4.50, c_o=0.50),
    SkuSpec("SKU-MILK-01", "Organic Milk 1L", "dense", base_demand=55.0, c_u=2.00, c_o=1.50),
    SkuSpec("SKU-PASTA-01", "Dry Pasta 500g", "dense", base_demand=38.0, c_u=3.00, c_o=0.60),
    # Cold-start regime (short 21-day history -> TimesFM zero-shot territory)
    SkuSpec("SKU-COLD-01", "New Seasonal Matcha", "cold_start", base_demand=24.0, c_u=3.50, c_o=1.00, history_days=49),
    SkuSpec("SKU-COLD-02", "New Protein Bar", "cold_start", base_demand=18.0, c_u=3.20, c_o=0.80, history_days=49),
    # Intermittent tail regime (~80% zero-demand days -> Croston-TSB territory)
    SkuSpec("SKU-TAIL-01", "Specialty Fondue Pot", "intermittent", base_demand=4.5, c_u=12.00, c_o=3.00),
    SkuSpec("SKU-TAIL-02", "Replacement Blender Gasket", "intermittent", base_demand=3.0, c_u=8.00, c_o=1.00),
)


def generate_retail_dataset(
    seed: int = 42,
    total_days: int = 730,
    start_date: str = "2024-11-01",
) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    """Generate daily SKU-level retail demand with partial-day stockouts and unstructured promo emails."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start_date, periods=total_days, freq="D")

    rows: list[dict] = []
    promo_emails: list[dict[str, str]] = []

    # Define deterministic promo windows across the 2-year horizon (including holdout window)
    promo_windows = [
        (60, 67, 25, "email_blast"),
        (150, 157, 30, "app_banner"),
        (240, 247, 20, "in_store_endcap"),
        (340, 347, 35, "holiday_flyer"),
        (430, 437, 25, "email_blast"),
        (520, 527, 30, "app_banner"),
        (610, 617, 25, "in_store_endcap"),
        (706, 713, 35, "holiday_flyer"),  # Inside final 28-day holdout for Sidecar A lift test
    ]

    for spec in SKU_CATALOG:
        start_idx = total_days - spec.history_days
        for w_start, w_end, disc, chan in promo_windows:
            if spec.regime == "dense" and w_start >= start_idx:
                d_start = dates[w_start].strftime("%Y-%m-%d")
                d_end = dates[w_end].strftime("%Y-%m-%d")
                promo_emails.append(
                    {
                        "email_id": f"PROMO-{spec.sku_id}-{w_start}",
                        "text": (
                            f"Heads up merchants: {spec.name} ({spec.sku_id}) will run a "
                            f"{disc}% off promotion via {chan} from {d_start} through {d_end}. "
                            f"Expect heavy weekend traffic."
                        ),
                    }
                )

        for t in range(start_idx, total_days):
            dt = dates[t]
            dow = dt.dayofweek
            weekend_boost = 1.28 if dow in (4, 5, 6) else 0.92
            yearly = 1.0 + 0.18 * np.sin(2 * np.pi * t / 365.25)

            promo_disc = 0
            if spec.regime == "dense":
                for w_start, w_end, disc, _ in promo_windows:
                    if w_start <= t <= w_end:
                        promo_disc = disc
                        break
            promo_mult = 1.0 + (promo_disc / 100.0) * 1.9  # Strong real promo lift

            if spec.regime == "intermittent":
                occurs = rng.random() < 0.20
                true_demand = int(rng.poisson(spec.base_demand)) if occurs else 0
            else:
                mu = max(1.0, spec.base_demand * weekend_boost * yearly * promo_mult)
                true_demand = int(rng.poisson(mu))

            # Inject periodic stockouts (both partial-day censored > 0 and full-day 0)
            in_stockout_window = (spec.regime == "dense") and (t % 37 in (0, 1, 2, 3))
            if in_stockout_window:
                if t % 37 in (0, 1):
                    # Partial-day stockout: e.g. sells 12 by 11:00 a.m. before shelf empties
                    on_hand = max(1, int(true_demand * rng.uniform(0.25, 0.55)))
                else:
                    # Full-day stockout: shelf empty all day -> observed_sales = 0
                    on_hand = 0
            else:
                on_hand = max(true_demand + 15, int(spec.base_demand * 2.5))

            observed_sales = min(true_demand, on_hand)
            stockout = observed_sales >= on_hand and on_hand <= true_demand

            rows.append(
                {
                    "date": dt,
                    "day_idx": t,
                    "sku_id": spec.sku_id,
                    "sku_name": spec.name,
                    "regime": spec.regime,
                    "c_u": spec.c_u,
                    "c_o": spec.c_o,
                    "critical_fractile": spec.critical_fractile,
                    "true_demand": true_demand,
                    "on_hand": on_hand,
                    "observed_sales": observed_sales,
                    "stockout": bool(stockout),
                    "true_promo_discount": promo_disc,
                }
            )

    return pd.DataFrame(rows), promo_emails
