"""
scenario_c.py
Kịch bản C: Hiệu năng Bulk INSERT, UPDATE, DELETE và Quản lý không gian (Space Reclamation).

Thực hiện tuần tự 6 phép đo tương ứng với Bảng 3.3 trong báo cáo:
1. Thời gian Bulk INSERT 10.000 đơn hàng (Batch = 1.000) (ms)
2. Thời gian UPDATE hàng loạt status 'PENDING' -> 'PROCESSING' (ms)
3. Thời gian DELETE nhóm đơn hàng 'CANCELLED' (~1.500 đơn) (ms)
4. Dung lượng tệp trên đĩa (.ibd / .wt) NGAY SAU lệnh DELETE (MB)
5. Vùng trống nội bộ chờ tái sử dụng (Data_free vs. Reusable) (MB)
6. Dung lượng tệp đĩa SAU khi chạy OPTIMIZE TABLE / compact (MB)
"""
import contextlib
import io
import time
from mysql.connector import connect
from pymongo import MongoClient
import statistics

from common import (
    MYSQL_CFG,
    MONGO_URI,
    generate_random_data,
    mysql_fresh,
    mysql_load_ref,
    mysql_insert_orders,
    mongo_fresh,
    mongo_load_ref,
    to_doc,
    ms,
)

MYSQL_DB = "benchmark_mysql"
MONGO_DB = "benchmark_mongo"
MONGO_COLLECTION = "orders"
TABLES = ("orders", "order_items")


def mb(bytes_value):
    return round((bytes_value or 0) / (1024 * 1024), 4)


def mongo_insert_orders_clean(db, orders, cmap, pmap, batch=1000):
    """Chỉ insert vào 1 collection 'orders' (nhúng items) đúng chuẩn thiết kế."""
    times = []
    for i in range(0, len(orders), batch):
        docs = [to_doc(o, cmap, pmap) for o in orders[i:i + batch]]
        t0 = time.perf_counter()
        db[MONGO_COLLECTION].insert_many(docs)
        times.append(ms(t0))
    return times


def create_secondary_indexes(cnn, mongo_db):
    """Tạo 2 secondary index giống Kịch bản B để môi trường UPDATE/DELETE sát thực tế."""
    cur = cnn.cursor()
    cur.execute("""
        SELECT index_name FROM information_schema.statistics
        WHERE table_schema = %s AND table_name = 'orders'
    """, (MYSQL_DB,))
    existing = {row[0] for row in cur.fetchall()}

    if "idx_cust_date" not in existing:
        cur.execute("CREATE INDEX idx_cust_date ON orders(customer_id, order_date)")
    if "idx_status" not in existing:
        cur.execute("CREATE INDEX idx_status ON orders(status)")
    cnn.commit()
    cur.close()

    mongo_db[MONGO_COLLECTION].create_index(
        [("customer_id", 1), ("order_date", 1)], name="idx_cust_date"
    )
    mongo_db[MONGO_COLLECTION].create_index(
        [("status", 1)], name="idx_status"
    )


