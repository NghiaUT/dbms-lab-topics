from common import (
    generate_random_data,
    mysql_fresh,
    mysql_load_ref,
    mysql_insert_orders,
    mongo_fresh,
    mongo_load_ref,
    mongo_insert_orders,
)

def main():
    customers, products, orders = generate_random_data()

    print("Đã sinh dữ liệu:", len(customers), "customers,",
          len(products), "products,", len(orders), "orders")

    # Benchmark MySQL
    print("\n=== MYSQL ===")
    mysql = mysql_fresh("benchmark_mysql")
    mysql_load_ref(mysql, customers, products)

    mysql_times = mysql_insert_orders(mysql, orders, 1000)

    print("Thời gian từng batch (ms):", mysql_times)
    print("Tổng thời gian INSERT:", round(sum(mysql_times), 1), "ms")
    mysql.close()

    # Benchmark MongoDB
    print("\n=== MONGODB ===")
    client, db = mongo_fresh("benchmark_mongo")
    cmap, pmap = mongo_load_ref(db, customers, products)

    mongo_times = mongo_insert_orders(db, orders, cmap, pmap, 1000)

    print("Thời gian từng batch (ms):", mongo_times)
    print("Tổng thời gian INSERT:", round(sum(mongo_times), 2), "ms")

    print("Số orders MySQL:", len(orders))
    print("Số orders MongoDB:", db.orders.count_documents({}))

    client.close()

if __name__ == "__main__":
    main()