"""PyCharm 启动入口。先启动 Docker 和异步进程，详见 README。"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.app:app", host="127.0.0.1", port=8028, access_log=False)
