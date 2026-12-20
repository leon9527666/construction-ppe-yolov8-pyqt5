"""HTTP adapter for DeepSeek chat completions."""

from collections.abc import Callable
from http.client import HTTPException
import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ppe_app.application.intelligence import IntelligenceError


DEFAULT_MODEL = "deepseek-flash"
CHAT_COMPLETIONS_URL = "https://api.deepseek.com/chat/completions"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_ERROR_MESSAGES = {
    400: "DeepSeek 未接受请求格式，请检查应用配置。",
    401: "DeepSeek 认证失败，请检查 API 密钥是否有效。",
    402: "DeepSeek 账号余额不足。",
    403: "DeepSeek 拒绝访问，请检查密钥权限。",
    408: "DeepSeek 请求超时，请稍后重试。",
    422: "DeepSeek 未接受模型或请求参数，请检查应用配置。",
    429: "DeepSeek 请求过于频繁，请稍后重试。",
    500: "DeepSeek 服务暂时异常，请稍后重试。",
    502: "DeepSeek 服务暂时无法连接，请稍后重试。",
    503: "DeepSeek 服务繁忙，请稍后重试。",
    504: "DeepSeek 请求超时，请稍后重试。",
}


class DeepSeekError(IntelligenceError):
    """An API or network failure with a message safe to show in the UI."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        # The Authorization header belongs only to the official chat endpoint.
        return None


class DeepSeekClient:
    def __init__(
        self,
        api_key: str | Callable[[], str | None],
        model: str = DEFAULT_MODEL,
        *,
        timeout: float = 35.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def complete(self, messages: list[dict[str, str]]) -> str:
        try:
            key = self._api_key() if callable(self._api_key) else self._api_key
        except (OSError, ValueError):
            raise DeepSeekError("无法读取本机保存的 DeepSeek API 密钥。") from None
        key = (key or "").strip()
        if not key:
            raise DeepSeekError("请先在设置中填写 DeepSeek API 密钥。")
        if not key.isascii() or any(char.isspace() for char in key):
            raise DeepSeekError("DeepSeek API 密钥格式有误，请检查后重新保存。")

        data = json.dumps(
            {
                "model": self._model,
                "messages": messages,
                "thinking": {"type": "disabled"},
                "max_tokens": 1800,
                "stream": False,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            CHAT_COMPLETIONS_URL,
            data=data,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST",
        )
        request.add_unredirected_header("Authorization", f"Bearer {key}")

        try:
            with build_opener(_NoRedirect()).open(request, timeout=self._timeout) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            error.close()
            message = _ERROR_MESSAGES.get(error.code, f"DeepSeek 请求失败（HTTP {error.code}）。")
            raise DeepSeekError(message) from None
        except TimeoutError:
            raise DeepSeekError("DeepSeek 请求超时，请稍后重试。") from None
        except URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise DeepSeekError("DeepSeek 请求超时，请稍后重试。") from None
            raise DeepSeekError("无法连接 DeepSeek，请检查网络后重试。") from None
        except (OSError, HTTPException):
            raise DeepSeekError("DeepSeek 连接中断，请稍后重试。") from None

        if len(body) > MAX_RESPONSE_BYTES:
            raise DeepSeekError("DeepSeek 返回内容超出大小限制。")
        try:
            choice = json.loads(body)["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, TypeError, KeyError, IndexError):
            raise DeepSeekError("无法读取 DeepSeek 的回答，请稍后重试。") from None

        if not isinstance(content, str) or not content.strip():
            raise DeepSeekError("DeepSeek 未返回文字回答，请尝试换一种问法。")
        text = content.strip()
        if choice.get("finish_reason") == "length":
            text += "\n\n回答已达到长度限制。"
        return text
