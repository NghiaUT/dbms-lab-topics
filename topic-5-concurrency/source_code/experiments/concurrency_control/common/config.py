"""Load validated YAML without exposing credentials in error messages."""

from pathlib import Path
import re
import secrets

import yaml

TOPIC_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = TOPIC_ROOT.parents[1]
EXPERIMENT_DATABASE = "dbms_concurrency"


class ConfigError(ValueError):
    """Invalid or missing local experiment configuration."""


def resolve_config_path(path="config/config.yaml"):
    """Relative config paths always start at the topic directory, not cwd."""
    path = Path(path)
    return path if path.is_absolute() else TOPIC_ROOT / path


def require_experiment_database(database):
    if database != EXPERIMENT_DATABASE:
        raise ConfigError(f"Setup/reset chỉ cho phép database {EXPERIMENT_DATABASE}.")


def _text(section, field, label, allow_empty=False):
    value = section.get(field)
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ConfigError(f"{label}.{field} phải là chuỗi{' (có thể rỗng)' if allow_empty else ' không rỗng'}.")
    return value


def _positive_int(section, field, label, maximum=None):
    value = section.get(field)
    if type(value) is not int or value <= 0 or (maximum and value > maximum):
        raise ConfigError(f"{label}.{field} phải là số nguyên dương hợp lệ.")


def load_config(path="config/config.yaml"):
    target = resolve_config_path(path)
    try:
        with target.open(encoding="utf-8") as stream:
            config = yaml.safe_load(stream)
    except FileNotFoundError:
        raise ConfigError("Chưa có config.yaml. Chạy: python run.py init-config") from None
    except (yaml.YAMLError, OSError):
        raise ConfigError("Không đọc được YAML cấu hình; kiểm tra định dạng và quyền truy cập.") from None
    if not isinstance(config, dict):
        raise ConfigError("Cấu hình phải là một YAML mapping.")
    for label in ("mysql", "mongodb", "experiment"):
        if not isinstance(config.get(label), dict):
            raise ConfigError(f"Thiếu section {label}.")
    sql, mongo, experiment = (config[key] for key in ("mysql", "mongodb", "experiment"))
    for key in ("host", "user", "database", "password"):
        _text(sql, key, "mysql", allow_empty=key == "password")
    if not re.fullmatch(r"[A-Za-z0-9_]+", sql["database"]):
        raise ConfigError("mysql.database chỉ được chứa chữ ASCII, số và dấu gạch dưới.")
    _positive_int(sql, "port", "mysql", 65535)
    for key in ("connect_timeout", "read_timeout", "write_timeout"):
        sql.setdefault(key, 5 if key == "connect_timeout" else 10)
        _positive_int(sql, key, "mysql")
    for key in ("uri", "database", "user", "password", "auth_source"):
        _text(mongo, key, "mongodb", allow_empty=key == "password")
    if not mongo["uri"].startswith(("mongodb://", "mongodb+srv://")):
        raise ConfigError("mongodb.uri phải bắt đầu bằng mongodb:// hoặc mongodb+srv://.")
    for key, default in (("server_selection_timeout_ms", 5000), ("connect_timeout_ms", 5000),
                         ("socket_timeout_ms", 10000), ("max_pool_size", 120)):
        mongo.setdefault(key, default)
        _positive_int(mongo, key, "mongodb")
    for key in ("total_operations", "repetitions"):
        _positive_int(experiment, key, "experiment")
    workers = experiment.get("workers")
    if not isinstance(workers, list) or not workers or any(type(v) is not int or v <= 0 for v in workers):
        raise ConfigError("experiment.workers phải là danh sách số nguyên dương.")
    if type(experiment.get("seed")) is not int:
        raise ConfigError("experiment.seed phải là số nguyên.")
    _text(experiment, "output_directory", "experiment")
    return config


def init_local_config():
    """Generate matching Compose and Python credentials once; never overwrite."""
    config_path = resolve_config_path()
    env_path = PROJECT_ROOT / ".env"
    if config_path.exists() or env_path.exists():
        raise ConfigError("Đã có .env hoặc config.yaml; giữ nguyên để tránh lệch mật khẩu volume DB.")
    config = yaml.safe_load((TOPIC_ROOT / "config/config.example.yaml").read_text(encoding="utf-8"))
    credentials = {key: secrets.token_hex(20) for key in (
        "DBMS_MYSQL_PASSWORD", "DBMS_MYSQL_ROOT_PASSWORD", "DBMS_MONGO_PASSWORD", "DBMS_MONGO_ROOT_PASSWORD"
    )}
    config["mysql"]["password"] = credentials["DBMS_MYSQL_PASSWORD"]
    config["mongodb"]["password"] = credentials["DBMS_MONGO_PASSWORD"]
    # Exclusive creation protects existing local configuration.
    with env_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("# Local Docker credentials; do not commit.\n")
        stream.writelines(f"{key}={value}\n" for key, value in credentials.items())
    with config_path.open("x", encoding="utf-8", newline="\n") as stream:
        yaml.safe_dump(config, stream, allow_unicode=True, sort_keys=False)
    return config_path
