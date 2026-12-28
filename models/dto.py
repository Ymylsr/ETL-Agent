from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Body):
    account: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class Question(Body):
    source: str
    question: str = Field(min_length=3, max_length=1200)


class Answer(Body):
    mode: Literal["snapshot"] = "snapshot"
    key: Literal["event_id"] = "event_id"
    unit: Literal["ms"] = "ms"
    maxRejectRate: float = Field(gt=0, le=1)


class Preparation(Body):
    version: str
    checker: str = "checker"
    security: str = "security"


class Decision(Body):
    approved: bool
    reason: str = Field(min_length=2, max_length=300)
    fingerprint: str


class Connection(Body):
    name: str = Field(min_length=1, max_length=60)
    kind: Literal["mysql", "demo_pg", "postgres", "oracle", "clickhouse", "doris", "rest", "s3", "minio"]
    host: str = ""
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = ""
    table: str = ""
    user: str = ""
    password: str = ""
    path: str = ""


class Member(Login):
    role: Literal["maker", "checker", "security", "operator", "auditor"]


class Policy(Body):
    cap: int = Field(ge=1, le=20)


class Schedule(Preparation):
    minutes: int = Field(ge=5, le=43200)
