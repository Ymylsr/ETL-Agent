"""签发、验签、单次消费和审计。密钥由本机初始化脚本生成，私钥不出服务端。"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException

from common.config.settings import env
from utils.clients.db import J, all_rows, one

key = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(env["SIGNING_SEED"].encode()).digest())


def uid():
    return secrets.token_hex(12)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sign(value):
    return base64.b64encode(key.sign(canonical(value))).decode()


def verify(value, sig):
    try:
        key.public_key().verify(base64.b64decode(sig), canonical(value))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def require(condition, msg="无权执行该操作", status=403):
    if not condition:
        raise HTTPException(status, msg)


def password(raw, salt=None):
    salt = salt or os.urandom(16).hex()
    return salt + ":" + hashlib.scrypt(raw.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def matches(raw, encoded):
    return hmac.compare_digest(password(raw, encoded.split(":")[0]), encoded)


def issue(binding):
    now = int(time.time())
    claims = dict(binding, jti=uid(), iat=now, exp=now + 300)
    return claims, sign(claims)


def consume(c, cap, binding):
    """与创建运行记录共用连接，任何一步失败都不留下已消费的孤立令牌。"""
    claims, sig = cap
    require(
        verify(claims, sig) and all(claims.get(k) == v for k, v in binding.items()), "授权签名或范围无效"
    )
    require(claims["iat"] <= time.time() < claims["exp"] <= claims["iat"] + 300, "授权已过期")
    require(
        one(
            c,
            "INSERT INTO capability_use(jti) VALUES(%s) ON CONFLICT DO NOTHING RETURNING jti",
            claims["jti"],
        ),
        "授权已使用",
        409,
    )


def audit(c, project, actor, kind, **details):
    """同项目串行追加，避免并发审批分叉。每条记录都签名，外部审计可导出校验。"""
    c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("ledger:" + project,))
    last = one(c, "SELECT digest FROM events WHERE project=%s ORDER BY seq DESC LIMIT 1", project)
    fact = dict(
        project=project,
        actor=actor,
        kind=kind,
        details=details,
        stamp=datetime.now(timezone.utc).isoformat(),
        prev=last["digest"] if last else "0" * 64,
    )
    digest = sha(fact)
    c.execute(
        "INSERT INTO events(project,actor,kind,details,stamp,prev,digest,signature) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
        (project, actor, kind, J(details), fact["stamp"], fact["prev"], digest, sign(digest)),
    )


def evidence(c, project):
    rows = all_rows(c, "SELECT * FROM events WHERE project=%s ORDER BY seq", project)
    prev = "0" * 64
    for row in rows:
        fact = {k: row[k] for k in ("project", "actor", "kind", "details", "stamp", "prev")}
        row["verified"] = (
            row["prev"] == prev
            and sha(fact) == row["digest"]
            and verify(row["digest"], row["signature"])
        )
        prev = row["digest"]
    return rows[::-1]
