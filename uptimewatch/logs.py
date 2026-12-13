"""JSON logging: one JSON object per line to stdout (docker logs) and, optionally, to LOG_FILE on a volume."""
import json
import logging
import sys
import time


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"time": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + "Z",
                "level": record.levelname, "msg": record.getMessage()}
        data.update(getattr(record, "extra_fields", {}))
        return json.dumps(data, ensure_ascii=False)


class _Adapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        fields = kwargs.pop("fields", None)
        if fields:
            kwargs.setdefault("extra", {})["extra_fields"] = fields
        return msg, kwargs


def setup(log_file: str = "") -> logging.LoggerAdapter:
    logger = logging.getLogger("uptimewatch")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = JsonFormatter()
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        try:
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError as exc:  # keep running with stdout only
            print(f"cannot open LOG_FILE {log_file}: {exc}", file=sys.stderr)
    for h in handlers:
        h.setFormatter(fmt)
        logger.addHandler(h)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    return _Adapter(logger, {})
