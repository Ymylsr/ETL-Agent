"""创建可选样例库口令，不接触用户原有 MySQL 实例。"""

import secrets

from common.config.settings import ROOT, env

with (ROOT / ".env").open("a") as f:
    for key in ("SAMPLE_ADMIN", "SAMPLE_READER"):
        if not env.get(key):
            f.write(key + "=" + secrets.token_hex(20) + "\n")
