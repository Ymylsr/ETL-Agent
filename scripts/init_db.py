"""仅对项目独立数据库建表，每次启动可安全重跑。"""

from common.config.settings import ROLES, ROOT, env
from harness.security import password
from utils.clients.db import J, db
from utils.clients.profile import file_profile


def init():
    with db() as c:
        c.execute((ROOT / "models/schema.sql").read_text(encoding="utf8"))
        c.execute(
            "INSERT INTO projects VALUES('demo','training','日志治理实验室') ON CONFLICT DO NOTHING"
        )
        c.execute("INSERT INTO policy VALUES('demo',1,20) ON CONFLICT DO NOTHING")
        for role in ROLES:
            c.execute(
                "INSERT INTO members VALUES(%s,'demo',%s,%s,true) ON CONFLICT DO NOTHING",
                (role, role, password(env["INIT_" + role.upper()])),
            )
        for code, name in zip("ABC", ["正常访问日志", "格式漂移日志", "阈值边界日志"]):
            c.execute(
                "INSERT INTO assets(id,project,name,kind,profile) VALUES(%s,'demo',%s,'csv',%s) ON CONFLICT DO NOTHING",
                (code, code + " · " + name, J(file_profile(code + ".csv"))),
            )
    with db(True) as c:
        c.execute("""CREATE SCHEMA IF NOT EXISTS analytics;
        CREATE SCHEMA IF NOT EXISTS quarantine;
        CREATE TABLE IF NOT EXISTS analytics.logs_day(event_id bigint primary key, latency_ms integer NOT NULL);
        CREATE TABLE IF NOT EXISTS analytics.publish_history(run_id text primary key, prior text, published timestamptz DEFAULT now(), reverted boolean DEFAULT false);
        CREATE TABLE IF NOT EXISTS quarantine.logs_error(run_id text,event_id bigint,latency_raw text,error_code text);""")


if __name__ == "__main__":
    init()
