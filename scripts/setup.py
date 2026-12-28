"""一次性创建本机演示环境。重复运行不会覆盖已有口令或上传数据。"""

import os
import pathlib
import secrets

base = pathlib.Path(__file__).resolve().parents[1]
os.chdir(base)
for directory in ("data", "storage", "logs", "docker/lib", "screenshots"):
    pathlib.Path(directory).mkdir(exist_ok=True)


def token():
    return secrets.token_hex(24)


if not pathlib.Path(".env").exists():
    settings = {
        k: token()
        for k in (
            "PG_ADMIN",
            "CONTROL_PASSWORD",
            "TARGET_PASSWORD",
            "REDIS_PASSWORD",
            "VAULT_BOOT",
            "SIGNING_SEED",
            "CIPHER_SEED",
        )
    }
    settings.update(
        {
            f"INIT_{role.upper()}": secrets.token_urlsafe(12)
            for role in ("maker", "checker", "security", "operator", "auditor")
        }
    )
    pathlib.Path(".env").write_text(
        "".join(f"{k}={v}\n" for k, v in settings.items()) + "LLM_MODEL=qwen-plus\n", encoding="utf-8"
    )
for name, n in [("A", 10000), ("B", 100000), ("C", 1000)]:
    path = pathlib.Path("data") / f"{name}.csv"
    if not path.exists():
        with path.open("w", encoding="utf8", newline="") as f:
            f.write("event_id,latency_raw\n")
            for i in range(1, n + 1):
                bad = {"A": i % 50 == 0, "B": i > 1000, "C": i % 5 == 0}[name]
                f.write(f"{i},{'125ms' if bad else '125'}\n")
print("演示数据就绪。初始账号口令请在项目本地 .env 的 INIT_ 项查看。")
