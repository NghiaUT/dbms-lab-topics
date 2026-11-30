# common.py
import os
import random, time
from datetime import datetime
from decimal import Decimal
from faker import Faker
import mysql.connector
from pymongo import MongoClient
from bson import ObjectId
from bson.int64 import Int64
from bson.decimal128 import Decimal128

def generate_random_data():
    Faker.seed(42); random.seed(42)
    fake = Faker()
    customers = [dict(customer_id=i, full_name=fake.name(), email=fake.unique.email(),
                      phone=fake.phone_number(), street=fake.street_address(),
                      city=fake.city()) for i in range(1, 1001)]
    cats = ["Electronics","Books","Home","Fashion","Sports","Toys","Beauty"]
    products = [dict(product_id=i, sku=f"SKU-{i:05d}", product_name=fake.catch_phrase()[:90],
                     category=random.choice(cats),
                     current_price=Decimal(str(round(random.uniform(5, 500), 2))),
                     stock_qty=random.randint(0, 1000)) for i in range(1, 501)]
    # phân bổ status CHÍNH XÁC 25/25/35/15 rồi xáo trộn (10.000 đơn)
    statuses = ["PENDING"]*2500 + ["PROCESSING"]*2500 + ["COMPLETED"]*3500 + ["CANCELLED"]*1500
    random.shuffle(statuses)
    orders = []
    # Tạo mới 10.000 Orders
    for oid in range(1, 10001):
        c = random.choice(customers)
        items, total = [], Decimal("0")
        for p in random.sample(products, random.randint(1, 5)):   # không trùng product trong 1 đơn (do PK kép)
            q = random.randint(1, 5)
            lt = p["current_price"] * q
            total += lt
            items.append(dict(product_id=p["product_id"], product_name=p["product_name"],
                              quantity=q, unit_price=p["current_price"], line_total=lt))
        orders.append(dict(order_id=oid, customer_id=c["customer_id"],
            order_date=fake.date_time_between_dates(datetime(2026,1,1), datetime(2026,12,31)),
            status=statuses[oid-1], shipping_street=c["street"], shipping_city=c["city"],
            total_amount=total, items=items))
    return customers, products, orders

MYSQL_CFG = dict(host="localhost", port=int(os.environ.get('TOPIC_MYSQL_PORT', '3306')), user="root", password="mysqlpassword")
MONGO_URI = "mongodb://localhost:27017"

def ms(t0): return round((time.perf_counter() - t0) * 1000, 1)

def mysql_fresh(dbname):
    cnn = mysql.connector.connect(**MYSQL_CFG)
    cur = cnn.cursor()
    with open("schema.sql", encoding="utf-8") as fh:
        sql = fh.read().replace("exp", dbname)
    for stmt in filter(str.strip, sql.split(";")):
        cur.execute(stmt)
    cnn.database = dbname
    return cnn

def mysql_load_ref(cnn, customers, products):
    cur = cnn.cursor()
    cur.executemany("INSERT INTO customers VALUES (%(customer_id)s,%(full_name)s,%(email)s,%(phone)s,%(street)s,%(city)s)", customers)
    cur.executemany("INSERT INTO products VALUES (%(product_id)s,%(sku)s,%(product_name)s,%(category)s,%(current_price)s,%(stock_qty)s)", products)
    cnn.commit()

def mysql_insert_orders(cnn, orders, batch=1000):
    cur, times = cnn.cursor(), []
    for i in range(0, len(orders), batch):
        chunk = orders[i:i+batch]
        chunk_without_items = [{k: o[k] for k in (
                        "order_id", "customer_id", "order_date", "status",
                        "shipping_street", "shipping_city", "total_amount"
                    )}
                    for o in chunk]
        t0 = time.perf_counter()
        cur.executemany("INSERT INTO orders VALUES (%(order_id)s,%(customer_id)s,%(order_date)s,%(status)s,%(shipping_street)s,%(shipping_city)s,%(total_amount)s)", chunk_without_items)
        cur.executemany("INSERT INTO order_items VALUES (%s,%s,%s,%s,%s)",
            [(o["order_id"], it["product_id"], it["quantity"], it["unit_price"], it["line_total"])
             for o in chunk for it in o["items"]])
        cnn.commit()
        times.append(ms(t0))
    return times

def mongo_fresh(dbname):
    cl = MongoClient(MONGO_URI); cl.drop_database(dbname); return cl, cl[dbname]

def mongo_load_ref(db, customers, products):
    cmap = {c["customer_id"]: ObjectId() for c in customers}
    pmap = {p["product_id"]: ObjectId() for p in products}
    db.customers.insert_many([{"_id": cmap[c["customer_id"]], **{k: c[k] for k in ("full_name","email","phone","street","city")}} for c in customers])
    db.products.insert_many([{"_id": pmap[p["product_id"]], "sku": p["sku"], "product_name": p["product_name"],
        "category": p["category"], "current_price": Decimal128(p["current_price"]), "stock_qty": p["stock_qty"]} for p in products])
    return cmap, pmap

def to_doc(o, cmap, pmap):
    return {"_id": ObjectId(), "order_code": Int64(o["order_id"]), "customer_id": cmap[o["customer_id"]],
        "order_date": o["order_date"], "status": o["status"],
        "shipping_address": {"street": o["shipping_street"], "city": o["shipping_city"]},
        "items": [{"product_id": pmap[i["product_id"]], "product_name": i["product_name"],
                   "quantity": i["quantity"], "unit_price": Decimal128(i["unit_price"]),
                   "line_total": Decimal128(i["line_total"])} for i in o["items"]],
        "total_amount": Decimal128(o["total_amount"])}

def orders_items_to_list(order_items):
    return [{
            "_id": ObjectId(),
            "product_id" : i["product_id"],
            "product_name" : i["product_name"],
            "unit_price" : Decimal128(str(i["unit_price"])),
            "quantity" : i["quantity"],
            "line_total" : Decimal128(str(i["line_total"]))
        } for i in order_items]

def mongo_insert_orders(db, orders, cmap, pmap, batch=1000):
    times = []
    for i in range(0, len(orders), batch):
        docs = [to_doc(o, cmap, pmap) for o in orders[i:i+batch]]   # dựng doc ngoài vòng đo
        # Test xem nếu mongo lưu thêm collection order_items.
        order_items_docs = orders_items_to_list([item for o in orders[i:i+batch] for item in o["items"]])
        t0 = time.perf_counter()
        db.orders.insert_many(docs)
        times.append(ms(t0))
    return times


def pct_diff(mongo_val, mysql_val):
    """Tính chênh lệch phần trăm giữa MongoDB và MySQL."""
    if not mysql_val:
        return "N/A"
    diff = ((mongo_val - mysql_val) / mysql_val) * 100
    return f"{diff:+.2f}%"


def print_report_table(title, headers, rows):
    """In bảng kết quả dạng box-drawing gọn đẹp giống bảng trong báo cáo."""
    str_rows = [[str(c) for c in r] for r in rows]
    widths = [
        max(len(headers[i]), *(len(r[i]) for r in str_rows))
        for i in range(len(headers))
    ]
    sep = "┼".join("─" * (w + 2) for w in widths)
    top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
    mid = "├" + sep + "┤"
    bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"

    def fmt_row(vals):
        cells = [
            f" {vals[i]:<{widths[i]}} " if i == 0 else f" {vals[i]:>{widths[i]}} "
            for i in range(len(vals))
        ]
        return "│" + "│".join(cells) + "│"

    print(f"\n{title}")
    print(top)
    print(fmt_row(headers))
    print(mid)
    for r in str_rows:
        print(fmt_row(r))
    print(bot)
