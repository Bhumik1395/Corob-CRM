import os
from dbutils.pooled_db import PooledDB
import pymysql

import threading
from contextlib import contextmanager

from app.core import config

_pool: PooledDB | None = None

_source_pool: PooledDB | None = None
_source_lock = threading.Lock()

def get_pool() -> PooledDB:
    global _pool
    if _pool is None:
        ssl_kwargs = {}
        if os.getenv("MYSQL_SSL", "").lower() in ("1", "true", "yes"):
            ca = os.getenv("MYSQL_SSL_CA")
            if not ca:
                raise RuntimeError("MYSQL_SSL is on but MYSQL_SSL_CA is not set: refusing an unverified TLS connection")
            ssl_kwargs["ssl"] = {"ca": ca}

        _pool = PooledDB(
            creator=pymysql,
            maxconnections=int(os.getenv("MYSQL_POOL_SIZE", "10")),
            mincached=2,
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "corob"),
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE", "corob_service"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
            connect_timeout=10,
            **ssl_kwargs,
        )
    return _pool

def get_source_pool() -> PooledDB:
    global _source_pool
    if _source_pool is None:
        with _source_lock:
            if _source_pool is None:
                ssl = None
                if config.SOURCE_DB_SSL:
                    if not config.SOURCE_DB_SSL_CA:
                        raise RuntimeError("SOURCE_DB_SSL=true requires SOURCE_DB_SSL_CA")
                    ssl = {"ca": config.SOURCE_DB_SSL_CA}
                _source_pool = PooledDB(
                    creator=pymysql,
                    mincached=1,
                    maxcached=4,
                    maxconnections=8,
                    blocking=True,
                    host=config.SOURCE_DB_HOST,
                    port=config.SOURCE_DB_PORT,
                    user=config.SOURCE_DB_USER,
                    password=config.SOURCE_DB_PASSWORD,
                    database=config.SOURCE_DB_NAME,
                    charset="utf8mb4",
                    cursorclass=pymysql.cursors.DictCursor,
                    ssl=ssl,
                    connect_timeout=10,
                    read_timeout=60,
                    autocommit=True,
                    setsession=["SET SESSION TRANSACTION READ ONLY"],
                )
    return _source_pool


def get_connection():
    return get_pool().connection()

@contextmanager
def get_source_connection():
    conn = get_source_pool().connection()
    try:
        yield conn
    finally:
        conn.close()

def _get_sqlalchemy_components():
    from app.domains._adapters import engine as _engine, SessionLocal as _SessionLocal
    return _engine, _SessionLocal


def __getattr__(name: str):
    if name in ('engine', 'SessionLocal'):
        eng, sess = _get_sqlalchemy_components()
        globals()['engine'] = eng
        globals()['SessionLocal'] = sess
        return globals()[name]
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
