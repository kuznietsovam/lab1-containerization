"""uptimewatch - HTTP availability monitor (Flask REST API + background checker + SQL database)."""
from flask import Flask

from . import api, logs
from .checker import Checker
from .config import Config
from .db import Store


def create_app(cfg: Config | None = None) -> Flask:
    cfg = cfg or Config.from_env()
    app = Flask(__name__, static_folder="static")
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    log = logs.setup(cfg.log_file)
    store = Store(cfg)
    checker = Checker(store, log)
    app.extensions.update(store=store, checker=checker, log=log, cfg=cfg)
    app.register_blueprint(api.bp)
    api.register_access_log(app)
    if cfg.run_checker:
        checker.start()
    log.info("started", fields={"db": cfg.db_driver, "port": cfg.listen_port})
    return app
