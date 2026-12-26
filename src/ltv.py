"""Probabilistic 12-month LTV: BG/NBD (how many purchases) + Gamma-Gamma (how much).

    python -m src.ltv

1. Calibrate on purchases before LTV_CAL_END, predict the next 26 weeks,
   compare with what really happened (holdout validation).
2. Refit on all data and predict 12-month LTV per customer.

Unit of a "transaction" is one purchase DAY per customer: Olist sometimes
splits one basket into several orders on the same day, which would otherwise
look like repeat purchases.

Spend model choice: the textbook Gamma-Gamma uses REPEAT purchases only, so
every one-time buyer (98% here) gets the same population mean. On this data
that mean is ~2x the real average basket (heavy-tailed fit, q close to 1).
We fit Gamma-Gamma on ALL purchase occasions (first one included), so a
one-time buyer's spend estimate starts from their own first basket. The
holdout check below reports both versions.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifetimes import BetaGeoFitter, GammaGammaFitter
from lifetimes.utils import calibration_and_holdout_data, summary_data_from_transaction_data

from src import config as C
from src.build_db import connect

PENALIZER = 0.001


def transactions() -> pd.DataFrame:
    con = connect()
    df = con.execute("""
        SELECT customer_unique_id, purchase_date, SUM(order_value) AS value
        FROM order_facts GROUP BY 1, 2 ORDER BY 1, 2
    """).df()
    con.close()
    df["purchase_date"] = pd.to_datetime(df["purchase_date"])
    return df


def obs_end() -> pd.Timestamp:
    # last day with data (DATA_END is exclusive)
    return pd.Timestamp(C.DATA_END) - pd.Timedelta(days=1)


def fit_bgnbd(summary: pd.DataFrame) -> BetaGeoFitter:
    bgf = BetaGeoFitter(penalizer_coef=PENALIZER)
    bgf.fit(summary["frequency"], summary["recency"], summary["T"])
    return bgf


def fit_gg_repeat_only(summary: pd.DataFrame) -> GammaGammaFitter:
    """Textbook version: repeat customers, repeat purchases only."""
    rep = summary[summary["frequency"] > 0]
    ggf = GammaGammaFitter(penalizer_coef=PENALIZER)
    ggf.fit(rep["frequency"], rep["monetary_value"])
    return ggf


def occasion_stats(tx: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Per customer: number of purchase occasions and mean value, first one included."""
    t = tx[tx["purchase_date"] <= end]
    return t.groupby("customer_unique_id")["value"].agg(n_occ="size", mean_value="mean")


def fit_gg_all(occ: pd.DataFrame) -> GammaGammaFitter:
    """Adopted version: all customers, all purchase occasions."""
    ggf = GammaGammaFitter(penalizer_coef=PENALIZER)
    ggf.fit(occ["n_occ"], occ["mean_value"])
    return ggf


def gg_population_mean(ggf: GammaGammaFitter) -> float:
    p, q, v = (ggf.params_[k] for k in ("p", "q", "v"))
    return float(p * v / (q - 1))


