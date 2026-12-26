# Customer LTV & Churn: Who to Save and How Much to Spend

Customer lifetime value, churn and retention-budget analysis on the **Olist Brazilian e-commerce** dataset
(9 linked tables, 98,198 valid orders, 94,983 customers, Sep 2016 to Aug 2018).
SQL in DuckDB, BG/NBD + Gamma-Gamma for LTV, XGBoost + SHAP for churn, a delivery-delay study, and a
Streamlit budget optimizer.

**Live dashboard:** https://ltv-churn-88subarno88.streamlit.app

**Question:** which customers are worth retention budget, how much should we spend, and does a targeted
campaign beat a blanket discount?

**Answer:** almost nobody comes back on their own: only 2.2% of customers ever bought twice, and the model
expects about 1% to buy again in the next 6 months. So the value of a campaign depends mostly on
**basket size**, not on finding "loyal" customers. Under the base assumptions, a campaign targeted at
6 of 8 segments (49,729 customers) needs **R$93.9k** and returns an expected **1.88×**. A blanket voucher to all
94,983 customers needs R$137.3k and returns 1.66×.

**Recommendation:** target the big-basket and repeat segments, skip *New customers* and *Hibernating*
(45k low-basket customers, 1.1 to 1.3× ROI, which turns into a loss if response is weaker than assumed).
Fix late deliveries for the reviews, not as a retention lever. See [`memo.md`](memo.md).

## Headline results

| | Result |
|---|---|
| Repeat behaviour | 2.2% of 94,983 customers ever bought on two different days; 1.2% bought again within 180 days of the 2018-03-01 snapshot |
| LTV model check (184-day holdout) | BG/NBD predicted **821** repeat purchases vs **720** actual (naive rate model: 1,565). Predicted basket of holdout buyers R$149 vs actual R$147 |
| 12-month LTV | R$275k of expected repeat revenue across the base; mean R$2.90, top 10% of customers hold **47%** of it |
| Churn model (out-of-time test) | XGBoost ROC-AUC 0.589, top decile captures 20% of returning buyers (**2.0× lift**). A logistic model on R, F, M does as well (AUC 0.588, 2.1× lift): repurchase is hard to predict here |
| What drives buying again (SHAP) | recency, number of card installments, review score, freight share, basket size, having bought before, category (furniture/decor, health/beauty) |
| Late delivery | 7.0% of first orders arrive late. Late costs **2.0 review stars** after controls (95% CI 1.99 to 2.07). Repurchase 2.01% → 1.58% (−21%) raw, but **not significant after controls** (odds ratio 0.83, 95% CI 0.64 to 1.08, p = 0.17) |
| Retention budget (base assumptions) | Targeted: R$93.9k budget, R$82.5k expected profit, 1.88× ROI. Blanket: R$137.3k, R$91.1k, 1.66× |
| Downside (2% response, 30% margin) | Blanket loses R$1.9k; targeting only Champions still makes R$3.1k (2.2×) |

Base campaign assumptions (not in the data, so they are inputs in the dashboard): 30% gross margin,
5% average response among would-be churners, 10% voucher, R$0.50 contact cost, 1.5× ROI hurdle.

## Method

1. **Data model** (`sql/01_load.sql`, `sql/02_order_facts.sql`): load the 9 CSVs into DuckDB and build one row
   per valid order with value, freight, category, payment, review and delivery timing.
   ERD: [`outputs/figures/erd.png`](outputs/figures/erd.png).
   - The person is `customer_unique_id`. `customer_id` is new for every order (99,441 ids, 96,096 people).
   - Canceled and unavailable orders are dropped; orders after Aug 2018 are dropped (the export tails off).
   - A "purchase occasion" is one customer-day, because Olist splits some baskets into several orders.
2. **Customer features** (`sql/03_customer_features.sql`): a snapshot at any cutoff date with recency, frequency,
   value, review, lateness, freight, installments, category, state, and a "bought again in 180 days" label.
   A delivery date or review only counts if it happened before the cutoff (no leakage).
3. **RFM** (`sql/04_rfm.sql`): R and M quintiles; F is 1 / 2 / 3+ occasions (an F quintile would be random
   because 97% of people have one occasion). Eight named segments.
4. **LTV** (`src/ltv.py`): BG/NBD for the number of purchases, Gamma-Gamma for spend, 12 months, 1% monthly
   discount. Validated on a 184-day holdout. Gamma-Gamma is fitted on all purchase occasions, not repeat-only:
   the textbook version gave every one-time buyer the same heavy-tailed mean (R$269 predicted vs R$147 actual
   basket for holdout buyers).
5. **Churn** (`src/churn.py`): train on the 2017-09-01 snapshot, test on 2018-03-01 (out-of-time), compared with
   recency-only and logistic baselines. SHAP on the test set. The final model is refit on the latest labelled
   snapshot and scores every customer.
6. **Delivery delay** (`src/delivery.py`, `sql/05_delivery.sql`): first orders with a full 180-day follow-up. Raw gap
   with confidence intervals, then logistic regression with controls (state, category, basket, freight,
   installments, promised days, month), then the same with review score added, as a mediation check.
7. **Budget optimizer** (`src/budget.py`): per customer, expected gain = margin × response × P(churn) ×
   (next basket + 12-month LTV); cost = contact + voucher paid on saved orders and on orders that would have
   happened anyway. Response is spread across customers in proportion to the churn model's P(buy again).
   Segments above the ROI hurdle are targeted. Sensitivity grid in `outputs/tables/budget_sensitivity.csv`.

`src/checks.py` runs 12 data validation checks (`sql/99_checks.sql`); all pass. The whole pipeline is
deterministic: two runs from scratch give identical outputs.

## Repository

```
sql/          01 load, 02 order facts, 03 customer snapshot, 04 RFM, 05 delivery, 99 checks
src/          build_db, checks, erd, rfm, ltv, churn, delivery, budget, run_all, download_data
notebooks/    01 data model + RFM, 02 LTV, 03 churn + SHAP, 04 delivery + budget (executed)
outputs/      figures/ (ERD, SHAP, LTV validation, ...) and tables/ (every number in this README)
data/app/     customer scores used by the dashboard (no ids)
streamlit_app.py   dashboard: budget optimizer, segments, LTV, churn drivers, delivery
memo.md       one-page recommendation
```

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-pipeline.txt
python -m src.download_data      # 9 CSVs, ~120 MB, from Olist's public GitHub repo
python -m src.run_all            # builds data/olist.duckdb, runs checks, models, outputs
streamlit run streamlit_app.py   # dashboard
```

## Limits

- Campaign response, margin and costs are assumptions: Olist has no campaign data. The ranking of segments
  holds across the sensitivity grid, but the profit numbers move a lot with response rate. A holdout test
  (send to a random half of a target segment) is the way to measure the real response.
- Repurchase is rare and weakly predictable (AUC about 0.59). The model is useful for ranking, not for
  confident individual predictions.
- The delivery finding is observational. Controls reduce confounding but cannot remove it.
- Data ends Aug 2018, so 12-month LTV is a forecast beyond the data that cannot be checked directly. The
  184-day holdout is the evidence for it.

Data: [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (CC BY-NC-SA 4.0).
