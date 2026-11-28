"""
scenario_b.py
Kịch bản B: Đo dung lượng dữ liệu và index trước/sau khi tạo 2 secondary index.

Yêu cầu:
- common.py có MYSQL_CFG và MONGO_URI.
- Dữ liệu đã được nạp trước vào:
    MySQL: benchmark_mysql (orders + order_items)
    MongoDB: benchmark_mongo.orders
- Chạy script từ cùng thư mục với common.py.

Script không xóa dữ liệu. Chạy lại sẽ không tạo trùng index.
"""
import contextlib
import io
from pprint import pprint

from mysql.connector import connect
from pymongo import MongoClient

from common import *

MYSQL_DB = "benchmark_mysql"
MONGO_DB = "benchmark_mongo"
MONGO_COLLECTION = "orders"
TABLES = ("orders", "order_items")


def mb(bytes_value):
    return round((bytes_value or 0) / (1024 * 1024), 6)


def mysql_measure(cnn, label):
    """Đo dung lượng InnoDB được báo cáo bởi information_schema."""
    cur = cnn.cursor(dictionary=True)
    placeholders = ",".join(["%s"] * len(TABLES))
    sql = f"""
        SELECT table_name, table_rows, data_length, index_length, data_free
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name IN ({placeholders})
        ORDER BY table_name
    """
    cur.execute(sql, (MYSQL_DB, *TABLES))
    rows = [
        {str(k).lower(): v for k, v in row.items()}
        for row in cur.fetchall()
    ]

    print(f"\n--- MySQL: {label} ---")
    if len(rows) != len(TABLES):
        print(f"CẢNH BÁO: tìm thấy {len(rows)}/{len(TABLES)} bảng. "
              "Kiểm tra tên database/bảng và đã nạp dữ liệu chưa.")

    totals = {
        "rows_estimate": 0,
        "data_bytes": 0,
        "index_bytes": 0,
        "free_bytes": 0,
    }
    for row in rows:
        print(
            f"{row['table_name']}: rows≈{row['table_rows']}, "
            f"data={mb(row['data_length'])} MB, "
            f"index={mb(row['index_length'])} MB, "
            f"free={mb(row['data_free'])} MB"
        )
        totals["rows_estimate"] += row["table_rows"] or 0
        totals["data_bytes"] += row["data_length"] or 0
        totals["index_bytes"] += row["index_length"] or 0
        totals["free_bytes"] += row["data_free"] or 0

    print(
        "TỔNG orders + order_items: "
        f"data={mb(totals['data_bytes'])} MB, "
        f"index={mb(totals['index_bytes'])} MB, "
        f"data+index={mb(totals['data_bytes'] + totals['index_bytes'])} MB, "
        f"free={mb(totals['free_bytes'])} MB"
    )
    cur.close()
    return totals


def mongo_measure(db, label):
    """Đo stats của collection orders; storageSize phản ánh storage được cấp phát."""
    db.client.admin.command("fsync")
    
    stats = db.command({
        "collStats": MONGO_COLLECTION,
        "scale": 1
    })
    index_sizes = stats.get("indexSizes", {})
    reusable_bytes = None
    wt = stats.get("wiredTiger", {})
    block_manager = wt.get("block-manager", {})
    if "file bytes available for reuse" in block_manager:
        reusable_bytes = block_manager["file bytes available for reuse"]

    print(f"\n--- MongoDB: {label} ---")
    print(f"documents={stats.get('count')}")
    print(f"dataSize={mb(stats.get('size'))} MB")
    print(f"storageSize={mb(stats.get('storageSize'))} MB")
    print(f"totalIndexSize={mb(stats.get('totalIndexSize'))} MB")
    print(f"total footprint (storageSize + totalIndexSize)="
          f"{mb((stats.get('storageSize') or 0) + (stats.get('totalIndexSize') or 0))} MB")
    print("Chi tiết index (MB):")
    pprint({name: mb(size) for name, size in index_sizes.items()})
    if reusable_bytes is not None:
        print(f"WiredTiger bytes available for reuse={mb(reusable_bytes)} MB")
    else:
        print("WiredTiger reusable bytes: trường không có trong output phiên bản này.")
    return stats


def create_indexes(cnn, mongo_db):
    print("\n=== TẠO 2 SECONDARY INDEX ===")

    cur = cnn.cursor()
    # Nếu index đã tồn tại, MySQL có thể báo lỗi trùng tên.
    # Kiểm tra trước để script chạy lại an toàn.
    cur.execute("""
        SELECT index_name
        FROM information_schema.statistics
        WHERE table_schema = %s AND table_name = 'orders'
    """, (MYSQL_DB,))
    existing = {row[0] for row in cur.fetchall()}

    if "idx_cust_date" not in existing:
        cur.execute(
            "CREATE INDEX idx_cust_date ON orders(customer_id, order_date)"
        )
        print("MySQL: đã tạo idx_cust_date")
    else:
        print("MySQL: idx_cust_date đã tồn tại, bỏ qua")

    if "idx_status" not in existing:
        cur.execute("CREATE INDEX idx_status ON orders(status)")
        print("MySQL: đã tạo idx_status")
    else:
        print("MySQL: idx_status đã tồn tại, bỏ qua")
    cnn.commit()
    cur.close()

    # Tên index được đặt rõ ràng để dễ đối chiếu với MySQL.
    mongo_db[MONGO_COLLECTION].create_index(
        [("customer_id", 1), ("order_date", 1)],
        name="idx_cust_date",
    )
    mongo_db[MONGO_COLLECTION].create_index(
        [("status", 1)],
        name="idx_status",
    )
    print("MongoDB: đã tạo/đảm bảo idx_cust_date và idx_status")

