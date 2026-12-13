"""Background checker: every second probes the targets whose interval has elapsed."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests


class Checker:
    def __init__(self, store, log):
        self.store, self.log = store, log
        self._last: dict[int, float] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()

    @staticmethod
    def probe(url: str) -> dict:
        """One HTTP GET; returns the result dict (does not store it)."""
        res = {"ts": int(time.time()), "ok": False, "status_code": 0, "latency_ms": 0, "error": ""}
        start = time.monotonic()
        try:
            r = requests.get(url, timeout=3, allow_redirects=False, headers={"User-Agent": "uptimewatch/1.0"})
            res["latency_ms"] = int((time.monotonic() - start) * 1000)
            res["status_code"] = r.status_code
            res["ok"] = 200 <= r.status_code < 400
            if not res["ok"]:
                res["error"] = f"{r.status_code} {r.reason}"
        except requests.RequestException as exc:
            res["latency_ms"] = int((time.monotonic() - start) * 1000)
            res["error"] = str(exc)[:300]
        return res

    def check_now(self, target: dict) -> dict:
        res = self.probe(target["url"])
        self.store.add_check(target["id"], res["ts"], res["ok"], res["status_code"], res["latency_ms"], res["error"])
        with self._lock:
            self._last[target["id"]] = time.monotonic()
        self.log.info("check", fields={"target": target["name"], "url": target["url"], "ok": res["ok"],
                                       "status": res["status_code"], "latency_ms": res["latency_ms"], "error": res["error"]})
        return {**res, "target_id": target["id"]}

    def _due(self, t: dict) -> bool:
        with self._lock:
            last = self._last.get(t["id"])
        return last is None or time.monotonic() - last >= t["interval_sec"]

    def run(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            while not self._stop.wait(1.0):
                try:
                    for t in self.store.list_targets():
                        if self._due(t):
                            with self._lock:
                                self._last[t["id"]] = time.monotonic()  # prevent double scheduling
                            pool.submit(self._safe, t)
                except Exception as exc:  # keep the loop alive (e.g. DB restarting)
                    self.log.error("checker loop", fields={"error": str(exc)})

    def _safe(self, t):
        try:
            self.check_now(t)
        except Exception as exc:
            self.log.error("check failed", fields={"target": t["name"], "error": str(exc)})

    def start(self):
        threading.Thread(target=self.run, name="checker", daemon=True).start()

    def stop(self):
        self._stop.set()
