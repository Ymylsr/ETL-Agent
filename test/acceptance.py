"""真实演示环境测试，写入 etl_demo，禁止指向生产库。运行 python -m test.acceptance。"""

import json
import sys
import time

import httpx

from common.config.settings import ROLES, ROOT, env
from harness.security import uid
from utils.clients.db import db, one


def post(client, url, body=None, expected=200, **opts):
    r = client.post(url, json=body or {}, **opts)
    assert r.status_code == expected, (url, r.status_code, r.text[:220])
    return r.json()


def snapshot():
    with db(True) as c:
        return one(
            c,
            "SELECT count(*) n,md5(string_agg(event_id::text||':'||latency_ms::text,',' ORDER BY event_id)) checksum FROM analytics.logs_day",
        )


def run(c, code):
    maker, operator = c["maker"], c["operator"]
    before = snapshot()
    q = (
        "将合成访问日志写到分析库，错误率超过 20% 停止。"
        if code == "C"
        else "将本批次合成 CSV 访问日志导入分析库，按 event_id 唯一，延迟单位毫秒，整表快照替换，错误率超过20%停止。"
    )
    w = post(maker, "workflows", dict(source=code, question=q))
    if "prompt" in w:
        print("interrupt", w["prompt"], flush=True)
        w = post(maker, "workflows/" + w["id"] + "/resume", {"maxRejectRate": 0.2})
    print("provider", w["artifact"]["provider"], "errors", w["errors"], flush=True)
    assert not w["errors"]
    version = post(maker, "workflows/" + w["id"] + "/freeze")["id"]
    post(maker, "preparations", dict(version=version, checker="maker"), 403)
    pid = post(maker, "preparations", dict(version=version))["id"]
    p = next(p for p in maker.get("dashboard").json()["preparations"] if p["id"] == pid)
    url = "preparations/" + pid
    review = dict(approved=True, reason="核对日志映射和运行预算", fingerprint=p["fingerprint"])
    post(maker, url + "/decisions", review, 403)
    post(c["checker"], url + "/decisions", review)
    headers = {"Idempotency-Key": uid()}
    post(operator, url + "/commit", expected=409, headers=headers)
    post(c["security"], url + "/decisions", review)
    rid = post(operator, url + "/commit", expected=202, headers=headers)["id"]
    assert post(operator, url + "/commit", expected=202, headers=headers)["id"] == rid
    post(operator, url + "/commit", expected=409, headers={"Idempotency-Key": uid()})
    report = "runs/" + rid
    last = None
    for i in range(120):
        time.sleep(1)
        r = operator.get(report).json()
        if last != r["state"]:
            last = r["state"]
            print(code, rid, last, r["diagnosis"], r["metrics"].get("rows"), flush=True)
        if last == "stopped" and code == "B":
            post(operator, report + "/rollback")
        if last in ("failed", "succeeded", "rolled_back"):
            break
    assert all(e["verified"] for e in r["evidence"])
    after = snapshot()
    out = dict(
        code=code, rid=rid, job=r["job"], state=last, metrics=r["metrics"], before=before, after=after
    )
    print(out, flush=True)
    (ROOT / "doc").mkdir(exist_ok=True)
    (ROOT / "doc" / f"acceptance-{code}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    if code == "B":
        assert last == "rolled_back" and before == after and r["metrics"]["trigger"]["reject"] > 0.2
        assert r["metrics"]["engine"] in ("CANCELED", "CANCELLED", "STOPPED")
    else:
        assert (
            last == "succeeded"
            and (after["n"], r["metrics"]["bad"]) == {"A": (9800, 200), "C": (800, 200)}[code]
        )


def main(codes="CAB"):
    clients = {}
    for role in ROLES:
        client = httpx.Client(base_url="http://127.0.0.1:8028/api/", timeout=80)
        post(client, "login", dict(account=role, password=env["INIT_" + role.upper()]))
        clients[role] = client
    for code in codes:
        run(clients, code)
    events = clients["auditor"].get("events").json()
    assert events and all(e["verified"] for e in events)
    print(post(clients["security"], "benchmarks")["summary"])
    for c in clients.values():
        post(c, "logout")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "CAB")
