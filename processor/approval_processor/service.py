"""准备、双人审批、提交。每次从数据库重读制品，不信任前端提供的授权信息。"""

import secrets

from harness.gate import fingerprint, risk, validate
from harness.security import audit, consume, issue, require, sha, sign, uid
from utils.clients.db import J, all_rows, one
from utils.clients.profile import file_profile


def policy(c, project):
    return one(
        c,
        "SELECT policy.rev,cap,rotations.rev AS secret_rev FROM policy JOIN rotations USING(project) WHERE project=%s",
        project,
    )


def check_version(c, project, artifact):
    plan = artifact["plan"]
    src = one(c, "SELECT * FROM assets WHERE project=%s AND id=%s", project, plan["source"])
    require(src and src["kind"] == "csv", "未授权数据源")
    profile = file_profile(src["profile"]["file"])
    require(fingerprint(profile) == plan["profile"], "源文件已变化，请刷新探查并重新生成", 409)
    current = policy(c, project)
    require(current == artifact["policy"], "策略已更新，请重新生成", 409)
    errors = validate(plan, artifact["hocon"], profile, current["cap"])
    require(not errors, " / ".join(errors), 422)
    return profile


def prepare(c, user, version, slots):
    project, actor = user["project"], user["id"]
    v = one(c, "SELECT * FROM versions WHERE project=%s AND id=%s AND actor=%s", project, version, actor)
    require(v, "版本不存在或未获授权")
    check_version(c, project, v["artifact"])
    require(len(set(slots.values()) | {actor}) == 3, "申请人和审批人必须是三名不同成员")
    for role, name in slots.items():
        require(
            one(
                c,
                "SELECT id FROM members WHERE project=%s AND id=%s AND role=%s AND enabled",
                project,
                name,
                role,
            ),
            "审批人岗位不匹配",
        )
    plan = v["artifact"]["plan"]
    facts = dict(
        version=version,
        sha=v["sha"],
        risk=risk("publish"),
        source=plan["source"],
        target=plan["target"],
        budget=plan["budget"],
        slots=slots,
        environment="local",
        sensitivity="合成日志 / 受限",
        profile=plan["profile"],
        rollback="发布前清理影子表。已发布则锁定当前版本，双人复核后恢复备份。",
    )
    pid = uid()
    c.execute(
        "INSERT INTO preparations(id,project,version,maker,facts,fingerprint) VALUES(%s,%s,%s,%s,%s,%s)",
        (pid, project, version, actor, J(facts), sha(facts)),
    )
    audit(c, project, actor, "prepare", prep=pid, sha=v["sha"], fingerprint=sha(facts))
    return pid


def locked(c, user, pid):
    row = one(
        c, "SELECT * FROM preparations WHERE project=%s AND id=%s FOR UPDATE", user["project"], pid
    )
    require(row, "准备单不可见")
    require(sha(row["facts"]) == row["fingerprint"], "准备单指纹错误", 409)
    return row


def approve(c, user, pid, body):
    p = locked(c, user, pid)
    slot, actor = user["role"], user["id"]
    require(actor != p["maker"] and p["facts"]["slots"].get(slot) == actor, "禁止自批或代替其他岗位审批")
    require(
        p["state"] == "pending" and p["fingerprint"] == body.fingerprint, "审批已结束或版本变化", 409
    )
    require(
        not one(
            c, "SELECT actor FROM decisions WHERE prep=%s AND (actor=%s OR slot=%s)", pid, actor, slot
        ),
        "已经审批",
        409,
    )
    c.execute(
        "INSERT INTO decisions(prep,slot,actor,approved,reason,fingerprint) VALUES(%s,%s,%s,%s,%s,%s)",
        (pid, slot, actor, body.approved, body.reason, p["fingerprint"]),
    )
    state = (
        "rejected"
        if not body.approved
        else (
            "approved"
            if len(all_rows(c, "SELECT slot FROM decisions WHERE prep=%s", pid)) == 2
            else "pending"
        )
    )
    c.execute("UPDATE preparations SET state=%s WHERE id=%s", (state, pid))
    if p["facts"].get("restore") and not body.approved:
        c.execute("UPDATE restores SET state='rejected' WHERE prep=%s", (pid,))
    audit(
        c,
        user["project"],
        actor,
        "approve" if body.approved else "reject",
        prep=pid,
        slot=slot,
        fingerprint=p["fingerprint"],
    )
    return state


def enqueue(c, run, action):
    cid = uid()
    sig = sign([cid, run, action])
    c.execute("INSERT INTO outbox(id,run,action,signature) VALUES(%s,%s,%s,%s)", (cid, run, action, sig))


