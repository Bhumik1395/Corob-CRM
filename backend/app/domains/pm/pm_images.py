import base64
from collections import OrderedDict
import io
import logging
import os
import re
import threading

from dbutils.pooled_db import PooledDB
import pymysql

log = logging.getLogger(__name__)

_IDENT = re.compile(r"^[A-Za-z0-9_]+$")
MAX_SIDE = 1400
_MAX_CACHE_BYTES = int(os.getenv("PM_IMG_CACHE_MAX_MB", "256")) * 1024 * 1024

MAX_IMAGES_PER_TICKET = int(os.getenv("PM_IMG_MAX_PER_TICKET", "20"))
_QUERY_TIMEOUT_MS = int(os.getenv("PM_IMG_QUERY_TIMEOUT_MS", "30000"))
DEFAULT_BATCH_SIZE = int(os.getenv("PM_IMG_BATCH_SIZE", "50"))

_img_pool: PooledDB | None = None
_pool_lock = threading.Lock()

_cache_lock = threading.Lock()
_img_cache: OrderedDict[str, list[str]] = OrderedDict()
_cache_bytes = 0


def _ident(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"Unsafe SQL identifier in env config: {name!r}")
    return f"`{name}`"


def _hint() -> str:
    return f"/*+ MAX_EXECUTION_TIME({_QUERY_TIMEOUT_MS}) */ "


def _is_configured() -> bool:
    return bool(
        os.getenv("PM_IMG_TABLE")
        and os.getenv("PM_IMG_TICKET_COL")
        and os.getenv("PM_IMG_BLOB_COL")
    )


def _get_img_pool() -> PooledDB:
    global _img_pool
    if _img_pool is None:
        with _pool_lock:
            if _img_pool is None:
                _img_pool = PooledDB(
                    creator=pymysql,
                    mincached=1,
                    maxcached=4,
                    maxconnections=8,
                    blocking=True,
                    host=os.getenv("PM_IMG_DB_HOST", "localhost"),
                    port=int(os.getenv("PM_IMG_DB_PORT", "3306")),
                    user=os.getenv("PM_IMG_DB_USER", ""),
                    password=os.getenv("PM_IMG_DB_PASSWORD", ""),
                    database=os.getenv("PM_IMG_DB_NAME", ""),
                    charset="utf8mb4",
                    cursorclass=pymysql.cursors.DictCursor,
                    connect_timeout=5,
                    read_timeout=30,
                )
    return _img_pool


def _to_data_uri(raw: bytes) -> str | None:
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(raw))
        img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        log.exception("Could not decode a ticket image")
        return None


def _entry_size(uris: list[str]) -> int:
    return sum(len(u) for u in uris)


def _cache_put(ticket_key: str, uris: list[str]) -> None:
    global _cache_bytes
    size = _entry_size(uris)
    if size > _MAX_CACHE_BYTES:
        return
    with _cache_lock:
        if ticket_key in _img_cache:
            _cache_bytes -= _entry_size(_img_cache.pop(ticket_key))
        while _img_cache and _cache_bytes + size > _MAX_CACHE_BYTES:
            _, evicted = _img_cache.popitem(last=False)
            _cache_bytes -= _entry_size(evicted)
        _img_cache[ticket_key] = uris
        _cache_bytes += size


def _cache_get(ticket_key: str) -> list[str] | None:
    with _cache_lock:
        uris = _img_cache.get(ticket_key)
        if uris is not None:
            _img_cache.move_to_end(ticket_key)
            return list(uris)
    return None


def clear_image_cache() -> None:
    global _cache_bytes
    with _cache_lock:
        _img_cache.clear()
        _cache_bytes = 0


def _batch_sql_windowed(table: str, ticket_col: str, blob_col: str,
                        order_col: str | None, marks: str) -> str:
    order = _ident(order_col) if order_col else _ident(ticket_col)
    inner = (
        f"SELECT {_ident(ticket_col)} AS ticket_id, {_ident(blob_col)} AS img, "
        f"ROW_NUMBER() OVER (PARTITION BY {_ident(ticket_col)} ORDER BY {order}) AS rn "
        f"FROM {_ident(table)} WHERE {_ident(ticket_col)} IN ({marks})"
    )
    return f"SELECT {_hint()}ticket_id, img FROM ({inner}) t WHERE rn <= %s"


def _batch_sql_plain(table: str, ticket_col: str, blob_col: str,
                     order_col: str | None, marks: str) -> str:
    sql = (
        f"SELECT {_hint()}{_ident(ticket_col)} AS ticket_id, {_ident(blob_col)} AS img "
        f"FROM {_ident(table)} WHERE {_ident(ticket_col)} IN ({marks})"
    )
    if order_col:
        sql += f" ORDER BY {_ident(ticket_col)}, {_ident(order_col)}"
    return sql


