import time
import mysql.connector
from pymongo import MongoClient

from common import MYSQL_CFG, MONGO_URI
import scenario_a
import scenario_b
import scenario_c


def wait_for_databases(timeout=60):
    """Đợi MySQL và MongoDB Docker sẵn sàng nhận kết nối."""
    deadline = time.time() + timeout

    print("Đang kiểm tra kết nối MySQL...")
    while True:
        try:
            cnn = mysql.connector.connect(**MYSQL_CFG)
            cnn.close()
            print("-> MySQL đã sẵn sàng.")
            break
        except Exception as e:
            if time.time() > deadline:
                raise RuntimeError(f"Không thể kết nối MySQL sau {timeout}s: {e}")
            time.sleep(2)

    print("Đang kiểm tra kết nối MongoDB...")
    while True:
        try:
            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
            client.admin.command("ping")
            client.close()
            print("-> MongoDB đã sẵn sàng.")
            break
        except Exception as e:
            if time.time() > deadline:
                raise RuntimeError(f"Không thể kết nối MongoDB sau {timeout}s: {e}")
            time.sleep(2)


def run_all():
    wait_for_databases()

    print("\n" + "=" * 60)
    print("CHẠY KỊCH BẢN A: BULK INSERT BENCHMARK")
    print("=" * 60)
    scenario_a.main()

    print("\n" + "=" * 60)
    print("CHẠY KỊCH BẢN B: ĐO DUNG LƯỢNG DỮ LIỆU & INDEX")
    print("=" * 60)
    scenario_b.main()

    print("\n" + "=" * 60)
    print("CHẠY KỊCH BẢN C: DML & SPACE RECLAMATION")
    print("=" * 60)
    scenario_c.run_benchmark(1, 5)


if __name__ == "__main__":
    run_all()
