"""验证只读探查和脱敏。需启动 compose.sample.yaml 中的独立样例。"""

import httpx

from common.config.settings import env
from test.acceptance import post

with httpx.Client(base_url="http://127.0.0.1:8028/api/", timeout=15) as client:
    post(client, "login", dict(account="maker", password=env["INIT_MAKER"]))
    title = "MySQL · 合成日志"
    found = next((a for a in client.get("dashboard").json()["assets"] if a["name"] == title), None)
    if found:
        result = found["profile"]
    else:
        result = post(
            client,
            "connections",
            dict(
                name=title,
                kind="mysql",
                host="127.0.0.1",
                port=13306,
                user="etl_read",
                password=env["SAMPLE_READER"],
                database="etl_samples",
                table="access_log",
            ),
        )
    assert result["samples"][0]["contact"] == "***" and "example.invalid" not in str(result)
    print(result)
    post(client, "logout")
