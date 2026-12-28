"""公共配置只加载一次，敏感值不写日志、不返回浏览器。"""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
env = os.environ
CONTROL = env.get(
    "CONTROL_DSN", f"postgresql://etl_app:{env['CONTROL_PASSWORD']}@127.0.0.1:15432/etl_control"
)
TARGET = env.get(
    "TARGET_DSN", f"postgresql://etl_writer:{env['TARGET_PASSWORD']}@127.0.0.1:15432/etl_demo"
)
BROKER = env.get("BROKER_URL", f"redis://:{env['REDIS_PASSWORD']}@127.0.0.1:16379/0")
ZETA = env.get("ZETA_URL", "http://127.0.0.1:18080")
VAULT = env.get("VAULT_ADDR", "http://127.0.0.1:18200")
ROLES = {
    "maker": "数据工程师",
    "checker": "数据审批人",
    "security": "安全审批人",
    "operator": "系统操作员",
    "auditor": "审计人员",
}
DATA = ROOT / "data"
