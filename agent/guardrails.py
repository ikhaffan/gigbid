"""E4 guardrails: PII masking for logs and traces, and delimiting of untrusted text."""
import re
from typing import Any

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")
PHONE = re.compile(r"\+?\d[\d\s().-]{8,}\d")
SECRET = {"token", "password", "authorization", "access_token", "refresh_token", "api_key"}


def mask(obj: Any) -> Any:
    if isinstance(obj, str):
        return PHONE.sub("[phone]", CARD.sub("[card]", EMAIL.sub("[email]", obj)))
    if isinstance(obj, dict):
        return {k: "[secret]" if str(k).lower() in SECRET else mask(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [mask(v) for v in obj]
    return obj


def untrusted(text: str) -> str:
    """Quote third-party text so it cannot close its own delimiter."""
    return "<untrusted>\n" + text.replace("<untrusted>", "").replace("</untrusted>", "") + "\n</untrusted>"
