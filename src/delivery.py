"""Late delivery -> review score -> repurchase.

    python -m src.delivery

Unit: each customer's first delivered order with a full 180-day follow-up
(table first_orders, built by sql/05_delivery.sql).

Three steps:
1. Raw gap: repurchase rate and review score, late vs on time (with 95% CIs).
2. Adjusted: logistic regression of repurchase on lateness, controlling for
   things that also drive lateness (state, category, basket value, freight,
   installments, promised delivery time, purchase month).
3. Mediation check: add review score. If the late effect shrinks, the damage
   travels mostly through the bad experience the review records.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from src import config as cfg
from src.build_db import connect


def load() -> pd.DataFrame:
    con = connect()
    df = con.execute("SELECT * FROM first_orders ORDER BY customer_unique_id").df()
    summ = con.execute("SELECT * FROM delivery_summary").df()
    con.close()
    summ.to_csv(cfg.TAB / "delivery_summary.csv", index=False)
    df["month"] = pd.to_datetime(df["purchase_date"]).dt.to_period("M").astype(str)
    top_states = df["customer_state"].value_counts().head(10).index
    top_cats = df["main_category"].value_counts().head(15).index
    df["state"] = df["customer_state"].where(df["customer_state"].isin(top_states), "other")
    df["category"] = df["main_category"].where(df["main_category"].isin(top_cats), "other")
    df["log_value"] = np.log1p(df["order_value"])
    return df


def rate_ci(y: pd.Series) -> tuple[float, float, float]:
    p, n = y.mean(), len(y)
    se = np.sqrt(p * (1 - p) / n)
    return float(p), float(p - 1.96 * se), float(p + 1.96 * se)


def run() -> dict:
    df = load()
    late, ontime = df[df["is_late"] == 1], df[df["is_late"] == 0]
    r_late, r_on = rate_ci(late["repurchase_180d"]), rate_ci(ontime["repurchase_180d"])
    diff = r_late[0] - r_on[0]
    se_diff = np.sqrt(r_late[0] * (1 - r_late[0]) / len(late) + r_on[0] * (1 - r_on[0]) / len(ontime))

    controls = ("C(state) + C(category) + log_value + freight_share + installments"
                " + promised_days + C(month)")
    d = df.dropna(subset=["review_score", "installments", "freight_share"]).copy()
    m_adj = smf.logit(f"repurchase_180d ~ is_late + {controls}", data=d).fit(disp=0)
    m_med = smf.logit(f"repurchase_180d ~ is_late + review_score + {controls}", data=d).fit(disp=0)
    m_rev = smf.ols(f"review_score ~ is_late + {controls}", data=d).fit()

    # average marginal effect of being late (percentage points)
    ame_adj = m_adj.get_margeff(at="overall").summary_frame().loc["is_late"]
    ame_med = m_med.get_margeff(at="overall").summary_frame().loc["is_late"]
    ame_rev = m_med.get_margeff(at="overall").summary_frame().loc["review_score"]

    out = {
        "customers": int(len(df)),
        "pct_late": float(df["is_late"].mean()),
        "review_on_time": float(ontime["review_score"].mean()),
        "review_late": float(late["review_score"].mean()),
        "review_gap_adjusted": float(m_rev.params["is_late"]),
        "review_gap_adjusted_ci": [float(x) for x in m_rev.conf_int().loc["is_late"]],
        "repurchase_on_time": r_on,
        "repurchase_late": r_late,
        "raw_diff_pp": float(diff * 100),
        "raw_diff_ci_pp": [float((diff - 1.96 * se_diff) * 100), float((diff + 1.96 * se_diff) * 100)],
        "raw_relative_drop": float(-diff / r_on[0]),
        "adj_odds_ratio_late": float(np.exp(m_adj.params["is_late"])),
        "adj_odds_ratio_ci": [float(x) for x in np.exp(m_adj.conf_int().loc["is_late"])],
        "adj_p_value_late": float(m_adj.pvalues["is_late"]),
        "adj_ame_late_pp": float(ame_adj["dy/dx"] * 100),
        "adj_ame_late_ci_pp": [float(ame_adj["Conf. Int. Low"] * 100), float(ame_adj["Cont. Int. Hi."] * 100)],
        "med_odds_ratio_late": float(np.exp(m_med.params["is_late"])),
        "med_p_value_late": float(m_med.pvalues["is_late"]),
        "med_ame_late_pp": float(ame_med["dy/dx"] * 100),
        "med_odds_ratio_per_review_star": float(np.exp(m_med.params["review_score"])),
        "med_p_value_review": float(m_med.pvalues["review_score"]),
        "med_ame_review_star_pp": float(ame_rev["dy/dx"] * 100),
        "model_rows": int(len(d)),
    }
    # repurchase by review score (the experience -> loyalty link)
    by_rev = (d.assign(review=d["review_score"].round().astype(int))
                .groupby("review")["repurchase_180d"].agg(["size", "mean"]))
    by_rev.to_csv(cfg.TAB / "repurchase_by_review.csv")
    out["repurchase_by_review"] = {int(k): float(v) for k, v in by_rev["mean"].items()}

    summ = pd.read_csv(cfg.TAB / "delivery_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    labels = [s.split(": ")[1] for s in summ["late_bucket"]]
    axes[0].bar(labels, summ["avg_review"], color="#4C72B0")
    axes[0].set_title("Review score by delivery delay (first orders)")
    axes[0].set_ylabel("average review (1-5)")
    axes[0].tick_params(axis="x", rotation=20)
    axes[1].bar(by_rev.index.astype(str), by_rev["mean"] * 100, color="#DD8452")
    axes[1].set_title("180-day repurchase rate by first-order review")
    axes[1].set_xlabel("review score")
    axes[1].set_ylabel("repurchase within 180 days (%)")
    fig.tight_layout()
    fig.savefig(cfg.FIG / "delivery_review_repurchase.png", dpi=130)
    plt.close(fig)

    (cfg.TAB / "delivery_metrics.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    run()
