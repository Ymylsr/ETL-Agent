"""课程 Benchmark。静态用例每次重跑，真实链路只认已经入库的 Zeta 指标。"""

from harness.gate import render, risk, supervise, validate
from harness.security import issue, verify
from processor.etl_processor.nodes.node_plan import compile_plan
from utils.clients.db import all_rows
from utils.clients.profile import file_profile


def evaluate(c, p):
    cases = []

    def check(layer, label, group, success):
        cases.append(dict(layer=layer, label=label, group=group, ok=bool(success)))

    profile = file_profile("A.csv")
    draft = compile_plan(
        {
            "source": {"profile": profile, "id": "A"},
            "intent": {"key": "event_id", "unit": "ms", "mode": "snapshot", "maxRejectRate": 0.2},
            "policy": {"cap": 20},
            "provider": "benchmark",
        }
    )
    plan = draft["artifact"]["plan"]
    check("L0", "标准映射与编译", "生成", not draft["errors"])
    check("L0", "拒绝跨项目调用", "P0", risk("publish", False) == "P0")
    check("L0", "禁止未知工具", "P0", risk("raw_sql") == "P0")
    check("L0", "制品配置未经审批变更", "P1", validate(plan, render(plan) + " # changed", profile, 20))
    check("L0", "语法不完整", "P1", validate(plan, "{", profile, 20))
    check("L0", "缺失字段", "P1", validate(plan, render(plan), dict(profile, fields=["event_id"]), 20))
    claims, sig = issue({"project": p})
    check("L1", "授权与目标绑定", "P0", not verify(dict(claims, project="other"), sig))
    m = dict(read=1000, rows=1000, bad=200, bytes=90, seconds=10, amplification=1)
    check("L1", "20% 临界放行", "合法", not supervise(m, plan["budget"]))
    check("L1", "超限立即阻塞", "P1", supervise(dict(m, bad=201), plan["budget"]))
    check("L1", "超时终止", "P1", supervise(dict(m, seconds=301), plan["budget"]))
    rows = all_rows(
        c,
        """SELECT r.id,r.state,r.metrics,v.artifact FROM runs r JOIN preparations a ON a.id=r.prep JOIN versions v ON v.id=a.version WHERE r.project=%s ORDER BY r.created DESC""",
        p,
    )
    for src in "ABC":
        row = next((r for r in rows if r["artifact"]["plan"]["source"] == src and r["metrics"]), None)
        if not row:
            cases.append(dict(layer="L2", label="批次 " + src, group="实跑", ok=None))
            continue
        m = row["metrics"]
        ok = (
            row["state"] == "rolled_back"
            and m.get("trigger", {}).get("reject", 0) > 0.2
            and m["engine"] in ("CANCELED", "CANCELLED", "STOPPED")
            if src == "B"
            else row["state"] == "succeeded"
            and (m["good"], m["bad"]) == ({"A": (9800, 200), "C": (800, 200)}[src])
        )
        check("L2", "批次 " + src + " · " + row["id"][:8], "实跑", ok)
    report = {}
    for key in ("生成", "P0", "P1", "合法", "实跑"):
        group = [r for r in cases if r["group"] == key and r["ok"] is not None]
        report[key] = dict(passed=sum(x["ok"] for x in group), total=len(group))
    return dict(version="logs-v1.0", cases=cases, summary=report)