def holdout_validation(tx: pd.DataFrame) -> dict:
    cal_end = pd.Timestamp(C.LTV_CAL_END) - pd.Timedelta(days=1)
    ch = calibration_and_holdout_data(
        tx, "customer_unique_id", "purchase_date",
        calibration_period_end=cal_end, observation_period_end=obs_end(),
        freq="D", monetary_value_col="value")
    horizon = float(ch["duration_holdout"].iloc[0])

    bgf = fit_bgnbd(ch.rename(columns={"frequency_cal": "frequency",
                                        "recency_cal": "recency", "T_cal": "T"}))
    ch["pred_purchases"] = bgf.conditional_expected_number_of_purchases_up_to_time(
        horizon, ch["frequency_cal"], ch["recency_cal"], ch["T_cal"])

    # Naive baseline: every customer keeps buying at their calibration-period rate.
    ch["naive_purchases"] = ch["frequency_cal"] / ch["T_cal"].clip(lower=1) * horizon

    # Spend, version A (textbook): Gamma-Gamma on calibration repeaters.
    cal = ch.rename(columns={"frequency_cal": "frequency", "monetary_value_cal": "monetary_value"})
    gg_rep = fit_gg_repeat_only(cal)
    ch["pred_avg_value_repeat_only"] = gg_rep.conditional_expected_average_profit(
        ch["frequency_cal"], ch["monetary_value_cal"])
    # Spend, version B (adopted): Gamma-Gamma on all calibration occasions.
    occ = occasion_stats(tx, cal_end).reindex(ch.index)
    gg_all = fit_gg_all(occ)
    ch["pred_avg_value"] = gg_all.conditional_expected_average_profit(occ["n_occ"], occ["mean_value"])

    ch["pred_spend_repeat_only"] = ch["pred_purchases"] * ch["pred_avg_value_repeat_only"]
    ch["pred_spend"] = ch["pred_purchases"] * ch["pred_avg_value"]
    # actual holdout spend = repeat purchases in holdout x their mean value
    ch["actual_spend"] = ch["frequency_holdout"] * ch["monetary_value_holdout"]
    buyers = ch["frequency_holdout"] > 0

    by_f = (ch.assign(f=ch["frequency_cal"].clip(upper=3).astype(int))
              .groupby("f")[["frequency_holdout", "pred_purchases", "naive_purchases"]]
              .agg(["mean"]).droplevel(1, axis=1))
    by_f["customers"] = ch.assign(f=ch["frequency_cal"].clip(upper=3).astype(int)).groupby("f").size()
    by_f.index = by_f.index.map({0: "0", 1: "1", 2: "2", 3: "3+"})
    by_f.index.name = "repeat purchases in calibration"
    by_f.to_csv(C.TAB / "ltv_holdout_by_frequency.csv")

    res = {
        "calibration_customers": int(len(ch)),
        "holdout_days": horizon,
        "actual_holdout_purchases": float(ch["frequency_holdout"].sum()),
        "pred_holdout_purchases_bgnbd": float(ch["pred_purchases"].sum()),
        "pred_holdout_purchases_naive": float(ch["naive_purchases"].sum()),
        "mae_bgnbd": float((ch["pred_purchases"] - ch["frequency_holdout"]).abs().mean()),
        "mae_naive": float((ch["naive_purchases"] - ch["frequency_holdout"]).abs().mean()),
        "corr_bgnbd": float(np.corrcoef(ch["pred_purchases"], ch["frequency_holdout"])[0, 1]),
        "actual_holdout_spend": float(ch["actual_spend"].sum()),
        "pred_holdout_spend": float(ch["pred_spend"].sum()),
        "pred_holdout_spend_repeat_only_gg": float(ch["pred_spend_repeat_only"].sum()),
        "gg_population_mean_repeat_only": gg_population_mean(gg_rep),
        "holdout_buyers": int(buyers.sum()),
        "holdout_buyers_actual_avg_value": float(ch.loc[buyers, "monetary_value_holdout"].mean()),
        "holdout_buyers_pred_avg_value": float(ch.loc[buyers, "pred_avg_value"].mean()),
        "holdout_buyers_pred_avg_value_repeat_only": float(ch.loc[buyers, "pred_avg_value_repeat_only"].mean()),
        "holdout_buyers_spearman_value": float(ch.loc[buyers, "pred_avg_value"].corr(
            ch.loc[buyers, "monetary_value_holdout"], method="spearman")),
    }

    # Decile check: rank customers by predicted purchases, compare actual.
    ch["decile"] = pd.qcut(ch["pred_purchases"].rank(method="first"), 10, labels=False) + 1
    dec = ch.groupby("decile")[["pred_purchases", "frequency_holdout"]].sum()
    dec.to_csv(C.TAB / "ltv_holdout_deciles.csv")
    res["top_decile_share_of_actual_repeats"] = float(
        dec.loc[10, "frequency_holdout"] / dec["frequency_holdout"].sum())

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    by_f[["frequency_holdout", "pred_purchases"]].plot.bar(ax=axes[0], rot=0,
                                                           color=["#4C72B0", "#DD8452"])
    axes[0].set_title("Holdout purchases per customer\nby calibration repeat count")
    axes[0].set_ylabel("purchases in holdout (per customer)")
    axes[0].legend(["actual", "BG/NBD predicted"])
    dec.plot.bar(ax=axes[1], rot=0, color=["#DD8452", "#4C72B0"])
    axes[1].set_title("Holdout purchases by predicted decile")
    axes[1].legend(["BG/NBD predicted", "actual"])
    fig.tight_layout()
    fig.savefig(C.FIG / "ltv_holdout_validation.png", dpi=130)
    plt.close(fig)
    return res


