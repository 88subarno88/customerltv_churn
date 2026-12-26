-- Load the 9 raw Olist CSVs into DuckDB tables.
-- {raw} is replaced by the raw data folder at run time (src/build_db.py).

CREATE OR REPLACE TABLE customers AS
SELECT * FROM read_csv('{raw}/olist_customers_dataset.csv', header = true,
    columns = {'customer_id': 'VARCHAR', 'customer_unique_id': 'VARCHAR',
               'customer_zip_code_prefix': 'VARCHAR', 'customer_city': 'VARCHAR',
               'customer_state': 'VARCHAR'});

CREATE OR REPLACE TABLE orders AS
SELECT * FROM read_csv_auto('{raw}/olist_orders_dataset.csv', header = true);

CREATE OR REPLACE TABLE order_items AS
SELECT * FROM read_csv_auto('{raw}/olist_order_items_dataset.csv', header = true);

CREATE OR REPLACE TABLE order_payments AS
SELECT * FROM read_csv_auto('{raw}/olist_order_payments_dataset.csv', header = true);

-- Review comments contain quotes and line breaks: force a strict CSV parse.
CREATE OR REPLACE TABLE order_reviews AS
SELECT * FROM read_csv('{raw}/olist_order_reviews_dataset.csv', header = true,
    quote = '"', escape = '"',
    columns = {'review_id': 'VARCHAR', 'order_id': 'VARCHAR', 'review_score': 'INTEGER',
               'review_comment_title': 'VARCHAR', 'review_comment_message': 'VARCHAR',
               'review_creation_date': 'TIMESTAMP', 'review_answer_timestamp': 'TIMESTAMP'});

CREATE OR REPLACE TABLE products AS
SELECT * FROM read_csv_auto('{raw}/olist_products_dataset.csv', header = true);

CREATE OR REPLACE TABLE sellers AS
SELECT * FROM read_csv('{raw}/olist_sellers_dataset.csv', header = true,
    columns = {'seller_id': 'VARCHAR', 'seller_zip_code_prefix': 'VARCHAR',
               'seller_city': 'VARCHAR', 'seller_state': 'VARCHAR'});

CREATE OR REPLACE TABLE geolocation AS
SELECT * FROM read_csv('{raw}/olist_geolocation_dataset.csv', header = true,
    columns = {'geolocation_zip_code_prefix': 'VARCHAR', 'geolocation_lat': 'DOUBLE',
               'geolocation_lng': 'DOUBLE', 'geolocation_city': 'VARCHAR',
               'geolocation_state': 'VARCHAR'});

CREATE OR REPLACE TABLE category_translation AS
SELECT * FROM read_csv_auto('{raw}/product_category_name_translation.csv', header = true);
