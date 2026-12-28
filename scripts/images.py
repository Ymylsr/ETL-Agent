"""国内网络可用的项目镜像构建器。先判断镜像是否已存在，避免每次重复下载。"""

import concurrent.futures
import hashlib
import json
import os
import subprocess
from pathlib import Path

base = Path(__file__).resolve().parents[1]
os.chdir(base)
lib = base / "docker/lib"
lib.mkdir(exist_ok=True)


def present(tag):
    return (
        subprocess.run(
            ["docker", "image", "inspect", tag], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ).returncode
        == 0
    )


def download(item):
    path = lib / item["name"]

    def verified(p):
        if not p.is_file():
            return False
        with p.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest() == item["digest"]

    if verified(path):
        return
    chunk = 4_000_000

    def fetch(index):
        start = index * chunk
        end = min(start + chunk, item["bytes"]) - 1
        part = lib / (path.name + ".chunk" + str(index))
        for attempt in range(3):
            if part.exists() and part.stat().st_size == end - start + 1:
                return part
            url = item["urls"][attempt % len(item["urls"])]
            subprocess.run(
                [
                    "curl.exe",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--location",
                    "--max-time",
                    "420",
                    "--range",
                    f"{start}-{end}",
                    "-o",
                    str(part),
                    url,
                ]
            )
        if part.is_file() and part.stat().st_size == end - start + 1:
            return part
        raise RuntimeError(f"下载失败 {path.name} 分片 {index}")

    print("Downloading", path.name, flush=True)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        parts = list(pool.map(fetch, range((item["bytes"] + chunk - 1) // chunk)))
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as out:
        for part in parts:
            out.write(part.read_bytes())
    if not verified(tmp):
        raise RuntimeError("校验失败 " + path.name)
    tmp.replace(path)
    for part in parts:
        part.unlink()


def build():
    images = {"PG": "pg:16", "Zeta": "zeta:3.0.0", "Vault": "vault:1.18", "Redis": "redis:7"}
    missing = {k: "etl-local/" + tag for k, tag in images.items() if not present("etl-local/" + tag)}
    if not missing:
        return
    if not present("python:3.13-slim"):
        if subprocess.run(["docker", "pull", "python:3.13-slim"]).returncode:
            mirror = "docker.m.daocloud.io/library/python:3.13-slim"
            subprocess.run(["docker", "pull", mirror], check=True)
            subprocess.run(["docker", "tag", mirror, "python:3.13-slim"], check=True)
    for item in json.loads((base / "docker/artifacts.json").read_text(encoding="utf8")):
        if item["image"] in missing:
            download(item)
    for key, image in missing.items():
        subprocess.run(
            ["docker", "build", "-t", image, "-f", f"docker/{key}.Dockerfile", "docker"], check=True
        )


if __name__ == "__main__":
    build()
