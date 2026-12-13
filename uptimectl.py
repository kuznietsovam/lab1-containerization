#!/usr/bin/env python3
"""uptimectl - command-line client that runs ON THE HOST and talks to the uptimewatch API inside a container.
It also contains `demo-target`, a tiny HTTP service started on the host so that the container can monitor it
(the container -> host direction of the host <-> container interaction). Standard library only."""
import argparse
import itertools
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API = os.environ.get("UPTIME_API", "http://127.0.0.1:8080")


def call(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except urllib.error.URLError as e:
        print("error:", e.reason, file=sys.stderr)
        sys.exit(2)


def show(raw: bytes):
    try:
        print(json.dumps(json.loads(raw), indent=2, ensure_ascii=False))
    except ValueError:
        print(raw.decode(errors="replace"))


def demo_target(port: int):
    counter = itertools.count(1)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            print(f"{time.strftime('%H:%M:%S')} GET {self.path} from {self.client_address[0]}", flush=True)
            if self.path == "/flaky" and next(counter) % 3 == 0:
                self.send_error(500, "simulated failure")
                return
            body = b"host service is up\n" if self.path == "/healthz" else b"ok\n"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # silence the default stderr log, we print our own line
            pass

    print(f"demo target listening on :{port}  (/healthz, /flaky fails every 3rd call)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


def main():
    p = argparse.ArgumentParser(prog="uptimectl", description="host-side client for uptimewatch (API: $UPTIME_API)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    a = sub.add_parser("add"); a.add_argument("name"); a.add_argument("url"); a.add_argument("interval", nargs="?", type=int)
    sub.add_parser("list")
    sub.add_parser("summary")
    c = sub.add_parser("checks"); c.add_argument("id", type=int); c.add_argument("limit", nargs="?", type=int, default=20)
    k = sub.add_parser("check"); k.add_argument("id", type=int)
    r = sub.add_parser("rm"); r.add_argument("id", type=int)
    d = sub.add_parser("demo-target"); d.add_argument("port", nargs="?", type=int, default=9100)
    args = p.parse_args()

    if args.cmd == "health":
        show(call("GET", "/healthz")[1])
    elif args.cmd == "add":
        body = {"name": args.name, "url": args.url}
        if args.interval:
            body["interval_sec"] = args.interval
        code, raw = call("POST", "/api/targets", body)
        show(raw)
        sys.exit(0 if code < 300 else 1)
    elif args.cmd == "list":
        show(call("GET", "/api/targets")[1])
    elif args.cmd == "summary":
        show(call("GET", "/api/summary")[1])
    elif args.cmd == "checks":
        show(call("GET", f"/api/targets/{args.id}/checks?limit={args.limit}")[1])
    elif args.cmd == "check":
        show(call("POST", f"/api/targets/{args.id}/check")[1])
    elif args.cmd == "rm":
        print("HTTP", call("DELETE", f"/api/targets/{args.id}")[0])
    elif args.cmd == "demo-target":
        demo_target(args.port)


if __name__ == "__main__":
    main()
