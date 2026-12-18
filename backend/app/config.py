import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", str(BASE_DIR / "uploads")))
SUBMISSIONS_DIR = UPLOADS_DIR / "submissions"
REFERENCES_DIR = UPLOADS_DIR / "references"
SAMPLES_DIR = UPLOADS_DIR / "samples"

for d in (DATA_DIR, UPLOADS_DIR, SUBMISSIONS_DIR, REFERENCES_DIR, SAMPLES_DIR):
    d.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'topshiriq.db'}")
JWT_SECRET = os.getenv("JWT_SECRET", "topshiriq-liquid-glass-secret-key-2026-change-in-prod")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
UPLOAD_CHUNK_SIZE = 256 * 1024  # 256 KB
