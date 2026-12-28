"""按白名单打包。默认不包含本地配置、依赖、日志、缓存、数据库或用户上传内容。"""

import zipfile
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
out = root.parent / "ETL-Agent-源码与验收.zip"
extensions = {
    ".py",
    ".sql",
    ".ps1",
    ".sh",
    ".prompt",
    ".ts",
    ".js",
    ".vue",
    ".css",
    ".mjs",
    ".html",
    ".toml",
    ".md",
    ".json",
    ".png",
    ".yaml",
    ".Dockerfile",
}
items = [
    root / name
    for name in [
        ".gitignore",
        ".env.example",
        "uv.lock",
        "pyproject.toml",
        "README.md",
        "main.py",
        "compose.yaml",
        "compose.local.yaml",
        "compose.sample.yaml",
        "start.ps1",
        "stop.ps1",
        "docker/.dockerignore",
    ]
]
for folder in (
    "api",
    "models",
    "frontend",
    "benchmark",
    "common",
    "processor",
    "utils",
    "harness",
    "workers",
    "test",
    "scripts",
    "doc",
    "docker",
    "screenshots",
):
    items.extend(
        p
        for p in (root / folder).rglob("*")
        if p.is_file()
        and p.suffix in extensions
        and not {"node_modules", "dist", "lib", "__pycache__"}.intersection(p.relative_to(root).parts)
    )
secrets = [
    str(v).encode()
    for k, v in dotenv_values(root / ".env").items()
    if v
    and len(v) > 10
    and k.startswith(
        (
            "INIT_",
            "PG_",
            "SAMPLE_",
            "SIGNING_",
            "CIPHER_",
            "VAULT_BOOT",
            "CONTROL_",
            "TARGET_",
            "REDIS_PASSWORD",
            "DASHSCOPE_",
        )
    )
]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(set(items)):
        content = p.read_bytes()
        if any(value in content for value in secrets):
            raise ValueError("交付中包含本机凭据：" + p.name)
        z.writestr("ETL-Agent/" + p.relative_to(root).as_posix(), content)
with zipfile.ZipFile(out) as z:
    assert not z.testzip()
    print("Archive verified", len(z.namelist()), out.stat().st_size)
