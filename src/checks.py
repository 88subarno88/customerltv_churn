"""Run sql/99_checks.sql and fail loudly if any check fails.

    python -m src.checks
"""
import sys

from src import config as C
from src.build_db import connect, render


def run() -> bool:
    con = connect()
    df = con.execute(render("99_checks.sql")).df()
    con.close()
    df.to_csv(C.TAB / "validation_checks.csv", index=False)
    print(df.to_string(index=False))
    ok = (df["result"] == "PASS").all()
    print(f"\n{(df['result'] == 'PASS').sum()}/{len(df)} checks passed")
    return ok


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
