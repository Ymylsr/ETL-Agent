"""只在本地初始化时使用开发 Vault 管理凭据，应用仅能读写独立项目路径。"""

import httpx

from common.config.settings import ROOT, VAULT, env
from utils.clients.secret_provider import restore_all

with httpx.Client(base_url=VAULT + "/v1/", headers={"X-Vault-Token": env["VAULT_BOOT"]}) as c:
    c.put(
        "sys/policies/acl/etl-local",
        json={"policy": 'path "secret/data/etl/*" { capabilities = ["create","read","update"] }'},
    ).raise_for_status()
    r = c.post(
        "auth/token/create", json={"policies": ["etl-local"], "ttl": "24h", "no_default_policy": True}
    )
    r.raise_for_status()
    (ROOT / "storage/vault-token").write_text(r.json()["auth"]["client_token"])
restore_all()
print("Vault KV v2 ready")
