"""Download the 9 Olist CSVs (~120 MB) into data/raw/.

    python -m src.download_data

Source: Olist's public repository github.com/olist/work-at-olist-data (the
same files as the Kaggle "Brazilian E-Commerce Public Dataset by Olist").
"""
import urllib.request

from src import config as cfg

BASE = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets/"
FILES = [
    "olist_customers_dataset.csv", "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv", "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv", "olist_orders_dataset.csv",
    "olist_products_dataset.csv", "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]


def main() -> None:
    cfg.RAW.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        dest = cfg.RAW / f
        if dest.exists() and dest.stat().st_size > 0:
            print("exists", f)
            continue
        urllib.request.urlretrieve(BASE + f, dest)
        print("downloaded", f, f"{dest.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
