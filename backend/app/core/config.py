import os


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


DATA_SOURCE = os.getenv("DATA_SOURCE", "mysql").strip().lower()
if DATA_SOURCE not in ("mysql", "excel"):
    raise RuntimeError(f"DATA_SOURCE must be 'mysql' or 'excel', got {DATA_SOURCE!r}")

ENABLE_EXCEL_UPLOAD = _bool("ENABLE_EXCEL_UPLOAD", False)

SOURCE_DB_HOST = os.getenv("SOURCE_DB_HOST", "")
SOURCE_DB_PORT = int(os.getenv("SOURCE_DB_PORT", "3306"))
SOURCE_DB_NAME = os.getenv("SOURCE_DB_NAME", "")
SOURCE_DB_USER = os.getenv("SOURCE_DB_USER", "")
SOURCE_DB_PASSWORD = os.getenv("SOURCE_DB_PASSWORD", "")
SOURCE_DB_SSL = _bool("SOURCE_DB_SSL", True)
SOURCE_DB_SSL_CA = os.getenv("SOURCE_DB_SSL_CA", "")

SOURCE_CACHE_TTL_SECONDS = int(os.getenv("SOURCE_CACHE_TTL_SECONDS", "300"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "3600"))

SOURCE_MAX_ROWS = int(os.getenv("SOURCE_MAX_ROWS", "2000000"))
SOURCE_QUERY_TIMEOUT_MS = int(os.getenv("SOURCE_QUERY_TIMEOUT_MS", "300000"))
SOURCE_FETCH_CHUNK = int(os.getenv("SOURCE_FETCH_CHUNK", "20000"))

STARTUP_RECENT_MONTHS = int(os.getenv("STARTUP_RECENT_MONTHS", "12"))