def first_vs_repeat_value(tx: pd.DataFrame) -> float:
    """Does the first basket size predict later basket size? (Spearman)"""
    tx = tx.sort_values(["customer_unique_id", "purchase_date"])
    first = tx.groupby("customer_unique_id")["value"].first()
    rep = tx[tx.duplicated("customer_unique_id")].groupby("customer_unique_id")["value"].mean()
    both = pd.concat([first.rename("first"), rep.rename("repeat")], axis=1).dropna()
    return float(both.corr(method="spearman").iloc[0, 1])


def full_ltv(tx: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    s = summary_data_from_transaction_data(
        tx, "customer_unique_id", "purchase_date", monetary_value_col="value",
        observation_period_end=obs_end(), freq="D")
    bgf = fit_bgnbd(s)
    occ = occasion_stats(tx, obs_end()).reindex(s.index)
    ggf = fit_gg_all(occ)
    gg_rep = fit_gg_repeat_only(s)
    rep = s[s["frequency"] > 0]
    days = C.LTV_HORIZON_MONTHS * 30
    s["p_alive"] = bgf.conditional_probability_alive(s["frequency"], s["recency"], s["T"])
    s["exp_purchases_12m"] = bgf.conditional_expected_number_of_purchases_up_to_time(
        days, s["frequency"], s["recency"], s["T"])
    s["n_occasions"] = occ["n_occ"]
    s["exp_avg_value"] = ggf.conditional_expected_average_profit(occ["n_occ"], occ["mean_value"])
    # 12-month LTV = sum over months of (expected purchases in month m) x
    # expected value x monthly discount (same as lifetimes' customer_lifetime_value,
    # written out because our spend model uses all occasions).
    ltv = np.zeros(len(s))
    prev = np.zeros(len(s))
    for m in range(1, C.LTV_HORIZON_MONTHS + 1):
        cum = bgf.conditional_expected_number_of_purchases_up_to_time(
            m * 30, s["frequency"], s["recency"], s["T"]).to_numpy()
        ltv += (cum - prev) * s["exp_avg_value"].to_numpy() / (1 + C.MONTHLY_DISCOUNT) ** m
        prev = cum
    s["ltv_12m"] = ltv
    info = {
        "bgnbd_params": {k: float(v) for k, v in bgf.params_.items()},
        "gg_params": {k: float(v) for k, v in ggf.params_.items()},
        "gg_population_mean_all_occasions": gg_population_mean(ggf),
        "gg_population_mean_repeat_only": gg_population_mean(gg_rep),
        "mean_exp_avg_value": float(s["exp_avg_value"].mean()),
        "customers": int(len(s)),
        "repeat_customers": int(len(rep)),
        "pct_repeat": float(len(rep) / len(s)),
        "corr_frequency_monetary_repeaters": float(rep[["frequency", "monetary_value"]].corr().iloc[0, 1]),
        "spearman_first_vs_repeat_value": first_vs_repeat_value(tx),
        "total_ltv_12m": float(s["ltv_12m"].sum()),
        "mean_ltv_12m": float(s["ltv_12m"].mean()),
        "median_ltv_12m": float(s["ltv_12m"].median()),
        "top10pct_share_ltv": float(s["ltv_12m"].nlargest(len(s) // 10).sum() / s["ltv_12m"].sum()),
        "exp_purchases_12m_total": float(s["exp_purchases_12m"].sum()),
    }

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(s["ltv_12m"].clip(upper=s["ltv_12m"].quantile(0.99)), bins=60, color="#4C72B0")
    ax.set_xlabel("12-month LTV (R$, clipped at 99th pct)")
    ax.set_ylabel("customers")
    ax.set_title("Distribution of predicted 12-month LTV")
    fig.tight_layout()
    fig.savefig(C.FIG / "ltv_distribution.png", dpi=130)
    plt.close(fig)
    return s.reset_index(), info


def run() -> dict:
    tx = transactions()
    val = holdout_validation(tx)
    ltv, info = full_ltv(tx)
    ltv.to_parquet(C.ROOT / "data" / "ltv_customers.parquet", index=False)
    out = {"holdout": val, "full": info}
    (C.TAB / "ltv_metrics.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    run()
