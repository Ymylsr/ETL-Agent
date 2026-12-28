"""Beat 定时唤醒调度器。Worker 每轮只推进一个阶段，长作业由 Zeta 异步处理。"""

from datetime import datetime, timezone

import httpx
from celery import Celery
from redis import Redis

from common.config.settings import BROKER
from common.logging.logger import logger
from harness.gate import supervise
from harness.security import audit, require, verify
from processor.approval_processor.service import check_version
from processor.execution_processor import target
from utils.clients import zeta
from utils.clients.db import J, all_rows, db, one

app = Celery("etl", broker=BROKER)
app.conf.update(
    task_default_queue="etl.local",
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_ignore_result=True,
    accept_content=["json"],
    task_serializer="json",
    broker_transport_options={"visibility_timeout": 90},
    beat_schedule={"poll": {"task": "etl.tick", "schedule": 1.0, "options": {"expires": 5}}},
)
cache = Redis.from_url(BROKER)


def transition(c, r, state, msg=""):
    terminal = state in ("failed", "succeeded", "stopped", "rolled_back")
    c.execute(
        """UPDATE runs SET state=%s,diagnosis=%s,ended=CASE WHEN %s THEN now() ELSE ended END WHERE id=%s""",
        (state, msg, terminal, r["id"]),
    )
    audit(c, r["project"], "worker", state, run=r["id"], job=r["job"], reason=msg)
    logger.info("运行 {} → {}", r["id"], state)


def job_row(c, rid):
    return one(
        c,
        """SELECT r.*,v.artifact,v.sha FROM runs r JOIN preparations p ON p.id=r.prep
         JOIN versions v ON v.id=p.version WHERE r.id=%s FOR UPDATE OF r""",
        rid,
    )


@app.task(name="etl.deliver", acks_late=True)
def deliver(cid):
    """Outbox 可能重复投递。抢占记录后先提交 submitting，再请求外部引擎，超时只对账。"""
    with db() as c:
        cmd = one(c, "SELECT * FROM outbox WHERE id=%s FOR UPDATE", cid)
        if not cmd or cmd["consumed"]:
            return
        rid = cmd["run"]
        require(verify([cid, rid, cmd["action"]], cmd["signature"]))
        r = job_row(c, rid)
        c.execute("UPDATE outbox SET consumed=now() WHERE id=%s", (cid,))
        if cmd["action"] == "restore" and r["state"] == "restoring":
            success = target.restore(rid)
            c.execute(
                "UPDATE restores SET state=%s WHERE run=%s AND state='approved'",
                ("done" if success else "stale", rid),
            )
            transition(
                c,
                r,
                "restored" if success else "succeeded",
                "已恢复上一版" if success else "已有新版本，自动恢复已阻止",
            )
            return
        if cmd["action"] == "rollback" and r["state"] == "rolling_back":
            target.rollback(rid)
            transition(c, r, "rolled_back", r["diagnosis"])
            return
        if r["state"] != "queued" or cmd["action"] != "execute":
            return
        c.execute("UPDATE runs SET started=now() WHERE id=%s", (rid,))
        transition(c, r, "submitting")
    sent = False
    try:
        with db() as c:
            check_version(c, r["project"], r["artifact"])
        target.stage(rid)
        sent = True
        job = zeta.submit(r["job"], rid, r["artifact"]["hocon"])
        with db() as c:
            c.execute("UPDATE runs SET job=%s WHERE id=%s", (job, rid))
            transition(c, dict(r, job=job), "running")
    except Exception as e:
        uncertain = sent and not (isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 400)
        with db() as c:
            transition(
                c,
                r,
                "reconciling" if uncertain else "failed",
                "提交结果待核实，禁止重复投递"
                if uncertain
                else "检查制品、数据源和插件 · " + type(e).__name__,
            )


