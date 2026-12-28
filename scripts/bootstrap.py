"""管理员只在初始化使用。应用账号不能创建数据库或角色。"""

import secrets

import psycopg
from psycopg import sql

from common.config.settings import ROOT, env
from scripts.init_db import init
from utils.clients.db import db
from utils.clients.profile import vault_put


def bootstrap():
    secret = ROOT / "storage/ingest"
    if not secret.exists():
        secret.write_text(secrets.token_hex(24))
    with psycopg.connect(
        host="127.0.0.1",
        port=15432,
        user="postgres",
        dbname="postgres",
        password=env["PG_ADMIN"],
        autocommit=True,
    ) as c:
        for role, key in [
            ("etl_app", env["CONTROL_PASSWORD"]),
            ("etl_writer", env["TARGET_PASSWORD"]),
            ("etl_ingest", secret.read_text()),
        ]:
            if not c.execute("select 1 from pg_roles where rolname=%s", (role,)).fetchone():
                c.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(key)
                    )
                )
        for name, role in [("etl_control", "etl_app"), ("etl_demo", "etl_writer")]:
            if not c.execute("select 1 from pg_database where datname=%s", (name,)).fetchone():
                c.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(name), sql.Identifier(role)
                    )
                )
            c.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
            c.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(name), sql.Identifier(role)
                )
            )
        c.execute("GRANT CONNECT ON DATABASE etl_demo TO etl_ingest")
    init()
    with db(True) as c:
        c.execute("GRANT USAGE ON SCHEMA analytics TO etl_ingest")
    if (ROOT / "storage/vault-token").exists():
        vault_put("ingest", {"password": secret.read_text()})
    print("PostgreSQL ready")


if __name__ == "__main__":
    bootstrap()
