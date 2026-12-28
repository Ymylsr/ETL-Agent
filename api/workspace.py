"""业务路由。每次请求都由会话推导项目 ID，不接受前端覆盖所属项目。"""

import re
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, UploadFile

from api.auth import current, only
from common.config.settings import DATA
from harness.security import audit, evidence, require, sha, uid
from models.dto import Answer, Connection, Decision, Policy, Preparation, Question, Schedule
from processor.approval_processor.service import (
    approve,
    check_version,
    commit,
    enqueue,
    policy,
    prepare,
    prepare_restore,
)
from processor.etl_processor.main_graph import invoke
from utils.clients.db import J, all_rows, db, one
from utils.clients.profile import file_profile, probe, vault_put

router = APIRouter()


@router.get("/dashboard")
def dashboard(u=Depends(current)):
    p = u["project"]
    with db() as c:
        return dict(
            schedules=all_rows(
                c, "SELECT * FROM schedules WHERE project=%s AND enabled ORDER BY next_at", p
            ),
            assets=all_rows(
                c,
                "SELECT id,name,kind,profile,created FROM assets WHERE project=%s ORDER BY created DESC,id",
                p,
            ),
            versions=all_rows(
                c, "SELECT * FROM versions WHERE project=%s ORDER BY created DESC LIMIT 100", p
            ),
            preparations=all_rows(
                c,
                """SELECT p.*,COALESCE((SELECT jsonb_agg(d) FROM decisions d WHERE d.prep=p.id),'[]') decisions FROM preparations p WHERE project=%s ORDER BY created DESC LIMIT 100""",
                p,
            ),
            members=all_rows(c, "SELECT id,role,enabled FROM members WHERE project=%s ORDER BY id", p),
            runs=all_rows(
                c,
                """SELECT r.*,v.sha,v.artifact->'plan' plan FROM runs r JOIN preparations p ON p.id=r.prep JOIN versions v ON v.id=p.version WHERE r.project=%s ORDER BY r.created DESC LIMIT 100""",
                p,
            ),
            dialogues=all_rows(
                c,
                "SELECT * FROM dialogues WHERE project=%s AND actor=%s ORDER BY created DESC LIMIT 20",
                p,
                u["id"],
            ),
            benchmarks=all_rows(
                c, "SELECT * FROM benchmarks WHERE project=%s ORDER BY created DESC LIMIT 10", p
            ),
            policy=policy(c, p),
        )


@router.post("/assets/upload")
def upload(file: UploadFile, u=only("maker")):
    ext = Path(file.filename or "").suffix.lower()
    require(ext in (".csv", ".json", ".xlsx", ".parquet"), "仅接受 CSV、JSON、Excel 或 Parquet", 422)
    content = file.file.read(32 * 1024**2 + 1)
    require(0 < len(content) <= 32 * 1024**2, "文件为空或超出 32 MiB", 422)
    aid = uid()
    path = DATA / (aid + ext)
    path.write_bytes(content)
    try:
        prof = file_profile(path.name)
        with db() as c:
            c.execute(
                "INSERT INTO assets(id,project,name,kind,profile) VALUES(%s,%s,%s,%s,%s)",
                (aid, u["project"], Path(file.filename).name, ext[1:], J(prof)),
            )
            audit(c, u["project"], u["id"], "upload", source=aid)
    except Exception as ex:
        path.unlink(missing_ok=True)
        if isinstance(ex, HTTPException):
            raise
        raise HTTPException(422, "文件格式错误或资产名称重复") from None
    return prof


@router.post("/connections")
def connection(body: Connection, u=only("maker")):
    params = body.model_dump()
    aid = uid()
    try:
        profile = probe(body.kind, params)
        ref = None
        if body.kind != "demo_pg":
            vault_put(aid, params)
            ref = aid
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "连接失败。检查授权、地址、对象名及 Vault 状态") from None
    with db() as c:
        c.execute(
            "INSERT INTO assets(id,project,name,kind,profile,secret_ref) VALUES(%s,%s,%s,%s,%s,%s)",
            (aid, u["project"], body.name, body.kind, J(profile), ref),
        )
        audit(c, u["project"], u["id"], "profile", source=aid)
    return profile


