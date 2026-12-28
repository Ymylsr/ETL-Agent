from functools import wraps
from time import monotonic

from loguru import logger

from common.config.settings import ROOT

logger.add(ROOT / "logs" / "etl.log", rotation="5 MB", retention=5, diagnose=False, backtrace=False)


def node_log(name):
    """节点只记录结果和耗时。禁止打印包含用户输入、Token 的完整状态。"""

    def decorate(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            start = monotonic()
            try:
                return fn(*args, **kwargs)
            finally:
                logger.info("节点 {} 耗时 {:.2f}s", name, monotonic() - start)

        return call

    return decorate
