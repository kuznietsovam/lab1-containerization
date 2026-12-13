"""Configuration comes only from environment variables (12-factor). Secrets can be given as a file (KEY_FILE)."""
import os
from dataclasses import dataclass

VERSION = os.environ.get("APP_VERSION", "dev")


def secret(name: str) -> str:
    path = os.environ.get(name + "_FILE")
    if path:
        try:
            with open(path, encoding="utf-8") as fh:
                return fh.read().strip()
        except OSError:
            pass
    return os.environ.get(name, "")


@dataclass
class Config:
    db_driver: str = "sqlite"
    sqlite_path: str = "./data/uptime.db"
    db_host: str = "db"
    db_port: int = 3306
    db_name: str = "uptimewatch"
    db_user: str = "uptime"
    db_password: str = ""
    log_file: str = ""
    listen_port: int = 8080
    run_checker: bool = True

    @classmethod
    def from_env(cls) -> "Config":
        e = os.environ.get
        return cls(
            db_driver=e("DB_DRIVER", "sqlite"), sqlite_path=e("SQLITE_PATH", "./data/uptime.db"),
            db_host=e("DB_HOST", "db"), db_port=int(e("DB_PORT", "3306")), db_name=e("DB_NAME", "uptimewatch"),
            db_user=e("DB_USER", "uptime"), db_password=secret("DB_PASSWORD"),
            log_file=e("LOG_FILE", ""), listen_port=int(e("PORT", "8080")),
        )
