"""RFM segment summary and chart (segments are built in sql/04_rfm.sql).

    python -m src.rfm
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src import config as cfg
from src.build_db import connect


def run() -> pd.DataFrame:
    con = connect()
    summ = con.execute("SELECT * FROM rfm_segment_summary").df()
    grid = con.execute("""
        SELECT r_score, f_score, COUNT(*) AS customers, AVG(monetary) AS avg_monetary
        FROM customer_rfm GROUP BY 1, 2 ORDER BY 1, 2
    """).df()
    con.close()
    summ.to_csv(cfg.TAB / "rfm_segments.csv", index=False)
    grid.to_csv(cfg.TAB / "rfm_r_by_f.csv", index=False)

    s = summ.sort_values("customers")
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), sharey=True)
    axes[0].barh(s["segment"], s["pct_customers"], color="#4C72B0")
    axes[0].set_title("% of customers")
    axes[1].barh(s["segment"], s["pct_revenue"], color="#DD8452")
    axes[1].set_title("% of revenue")
    fig.suptitle("RFM segments (snapshot at end of data)")
    fig.tight_layout()
    fig.savefig(cfg.FIG / "rfm_segments.png", dpi=130)
    plt.close(fig)
    print(summ.to_string(index=False))
    return summ


if __name__ == "__main__":
    run()