def monitor(c, r):
    """执行期不传输业务行，只比对统计值。指标异常时锁住发布资格。"""
    rid, state = r["id"], r["state"]
    if state == "publishing":
        with db(True) as t:
            published = one(t, "SELECT 1 FROM analytics.publish_history WHERE run_id=%s", rid)
        if published:
            transition(c, r, "succeeded")
        else:
            target.publish(rid, r["metrics"]["good"])
            transition(c, r, "succeeded")
        return
    if state in ("pausing", "resuming"):
        target.pause(rid, state == "pausing")
        transition(c, r, "paused" if state == "pausing" else "running")
        return
    status, stats = zeta.info(r["job"])
    if status == "UNKNOWN":
        return
    elapsed = (datetime.now(timezone.utc) - r["started"]).total_seconds()
    m = target.sample(rid, elapsed)
    m.update(engine=status, sourceRows=int(stats.get("SourceReceivedCount", 0) or 0))
    m["read"] = max(m["read"], m["sourceRows"])
    m["amplification"] = m["rows"] / max(m["read"], 1)
    m["sha"] = r["sha"]
    budget = r["artifact"]["plan"]["budget"]
    reason = supervise(m, budget)
    if r["metrics"].get("trigger"):
        m["trigger"] = r["metrics"]["trigger"]
    elif reason:
        m["trigger"] = {k: m[k] for k in ("rows", "bad", "reject", "seconds")}
    c.execute("INSERT INTO metrics(run,snapshot) VALUES(%s,%s)", (rid, J(m)))
    c.execute("UPDATE runs SET metrics=%s WHERE id=%s", (J(m), rid))
    terminal = status in ("FINISHED", "CANCELED", "CANCELLED", "FAILED", "STOPPED", "TERMINATED")
    if state == "stopping" or reason or m.get("trigger"):
        msg = r["diagnosis"] or reason or "操作员主动取消"
        if terminal:
            transition(c, r, "stopped", msg)
        elif not r["metrics"].get("cancelSent") or int(elapsed) % 6 == 0:
            target.pause(rid, False)
            try:
                zeta.stop(r["job"])
            except httpx.HTTPError:
                msg += " · 正在重试中断"
            m["cancelSent"] = True
            c.execute("UPDATE runs SET metrics=%s WHERE id=%s", (J(m), rid))
            transition(c, r, "stopping", msg)
        else:
            m["cancelSent"] = True
            c.execute("UPDATE runs SET metrics=%s WHERE id=%s", (J(m), rid))
        return
    if status == "FINISHED":
        profile = check_version(c, r["project"], r["artifact"])
        if m["rows"] != profile["rows"] or m["read"] != m["rows"] or not m["good"]:
            transition(c, r, "failed", "输入与质量分流不平衡，禁止发布")
        else:
            # 先把发布意图持久化，下一轮再交换，跨库断连也能按历史对账。
            transition(c, r, "publishing")
    elif terminal:
        transition(c, r, "failed", "Zeta " + status + "，请核查输入类型、重复键或插件")
    elif state in ("submitting", "reconciling"):
        transition(c, r, "running")


@app.task(name="etl.tick")
def tick():
    cache.setex("etl:Worker", 20, "1")
    cache.setex("etl:Beat", 10, "1")
    with db() as c:
        for item in all_rows(
            c,
            """SELECT id FROM outbox WHERE consumed IS NULL AND
              (delivered IS NULL OR delivered<now()-interval '20 seconds') FOR UPDATE SKIP LOCKED""",
        ):
            deliver.delay(item["id"])
            c.execute("UPDATE outbox SET delivered=now() WHERE id=%s", (item["id"],))
        rows = all_rows(
            c,
            """SELECT id FROM runs WHERE state IN
         ('running','stopping','pausing','paused','resuming','reconciling','publishing') OR
         (state='submitting' AND started<now()-interval '50 seconds')""",
        )
    schedule_due()
    for row in rows:
        try:
            with db() as c:
                r = job_row(c, row["id"])
                if r["state"] in (
                    "running",
                    "stopping",
                    "pausing",
                    "paused",
                    "resuming",
                    "reconciling",
                    "publishing",
                    "submitting",
                ):
                    monitor(c, r)
        except Exception as e:
            logger.warning("监督 {} 暂不可用 {}", row["id"], type(e).__name__)
            with db() as c:
                r = job_row(c, row["id"])
                if r["state"] == "publishing":
                    # 目标库可能已成功，下一轮先按 publish_history 对账。
                    continue
                if r["state"] in ("running", "paused", "stopping", "resuming", "pausing"):
                    transition(c, r, "stopping", "监督指标中断，保护性停止")
                    try:
                        target.pause(r["id"], False)
                        zeta.stop(r["job"])
                    except Exception:
                        pass


def schedule_due():
    """每个周期只产生一张新准备单。调度器永远不会代表审批人批准。"""
    from fastapi import HTTPException

    from processor.approval_processor.service import prepare

    with db() as c:
        due = all_rows(
            c, "SELECT * FROM schedules WHERE enabled AND next_at<=now() FOR UPDATE SKIP LOCKED"
        )
        for row in due:
            try:
                with c.transaction():
                    user = one(
                        c,
                        "SELECT * FROM members WHERE id=%s AND role='maker' AND project=%s AND enabled",
                        row["maker"],
                        row["project"],
                    )
                    require(user)
                    pid = prepare(c, user, row["version"], row["slots"])
                    c.execute(
                        "UPDATE schedules SET last_prep=%s,next_at=now()+interval '1 minute'*interval_minutes WHERE id=%s",
                        (pid, row["id"]),
                    )
            except HTTPException:
                c.execute("UPDATE schedules SET enabled=false WHERE id=%s", (row["id"],))
                audit(c, row["project"], "beat", "schedule.blocked", schedule=row["id"])
