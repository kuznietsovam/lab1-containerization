import pytest

from uptimewatch import create_app
from uptimewatch.config import Config


@pytest.fixture()
def app(tmp_path):
    cfg = Config(db_driver="sqlite", sqlite_path=str(tmp_path / "t.db"), run_checker=False)
    return create_app(cfg)


@pytest.fixture()
def client(app):
    return app.test_client()
