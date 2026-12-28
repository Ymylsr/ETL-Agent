"""REST 客户端只返回非敏感的作业标识和状态。切勿把远端原始响应传到 UI。"""

import httpx

from common.config.settings import ROOT, VAULT, ZETA


def submit(job, rid, template):
    vault_token = (ROOT / "storage/vault-token").read_text().strip()
    r = httpx.get(
        VAULT + "/v1/secret/data/etl/ingest", headers={"X-Vault-Token": vault_token}, timeout=5
    )
    r.raise_for_status()
    password = r.json()["data"]["data"]["password"]
    config = template.replace("__RUN__", rid).replace("__SECRET_INGEST__", password)
    result = httpx.post(
        ZETA + "/submit-job/upload",
        params={"jobId": job, "jobName": "logs_" + rid},
        files={"config_file": ("pipeline.conf", config.encode(), "application/octet-stream")},
        timeout=40,
    )
    result.raise_for_status()
    data = result.json()
    if not data.get("jobId"):
        raise ValueError("Zeta 未返回作业编号")
    return str(data["jobId"])


def info(job):
    resp = httpx.get(ZETA + "/job-info/" + job, timeout=5)
    resp.raise_for_status()
    result = resp.json()
    return result.get("jobStatus", "UNKNOWN"), result.get("metrics", {})


def stop(job):
    r = httpx.post(ZETA + "/stop-job", json={"jobId": job, "isStopWithSavePoint": False}, timeout=12)
    r.raise_for_status()
