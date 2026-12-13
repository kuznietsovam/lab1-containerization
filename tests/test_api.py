import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


@pytest.fixture()
def upstream():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    srv.shutdown()


def test_health(client):
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json["status"] == "ok"


def test_validation(client):
    assert client.post("/api/targets", json={"name": "", "url": "x"}).status_code == 400
    assert client.post("/api/targets", json={"name": "u", "url": "ftp://x"}).status_code == 400
    assert client.post("/api/targets", json={"name": "u", "url": "http://x", "interval_sec": 1}).status_code == 400
    assert client.post("/api/targets", data="not json", content_type="application/json").status_code == 400


def test_full_flow(client, upstream):
    r = client.post("/api/targets", json={"name": "local", "url": upstream, "interval_sec": 5})
    assert r.status_code == 201
    tid = r.json["id"]
    assert client.post("/api/targets", json={"name": "local", "url": upstream}).status_code == 409
    chk = client.post(f"/api/targets/{tid}/check")
    assert chk.status_code == 200 and chk.json["ok"] is True
    s = client.get("/api/summary").json[0]
    assert s["uptime_pct"] == 100 and s["checks"] == 1
    assert len(client.get(f"/api/targets/{tid}/checks?limit=5").json) == 1
    assert client.delete(f"/api/targets/{tid}").status_code == 204
    assert client.get(f"/api/targets/{tid}").status_code == 404


def test_dashboard(client):
    assert b"uptimewatch" in client.get("/").data
