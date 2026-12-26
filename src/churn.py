"""Churn (no repurchase in the next 180 days) with XGBoost + SHAP.

    python -m src.churn

Validation is out-of-time: train on the 2017-09-01 snapshot, test on the
2018-03-01 snapshot. The final model is refit on the 2018-03-01 snapshot and
scores every customer as of the end of the data.
The model predicts P(buy again); P(churn) = 1 - P(buy again).
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import xgboost as xgb
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src import config as C
from src.build_db import connect

NUMERIC = [
    "recency_days", "tenure_days", "n_orders", "n_purchase_days", "total_value",
    "avg_occasion_value", "max_order_value", "first_order_value", "last_order_value",
    "avg_freight_share", "last_freight_share", "avg_installments", "last_installments",
    "ever_voucher", "n_distinct_categories", "last_n_items", "last_n_sellers",
    "avg_review", "min_review", "last_review",
    "pct_late", "worst_days_late", "last_is_late", "last_days_late",
    "avg_delivery_days", "last_delivery_days", "last_promised_days", "last_pending",
]
CATEGORICAL = {"customer_state": 10, "last_category": 15, "last_payment_type": 4}
SEED = 42
# min_child_weight is a sum of hessians p(1-p), not a row count. With ~1.5%
# positives each row weighs ~0.015, so the default-ish 10 would need ~650 rows
# per leaf and the model could never isolate the few hundred repeat buyers.
XGB_PARAMS = dict(max_depth=3, learning_rate=0.03, min_child_weight=1, subsample=0.8,
                  colsample_bytree=0.8, reg_lambda=5.0, eval_metric="logloss",
                  random_state=SEED, n_jobs=4)


def load(table: str) -> pd.DataFrame:
    con = connect()
    # fixed row order: DuckDB output order can change between builds, which
    # would change the CV folds and the model
    df = con.execute(f"SELECT * FROM {table} ORDER BY customer_unique_id").df()
    con.close()
    return df


class Encoder:
    """One-hot the top-N levels of each categorical (levels learned on train)."""

    def fit(self, df: pd.DataFrame) -> "Encoder":
        self.levels = {c: df[c].value_counts().head(n).index.tolist()
                       for c, n in CATEGORICAL.items()}
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[NUMERIC].astype(float).copy()
        for c, lv in self.levels.items():
            for v in lv:
                X[f"{c}={v}"] = (df[c] == v).astype(float)
        return X


def lift_at(y: np.ndarray, p: np.ndarray, frac: float = 0.1) -> tuple[float, float]:
    k = int(len(y) * frac)
    top = np.argsort(-p)[:k]
    rate_top = y[top].mean()
    return float(rate_top / y.mean()), float(y[top].sum() / y.sum())


def metrics(name: str, y: np.ndarray, p: np.ndarray) -> dict:
    lift, capture = lift_at(y, p)
    return {"model": name, "roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
            "lift_top10pct": lift, "capture_top10pct": capture,
            "mean_pred": float(np.mean(p)), "actual_rate": float(np.mean(y))}


def cv_n_trees(X: pd.DataFrame, y: np.ndarray) -> int:
    """Number of trees from 5-fold stratified CV (one 20% split holds only ~70
    positives, which made early stopping jump around)."""
    p = {k: v for k, v in XGB_PARAMS.items() if k not in ("random_state", "n_jobs", "learning_rate")}
    p.update(objective="binary:logistic", eta=XGB_PARAMS["learning_rate"], seed=SEED)
    cv = xgb.cv(p, xgb.DMatrix(X, y), num_boost_round=3000, nfold=5, stratified=True,
                early_stopping_rounds=150, seed=SEED)
    return len(cv)


def train_xgb(X: pd.DataFrame, y: np.ndarray, n_estimators: int | None = None):
    if n_estimators is None:
        n_estimators = cv_n_trees(X, y)
    m = xgb.XGBClassifier(n_estimators=n_estimators, **XGB_PARAMS)
    m.fit(X, y, verbose=False)
    return m, n_estimators


def run() -> dict:
    train, test, now = load("churn_train"), load("churn_test"), load("customer_features")
    enc = Encoder().fit(train)
    Xtr, Xte = enc.transform(train), enc.transform(test)
    ytr, yte = train["bought_again"].to_numpy(), test["bought_again"].to_numpy()

    rows = []
    # Baseline 1: recency only (more recent = more likely to buy again)
    rows.append(metrics("Recency only", yte, -test["recency_days"].to_numpy()))
    # Baseline 2: logistic regression on R, F, M
    rfm_cols = ["recency_days", "n_purchase_days", "total_value"]
    lr_rfm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    lr_rfm.fit(train[rfm_cols], ytr)
    rows.append(metrics("Logistic (RFM)", yte, lr_rfm.predict_proba(test[rfm_cols])[:, 1]))
    # Baseline 3: logistic regression, all features
    lr_all = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                           LogisticRegression(max_iter=2000, C=0.1))
    lr_all.fit(Xtr, ytr)
    rows.append(metrics("Logistic (all features)", yte, lr_all.predict_proba(Xte)[:, 1]))
    # XGBoost
    model, n_trees = train_xgb(Xtr, ytr)
    p_te = model.predict_proba(Xte)[:, 1]
    rows.append(metrics("XGBoost (all features)", yte, p_te))
    res = pd.DataFrame(rows)
    res.to_csv(C.TAB / "churn_model_comparison.csv", index=False)
    print(res.round(4).to_string(index=False))

    # Decile table on the out-of-time test set
    dec = pd.DataFrame({"p": p_te, "y": yte})
    dec["decile"] = 10 - pd.qcut(dec["p"].rank(method="first"), 10, labels=False)
    dec_t = dec.groupby("decile").agg(customers=("y", "size"), buyers=("y", "sum"),
                                      pred_rate=("p", "mean"), actual_rate=("y", "mean"))
    dec_t.to_csv(C.TAB / "churn_test_deciles.csv")

    # SHAP on the out-of-time test set
    explainer = shap.TreeExplainer(model)
    sample = Xte.sample(n=min(10000, len(Xte)), random_state=SEED)
    sv = explainer.shap_values(sample)
    imp = (pd.DataFrame({"feature": sample.columns, "mean_abs_shap": np.abs(sv).mean(axis=0)})
             .sort_values("mean_abs_shap", ascending=False))
    imp.to_csv(C.TAB / "churn_shap_importance.csv", index=False)
    shap.summary_plot(sv, sample, max_display=15, show=False)
    plt.title("What drives buying again (SHAP, out-of-time test set)")
    plt.tight_layout()
    plt.savefig(C.FIG / "churn_shap_beeswarm.png", dpi=130)
    plt.close()
    shap.summary_plot(sv, sample, plot_type="bar", max_display=15, show=False)
    plt.tight_layout()
    plt.savefig(C.FIG / "churn_shap_bar.png", dpi=130)
    plt.close()

    # Final model: refit on the latest labelled snapshot, score everyone today.
    enc_f = Encoder().fit(test)
    final, _ = train_xgb(enc_f.transform(test), yte, n_estimators=n_trees)
    p_now = final.predict_proba(enc_f.transform(now))[:, 1]
    scores = pd.DataFrame({"customer_unique_id": now["customer_unique_id"],
                           "p_buy_again_180d": p_now, "p_churn": 1 - p_now})
    scores.to_parquet(C.ROOT / "data" / "churn_scores.parquet", index=False)

    out = {
        "train_rows": int(len(train)), "train_positive_rate": float(ytr.mean()),
        "test_rows": int(len(test)), "test_positive_rate": float(yte.mean()),
        "n_trees": n_trees,
        "comparison": res.to_dict(orient="records"),
        "top_features": imp.head(10).to_dict(orient="records"),
        "scored_customers": int(len(scores)),
        "mean_p_churn_now": float(scores["p_churn"].mean()),
    }
    (C.TAB / "churn_metrics.json").write_text(json.dumps(out, indent=2, default=float))
    print(json.dumps({k: v for k, v in out.items() if k != "comparison"}, indent=2, default=float))
    print(dec_t.round(4))
    return out


if __name__ == "__main__":
    run()
