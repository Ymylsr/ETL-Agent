import re

from langgraph.types import interrupt

from common.logging.logger import node_log
from harness.gate import MAPPING, TARGET, fingerprint, render, validate
from utils.lm.lm_utils import parse_intent


@node_log("解析需求")
def intent(state):
    obj, provider = parse_intent(state["question"])
    # 即使模型猜出了缺失值，也要求自然语言中出现对应依据，避免把追加误判为覆盖。
    for k, pattern in {
        "mode": r"替换|覆盖|快照|追加|snapshot|append",
        "unit": r"毫秒|秒|\bms\b",
        "key": "event_id",
        "maxRejectRate": r"%|百分之|0\.\d+",
    }.items():
        if not re.search(pattern, state["question"], re.I):
            obj[k] = None
    return {"intent": obj, "provider": provider, "repairs": []}


@node_log("参数澄清")
def clarify(state):
    obj = dict(state["intent"])
    labels = {"mode": "写入方式", "unit": "延迟单位", "key": "唯一键", "maxRejectRate": "拒绝率阈值"}
    missing = [v for k, v in labels.items() if not obj.get(k)]
    if missing:
        # 重入此节点时由 LangGraph 取回表单，前一节点不会重复请求大模型。
        result = interrupt(
            {
                "missing": missing,
                "message": "请确认" + "、".join(missing) + "，再生成方案。",
                "provider": state["provider"],
            }
        )
        obj.update(result)
    return {"intent": obj}


@node_log("编译与受限修复")
def compile_plan(state):
    obj = state["intent"]
    notes = []
    # 可修复生成格式，不能扩大运行预算或改变审批对象。
    if obj.get("mapping") != MAPPING:
        notes.append("第 1 轮 · 已按日志 Schema 补齐标准字段映射")
    rate = obj["maxRejectRate"]
    if isinstance(rate, str) and rate.endswith("%"):
        rate = float(rate[:-1]) / 100
        notes.append("第 2 轮 · 百分数转换为小数")
    src = state["source"]
    plan = dict(
        source=src["id"],
        file=src["profile"]["file"],
        profile=fingerprint(src["profile"]),
        target=TARGET,
        mode=obj["mode"],
        key=obj["key"],
        unit=obj["unit"],
        mapping=MAPPING,
        budget=dict(
            rows=150000, read=150000, bytes=52428800, seconds=300, amplification=1.05, reject=float(rate)
        ),
        quality={"rule": "0 至 600000 的十进制整数", "code": "E_LATENCY"},
        secretRef="secret/etl/ingest",
        schedule="manual",
        compiler="log-snapshot-v1",
        engine="Zeta 3.0.0",
    )
    config = render(plan)
    errors = validate(plan, config, src["profile"], state["policy"]["cap"])
    artifact = dict(
        plan=plan,
        hocon=config,
        policy=state["policy"],
        provider=state["provider"],
        repairs=notes,
        dag=["日志 CSV", "SeaTunnel", "质量校验", "影子表 / 隔离表", "原子发布"],
    )
    return {"artifact": artifact, "errors": errors, "repairs": notes}
