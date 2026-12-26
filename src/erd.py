"""Draw the ERD of the 9 Olist tables to outputs/figures/erd.png.

    python -m src.erd
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from src import config as cfg

TABLES = {
    # name: (x, y, [columns]); PK first, FKs marked
    "customers": (0.2, 6.6, ["customer_id (PK)", "customer_unique_id  <- the person",
                             "customer_zip_code_prefix", "customer_city", "customer_state"]),
    "orders": (4.4, 6.6, ["order_id (PK)", "customer_id (FK)", "order_status",
                          "order_purchase_timestamp", "order_delivered_customer_date",
                          "order_estimated_delivery_date"]),
    "order_reviews": (8.6, 8.4, ["review_id", "order_id (FK)", "review_score",
                                 "review_creation_date"]),
    "order_payments": (8.6, 5.6, ["order_id (FK)", "payment_sequential", "payment_type",
                                  "payment_installments", "payment_value"]),
    "order_items": (4.4, 2.6, ["order_id (FK)", "order_item_id", "product_id (FK)",
                               "seller_id (FK)", "price", "freight_value"]),
    "products": (0.2, 2.2, ["product_id (PK)", "product_category_name (FK)",
                            "product_weight_g", "product_photos_qty"]),
    "category_translation": (0.2, -0.4, ["product_category_name (PK)",
                                         "product_category_name_english"]),
    "sellers": (8.6, 2.2, ["seller_id (PK)", "seller_zip_code_prefix", "seller_city",
                           "seller_state"]),
    "geolocation": (8.6, -0.4, ["geolocation_zip_code_prefix", "geolocation_lat",
                                "geolocation_lng", "geolocation_state"]),
}
LINKS = [  # (from, to, label)
    ("customers", "orders", "customer_id 1:1"),
    ("orders", "order_reviews", "order_id 1:n"),
    ("orders", "order_payments", "order_id 1:n"),
    ("orders", "order_items", "order_id 1:n"),
    ("order_items", "products", "product_id n:1"),
    ("order_items", "sellers", "seller_id n:1"),
    ("products", "category_translation", "category n:1"),
    ("sellers", "geolocation", "zip prefix (n:n)"),
]
W, ROW = 3.6, 0.32


def box_geom(name):
    x, y, cols = TABLES[name]
    h = ROW * (len(cols) + 1) + 0.1
    return x, y, W, h


def main():
    fig, ax = plt.subplots(figsize=(14, 10))
    for name, (x, y, cols) in TABLES.items():
        _, _, w, h = box_geom(name)
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                    fc="#F5F7FB", ec="#2F4B7C", lw=1.5))
        ax.add_patch(FancyBboxPatch((x, y + h - ROW - 0.05), w, ROW + 0.05,
                                    boxstyle="round,pad=0.02", fc="#2F4B7C", ec="#2F4B7C"))
        ax.text(x + 0.1, y + h - ROW / 2 - 0.03, name, color="white", weight="bold",
                va="center", fontsize=11)
        for i, c in enumerate(cols):
            ax.text(x + 0.1, y + h - ROW * (i + 1.5) - 0.05, c, va="center", fontsize=9,
                    weight="bold" if "PK" in c else "normal")
    for a, b, label in LINKS:
        ax_, ay, aw, ah = box_geom(a)
        bx, by, bw, bh = box_geom(b)
        p1 = (ax_ + aw / 2, ay + ah / 2)
        p2 = (bx + bw / 2, by + bh / 2)
        ax.annotate("", xy=p2, xytext=p1, zorder=0,
                    arrowprops=dict(arrowstyle="-", color="#888", lw=1.2))
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, label, fontsize=8, color="#555",
                ha="center", va="center", bbox=dict(fc="white", ec="none", pad=1), zorder=3)
    ax.set_xlim(-0.2, 12.6)
    ax.set_ylim(-0.8, 10.6)
    ax.axis("off")
    ax.set_title("Olist e-commerce: 9 tables. One person = customer_unique_id "
                 "(customer_id is new for every order)", fontsize=12)
    fig.tight_layout()
    fig.savefig(cfg.FIG / "erd.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
