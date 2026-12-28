from typing import Any, TypedDict


class ETLGraphState(TypedDict, total=False):
    """可持久化的设计状态。不要在状态中放数据库连接、令牌和用户口令。"""

    question: str
    source: dict
    policy: dict
    intent: dict[str, Any]
    provider: str
    repairs: list[str]
    artifact: dict
    errors: list[str]