def commit(c, user, pid, request_id):
    p = locked(c, user, pid)
    project, actor = user["project"], user["id"]
    if p["facts"].get("restore"):
        return commit_restore(c, user, p)
    prior = one(c, "SELECT * FROM runs WHERE project=%s AND request_id=%s", project, request_id)
    if prior:
        require(prior["actor"] == actor and prior["prep"] == pid, "请求号冲突", 409)
        return prior["id"]
    require(p["state"] == "approved", "需先完成双人审批或该单已提交", 409)
    rows = all_rows(
        c,
        """SELECT d.* FROM decisions d JOIN members m ON d.actor=m.id AND d.slot=m.role
        WHERE d.prep=%s AND d.approved AND m.enabled AND m.project=%s AND d.fingerprint=%s""",
        pid,
        project,
        p["fingerprint"],
    )
    require(
        {r["slot"]: r["actor"] for r in rows} == p["facts"]["slots"] and len(rows) == 2, "审批授权已失效"
    )
    v = one(c, "SELECT * FROM versions WHERE project=%s AND id=%s", project, p["version"])
    require(sha(v["artifact"]) == p["facts"]["sha"], "制品摘要不匹配", 409)
    check_version(c, project, v["artifact"])
    binding = dict(
        actor=actor,
        tool="publish",
        project=project,
        environment="local",
        target=p["facts"]["target"],
        fingerprint=p["fingerprint"],
        sha=v["sha"],
    )
    cap = issue(binding)
    consume(c, cap, binding)
    rid = uid()
    c.execute(
        "INSERT INTO runs(id,project,prep,actor,job,state,request_id) VALUES(%s,%s,%s,%s,%s,'queued',%s)",
        (rid, project, pid, actor, str(secrets.randbelow(8 * 10**17) + 10**17), request_id),
    )
    enqueue(c, rid, "execute")
    c.execute("UPDATE preparations SET state='committed' WHERE id=%s", (pid,))
    audit(
        c,
        project,
        actor,
        "commit",
        run=rid,
        prep=pid,
        sha=v["sha"],
        jti=cap[0]["jti"],
        expires=cap[0]["exp"],
    )
    return rid


def prepare_restore(c, user, rid):
    """发布后回退同样走独立审批，且只能撤销当前最新的发布。"""
    from processor.execution_processor.target import head

    r = one(
        c,
        """SELECT r.*,p.version,p.facts FROM runs r JOIN preparations p ON p.id=r.prep
              WHERE r.project=%s AND r.id=%s AND r.state='succeeded' FOR UPDATE OF r""",
        user["project"],
        rid,
    )
    require(r and head() == rid, "只允许恢复最新已发布版本", 409)
    facts = dict(r["facts"], restore=rid, rollback="恢复发布前备份，当前版本作为归档保留", risk="P1")
    pid = uid()
    c.execute(
        "INSERT INTO preparations(id,project,version,maker,facts,fingerprint) VALUES(%s,%s,%s,%s,%s,%s)",
        (pid, user["project"], r["version"], user["id"], J(facts), sha(facts)),
    )
    c.execute("INSERT INTO restores(prep,run,actor) VALUES(%s,%s,%s)", (pid, rid, user["id"]))
    audit(c, user["project"], user["id"], "restore.prepare", run=rid, prep=pid, sha=facts["sha"])
    return pid


def commit_restore(c, user, p):
    pid = p["id"]
    rid = p["facts"]["restore"]
    if p["state"] == "committed":
        return rid
    require(p["state"] == "approved", "恢复备份需要两名审批人", 409)
    slots = all_rows(
        c,
        """SELECT d.actor,d.slot FROM decisions d JOIN members m ON d.actor=m.id AND d.slot=m.role
                    WHERE d.prep=%s AND m.project=%s AND m.enabled AND d.approved AND d.fingerprint=%s""",
        pid,
        user["project"],
        p["fingerprint"],
    )
    require(
        len(slots) == 2 and {r["slot"]: r["actor"] for r in slots} == p["facts"]["slots"], "缺少有效审批"
    )
    binding = dict(
        tool="restore",
        run=rid,
        actor=user["id"],
        project=user["project"],
        environment="local",
        fingerprint=p["fingerprint"],
    )
    consume(c, issue(binding), binding)
    require(
        one(
            c,
            "UPDATE runs SET state='restoring' WHERE id=%s AND state='succeeded' AND project=%s RETURNING id",
            rid,
            user["project"],
        ),
        "版本不再可用",
        409,
    )
    c.execute("UPDATE restores SET state='approved' WHERE prep=%s", (pid,))
    c.execute("UPDATE preparations SET state='committed' WHERE id=%s", (pid,))
    enqueue(c, rid, "restore")
    audit(c, user["project"], user["id"], "restore.commit", run=rid, prep=pid)
    return rid
