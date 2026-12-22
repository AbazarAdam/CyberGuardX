"""Runtime settings. Every value can be overridden with an environment variable."""
import os
from pathlib import Path

VERSION = "5.0.0"
ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT / "frontend"
USER_AGENT = f"CyberGuardX/{VERSION} (+https://github.com/AbazarAdam/CyberGuardX)"


def db_path() -> Path:
    return Path(os.getenv("CGX_DB_PATH") or ROOT / "data" / "cyberguardx.db")


def allowed_hosts() -> list[str]:
    raw = os.getenv("CGX_ALLOWED_HOSTS", "127.0.0.1,localhost")
    return [h.strip() for h in raw.split(",") if h.strip()]


def scan_limit() -> int:
    """Website scans allowed per client in a 10 minute window."""
    return int(os.getenv("CGX_SCAN_LIMIT", "10"))


def hibp_api_key() -> str:
    return os.getenv("HIBP_API_KEY", "").strip()


def docs_enabled() -> bool:
    return os.getenv("CGX_ENABLE_DOCS", "") == "1"
