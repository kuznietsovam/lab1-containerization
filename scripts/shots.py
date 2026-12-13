"""Screenshots for the report (needs `uptimewatch.sh compose-up` + `compose-test` done): python scripts/shots.py evidence/screens"""
import sys, pathlib
from playwright.sync_api import sync_playwright
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
pw = pathlib.Path(__file__).resolve().parent.parent / "secrets" / "db_password.txt"
pwd = pw.read_text().strip()
with sync_playwright() as p:
    b = p.chromium.launch(); c = b.new_context(viewport={"width": 1180, "height": 760}, device_scale_factor=1.5); pg = c.new_page()
    pg.goto("http://127.0.0.1:18091/"); pg.wait_for_timeout(4500); pg.screenshot(path=str(out / "dashboard.png"), full_page=True)
    pg.goto("http://127.0.0.1:18092/"); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(out / "phpmyadmin-login.png"))
    pg.fill("input[name=pma_username]", "uptime"); pg.fill("input[name=pma_password]", pwd)
    pg.click("input[type=submit], button[type=submit]"); pg.wait_for_load_state("networkidle")
    pg.goto("http://127.0.0.1:18092/index.php?route=/sql&db=uptimewatch&table=checks&pos=0"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1000)
    pg.screenshot(path=str(out / "phpmyadmin-checks.png"))
    pg.goto("http://127.0.0.1:18092/index.php?route=/database/structure&db=uptimewatch"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1000)
    pg.screenshot(path=str(out / "phpmyadmin-structure.png"))
    b.close()