def mysql_space_stats(cnn, label):
    """Đo dung lượng vật lý và data_free của MySQL (orders + order_items)."""
    cur = cnn.cursor(dictionary=True)
    # Flush và cập nhật thống kê InnoDB trước khi đọc information_schema
    cur.execute("ANALYZE TABLE orders, order_items")
    cur.fetchall()

    # Tắt cache thống kê của information_schema trong phiên hiện tại (MySQL 8.0+)
    try:
        cur.execute("SET SESSION information_schema_stats_expiry = 0")
    except Exception:
        pass

    placeholders = ",".join(["%s"] * len(TABLES))
    sql = f"""
        SELECT table_name, table_rows, data_length, index_length, data_free
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name IN ({placeholders})
        ORDER BY table_name
    """
    cur.execute(sql, (MYSQL_DB, *TABLES))
    rows = [{str(k).lower(): v for k, v in row.items()} for row in cur.fetchall()]

    totals = {"data_bytes": 0, "index_bytes": 0, "free_bytes": 0}
    print(f"\n--- MySQL Space ({label}) ---")
    for r in rows:
        d, idx, fr = r["data_length"] or 0, r["index_length"] or 0, r["data_free"] or 0
        totals["data_bytes"] += d
        totals["index_bytes"] += idx
        totals["free_bytes"] += fr
        print(f"  {r['table_name']}: data={mb(d)} MB, index={mb(idx)} MB, data_free={mb(fr)} MB")

    # Tìm dung lượng tệp .ibd thực tế từ innodb_tablespaces (nếu có quyền)
    ibd_allocated_bytes = None
    try:
        cur.execute("""
            SELECT SUM(file_size), SUM(allocated_size)
            FROM information_schema.innodb_tablespaces
            WHERE name IN (%s, %s)
        """, (f"{MYSQL_DB}/orders", f"{MYSQL_DB}/order_items"))
        res = cur.fetchone()
        if res and list(res.values())[0] is not None:
            vals = list(res.values())
            ibd_allocated_bytes = int(vals[0])
    except Exception:
        pass

    cur.close()
    footprint_bytes = totals["data_bytes"] + totals["index_bytes"]
    totals["footprint_bytes"] = footprint_bytes
    totals["ibd_file_bytes"] = ibd_allocated_bytes or footprint_bytes

    print(f"  -> Tổng Data + Index: {mb(footprint_bytes)} MB")
    if ibd_allocated_bytes:
        print(f"  -> Tổng kích thước file .ibd trên đĩa (file_size): {mb(ibd_allocated_bytes)} MB")
    print(f"  -> Tổng Data_free (chờ tái sử dụng): {mb(totals['free_bytes'])} MB")
    return totals


def mongo_space_stats(db, label):
    """Đo storageSize, totalIndexSize và reusable bytes của MongoDB (sau khi fsync)."""
    # Ép WiredTiger flush toàn bộ dữ liệu/xóa từ cache xuống file .wt trên đĩa
    db.client.admin.command("fsync")

    stats = db.command({"collStats": MONGO_COLLECTION, "scale": 1})
    storage_bytes = stats.get("storageSize") or 0
    index_bytes = stats.get("totalIndexSize") or 0
    footprint_bytes = storage_bytes + index_bytes

    # Lấy vùng trống chờ tái sử dụng của cả collection (.wt) và các index
    wt = stats.get("wiredTiger", {})
    bm = wt.get("block-manager", {})
    coll_reusable = bm.get("file bytes available for reuse", 0)

    # Cộng thêm reusable bytes từ các index (nếu có trong indexDetails)
    idx_reusable = 0
    idx_details = stats.get("indexDetails", {})
    for idx_info in idx_details.values():
        idx_bm = idx_info.get("block-manager", {})
        idx_reusable += idx_bm.get("file bytes available for reuse", 0)

    total_reusable = coll_reusable + idx_reusable

    print(f"\n--- MongoDB Space ({label}) ---")
    print(f"  documents={stats.get('count')}")
    print(f"  storageSize (.wt data)={mb(storage_bytes)} MB")
    print(f"  totalIndexSize (.wt index)={mb(index_bytes)} MB")
    print(f"  -> Tổng footprint trên đĩa (storageSize + totalIndexSize): {mb(footprint_bytes)} MB")
    print(f"  -> WiredTiger reusable (collection={mb(coll_reusable)} MB, "
          f"index={mb(idx_reusable)} MB, tổng={mb(total_reusable)} MB)")

    return {
        "storage_bytes": storage_bytes,
        "index_bytes": index_bytes,
        "footprint_bytes": footprint_bytes,
        "coll_reusable_bytes": coll_reusable,
        "total_reusable_bytes": total_reusable,
    }


