import pytest

from uptimewatch import db
from uptimewatch.config import Config


@pytest.fixture()
def store(tmp_path):
    return db.Store(Config(db_driver="sqlite", sqlite_path=str(tmp_path / "s.db")), wait_seconds=1)


def test_target_lifecycle(store):
    t = store.create_target("a", "http://a", 5)
    assert t["id"] == 1
    with pytest.raises(db.Duplicate):
        store.create_target("a", "http://b", 5)
    assert store.get_target(t["id"])["name"] == "a"
    store.delete_target(t["id"])
    with pytest.raises(db.NotFound):
        store.get_target(t["id"])


def test_summary_uptime(store):
    t = store.create_target("x", "http://x", 5)
    for i, ok in enumerate([True, True, False, True]):
        store.add_check(t["id"], 100 + i, ok, 200, 1)
    s = store.summaries(20)[0]
    assert s["checks"] == 4 and s["uptime_pct"] == 75.0 and s["last_ok"] is True


def test_data_survive_reopen(tmp_path):
    cfg = Config(db_driver="sqlite", sqlite_path=str(tmp_path / "p.db"))
    db.Store(cfg, 1).create_target("keep", "http://k", 5)
    assert db.Store(cfg, 1).list_targets()[0]["name"] == "keep"   # a new "process" sees the same file
