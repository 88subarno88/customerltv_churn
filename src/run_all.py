"""Run the whole pipeline end to end.

    python -m src.run_all
"""
import sys

from src import budget, build_db, checks, churn, delivery, erd, ltv, rfm


def main() -> int:
    build_db.build()
    if not checks.run():
        print("Validation failed, stopping.")
        return 1
    erd.main()
    rfm.run()
    ltv.run()
    churn.run()
    delivery.run()
    budget.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
