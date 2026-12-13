"""python -m uptimewatch            -> development server (used for the local run on the host)
   python -m uptimewatch --healthcheck -> exit 0/1 depending on /healthz (used by the Docker HEALTHCHECK)"""
import os
import sys
import urllib.request

from . import create_app
from .config import Config


def healthcheck() -> int:
    port = os.environ.get("PORT", "8080")
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2) as r:
            return 0 if r.status == 200 else 1
    except Exception:
        return 1


if __name__ == "__main__":
    if "--healthcheck" in sys.argv:
        sys.exit(healthcheck())
    cfg = Config.from_env()
    create_app(cfg).run(host="0.0.0.0", port=cfg.listen_port, threaded=True, use_reloader=False)
