import os
import tempfile
from pathlib import Path

import pytest

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="vp_pytest_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_ROOT / 'test.db').as_posix()}"

from app.config import get_settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.ml.categorizer import categorizer_service  # noqa: E402

settings = get_settings()
settings.UPLOAD_DIR = _TMP_ROOT / "uploads"
settings.BACKUP_DIR = _TMP_ROOT / "backups"
settings.DATA_DIR = _TMP_ROOT / "data"
settings.ML_ARTIFACT_DIR = _TMP_ROOT / "ml_artifacts"
for _d in (settings.UPLOAD_DIR, settings.BACKUP_DIR, settings.DATA_DIR, settings.ML_ARTIFACT_DIR):
    _d.mkdir(parents=True, exist_ok=True)
categorizer_service.global_path = settings.ML_ARTIFACT_DIR / "categorizer_global.joblib"


@pytest.fixture(scope="session", autouse=True)
def init_test_env():
    Base.metadata.create_all(bind=engine)
    if not categorizer_service.global_path.exists():
        categorizer_service.train()
    yield


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