@router.post("/workflows")
def workflow(body: Question, u=only("maker")):
    require(
        not re.search(
            r"(?i)(api[_-]?key|password|密钥|口令|token|密码)\s*[:=：]|sk-[\w-]+|://[^\s/]+:[^\s/]+@",
            body.question,
        ),
        "请去除凭据后再提交需求",
        422,
    )
    p = u["project"]
    with db() as c:
        asset = one(
            c, "SELECT id,profile FROM assets WHERE id=%s AND project=%s AND kind='csv'", body.source, p
        )
        require(asset, "请选择本项目 CSV", 422)
        state = dict(question=body.question, source=asset, policy=policy(c, p))
    tid = uid()
    answer = invoke(p, u["id"], tid, state)
    with db() as c:
        c.execute(
            "INSERT INTO dialogues(id,project,actor,messages,ready) VALUES(%s,%s,%s,%s,%s)",
            (tid, p, u["id"], J([body.model_dump(), answer]), "artifact" in answer),
        )
        audit(c, p, u["id"], "workflow", thread=tid, source=body.source)
    return dict(id=tid, **answer)


@router.post("/workflows/{tid}/resume")
def resume(tid: str, body: Answer, u=only("maker")):
    with db() as c:
        d = one(
            c,
            "SELECT * FROM dialogues WHERE id=%s AND project=%s AND actor=%s FOR UPDATE",
            tid,
            u["project"],
            u["id"],
        )
        require(d and not d["ready"], "该会话无法继续", 409)
        answer = invoke(u["project"], u["id"], tid, body.model_dump(), True)
        c.execute(
            "UPDATE dialogues SET messages=%s,ready=true WHERE id=%s",
            (J([*d["messages"], body.model_dump(), answer]), tid),
        )
    return dict(id=tid, **answer)


@router.post("/workflows/{tid}/freeze")
def freeze(tid: str, u=only("maker")):
    with db() as c:
        d = one(
            c,
            "SELECT * FROM dialogues WHERE id=%s AND project=%s AND actor=%s AND ready",
            tid,
            u["project"],
            u["id"],
        )
        require(d, "尚未生成候选方案", 409)
        art = d["messages"][-1]["artifact"]
        check_version(c, u["project"], art)
        vid = uid()
        c.execute(
            "INSERT INTO versions(id,project,actor,artifact,sha) VALUES(%s,%s,%s,%s,%s)",
            (vid, u["project"], u["id"], J(art), sha(art)),
        )
        audit(c, u["project"], u["id"], "freeze", version=vid, sha=sha(art))
    return {"id": vid, "sha": sha(art)}


@router.post("/preparations")
def create(body: Preparation, u=only("maker")):
    with db() as c:
        return {"id": prepare(c, u, body.version, dict(checker=body.checker, security=body.security))}


@router.post("/preparations/{pid}/decisions")
def decide(pid: str, body: Decision, u=only("security", "checker")):
    with db() as c:
        return {"state": approve(c, u, pid, body)}


@router.post("/preparations/{pid}/commit", status_code=202)
def submit(pid: str, idempotency_key: str = Header(min_length=8, max_length=100), u=only("operator")):
    with db() as c:
        return {"id": commit(c, u, pid, idempotency_key)}


@router.get("/runs/{rid}")
def detail(rid: str, u=Depends(current)):
    with db() as c:
        r = one(c, "SELECT * FROM runs WHERE project=%s AND id=%s", u["project"], rid)
        require(r)
        r["series"] = all_rows(
            c, "SELECT created,snapshot FROM metrics WHERE run=%s ORDER BY created", rid
        )
        p = one(c, "SELECT * FROM preparations WHERE id=%s", r["prep"])
        r["facts"] = p["facts"]
        r["evidence"] = [
            e
            for e in evidence(c, u["project"])
            if e["details"].get("run") == rid or e["details"].get("prep") == r["prep"]
        ]
        return r


@router.post("/runs/{rid}/{action}")
def control(rid: str, action: str, u=only("operator")):
    with db() as c:
        r = one(c, "SELECT * FROM runs WHERE project=%s AND id=%s FOR UPDATE", u["project"], rid)
        require(r)
        allowed = {
            "stop": ("running", "paused"),
            "pause": ("running",),
            "resume": ("paused",),
            "rollback": ("failed", "stopped"),
        }
        require(r["state"] in allowed.get(action, ()), "当前状态不允许此操作", 409)
        if action == "rollback":
            enqueue(c, rid, action)
            state = "rolling_back"
        else:
            state = {"stop": "stopping", "pause": "pausing", "resume": "resuming"}[action]
        c.execute("UPDATE runs SET state=%s WHERE id=%s", (state, rid))
        audit(c, u["project"], u["id"], action, run=rid)
    return {"state": state}


