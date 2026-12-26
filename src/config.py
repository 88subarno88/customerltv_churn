"""Paths and analysis dates shared by every step."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "olist.duckdb"
SQL = ROOT / "sql"
FIG = ROOT / "outputs" / "figures"
TAB = ROOT / "outputs" / "tables"
APP_DATA = ROOT / "data" / "app"

# Order volume collapses after August 2018 (20 orders in Sep-Oct), so the
# observation window ends here. Every order on/after this date is dropped.
DATA_END = "2018-09-01"          # exclusive

# Window for "did the customer buy again?" labels.
LABEL_DAYS = 180

# Churn model: train on one cutoff, test on a later one (out-of-time).
CUTOFF_TRAIN = "2017-09-01"      # label window 2017-09-01 .. 2018-02-28
CUTOFF_TEST = "2018-03-01"       # label window 2018-03-01 .. 2018-08-28

# LTV model: calibrate before, check predictions after.
LTV_CAL_END = "2018-03-01"       # calibration: start .. 2018-02-28
LTV_HORIZON_MONTHS = 12
MONTHLY_DISCOUNT = 0.01

for p in (FIG, TAB, APP_DATA):
    p.mkdir(parents=True, exist_ok=True)
