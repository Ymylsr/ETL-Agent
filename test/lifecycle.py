"""完整生命周期验收。在 CAB 已实跑通过的独立样例项目使用。"""

import time

import httpx

from common.config.settings import ROLES, env
from harness.security import uid
from test.acceptance import post, snapshot


def wait_for(check):
    for _ in range(40):
        result = check()
        if result:
            return result
        time.sleep(1)
    raise TimeoutError("未在预期时间内观察到目标状态")


def run():
    clients = {}
    for role in ROLES:
        client = httpx.Client(base_url="http://127.0.0.1:8028/api/", timeout=60)
        post(client, "login", dict(account=role, password=env["INIT_" + role.upper()]))
        clients[role] = client
    maker, op = clients["maker"], clients["operator"]

    def dashboard():
        return maker.get("dashboard").json()

    def state(rid):
        return op.get("runs/" + rid).json()["state"]

    def approve(pid):
        p = next(r for r in dashboard()["preparations"] if r["id"] == pid)
        url = "preparations/" + pid
        for role in ("checker", "security"):
            post(
                clients[role],
                url + "/decisions",
                dict(approved=True, reason="生命周期验收：核对目标与备份", fingerprint=p["fingerprint"]),
            )
        return post(op, url + "/commit", expected=202, headers={"Idempotency-Key": uid()})["id"]

    before = snapshot()
    assert before["n"] == 9800
    rid = next(
        r["id"] for r in dashboard()["runs"] if r["state"] == "succeeded" and r["plan"]["source"] == "A"
    )
    pid = post(op, "restore/" + rid)["id"]
    approve(pid)
    wait_for(lambda: state(rid) == "restored")
    print("restored", snapshot(), flush=True)
    assert snapshot()["n"] == 800
    post(op, "rotate")
    print("rotation OK", flush=True)
    w = post(
        maker,
        "workflows",
        dict(question="合成日志整表快照覆盖，event_id 唯一，毫秒，错误超过20%停止。", source="A"),
    )
    if w.get("prompt"):
        w = post(maker, "workflows/" + w["id"] + "/resume", dict(maxRejectRate=0.2))
    version = post(maker, "workflows/" + w["id"] + "/freeze")["id"]
    sid = post(maker, "schedules", dict(version=version, minutes=1440))["id"]
    pid = wait_for(lambda: next(s for s in dashboard()["schedules"] if s["id"] == sid)["last_prep"])
    post(maker, "schedules/" + sid + "/disable")
    print("schedule OK", flush=True)
    rid = approve(pid)
    wait_for(lambda: state(rid) == "running")
    post(op, "runs/" + rid + "/pause")
    wait_for(lambda: state(rid) == "paused")
    post(op, "runs/" + rid + "/resume")
    wait_for(lambda: state(rid) == "succeeded")
    assert snapshot() == before
    print("pause/resume + new publish OK", snapshot(), flush=True)
    print(post(clients["security"], "benchmarks")["summary"])
    for client in clients.values():
        post(client, "logout")


if __name__ == "__main__":
    run()