@router.get("/events")
def ledger(u=only("security", "auditor")):
    with db() as c:
        return evidence(c, u["project"])


@router.post("/policy")
def adjust(body: Policy, u=only("security")):
    with db() as c:
        c.execute("UPDATE policy SET rev=rev+1,cap=%s WHERE project=%s", (body.cap, u["project"]))
        audit(c, u["project"], u["id"], "policy", cap=body.cap)
        return policy(c, u["project"])


@router.post("/benchmarks")
def bench(u=only("security")):
    from benchmark.evaluate import evaluate

    with db() as c:
        result = evaluate(c, u["project"])
        c.execute(
            "INSERT INTO benchmarks(id,project,report) VALUES(%s,%s,%s)",
            (uid(), u["project"], J(result)),
        )
        audit(c, u["project"], u["id"], "benchmark", sha=sha(result))
        return result


@router.post("/restore/{rid}")
def restore(rid: str, u=only("operator")):
    with db() as c:
        return {"id": prepare_restore(c, u, rid)}


@router.post("/schedules")
def schedule(body: Schedule, u=only("maker")):
    with db() as c:
        v = one(
            c,
            "SELECT artifact FROM versions WHERE project=%s AND actor=%s AND id=%s",
            u["project"],
            u["id"],
            body.version,
        )
        require(v)
        check_version(c, u["project"], v["artifact"])
        sid = uid()
        c.execute(
            """INSERT INTO schedules(id,project,maker,version,slots,interval_minutes,next_at)
         VALUES(%s,%s,%s,%s,%s,%s,now())""",
            (
                sid,
                u["project"],
                u["id"],
                body.version,
                J(dict(checker=body.checker, security=body.security)),
                body.minutes,
            ),
        )
        audit(c, u["project"], u["id"], "schedule.create", schedule=sid, interval=body.minutes)
        return {"id": sid}


@router.post("/schedules/{sid}/disable")
def disable(sid: str, u=only("maker")):
    with db() as c:
        require(
            one(
                c,
                "UPDATE schedules SET enabled=false WHERE project=%s AND maker=%s AND id=%s RETURNING id",
                u["project"],
                u["id"],
                sid,
            )
        )
        audit(c, u["project"], u["id"], "schedule.disable", schedule=sid)
        return {"ok": True}


@router.post("/rotate")
def rotate(u=only("operator")):
    """入库角色仅改自身密码。已有运行时禁止轮转。"""
    import secrets

    import psycopg
    from psycopg import sql

    from common.config.settings import ROOT
    from harness.security import consume, issue

    require(u["project"] == "demo")
    with db() as c:
        c.execute("LOCK TABLE runs IN SHARE ROW EXCLUSIVE MODE")
        require(
            not one(
                c,
                "SELECT 1 FROM runs WHERE state NOT IN ('succeeded','stopped','rolled_back','restored','failed')",
            ),
            "存在活跃作业，稍后再试",
            409,
        )
        binding = dict(
            tool="rotate", actor=u["id"], project=u["project"], target="etl_ingest", environment="local"
        )
        consume(c, issue(binding), binding)
        path = ROOT / "storage/ingest"
        old = path.read_text()
        new = secrets.token_hex(24)
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=15432,
                user="etl_ingest",
                dbname="etl_demo",
                password=old,
                connect_timeout=4,
            ) as t:
                t.execute(sql.SQL("ALTER ROLE etl_ingest PASSWORD {}").format(sql.Literal(new)))
                vault_put("ingest", {"password": new})
                path.write_text(new)
        except Exception:
            path.write_text(old)
            vault_put("ingest", {"password": old})
            raise HTTPException(503, "轮换未完成，请核对 Vault 就绪状态") from None
        c.execute("UPDATE rotations SET rev=rev+1 WHERE project=%s", (u["project"],))
        audit(c, u["project"], u["id"], "rotate", target="etl_ingest")
        return {"ok": True}
