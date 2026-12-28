from common.config.settings import ROOT


def load_prompt(name: str) -> str:
    return (ROOT / "common" / "prompt" / f"{name}.prompt").read_text(encoding="utf-8")
