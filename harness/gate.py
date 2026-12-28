"""模型不能构造任意 SQL。编译器只接受公开的快照模板，校验后再冻结。"""

import re

from pyhocon import ConfigFactory

from harness.security import sha

MAPPING = {"event_id": "event_id", "latency_raw": "latency_ms"}
TARGET = "analytics.logs_day"


def risk(tool, allowed=True, sensitive=False):
    if not allowed or tool not in ("profile", "publish", "rollback", "stage", "stop", "pause", "resume"):
        return "P0"
    if sensitive or tool in ("publish", "rollback"):
        return "P1"
    return "P3" if tool == "profile" else "P2"


def render(plan):
    # HOCON 模板只允许插入受管 CSV 文件名，其他占位符由 Worker 在内存中填充。
    return """env {
  parallelism = 1
  job.mode = "BATCH"
}
source {
  LocalFile {
    path = "/data/input/__FILE__"
    file_format_type = "csv"
    skip_header_row_number = 1
    field_delimiter = ","
    schema {
      fields {
        event_id = "bigint"
        latency_raw = "string"
      }
    }
  }
}
sink {
  Jdbc {
    driver = "org.postgresql.Driver"
    url = "jdbc:postgresql://postgres:5432/etl_demo"
    user = "etl_ingest"
    password = "__SECRET_INGEST__"
    query = "INSERT INTO analytics.input___RUN__ (event_id,latency_raw) VALUES (?,?)"
    batch_size = 100
    max_retries = 0
  }
}""".replace("__FILE__", plan["file"])


def validate(plan, hocon, profile, cap):
    errors = []
    try:
        ConfigFactory.parse_string(hocon, resolve=False)
    except Exception:
        return ["HOCON 语法错误"]
    if profile["fields"] != list(MAPPING) or plan["mapping"] != MAPPING:
        errors.append("Schema 或字段映射不匹配")
    if (
        plan["target"] != TARGET
        or plan["mode"] != "snapshot"
        or plan["key"] != "event_id"
        or plan["unit"] != "ms"
    ):
        errors.append("课程管道只允许 event_id 唯一、毫秒、整表快照")
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.csv", plan["file"]) or plan["file"] != profile["file"]:
        errors.append("未授权输入")
    if not 0 < plan["budget"]["reject"] <= cap / 100:
        errors.append("拒绝率超出安全策略上限")
    if hocon != render(plan):
        errors.append("插件、目标或命令与受管模板不一致")
    if not 0 < profile["rows"] <= plan["budget"]["rows"]:
        errors.append("输入为空或行数超限")
    return errors


def supervise(m, b):
    # 恰好等于阈值允许继续。按已分类行数计算，不能用文件总行数稀释早期错误。
    if m["bad"] > m["rows"] * b["reject"] + 1e-9:
        return "E_LATENCY · 非整数或超范围延迟比例超限，请检查上游是否增加了 ms 单位"
    for k, name in [
        ("read", "读取行数"),
        ("bytes", "写入字节"),
        ("seconds", "执行时长"),
        ("amplification", "输出放大比"),
    ]:
        if m[k] > b.get(k, b["rows"]):
            return name + "超限"
    return ""


def fingerprint(profile):
    return sha({k: profile[k] for k in ("sha", "fields", "rows", "file")})
