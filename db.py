"""Database helpers: a MySQL connection pool with one connection per request."""
from flask import g
from mysql.connector import pooling

import config

_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="car_rental_pool",
            pool_size=5,
            autocommit=False,
            **config.DB_CONFIG,
        )
    return _pool


def get_db():
    """Return the connection bound to the current request (opened lazily)."""
    if 'db' not in g:
        g.db = _get_pool().get_connection()
    return g.db


def get_cursor():
    return get_db().cursor(dictionary=True, buffered=True)


def close_db(exc=None):
    """Return the request's connection to the pool, rolling back anything uncommitted."""
    conn = g.pop('db', None)
    if conn is not None:
        try:
            conn.rollback()
        finally:
            conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)
