from fastapi import APIRouter, Depends, Request, Response
from redis import Redis

from common.config.settings import BROKER, ROLES
from harness.security import audit, matches, password, require, sha, uid
from models.dto import Login, Member
from utils.clients.db import db, one

router = APIRouter()
limiter = Redis.from_url(BROKER, socket_timeout=3)


def current(request: Request):
    with db() as c:
        user = one(
            c,
            """SELECT m.id,m.project,m.role,p.title,p.tenant FROM sessions s JOIN members m ON s.actor=m.id
        JOIN projects p ON p.id=m.project WHERE digest=%s AND deadline>now() AND m.enabled""",
            sha(request.cookies.get("etl_sid", "")),
        )
        require(user, "请先登录", 401)
        return user


def only(*roles):
    def guard(user=Depends(current)):
        require(user["role"] in roles)
        return user

    return Depends(guard)


@router.post("/login")
def login(body: Login, response: Response, request: Request):
    key = "etl:login:" + sha([body.account, request.client.host])
    count = limiter.incr(key)
    if count == 1:
        limiter.expire(key, 60)
    require(count <= 10, "尝试过多，请一分钟后重试", 429)
    with db() as c:
        u = one(c, "SELECT * FROM members WHERE id=%s AND enabled", body.account)
        require(u and matches(body.password, u["pwd"]), "账号或密码有误", 401)
        sid = uid() + uid()
        c.execute("INSERT INTO sessions VALUES(%s,%s,now()+interval '8 hours')", (sha(sid), u["id"]))
        audit(c, u["project"], u["id"], "login")
        response.set_cookie("etl_sid", sid, httponly=True, samesite="strict", max_age=28800)
        limiter.delete(key)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    with db() as c:
        c.execute("DELETE FROM sessions WHERE digest=%s", (sha(request.cookies.get("etl_sid", "")),))
    response.delete_cookie("etl_sid")
    return {"ok": True}


@router.get("/me")
def me(u=Depends(current)):
    return dict(**u, roleName=ROLES[u["role"]])


@router.post("/members")
def add_member(body: Member, u=only("security")):
    require(len(body.password) >= 12, "初始口令至少 12 位", 422)
    with db() as c:
        c.execute(
            "INSERT INTO members(id,project,role,pwd) VALUES(%s,%s,%s,%s)",
            (body.account, u["project"], body.role, password(body.password)),
        )
        audit(c, u["project"], u["id"], "member.create", member=body.account, role=body.role)
    return {"ok": True}
