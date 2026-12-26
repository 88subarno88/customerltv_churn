"""Customer LTV & Churn dashboard: segments, LTV, drivers, retention budget.

    streamlit run streamlit_app.py

Reads only small files committed to the repo (data/app, outputs/tables), so
it runs without the raw data.
"""
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.budget import Assumptions, plan, score

ROOT = Path(__file__).parent
TAB = ROOT / "outputs" / "tables"

st.set_page_config(page_title="Customer LTV & Churn: who to save", layout="wide")


@st.cache_data
def load():
    cust = pd.read_parquet(ROOT / "data" / "app" / "customers_scored.parquet")
    js = {k: json.loads((TAB / f"{k}_metrics.json").read_text())
          for k in ["ltv", "churn", "delivery", "budget"]}
    return cust, js


cust, M = load()

st.title("Customer LTV & Churn: who to save, and how much to spend")
st.caption("Olist Brazilian e-commerce, Sep 2016 to Aug 2018: 98k valid orders, 95k customers. "
           "All model numbers come from the pipeline in `src/`; campaign economics are assumptions you can change.")

k1, k2, k3, k4 = st.columns(4)
k1.metric("Customers", f"{len(cust):,}")
k2.metric("Ever bought twice", f"{M['ltv']['full']['pct_repeat']:.1%}")
k3.metric("Predicted 12-month repeat revenue", f"R$ {M['ltv']['full']['total_ltv_12m']:,.0f}")
k4.metric("Top 10% share of LTV", f"{M['ltv']['full']['top10pct_share_ltv']:.0%}")

tab_b, tab_s, tab_l, tab_c, tab_d = st.tabs(
    ["Budget optimizer", "Segments", "LTV", "Churn drivers", "Delivery delay"])

with tab_b:
    st.subheader("Targeted campaign vs blanket voucher")
    c1, c2, c3, c4, c5 = st.columns(5)
    d = Assumptions()
    a = Assumptions(
        margin=c1.slider("Gross margin", 0.05, 0.60, d.margin, 0.05),
        success=c2.slider("Avg success (uplift)", 0.01, 0.20, d.success, 0.01,
                          help="Share of would-be churners who buy because of the campaign"),
        discount=c3.slider("Voucher (% of basket)", 0.0, 0.30, d.discount, 0.01),
        contact_cost=c4.slider("Contact cost (R$)", 0.0, 3.0, d.contact_cost, 0.1),
        hurdle=c5.slider("ROI hurdle (x)", 1.0, 3.0, d.hurdle, 0.1),
    )
    df = cust.assign(customer_unique_id=range(len(cust)))
    seg, res = plan(score(df, a), a.hurdle)

    cols = st.columns(3)
    for col, key, label in zip(cols, ["blanket", "targeted_segments", "targeted_customers"],
                               ["Blanket: everyone", "Targeted: segments above hurdle",
                                "Targeted: customers above hurdle"]):
        r = res[key]
        col.markdown(f"**{label}**")
        col.metric("Customers", f"{r['customers']:,}")
        col.metric("Budget", f"R$ {r['budget']:,.0f}")
        col.metric("Expected profit", f"R$ {r['exp_profit']:,.0f}")
        col.metric("ROI (gain / cost)", f"{r['roi_multiple']:.2f}x")

    show = seg.reset_index()[["segment", "decision", "customers", "avg_p_churn", "avg_basket",
                              "avg_ltv_12m", "budget", "exp_gain", "exp_profit", "roi_multiple"]]
    st.dataframe(show.style.format({"avg_p_churn": "{:.3f}", "avg_basket": "R$ {:,.0f}",
                                    "avg_ltv_12m": "R$ {:,.2f}", "budget": "R$ {:,.0f}",
                                    "exp_gain": "R$ {:,.0f}", "exp_profit": "R$ {:,.0f}",
                                    "roi_multiple": "{:.2f}x"}),
                 width="stretch", hide_index=True)
    st.caption("Expected gain = margin x success_i x P(churn) x (next basket + 12-month LTV). "
               "success_i spreads the average success by the churn model's P(buy again). "
               "Cost = contact + voucher on saved orders and on orders that would have happened anyway. "
               f"Current assumptions: {asdict(a)}")

