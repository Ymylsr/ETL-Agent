"""受管探查。数据库只执行固定 SELECT，远程地址必须在管理员配置的清单内。"""

import csv
import hashlib
import io
import json
import re
from contextlib import closing
from pathlib import Path

import httpx

from common.config.settings import DATA, VAULT, env
from harness.security import require
from utils.clients.db import db


def describe(keys, rows, count=None, types=None):
    # 默认对所有样本值打码。只对课程公开的两个日志字段放行数字。
    keys = list(map(str, keys))

    def mask(k, v):
        if k in ("event_id", "latency_raw", "latency_ms") and re.fullmatch(r"\d{1,7}(ms)?", str(v)):
            return str(v)
        return "***" if v is not None else None

    return dict(
        fields=keys,
        types=types or ["string"] * len(keys),
        rows=count,
        samples=[{k: mask(k, v) for k, v in zip(keys, row)} for row in rows[:3]],
    )


def file_profile(name):
    path = DATA / Path(name).name
    require(path.is_file() and path.stat().st_size <= 32 * 1024**2, "文件不存在或超出 32 MiB", 422)
    content = path.read_bytes()
    ext = path.suffix.lower()
    if ext == ".csv":
        reader = csv.reader(io.StringIO(content.decode("utf-8-sig")), strict=True)
        columns = next(reader)
        sample = []
        n = 0
        for row in reader:
            require(len(row) == len(columns), "CSV 列数不一致", 422)
            n += 1
            if n <= 3:
                sample.append(row)
        result = describe(columns, sample, n)
    elif ext == ".xlsx":
        import zipfile

        from openpyxl import load_workbook

        with zipfile.ZipFile(path) as z:
            require(sum(x.file_size for x in z.infolist()) < 64 * 1024**2, "工作簿解压后过大", 422)
        with closing(load_workbook(path, read_only=True, data_only=True)) as book:
            sheet = book.active
            rows = sheet.iter_rows(values_only=True)
            result = describe(next(rows), [next(rows, []) for _ in range(3)], (sheet.max_row or 1) - 1)
    elif ext == ".parquet":
        import pyarrow.parquet as pq

        pf = pq.ParquetFile(path)
        batch = next(pf.iter_batches(batch_size=3), None)
        result = describe(
            pf.schema_arrow.names,
            [r.values() for r in batch.to_pylist()] if batch else [],
            pf.metadata.num_rows,
            [str(f.type) for f in pf.schema_arrow],
        )
    else:
        result = json_profile(json.loads(content))
    require(
        result["fields"]
        and len(set(result["fields"])) == len(result["fields"])
        and len(result["fields"]) <= 250,
        "列名为空、重复或过多",
        422,
    )
    return dict(result, file=path.name, sha=hashlib.sha256(content).hexdigest(), bytes=len(content))


def json_profile(data):
    require(isinstance(data, list) and data and isinstance(data[0], dict), "需要非空 JSON 对象数组", 422)
    keys = list(data[0])
    return describe(keys, [[r.get(k) for k in keys] for r in data[:3]], len(data))


def vault_put(reference, config, backup_copy=True):
    # 只把随机引用 ID 存到控制库。应用使用独立 Vault policy，不接收根令牌。
    token = (DATA.parent / "storage/vault-token").read_text().strip()
    result = httpx.post(
        f"{VAULT}/v1/secret/data/etl/{reference}",
        json={"data": config},
        headers={"X-Vault-Token": token},
        timeout=6,
    )
    result.raise_for_status()
    if reference != "ingest" and backup_copy:
        from utils.clients.secret_provider import backup

        backup(reference, config)
    return result.json()["data"]["version"]


def probe(kind, p):
    if kind == "demo_pg":
        with db(True) as c:
            c.execute("SET TRANSACTION READ ONLY")
            rows = c.execute("SELECT * FROM analytics.logs_day LIMIT 3").fetchall()
            return describe(
                ["event_id", "latency_ms"],
                [r.values() for r in rows],
                c.execute("select count(*) n from analytics.logs_day").fetchone()["n"],
                ["bigint", "integer"],
            )
    host = p.get("host", "")
    require(
        host
        and host in env.get("PROFILE_HOSTS", "127.0.0.1,localhost").split(",")
        and re.fullmatch("[a-zA-Z0-9.-]+", host),
        "主机不在 PROFILE_HOSTS 名单",
    )
    port = int(p["port"])
    if kind == "rest":
        require(str(p["path"]).startswith("/"), "需要以 / 开头的资源路径", 422)
        with httpx.stream(
            "GET", f"https://{host}:{port}{p['path']}", timeout=5, follow_redirects=False
        ) as resp:
            resp.raise_for_status()
            buf = bytearray()
            for part in resp.iter_bytes():
                buf.extend(part)
                require(len(buf) < 1024**2, "响应过大", 422)
            return json_profile(json.loads(buf))
    if kind in ("minio", "s3"):
        from minio import Minio

        client = Minio(f"{host}:{port}", access_key=p["user"], secret_key=p["password"], secure=True)
        stat = client.stat_object(p["database"], p["table"])
        require(stat.size <= 1024**2, "仅探查 1MiB 内样例", 422)
        with closing(client.get_object(p["database"], p["table"])) as obj:
            body = obj.read()
            if p["table"].endswith(".json"):
                return json_profile(json.loads(body))
            r = csv.reader(io.StringIO(body.decode("utf-8-sig")))
            return describe(next(r), [next(r, []) for _ in range(3)])
    table = p["table"]
    require(re.fullmatch(r"[A-Za-z_]\w{0,62}", table), "表名不合法", 422)
    args = dict(host=host, port=port, user=p["user"], password=p["password"])
    sql = f"SELECT * FROM {table} LIMIT 3"
    if kind == "clickhouse":
        import clickhouse_connect

        with closing(
            clickhouse_connect.get_client(
                host=host,
                port=port,
                username=p["user"],
                password=p["password"],
                database=p["database"],
                connect_timeout=4,
            )
        ) as conn:
            r = conn.query(sql)
            return describe(r.column_names, r.result_rows, types=[t.name for t in r.column_types])
    if kind == "oracle":
        import oracledb

        conn = oracledb.connect(**args, service_name=p["database"], tcp_connect_timeout=4)
        sql = f"SELECT * FROM {table} FETCH FIRST 3 ROWS ONLY"
    elif kind == "postgres":
        import psycopg

        conn = psycopg.connect(
            **args,
            dbname=p["database"],
            connect_timeout=4,
            options="-c default_transaction_read_only=on -c statement_timeout=5000",
        )
    else:
        import pymysql

        require(kind in ("mysql", "doris"), "未知连接器", 422)
        conn = pymysql.connect(**args, database=p["database"], connect_timeout=4, read_timeout=6)
    with closing(conn), conn.cursor() as cursor:
        cursor.execute(sql)
        return describe(
            [col[0] for col in cursor.description],
            cursor.fetchmany(3),
            types=[str(col[1]) for col in cursor.description],
        )