def load_data():
    customers, products, orders = generate_random_data()
    
    print("Đã sinh dữ liệu:", len(customers), "customers,",
            len(products), "products,", len(orders), "orders")

    # Benchmark MySQL
    print("\n=== MYSQL ===")
    mysql = mysql_fresh("benchmark_mysql")
    mysql_load_ref(mysql, customers, products)

    mysql_times = mysql_insert_orders(mysql, orders)

    print("Thời gian từng batch (ms):", mysql_times)
    print("Tổng thời gian INSERT:", round(sum(mysql_times), 1), "ms")
    mysql.close()

    # Benchmark MongoDB
    print("\n=== MONGODB ===")
    client, db = mongo_fresh("benchmark_mongo")
    cmap, pmap = mongo_load_ref(db, customers, products)

    mongo_times = mongo_insert_orders(db, orders, cmap, pmap)

    print("Thời gian từng batch (ms):", mongo_times)
    print("Tổng thời gian INSERT:", round(sum(mongo_times), 2), "ms")

    print("Số orders MySQL:", len(orders))
    print("Số orders MongoDB:", db.orders.count_documents({}))

    client.close()


def main():
    cnn = None
    client = None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            load_data()
            cnn = connect(**MYSQL_CFG, database=MYSQL_DB)
            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")
            mongo_db = client[MONGO_DB]

            # Cập nhật thống kê ước lượng của MySQL trước khi đọc information_schema.
            cur = cnn.cursor()
            cur.execute("ANALYZE TABLE orders, order_items")
            cur.fetchall()
            cur.close()

        with contextlib.redirect_stdout(io.StringIO()):
            mysql_before = mysql_measure(cnn, "TRƯỚC khi tạo secondary index")
            mongo_before = mongo_measure(mongo_db, "TRƯỚC khi tạo secondary index")

            create_indexes(cnn, mongo_db)

            cur = cnn.cursor()
            cur.execute("ANALYZE TABLE orders, order_items")
            cur.fetchall()
            cur.close()

            mysql_after = mysql_measure(cnn, "SAU khi tạo secondary index")
            mongo_after = mongo_measure(mongo_db, "SAU khi tạo secondary index")

        mysql_fp_before = mysql_before["data_bytes"] + mysql_before["index_bytes"]
        mysql_fp_after = mysql_after["data_bytes"] + mysql_after["index_bytes"]
        mongo_fp_before = (mongo_before.get("storageSize", 0)
                           + mongo_before.get("totalIndexSize", 0))
        mongo_fp_after = (mongo_after.get("storageSize", 0)
                          + mongo_after.get("totalIndexSize", 0))

        my_logic = round(mysql_before["data_bytes"] / (1024 * 1024), 4)
        mg_logic = round(mongo_before.get("size", 0) / (1024 * 1024), 4)
        my_disk_b = round(mysql_fp_before / (1024 * 1024), 4)
        mg_disk_b = round(mongo_before.get("storageSize", 0) / (1024 * 1024), 4)
        my_idx_b = round(mysql_before["index_bytes"] / (1024 * 1024), 4)
        mg_idx_b = round(mongo_before.get("totalIndexSize", 0) / (1024 * 1024), 4)
        my_idx_a = round(mysql_after["index_bytes"] / (1024 * 1024), 4)
        mg_idx_a = round(mongo_after.get("totalIndexSize", 0) / (1024 * 1024), 4)
        my_tot_a = round(mysql_fp_after / (1024 * 1024), 4)
        mg_tot_a = round(mongo_fp_after / (1024 * 1024), 4)

        print_report_table(
            "BẢNG 3.2: KỊCH BẢN B — DUNG LƯỢNG LƯU TRỮ 10.000 ĐƠN HÀNG (MB)",
            ["Chỉ số", "MySQL", "MongoDB", "Chênh lệch"],
            [
                ["Dữ liệu logic", f"{my_logic:.4f}", f"{mg_logic:.4f}", pct_diff(mg_logic, my_logic)],
                ["Dung lượng đĩa trước khi tạo index phụ", f"{my_disk_b:.4f}", f"{mg_disk_b:.4f}", pct_diff(mg_disk_b, my_disk_b)],
                ["Chỉ mục mặc định", f"{my_idx_b:.4f}", f"{mg_idx_b:.4f}", pct_diff(mg_idx_b, my_idx_b)],
                ["Chỉ mục sau khi tạo 2 secondary index", f"{my_idx_a:.4f}", f"{mg_idx_a:.4f}", pct_diff(mg_idx_a, my_idx_a)],
                ["Tổng dung lượng đĩa sau khi tạo index", f"{my_tot_a:.4f}", f"{mg_tot_a:.4f}", pct_diff(mg_tot_a, my_tot_a)],
            ],
        )
    except Exception as exc:
        print("\nLỖI:", exc)
        print("Kiểm tra server đang chạy, thông tin đăng nhập, tên database "
              "và dữ liệu đã được nạp.")
        raise
    finally:
        if cnn is not None and cnn.is_connected():
            cnn.close()
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
