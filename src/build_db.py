"""Build data/olist.duckdb from the raw CSVs by running the files in sql/.

    python -m src.build_db
"""
import duckdb

from src import config as C


def render(name: str, **params) -> str:
    text = (C.SQL / name).read_text()
    base = dict(raw=C.RAW.as_posix(), data_end=C.DATA_END, label_days=C.LABEL_DAYS,
                cutoff_train=C.CUTOFF_TRAIN, cutoff_test=C.CUTOFF_TEST)
    base.update(params)
    for k, v in base.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def connect(read_only: bool = True) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(C.DB_PATH), read_only=read_only)


def build() -> None:
    con = connect(read_only=False)
    con.execute(render("01_load.sql"))
    con.execute(render("02_order_facts.sql"))
    snapshots = {
        "customer_features": C.DATA_END,   # latest snapshot (label is empty here)
        "churn_train": C.CUTOFF_TRAIN,
        "churn_test": C.CUTOFF_TEST,
    }
    for table, cutoff in snapshots.items():
        con.execute(render("03_customer_features.sql", table=table, cutoff=cutoff))
    con.execute(render("04_rfm.sql"))
    con.execute(render("05_delivery.sql"))
    for t in ["orders", "order_facts", "customer_features", "churn_train", "churn_test",
              "customer_rfm", "first_orders"]:
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"{t:<20} {n:>9,}")
    con.close()


if __name__ == "__main__":
    build()
