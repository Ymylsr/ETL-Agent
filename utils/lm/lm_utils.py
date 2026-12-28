"""百炼 OpenAI 兼容接口。模型只参与需求解析，审批、签名和发布在服务端完成。"""

import json
import re

from langchain_openai import ChatOpenAI

from common.config.settings import env
from utils.load_prompt import load_prompt


def get_llm_client(model=None, json_mode=True):
    llm = ChatOpenAI(
        api_key=env.get("DASHSCOPE_API_KEY", ""),
        model=model or env.get("LLM_MODEL", "qwen-plus"),
        base_url=env.get("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        temperature=0,
        timeout=25,
        max_retries=1,
        extra_body={"enable_thinking": False},
    )
    return llm.bind(response_format={"type": "json_object"}) if json_mode else llm


def parse_intent(question):
    # 不把用户连接凭据、样本和真实字段值发送到模型。
    clean = re.sub(
        r"(?i)(password|密钥|口令|token)\s*[:=：]\s*\S+|sk-[\w-]+|[\w.+-]+@[\w.-]+|\b\d{11,}\b",
        "[已隐藏]",
        question,
    )
    if env.get("DASHSCOPE_API_KEY"):
        try:
            answer = get_llm_client().invoke([("system", load_prompt("plan")), ("human", clean)])
            obj = json.loads(answer.content)
            if isinstance(obj, dict):
                return obj, "百炼 · " + env.get("LLM_MODEL", "qwen-plus")
        except Exception:
            pass
    # 无网络或模型超时时显式标识降级，绝不以本地结果冒充在线推理。
    rate = re.search(r"(\d+(?:\.\d+)?)\s*%", question)
    return {
        "mode": "snapshot" if re.search("替换|覆盖|快照", question) else None,
        "unit": "ms" if "毫秒" in question else None,
        "key": "event_id" if "event_id" in question.lower() else None,
        "maxRejectRate": float(rate[1]) / 100 if rate else None,
    }, "本地规则 · 百炼未连接"