def run_scenario():
    print("=================================================================")
    print("KỊCH BẢN C — BULK INSERT, UPDATE, DELETE & QUẢN LÝ KHÔNG GIAN")
    print("=================================================================")

    # ------------------------------------------------------------------
    # BƯỚC 1: BULK INSERT 10.000 ĐƠN HÀNG (BATCH = 1.000)
    # ------------------------------------------------------------------
    customers, products, orders = generate_random_data()
    print(f"\n[1] Đã sinh dữ liệu: {len(customers)} customers, "
          f"{len(products)} products, {len(orders)} orders")

    # 1a. MySQL Bulk INSERT
    cnn = mysql_fresh(MYSQL_DB)
    mysql_load_ref(cnn, customers, products)
    mysql_insert_times = mysql_insert_orders(cnn, orders, batch=1000)
    mysql_insert_total_ms = round(sum(mysql_insert_times), 1)
    print(f"  MySQL Bulk INSERT (10 batches): {mysql_insert_times} -> Tổng = {mysql_insert_total_ms} ms")

    # 1b. MongoDB Bulk INSERT
    client, mongo_db = mongo_fresh(MONGO_DB)
    cmap, pmap = mongo_load_ref(mongo_db, customers, products)
    mongo_insert_times = mongo_insert_orders_clean(mongo_db, orders, cmap, pmap, batch=1000)
    mongo_insert_total_ms = round(sum(mongo_insert_times), 1)
    print(f"  MongoDB Bulk INSERT (10 batches): {mongo_insert_times} -> Tổng = {mongo_insert_total_ms} ms")

    # Tạo Secondary Index (idx_cust_date, idx_status) để đồng nhất với Kịch bản B
    create_secondary_indexes(cnn, mongo_db)
    print("\n  (Đã tạo 2 Secondary Index idx_cust_date & idx_status trên cả 2 hệ quản trị)")

    # Đo dung lượng TRƯỚC khi UPDATE/DELETE để tham chiếu
    mysql_before = mysql_space_stats(cnn, "TRƯỚC UPDATE/DELETE (10.000 đơn)")
    mongo_before = mongo_space_stats(mongo_db, "TRƯỚC UPDATE/DELETE (10.000 đơn)")

    # ------------------------------------------------------------------
    # BƯỚC 2: UPDATE HÀNG LOẠT status 'PENDING' -> 'PROCESSING' (~2.500 đơn)
    # ------------------------------------------------------------------
    print("\n[2] Thực hiện UPDATE status 'PENDING' -> 'PROCESSING'...")
    cur = cnn.cursor()
    t0 = time.perf_counter()
    cur.execute("UPDATE orders SET status = 'PROCESSING' WHERE status = 'PENDING'")
    cnn.commit()
    mysql_update_ms = ms(t0)
    mysql_updated_rows = cur.rowcount
    cur.close()

    t0 = time.perf_counter()
    res_upd = mongo_db[MONGO_COLLECTION].update_many(
        {"status": "PENDING"},
        {"$set": {"status": "PROCESSING"}}
    )
    mongo_update_ms = ms(t0)

    print(f"  MySQL UPDATE ({mysql_updated_rows} đơn): {mysql_update_ms} ms")
    print(f"  MongoDB UPDATE ({res_upd.modified_count} đơn): {mongo_update_ms} ms")

    # ------------------------------------------------------------------
    # BƯỚC 3: DELETE NHÓM ĐƠN HÀNG 'CANCELLED' (~1.500 đơn)
    # ------------------------------------------------------------------
    print("\n[3] Thực hiện DELETE nhóm đơn hàng status = 'CANCELLED'...")
    cur = cnn.cursor()
    t0 = time.perf_counter()
    # Xóa bảng con order_items trước (hoặc nếu schema có ON DELETE CASCADE thì chỉ cần xóa orders)
    cur.execute("""
        DELETE oi FROM order_items oi
        INNER JOIN orders o ON oi.order_id = o.order_id
        WHERE o.status = 'CANCELLED'
    """)
    cur.execute("DELETE FROM orders WHERE status = 'CANCELLED'")
    cnn.commit()
    mysql_delete_ms = ms(t0)
    mysql_deleted_rows = cur.rowcount
    cur.close()

    t0 = time.perf_counter()
    res_del = mongo_db[MONGO_COLLECTION].delete_many({"status": "CANCELLED"})
    mongo_delete_ms = ms(t0)

    print(f"  MySQL DELETE ({mysql_deleted_rows} đơn + items đi kèm): {mysql_delete_ms} ms")
    print(f"  MongoDB DELETE ({res_del.deleted_count} documents): {mongo_delete_ms} ms")

    # ------------------------------------------------------------------
    # BƯỚC 4 & 5: ĐO DUNG LƯỢNG ĐĨA & VÙNG TRỐNG NGAY SAU KHI DELETE
    # ------------------------------------------------------------------
    print("\n[4 & 5] Đo dung lượng đĩa và vùng trống nội bộ NGAY SAU DELETE...")
    mysql_after_del = mysql_space_stats(cnn, "NGAY SAU DELETE (còn 8.500 đơn)")
    mongo_after_del = mongo_space_stats(mongo_db, "NGAY SAU DELETE (còn 8.500 đơn)")

    # ------------------------------------------------------------------
    # BƯỚC 6: CHẠY OPTIMIZE TABLE (MySQL) & COMPACT (MongoDB) VÀ ĐO LẠI
    # ------------------------------------------------------------------
    print("\n[6] Thực hiện thu hồi không gian đĩa (OPTIMIZE TABLE / compact)...")
    cur = cnn.cursor()
    t0 = time.perf_counter()
    cur.execute("OPTIMIZE TABLE order_items, orders")
    cur.fetchall()
    mysql_opt_ms = ms(t0)
    cur.close()
    print(f"  MySQL OPTIMIZE TABLE hoàn tất trong {mysql_opt_ms} ms")

    t0 = time.perf_counter()
    mongo_db.command({"compact": MONGO_COLLECTION})
    mongo_compact_ms = ms(t0)
    print(f"  MongoDB compact hoàn tất trong {mongo_compact_ms} ms")

    mysql_after_opt = mysql_space_stats(cnn, "SAU KHI OPTIMIZE TABLE")
    mongo_after_opt = mongo_space_stats(mongo_db, "SAU KHI COMPACT")

    # ------------------------------------------------------------------
    # BẢNG TỔNG HỢP SỐ LIỆU CHO BÁO CÁO (MỤC 3.3)
    # ------------------------------------------------------------------
    print("\n=================================================================")
    print("TỔNG HỢP KẾT QUẢ ĐIỀN VÀO BẢNG 3.3 (KỊCH BẢN C)")
    print("=================================================================")
    print(f"1. Thời gian Bulk INSERT 10.000 đơn (Batch=1.000):")
    print(f"   - MySQL:   {mysql_insert_total_ms} ms")
    print(f"   - MongoDB: {mongo_insert_total_ms} ms")

    print(f"\n2. Thời gian UPDATE hàng loạt 'PENDING' -> 'PROCESSING' (2.500 đơn):")
    print(f"   - MySQL:   {mysql_update_ms} ms")
    print(f"   - MongoDB: {mongo_update_ms} ms")

    print(f"\n3. Thời gian DELETE nhóm đơn 'CANCELLED' (1.500 đơn):")
    print(f"   - MySQL:   {mysql_delete_ms} ms")
    print(f"   - MongoDB: {mongo_delete_ms} ms")

    print(f"\n4. Dung lượng tệp trên đĩa (.ibd / .wt) NGAY SAU lệnh DELETE:")
    print(f"   - MySQL (Data+Index): {mb(mysql_after_del['footprint_bytes'])} MB "
          f"(File .ibd thực tế: {mb(mysql_after_del['ibd_file_bytes'])} MB)")
    print(f"   - MongoDB (storageSize): {mb(mongo_after_del['storage_bytes'])} MB "
          f"(Tổng footprint cả Index: {mb(mongo_after_del['footprint_bytes'])} MB)")

    print(f"\n5. Vùng trống nội bộ chờ tái sử dụng (Data_free vs. Reusable):")
    print(f"   - MySQL (Data_free):   {mb(mysql_after_del['free_bytes'])} MB")
    print(f"   - MongoDB (Reusable):  {mb(mongo_after_del['coll_reusable_bytes'])} MB "
          f"(Tính cả Index reusable: {mb(mongo_after_del['total_reusable_bytes'])} MB)")

    print(f"\n6. Dung lượng tệp đĩa SAU khi chạy OPTIMIZE TABLE / compact:")
    print(f"   - MySQL (Data+Index): {mb(mysql_after_opt['footprint_bytes'])} MB "
          f"(File .ibd thực tế: {mb(mysql_after_opt['ibd_file_bytes'])} MB)")
    print(f"   - MongoDB (storageSize): {mb(mongo_after_opt['storage_bytes'])} MB "
          f"(Tổng footprint cả Index: {mb(mongo_after_opt['footprint_bytes'])} MB)")

    cnn.close()
    client.close()

    return {
        "mysql_insert": mysql_insert_total_ms,
        "mongo_insert": mongo_insert_total_ms,
        "mysql_update": mysql_update_ms,
        "mongo_update": mongo_update_ms,
        "mysql_delete": mysql_delete_ms,
        "mongo_delete": mongo_delete_ms,
    }

