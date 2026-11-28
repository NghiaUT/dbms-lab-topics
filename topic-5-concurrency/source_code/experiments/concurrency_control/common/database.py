"""Shared connection, fixture and inspection functions for B1, B2 and B3."""

from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor
from pymongo import MongoClient

from common.config import ConfigError, TOPIC_ROOT, require_experiment_database


B2_MONGO_URI = "mongodb://127.0.0.1:27019/?directConnection=true&replicaSet=rsB2"


def connect_mysql(config, *, select_database=True):
    s = config["mysql"]
    connection = pymysql.connect(host=s["host"], port=s["port"], user=s["user"], password=s["password"],
                                 database=s["database"] if select_database else None, autocommit=True, cursorclass=DictCursor,
                                 connect_timeout=s["connect_timeout"], read_timeout=s["read_timeout"],
                                 write_timeout=s["write_timeout"])
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return connection
    except BaseException:
        connection.close()
        raise


def connect_mongodb(config, *, b2=False):
    s = config["mongodb"]
    uri = config.get("mongodb_b2", {}).get("uri", B2_MONGO_URI) if b2 else s["uri"]
    client = MongoClient(uri, username=s["user"], password=s["password"], authSource=s["auth_source"],
                         retryWrites=False, maxPoolSize=s["max_pool_size"],
                         serverSelectionTimeoutMS=s["server_selection_timeout_ms"],
                         connectTimeoutMS=s["connect_timeout_ms"], socketTimeoutMS=s["socket_timeout_ms"])
    try:
        hello = client.admin.command("hello")
        if b2 and (hello.get("setName") != "rsB2" or not hello.get("isWritablePrimary")):
            raise ConfigError("B2 cần replica set rsB2 có primary tại cổng 27019.")
        return client
    except BaseException:
        client.close()
        raise


@contextmanager
def open_database(config, dbms, *, b2=False, select_database=True):
    resource = connect_mysql(config, select_database=select_database) if dbms == "mysql" else connect_mongodb(config, b2=b2)
    try:
        yield resource
    finally:
        resource.close()


def products_for(scenario, *, total_operations=10000, initial_stock=1):
    if scenario == "safe":
        if type(initial_stock) is not int or not 0 <= initial_stock <= 2147483647:
            raise ConfigError("Tồn kho không hợp lệ.")
        count, stock = 1, initial_stock
    elif scenario == "b2":
        count, stock = 2, 10
    elif scenario in ("benchmark-hotspot", "benchmark-distributed"):
        if type(total_operations) is not int or total_operations < 1:
            raise ConfigError("Số request phải là số nguyên dương.")
        count, stock = (1 if scenario.endswith("hotspot") else 1000), total_operations
    else:
        raise ConfigError("Scenario không được hỗ trợ.")
    return [{"id": i, "name": f"Demo product {i}", "stock": stock} for i in range(1, count + 1)]


def checked_table(table):
    if table not in ("products", "b2_products"):
        raise ConfigError("Chỉ sử dụng bảng/collection thực nghiệm.")
    return table


def reset_products(config, dbms, products, *, table="products", b2=False):
    require_experiment_database(config[dbms]["database"])
    table = checked_table(table)
    with open_database(config, dbms, b2=b2) as resource:
        if dbms == "mysql":
            try:
                with resource.cursor() as cursor:
                    cursor.execute(f"CREATE TABLE IF NOT EXISTS {table} (id BIGINT PRIMARY KEY, name VARCHAR(120) NOT NULL, stock INT NOT NULL CHECK(stock>=0)) ENGINE=InnoDB")
                    cursor.execute("SELECT ENGINE FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=%s", (table,))
                    if cursor.fetchone()["ENGINE"] != "InnoDB":
                        raise ConfigError("Thực nghiệm cần bảng InnoDB.")
                    resource.begin()
                    cursor.execute(f"DELETE FROM {table}")
                    cursor.executemany(f"INSERT INTO {table}(id,name,stock) VALUES(%s,%s,%s)",
                                       [(p["id"], p["name"], p["stock"]) for p in products])
                    resource.commit()
            except BaseException:
                resource.rollback()
                raise
        else:
            collection = resource[config["mongodb"]["database"]][table]
            collection.delete_many({})
            collection.insert_many([{"_id": p["id"], "name": p["name"], "stock": p["stock"]} for p in products])


def read_products(config, dbms, *, table="products", b2=False):
    table = checked_table(table)
    with open_database(config, dbms, b2=b2) as resource:
        if dbms == "mysql":
            with resource.cursor() as cursor:
                cursor.execute(f"SELECT id,name,stock FROM {table} ORDER BY id")
                return list(cursor.fetchall())
        return [{"id": p["_id"], "name": p["name"], "stock": p["stock"]}
                for p in resource[config["mongodb"]["database"]][table].find().sort("_id", 1)]


def stocks(config, dbms, *, table="products", b2=False):
    return {p["id"]: p["stock"] for p in read_products(config, dbms, table=table, b2=b2)}


def runtime_info(config, dbms, *, b2=False):
    with open_database(config, dbms, b2=b2) as resource:
        if dbms == "mysql":
            with resource.cursor() as cursor:
                cursor.execute("SELECT VERSION() AS version, @@server_uuid AS server_uuid, "
                               "@@innodb_deadlock_detect AS deadlock_detection, "
                               "@@innodb_flush_log_at_trx_commit AS flush_log_at_commit, "
                               "@@log_bin AS log_bin, @@sync_binlog AS sync_binlog, "
                               "@@transaction_isolation AS isolation_level")
                return {**cursor.fetchone(), "engine": "InnoDB", "connection_model": "one connection per worker"}
        hello = resource.admin.command("hello")
        info = {"version": resource.server_info()["version"], "replica_set": hello.get("setName"),
                "topology": resource.topology_description.topology_type_name,
                "connection_model": "shared MongoClient pool", "retry_writes": False}
        if not b2:
            status = resource.admin.command("serverStatus")
            info.update(engine=status["storageEngine"]["name"],
                        cache_max_bytes=status["wiredTiger"]["cache"]["maximum bytes configured"])
        return info


def setup(config, dbms):
    """Initialize the existing experiment DB without replacing current stock."""
    require_experiment_database(config[dbms]["database"])
    with open_database(config, dbms, select_database=dbms != "mysql") as resource:
        if dbms == "mysql":
            source = (TOPIC_ROOT / "setup/mysql_setup.sql").read_text(encoding="utf-8")
            source = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("--"))
            with resource.cursor() as cursor:
                for statement in source.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
        else:
            database = resource[config["mongodb"]["database"]]
            if "products" not in database.list_collection_names():
                database.create_collection("products", validator={"$jsonSchema": {
                    "bsonType": "object", "required": ["_id", "name", "stock"],
                    "properties": {"_id": {"bsonType": ["int", "long"]}, "name": {"bsonType": "string"},
                                   "stock": {"bsonType": ["int", "long"], "minimum": 0}}}})
            for p in ({"id": 1, "name": "Demo product 1", "stock": 1}, {"id": 2, "name": "Demo product 2", "stock": 10}):
                database.products.update_one({"_id": p["id"]}, {"$setOnInsert": {"name": p["name"], "stock": p["stock"]}}, upsert=True)
