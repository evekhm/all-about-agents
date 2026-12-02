"""Synthetic retail demand dataset generator matching Episode 03 Q3 mechanics.

Includes:
  - Three SKU regimes:
      * dense: 730 days total
      * cold_start: 49 days total (21 days training history + 28-day holdout)
      * intermittent: 730 days total (~80% zero-demand days)
  - Q3's exact Newsvendor SKUs:
      * Cut Fruit:    c_u = $2.20, c_o = $1.80 -> critical fractile 0.55 (P55)
      * AA Batteries: c_u = $4.50, c_o = $0.50 -> critical fractile 0.90 (P90)
  - Partial-day stockout censoring: `observed_sales = min(true_demand, on_hand)`
    so stockout days carry non-zero censored sales as well as zeros
  - Unstructured merchant promo emails with explicit `sent_date` timestamps
    (including post-cutoff emails to test real point-in-time leakage prevention)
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
    # Cold-start regime: 49 days total = 21-day training history + 28-day holdout
    SkuSpec("SKU-COLD-01", "New Seasonal Matcha", "cold_start", base_demand=24.0, c_u=3.50, c_o=1.00, history_days=49),
    SkuSpec("SKU-COLD-02", "New Protein Bar", "cold_start", base_demand=18.0, c_u=3.20, c_o=0.80, history_days=49),
    # Intermittent tail regime (~85% zero-demand days -> Croston-TSB territory)
    SkuSpec("SKU-TAIL-01", "Specialty Fondue Pot", "intermittent", base_demand=4.5, c_u=12.00, c_o=3.00),
    SkuSpec("SKU-TAIL-02", "Replacement Blender Gasket", "intermittent", base_demand=3.0, c_u=8.00, c_o=1.00),
    SkuSpec("SKU-TAIL-03", "Espresso Portafilter Seal", "intermittent", base_demand=3.5, c_u=10.00, c_o=1.50),
    SkuSpec("SKU-TAIL-04", "Cast-Iron Waffle Plate", "intermittent", base_demand=5.0, c_u=15.00, c_o=2.50),
)


def generate_retail_dataset(
    seed: int = 42,
    total_days: int = 730,
    start_date: str = "2024-11-01",
) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    """Generate daily SKU-level retail demand with partial-day stockouts and timestamped promo emails."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start_date, periods=total_days, freq="D")

    rows: list[dict] = []
    promo_emails: list[dict[str, str]] = []

    # (start_idx, end_idx, discount_pct, channel, sent_lead_days)
    # Normal promos are announced 14 days before they start (known before forecast cutoff).
    # The final flash promo (718..724) is announced only 2 days before it starts (AFTER the
    # 28-day holdout cutoff at day 702), so a real point-in-time gate must block it.
    promo_windows = [
        (60, 67, 25, "email_blast", 14),
        (150, 157, 30, "app_banner", 14),
        (240, 247, 20, "in_store_endcap", 14),
        (340, 347, 35, "holiday_flyer", 14),
        (430, 437, 25, "email_blast", 14),
        (520, 527, 30, "app_banner", 14),
        (610, 617, 25, "in_store_endcap", 14),
        (706, 713, 35, "holiday_flyer", 14),  # Sent day 692 <= cutoff 701 (valid point-in-time)
        (718, 724, 40, "email_blast", 2),     # Sent day 716 > cutoff 701 (post-cutoff flash promo -> leakage if used)
    ]

    for spec in SKU_CATALOG:
        start_idx = total_days - spec.history_days
        for w_start, w_end, disc, chan, lead_days in promo_windows:
            if spec.regime == "dense" and w_start >= start_idx:
                d_start = dates[w_start].strftime("%Y-%m-%d")
                d_end = dates[w_end].strftime("%Y-%m-%d")
                sent_idx = max(0, w_start - lead_days)
                d_sent = dates[sent_idx].strftime("%Y-%m-%d")
                promo_emails.append(
                    {
                        "email_id": f"PROMO-{spec.sku_id}-{w_start}",
                        "sent_date": d_sent,
                        "text": (
                            f"[Sent {d_sent}] Heads up merchants: {spec.name} ({spec.sku_id}) will run a "
                            f"{disc}% off promotion via {chan} from {d_start} through {d_end}. "
                            f"Expect heavy weekend traffic."
                        ),
                    }
                )

        for t in range(start_idx, total_days):
            dt = dates[t]
            dow = dt.day_of_week
            weekend_boost = 1.28 if dow in (4, 5, 6) else 0.92
            yearly = 1.0 + 0.18 * np.sin(2 * np.pi * t / 365.25)

            promo_disc = 0
            if spec.regime == "dense":
                for w_start, w_end, disc, _, _ in promo_windows:
                    if w_start <= t <= w_end:
                        promo_disc = disc
                        break
            promo_mult = 1.0 + (promo_disc / 100.0) * 1.9

            if spec.regime == "intermittent":
                occurs = rng.random() < 0.20
                true_demand = int(rng.poisson(spec.base_demand)) if occurs else 0
            else:
                mu = max(1.0, spec.base_demand * weekend_boost * yearly * promo_mult)
                true_demand = int(rng.poisson(mu))

            # Inject realistic demand-correlated right-censoring on dense SKUs:
            # On 2 of every 3 weeks, shelf capacity is tight (~70-90% of typical daily demand)
            # so peak days experience partial-day stockouts (sales = min(demand, on_hand) > 0),
            # plus 2 full-day zero stockouts per 21-day cycle. The 3rd week is unconstrained.
            if spec.regime == "dense":
                cycle_day = t % 21
                if cycle_day in (0, 1):
                    on_hand = 0
                elif cycle_day < 14:
                    on_hand = max(1, int(spec.base_demand * rng.uniform(0.70, 0.90)))
                else:
                    on_hand = max(true_demand + 20, int(spec.base_demand * 2.5))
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
