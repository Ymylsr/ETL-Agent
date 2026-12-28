"""仅用于本机开发的 Vault KV 恢复副本。密文文件不进入源码交付。"""

import base64
import hashlib
import json
import re

from cryptography.fernet import Fernet

from common.config.settings import ROOT, env


def provider():
    material = hashlib.sha256(env["CIPHER_SEED"].encode()).digest()
    return Fernet(base64.urlsafe_b64encode(material))


def backup(reference, values):
    if not re.fullmatch("[0-9a-f]{24}", reference):
        raise ValueError("无效引用")
    dest = ROOT / "storage" / f"{reference}.sealed"
    dest.write_bytes(provider().encrypt(json.dumps(values).encode()))


def restore_all():
    from utils.clients.profile import vault_put

    for file in (ROOT / "storage").glob("*.sealed"):
        config = json.loads(provider().decrypt(file.read_bytes()))
        vault_put(file.stem, config, backup_copy=False)
