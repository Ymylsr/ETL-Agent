"""测试使用数据库事务回滚，不写业务目标表。"""

import time

import pytest
from fastapi import HTTPException
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from benchmark.evaluate import evaluate
from harness.gate import render, risk, supervise, validate
from harness.security import consume, evidence, issue, sha, uid
from processor.etl_processor.main_graph import build_graph
from processor.etl_processor.nodes import node_plan
from utils.clients.db import db
from utils.clients.profile import describe, file_profile


def test_gate_and_resume(monkeypatch):
    calls = []

    def parse(q):
        calls.append(q)
        return {"mode": "append", "key": "event_id", "unit": "ms", "maxRejectRate": 0.2}, "测试"

    monkeypatch.setattr(node_plan, "parse_intent", parse)
    config = {"configurable": {"thread_id": uid()}}
    graph = build_graph(InMemorySaver())
    profile = file_profile("C.csv")
    first = graph.invoke(
        {
            "question": "写入日志，超 20% 停",
            "source": {"profile": profile, "id": "C"},
            "policy": {"cap": 20},
        },
        config,
    )
    assert len(first["__interrupt__"][0].value["missing"]) == 3
    after = graph.invoke(
        Command(resume={"mode": "snapshot", "key": "event_id", "unit": "ms", "maxRejectRate": 0.2}),
        config,
    )
    assert len(calls) == 1 and not after["errors"]
    plan = after["artifact"]["plan"]
    assert validate(plan, render(plan) + " #extra", profile, 20)
    assert validate(plan, render(plan), profile, 5)
    assert 'password = "__SECRET_INGEST__"' in render(plan)


@pytest.mark.parametrize("bad,stop", [(199, False), (200, False), (201, True)])
def test_limits(bad, stop):
    m = dict(read=1000, rows=1000, bad=bad, bytes=100, seconds=1, amplification=1)
    b = dict(rows=1500, bytes=500, seconds=10, amplification=1.05, reject=0.2)
    assert bool(supervise(m, b)) == stop


def test_mask():
    result = describe(["contact", "event_id"], [["abc@example.invalid", 35]])
    assert result["samples"] == [{"contact": "***", "event_id": "35"}]


def test_pdp():
    assert (
        risk("profile") == "P3"
        and risk("publish") == "P1"
        and risk("stage") == "P2"
        and risk("unlisted") == "P0"
    )


def test_broker_transaction(monkeypatch):
    with db() as c:
        binding = dict(project="demo", tool="stage")
        token = issue(binding)
        with pytest.raises(HTTPException):
            consume(c, token, dict(binding, project="other"))
        consume(c, token, binding)
        with pytest.raises(HTTPException):
            consume(c, token, binding)
        another = issue(binding)
        monkeypatch.setattr(time, "time", lambda: another[0]["exp"] + 1)
        with pytest.raises(HTTPException):
            consume(c, another, binding)
        c.rollback()


def test_bench():
    with db() as c:
        result = evaluate(c, "demo")
        assert all(i["ok"] for i in result["cases"] if i["layer"] != "L2")
        assert all(e["verified"] for e in evidence(c, "demo"))


def test_stable_digest():
    assert sha(dict(x=1, y=2)) == sha(dict(y=2, x=1))