def run_benchmark(warmup=1, runs=5):
    for i in range(warmup):
        print(f"[Kịch bản C] Đang chạy warm-up {i + 1}/{warmup}...", flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            run_scenario()

    results = []
    for i in range(runs):
        print(f"[Kịch bản C] Đang chạy lần đo {i + 1}/{runs}...", flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            res = run_scenario()
        results.append(res)
        time.sleep(2)  # Nghỉ 2 giây giữa các lần để ổ cứng hoàn tất background I/O

    stats_map = {}
    for key in results[0].keys():
        vals = [r[key] for r in results]
        avg_val = round(statistics.mean(vals), 1)
        stdev_val = round(statistics.stdev(vals), 1) if len(vals) > 1 else 0.0
        stats_map[key] = (avg_val, stdev_val)

    from common import print_report_table, pct_diff
    my_ins, my_ins_sd = stats_map["mysql_insert"]
    mg_ins, mg_ins_sd = stats_map["mongo_insert"]
    my_upd, my_upd_sd = stats_map["mysql_update"]
    mg_upd, mg_upd_sd = stats_map["mongo_update"]
    my_del, my_del_sd = stats_map["mysql_delete"]
    mg_del, mg_del_sd = stats_map["mongo_delete"]

    print_report_table(
        f"BẢNG 3.3: KỊCH BẢN C — THỜI GIAN GHI HÀNG LOẠT ({runs} lần đo, ms)",
        ["Chỉ số", "MySQL", "MongoDB", "Chênh lệch"],
        [
            ["Bulk INSERT 10.000 đơn (ms)", f"{my_ins:,.1f} ± {my_ins_sd:.1f}", f"{mg_ins:,.1f} ± {mg_ins_sd:.1f}", pct_diff(mg_ins, my_ins)],
            ["UPDATE ~2.500 đơn (ms)", f"{my_upd:,.1f} ± {my_upd_sd:.1f}", f"{mg_upd:,.1f} ± {mg_upd_sd:.1f}", pct_diff(mg_upd, my_upd)],
            ["DELETE ~1.500 đơn (ms)", f"{my_del:,.1f} ± {mg_del_sd:.1f}" if False else f"{my_del:,.1f} ± {my_del_sd:.1f}", f"{mg_del:,.1f} ± {mg_del_sd:.1f}", pct_diff(mg_del, my_del)],
        ],
    )
        

if __name__ == "__main__":
    run_benchmark(1, 5)