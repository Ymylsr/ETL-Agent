import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb as J

from common.config.settings import CONTROL, TARGET

__all__ = ["db", "one", "all_rows", "J"]


def db(target=False, **kwargs):
    """每个 with 块一笔事务。抛出异常由 psycopg 自动回滚。"""
    return psycopg.connect(
        TARGET if target else CONTROL, row_factory=dict_row, connect_timeout=4, **kwargs
    )


def one(c, sql, *params):
    return c.execute(sql, params).fetchone()


def all_rows(c, sql, *params):
    return c.execute(sql, params).fetchall()
