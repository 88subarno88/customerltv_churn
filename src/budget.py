"""Retention budget optimizer: targeted campaign vs blanket discount.

    python -m src.budget

Per customer i, if we send the campaign (a voucher for d% off the next order):

  value if saved   V_i  = expected next basket (Gamma-Gamma) + 12-month LTV
  success rate     s_i  = success x P(buy again)_i / mean P(buy again)
  expected gain    G_i  = margin x s_i x P(churn)_i x V_i
  expected cost    K_i  = contact cost
                        + d x basket_i x [s_i x P(churn)_i          (saved buyers use it)
                                          + (1 - P(churn)_i)]       (would-buy-anyway use it)
  expected profit  G_i - K_i
  ROI multiple     G_i / K_i

"Success" = average share of would-be churners who buy because of the
campaign (the uplift). It is spread across customers in proportion to the
churn model's P(buy again): someone who bought last month is assumed more
reachable than someone gone for 400 days.

Margin, success, discount and contact cost are ASSUMPTIONS, not data (there
is no campaign experiment in Olist). Because they are uncertain, a segment is
only targeted if its expected ROI clears a hurdle (default 1.5x), not just 1x.
The dashboard lets you change all of them; outputs/tables has a sensitivity grid.
"""
import json
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from src import config as cfg
from src.build_db import connect


@dataclass
class Assumptions:
    margin: float = 0.30        # gross margin on retained revenue
    success: float = 0.05       # uplift: share of would-be churners who come back because of it
    discount: float = 0.10      # voucher, share of the next basket
    contact_cost: float = 0.50  # R$ per targeted customer (message + handling)
    hurdle: float = 1.5         # minimum expected ROI multiple to target


def customer_table() -> pd.DataFrame:
    con = connect()
    rfm = con.execute("""
        SELECT r.customer_unique_id, r.segment, r.recency_days, r.frequency, r.monetary
        FROM customer_rfm r
        ORDER BY r.customer_unique_id
    """).df()
    con.close()
    ltv = pd.read_parquet(cfg.ROOT / "data" / "ltv_customers.parquet",
                          columns=["customer_unique_id", "p_alive", "exp_purchases_12m",
                                   "exp_avg_value", "ltv_12m"])
    ch = pd.read_parquet(cfg.ROOT / "data" / "churn_scores.parquet")
    df = rfm.merge(ltv, on="customer_unique_id", how="inner").merge(ch, on="customer_unique_id", how="inner")
    assert len(df) == len(rfm), "every RFM customer must have an LTV and a churn score"
    return df


def score(df: pd.DataFrame, a: Assumptions) -> pd.DataFrame:
    out = df.copy()
    basket = out["exp_avg_value"]
    p_buy = 1 - out["p_churn"]
    out["success_i"] = a.success * p_buy / p_buy.mean()
    out["value_if_saved"] = basket + out["ltv_12m"]
    out["exp_gain"] = a.margin * out["success_i"] * out["p_churn"] * out["value_if_saved"]
    out["exp_cost"] = a.contact_cost + a.discount * basket * (
        out["success_i"] * out["p_churn"] + p_buy)
    out["exp_profit"] = out["exp_gain"] - out["exp_cost"]
    out["roi_multiple"] = out["exp_gain"] / out["exp_cost"]
    return out


def plan(scored: pd.DataFrame, hurdle: float = Assumptions.hurdle) -> tuple[pd.DataFrame, dict]:
    seg = (scored.groupby("segment")
           .agg(customers=("customer_unique_id", "size"),
                avg_p_churn=("p_churn", "mean"),
                avg_basket=("exp_avg_value", "mean"),
                avg_ltv_12m=("ltv_12m", "mean"),
                total_ltv_12m=("ltv_12m", "sum"),
                exp_gain=("exp_gain", "sum"),
                budget=("exp_cost", "sum"),
                exp_profit=("exp_profit", "sum"))
           .sort_values("exp_profit", ascending=False))
    seg["roi_multiple"] = seg["exp_gain"] / seg["budget"]
    seg["decision"] = np.where(seg["roi_multiple"] >= hurdle, "TARGET", "SKIP")

    def summarize(mask: pd.Series) -> dict:
        s = scored[mask]
        cost, gain = s["exp_cost"].sum(), s["exp_gain"].sum()
        return {"customers": int(len(s)), "budget": float(cost), "exp_gain": float(gain),
                "exp_profit": float(gain - cost), "roi_multiple": float(gain / cost) if cost else 0.0}

    target_segs = seg.index[seg["decision"] == "TARGET"]
    res = {
        "blanket": summarize(pd.Series(True, index=scored.index)),
        "targeted_segments": summarize(scored["segment"].isin(target_segs)),
        "targeted_customers": summarize(scored["roi_multiple"] >= hurdle),
        "target_segments": list(target_segs),
    }
    return seg, res


def sensitivity(df: pd.DataFrame, base: Assumptions) -> pd.DataFrame:
    rows = []
    for success in (0.02, 0.05, 0.10, 0.15):
        for margin in (0.20, 0.30, 0.40):
            a = Assumptions(margin=margin, success=success, discount=base.discount,
                            contact_cost=base.contact_cost, hurdle=base.hurdle)
            _, r = plan(score(df, a), a.hurdle)
            rows.append({"success": success, "margin": margin,
                         "blanket_profit": r["blanket"]["exp_profit"],
                         "blanket_roi": r["blanket"]["roi_multiple"],
                         "targeted_profit": r["targeted_segments"]["exp_profit"],
                         "targeted_roi": r["targeted_segments"]["roi_multiple"],
                         "targeted_customers": r["targeted_segments"]["customers"],
                         "target_segments": ", ".join(r["target_segments"])})
    return pd.DataFrame(rows)


def run(a: Assumptions = Assumptions()) -> dict:
    df = customer_table()
    scored = score(df, a)
    seg, res = plan(scored, a.hurdle)
    seg.to_csv(cfg.TAB / "budget_by_segment.csv")
    sens = sensitivity(df, a)
    sens.to_csv(cfg.TAB / "budget_sensitivity.csv", index=False)

    # Small file for the dashboard: no ids, only what the optimizer needs.
    # float64 on purpose: float32 rounding made the app's totals drift from these.
    app = df[["segment", "frequency", "recency_days", "monetary", "p_alive",
              "exp_avg_value", "ltv_12m", "p_churn"]]
    app.to_parquet(cfg.APP_DATA / "customers_scored.parquet", index=False)

    res["assumptions"] = asdict(a)
    (cfg.TAB / "budget_metrics.json").write_text(json.dumps(res, indent=2))
    print(seg.round(2).to_string())
    print(json.dumps(res, indent=2))
    print(sens.round(2).to_string(index=False))
    return res


if __name__ == "__main__":
    run()