with tab_s:
    summ = cust.groupby("segment").agg(customers=("segment", "size"),
                                       revenue=("monetary", "sum"),
                                       avg_recency=("recency_days", "mean")).reset_index()
    l, r = st.columns(2)
    l.plotly_chart(px.bar(summ.sort_values("customers"), x="customers", y="segment",
                          orientation="h", title="Customers per RFM segment"), width="stretch")
    r.plotly_chart(px.bar(summ.sort_values("customers"), x="revenue", y="segment",
                          orientation="h", title="Historical revenue (R$) per segment"),
                   width="stretch")
    st.markdown("R and M are quintiles; F is 1 / 2 / 3+ purchase occasions, because 97% of people "
                "bought once and an F quintile would split identical customers at random.")

with tab_l:
    h = M["ltv"]["holdout"]
    st.markdown(f"**Holdout check (184 days):** BG/NBD predicted **{h['pred_holdout_purchases_bgnbd']:.0f}** "
                f"repeat purchases vs **{h['actual_holdout_purchases']:.0f}** actual "
                f"(naive rate model: {h['pred_holdout_purchases_naive']:.0f}). "
                f"Predicted basket of holdout buyers R$ {h['holdout_buyers_pred_avg_value']:.0f} vs "
                f"actual R$ {h['holdout_buyers_actual_avg_value']:.0f}.")
    clip = cust["ltv_12m"].quantile(0.99)
    st.plotly_chart(px.histogram(cust.assign(ltv=cust["ltv_12m"].clip(upper=clip)), x="ltv", nbins=60,
                                 title="Predicted 12-month LTV per customer (R$, clipped at 99th pct)"),
                    width="stretch")
    st.plotly_chart(px.box(cust, x="segment", y="ltv_12m", points=False, log_y=True,
                           title="12-month LTV by segment (log scale)"), width="stretch")

with tab_c:
    comp = pd.DataFrame(M["churn"]["comparison"])
    st.markdown("Out-of-time test: trained on the 2017-09-01 snapshot, tested on 2018-03-01. "
                f"Only {M['churn']['test_positive_rate']:.1%} of customers bought again within 180 days.")
    st.dataframe(comp.round(4), width="stretch", hide_index=True)
    imp = pd.read_csv(TAB / "churn_shap_importance.csv").head(15)
    st.plotly_chart(px.bar(imp.iloc[::-1], x="mean_abs_shap", y="feature", orientation="h",
                           title="Mean |SHAP| (drivers of buying again)"), width="stretch")
    st.image(str(ROOT / "outputs" / "figures" / "churn_shap_beeswarm.png"))

with tab_d:
    dm = M["delivery"]
    ds = pd.read_csv(TAB / "delivery_summary.csv")
    a1, a2, a3 = st.columns(3)
    a1.metric("First orders late", f"{dm['pct_late']:.1%}")
    a2.metric("Review drop when late (adjusted)", f"{dm['review_gap_adjusted']:.2f} stars")
    a3.metric("Repurchase: on time vs late",
              f"{dm['repurchase_on_time'][0]:.2%} vs {dm['repurchase_late'][0]:.2%}")
    l, r = st.columns(2)
    l.plotly_chart(px.bar(ds, x="late_bucket", y="avg_review", title="Average review by delay"),
                   width="stretch")
    r.plotly_chart(px.bar(ds, x="late_bucket", y="repurchase_pct", title="180-day repurchase % by delay"),
                   width="stretch")
    st.markdown(f"After controls (state, category, basket, freight, installments, promised days, month) the "
                f"odds ratio for late delivery on repurchase is **{dm['adj_odds_ratio_late']:.2f}** "
                f"(95% CI {dm['adj_odds_ratio_ci'][0]:.2f} to {dm['adj_odds_ratio_ci'][1]:.2f}, "
                f"p = {dm['adj_p_value_late']:.2f}): a negative but not significant effect. "
                "The review effect is large and certain; the loyalty effect is small.")
