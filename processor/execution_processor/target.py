"""目标数据库内分流。SeaTunnel 有且仅有写入本次入口的权限，没有发布权限。"""

import re

from harness.security import require
from utils.clients.db import db, one


def safe(rid):
    if not re.fullmatch("[a-f0-9]{24}", rid):
        raise ValueError("无效运行编号")


def stage(rid):
    """每次运行建立独立入口。有效数据写影子表，坏数据保留在受限隔离区。"""
    safe(rid)
    with db(True) as c:
        c.execute(f"""
        CREATE TABLE analytics.shadow_{rid} (LIKE analytics.logs_day INCLUDING ALL);
        CREATE TABLE analytics.input_{rid}(event_id bigint,latency_raw text);
        CREATE TABLE analytics.gate_{rid}(paused boolean);
        INSERT INTO analytics.gate_{rid} VALUES(false);
        CREATE FUNCTION analytics.classify_{rid}() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
        BEGIN
          IF NEW.event_id IS NULL THEN RAISE EXCEPTION 'Missing ID'; END IF;
          IF NEW.event_id % 100 = 0 THEN
            -- 给课程演示留出观察和取消时间。暂停只冻结写入，作业预算仍持续计时。
            PERFORM pg_sleep(0.045);
            WHILE (SELECT paused FROM analytics.gate_{rid}) LOOP
              PERFORM pg_sleep(0.25);
            END LOOP;
          END IF;
          IF (CASE WHEN NEW.latency_raw ~ '^[0-9]{{1,6}}$' THEN NEW.latency_raw::int<=600000 ELSE false END) THEN
            INSERT INTO analytics.shadow_{rid} VALUES(NEW.event_id,NEW.latency_raw::integer);
          ELSE
            INSERT INTO quarantine.logs_error VALUES('{rid}',NEW.event_id,NEW.latency_raw,'E_LATENCY');
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER classify BEFORE INSERT ON analytics.input_{rid} FOR EACH ROW EXECUTE FUNCTION analytics.classify_{rid}();
        GRANT INSERT ON analytics.input_{rid} TO etl_ingest;""")


def pause(rid, flag):
    safe(rid)
    with db(True) as c:
        c.execute(f"UPDATE analytics.gate_{rid} SET paused=%s", (flag,))


def sample(rid, seconds):
    safe(rid)
    with db(True) as c:
        counts = one(
            c,
            f"""SELECT
         (SELECT count(*) FROM analytics.input_{rid}) AS read,
         (SELECT count(*) FROM analytics.shadow_{rid}) AS good,
         (SELECT count(*) FROM quarantine.logs_error WHERE run_id=%s) AS bad,
         (SELECT coalesce(sum(pg_column_size(t)),0) FROM analytics.shadow_{rid} t)+
         (SELECT coalesce(sum(pg_column_size(t)),0) FROM quarantine.logs_error t WHERE run_id=%s) AS bytes""",
            rid,
            rid,
        )
    n = counts["good"] + counts["bad"]
    return dict(
        **counts,
        rows=n,
        seconds=round(seconds, 2),
        amplification=n / max(1, counts["read"]),
        reject=counts["bad"] / max(1, n),
        throughput=round(n / max(1, seconds)),
        errors={"E_LATENCY": counts["bad"]},
    )


def cleanup(c, rid):
    safe(rid)
    c.execute(f"""DROP TABLE IF EXISTS analytics.input_{rid};
                  DROP TABLE IF EXISTS analytics.gate_{rid};
                  DROP FUNCTION IF EXISTS analytics.classify_{rid}();
                  DROP TABLE IF EXISTS analytics.shadow_{rid};""")


def publish(rid, expected):
    safe(rid)
    with db(True) as c:
        c.execute("SET LOCAL lock_timeout='3s'")
        c.execute("LOCK TABLE analytics.logs_day IN ACCESS EXCLUSIVE MODE")
        if one(c, "SELECT 1 FROM analytics.publish_history WHERE run_id=%s", rid):
            return
        require(
            one(c, f"SELECT count(*) n FROM analytics.shadow_{rid}")["n"] == expected and expected > 0,
            "发布前对账异常",
            409,
        )
        prior = one(
            c,
            "SELECT run_id FROM analytics.publish_history WHERE NOT reverted ORDER BY published DESC LIMIT 1",
        )
        c.execute(f"ALTER TABLE analytics.logs_day RENAME TO backup_{rid}")
        c.execute(f"ALTER TABLE analytics.shadow_{rid} RENAME TO logs_day")
        c.execute(
            "INSERT INTO analytics.publish_history(run_id,prior) VALUES(%s,%s)",
            (rid, prior["run_id"] if prior else None),
        )
        cleanup(c, rid)


def rollback(rid):
    safe(rid)
    with db(True) as c:
        c.execute("SET LOCAL lock_timeout='3s'")
        require(
            not one(c, "SELECT 1 FROM analytics.publish_history WHERE run_id=%s", rid),
            "禁止清理已发布版本",
            409,
        )
        cleanup(c, rid)


def head():
    with db(True) as c:
        row = one(
            c,
            "SELECT run_id FROM analytics.publish_history WHERE NOT reverted ORDER BY published DESC LIMIT 1",
        )
        return row["run_id"] if row else None


def restore(rid):
    safe(rid)
    with db(True) as c:
        c.execute("SET LOCAL lock_timeout='3s'")
        c.execute("LOCK TABLE analytics.logs_day IN ACCESS EXCLUSIVE MODE")
        old = one(c, "SELECT reverted FROM analytics.publish_history WHERE run_id=%s", rid)
        if old and old["reverted"]:
            return True
        row = one(
            c,
            "SELECT run_id FROM analytics.publish_history WHERE NOT reverted ORDER BY published DESC LIMIT 1",
        )
        if not row or row["run_id"] != rid:
            return False
        c.execute(f"ALTER TABLE analytics.logs_day RENAME TO archived_{rid}")
        c.execute(f"ALTER TABLE analytics.backup_{rid} RENAME TO logs_day")
        c.execute("UPDATE analytics.publish_history SET reverted=true WHERE run_id=%s", (rid,))
        return True