def _run_batch_query(table, ticket_col, blob_col, order_col, query_ids, limit_per_ticket):
    marks = ", ".join(["%s"] * len(query_ids))
    with _get_img_pool().connection() as conn:
        with conn.cursor() as cur:
            try:
                sql = _batch_sql_windowed(table, ticket_col, blob_col, order_col, marks)
                cur.execute(sql, (*query_ids, limit_per_ticket))
            except pymysql.err.ProgrammingError:
                log.warning("Window functions unavailable; using plain PM image query")
                sql = _batch_sql_plain(table, ticket_col, blob_col, order_col, marks)
                cur.execute(sql, tuple(query_ids))
            return cur.fetchall()


def preload_ticket_images(
    ticket_nos: list[str],
    limit_per_ticket: int = 8,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict:
    if not _is_configured():
        log.info("PM image DB not configured; skipping PM image preload")
        return {"configured": False, "tickets_requested": 0, "tickets_cached": 0, "images_cached": 0}

    limit_per_ticket = max(1, min(int(limit_per_ticket), MAX_IMAGES_PER_TICKET))
    batch_size = max(1, int(batch_size))

    table = os.environ["PM_IMG_TABLE"]
    ticket_col = os.environ["PM_IMG_TICKET_COL"]
    blob_col = os.environ["PM_IMG_BLOB_COL"]
    order_col = os.getenv("PM_IMG_ORDER_COL")

    unique_raw: list[str] = []
    seen_raw: set[str] = set()
    for t in ticket_nos:
        s = str(t or "").strip()
        if s and s not in seen_raw:
            seen_raw.add(s)
            unique_raw.append(s)

    if not unique_raw:
        return {"configured": True, "tickets_requested": 0, "tickets_cached": 0, "images_cached": 0}

    tickets_cached = 0
    images_cached = 0

    for i in range(0, len(unique_raw), batch_size):
        batch = unique_raw[i:i + batch_size]
        lookup_map: dict[str, str] = {}
        query_ids: list[str] = []
        for raw_id in batch:
            alt_id = raw_id.replace("/", "_")
            lookup_map[raw_id] = raw_id
            lookup_map[alt_id] = raw_id
            query_ids.append(raw_id)
            if alt_id != raw_id:
                query_ids.append(alt_id)

        rows = _run_batch_query(table, ticket_col, blob_col, order_col, query_ids, limit_per_ticket)

        grouped: dict[str, list[str]] = {raw_id: [] for raw_id in batch}
        for r in rows:
            canon = lookup_map.get(str(r.get("ticket_id", "")).strip())
            if not canon or len(grouped[canon]) >= limit_per_ticket:
                continue
            blob = r.get("img")
            if isinstance(blob, (bytes, bytearray)) and blob:
                uri = _to_data_uri(bytes(blob))
                if uri:
                    grouped[canon].append(uri)

        for raw_id, uris in grouped.items():
            _cache_put(raw_id, uris)
            tickets_cached += 1
            images_cached += len(uris)

    return {
        "configured": True,
        "tickets_requested": len(unique_raw),
        "tickets_cached": tickets_cached,
        "images_cached": images_cached,
    }


def fetch_ticket_images(ticket_no: str, limit: int = 8) -> tuple[list[str], str | None]:
    limit = max(1, min(int(limit), MAX_IMAGES_PER_TICKET))
    raw_id = ticket_no.strip()
    cached = _cache_get(raw_id)
    if cached is not None:
        uris = cached[:limit]
        return uris, (None if uris else "No images were uploaded for this ticket.")

    if not _is_configured():
        return [], "Image database is not configured."

    table = os.environ["PM_IMG_TABLE"]
    ticket_col = os.environ["PM_IMG_TICKET_COL"]
    blob_col = os.environ["PM_IMG_BLOB_COL"]

    try:
        order_col = os.getenv("PM_IMG_ORDER_COL")
        sql = (
            f"SELECT {_hint()}{_ident(blob_col)} AS img FROM {_ident(table)} "
            f"WHERE {_ident(ticket_col)} IN (%s, %s)"
        )
        if order_col:
            sql += f" ORDER BY {_ident(order_col)}"
        sql += " LIMIT %s"

        alt_id = raw_id.replace("/", "_")
        with _get_img_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (raw_id, alt_id, limit))
                rows = cur.fetchall()
    except Exception:
        log.exception("Image database lookup failed for ticket %s", ticket_no)
        return [], "Images could not be loaded right now."

    uris = []
    for r in rows:
        blob = r.get("img")
        if isinstance(blob, (bytes, bytearray)) and blob:
            uri = _to_data_uri(bytes(blob))
            if uri:
                uris.append(uri)
    _cache_put(raw_id, uris)
    return uris, (None if uris else "No images were uploaded for this ticket.")
