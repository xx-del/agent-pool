"""失败语义分类：error + error_message 关键词规则 → 类别。

类别：timeout / network / auth / tool_missing / permission / parse / unknown。
规则匹配不区分大小写；error 名与 error_message 任一命中即归类；
error_message 优先级高于通用 error 名（如 "Error: timeout while waiting" → timeout）。
"""
from typing import Optional

_CATEGORY_KEYWORDS: dict = {
    "timeout": [
        "timeout", "timed out", "read timed", "超时",
    ],
    "network": [
        "connection", "network", "unreachable", "dns", "refused",
        "socket", "gaierror", "resolve", "网络",
    ],
    "auth": [
        "auth", "credential", "login", "unauthorized", "401",
        "403", "登录", "凭证", "publickey", "password incorrect",
        "username or password", "password is incorrect", "密码",
    ],
    "tool_missing": [
        "not found", "no such file", "module not found", "modulenotfound",
        "command not found", "filenotfound", "nosuchfile", "找不到", "不存在",
        "没有那个文件",
    ],
    "permission": [
        "permission denied", "not permitted", "permissionerror",
        "operation not permitted", "权限",
    ],
    "parse": [
        "jsondecodeerror", "parse", "invalid literal", "syntaxerror",
        "解析", "格式错误", "invalid json",
    ],
}

# 通用异常名（error/exception/valueerror/typeerror/runtimeerror 等）不列入任何
# 类别关键词表：即使出现在 error 名中也无法命中，误分类方向是 unknown 而非错误归类。
# （例如 "FileNotFoundError" 依赖 "filenotfound" 而非 "error" 命中）


def _text(*parts) -> str:
    return " ".join(str(p or "") for p in parts).lower()


def classify_error(error: Optional[str], error_message: Optional[str]) -> str:
    """返回失败类别；无法归类返回 'unknown'。"""
    err_txt = _text(error)
    msg_txt = _text(error_message)

    # 优先用 error_message（业务信号更具体）
    for category, words in _CATEGORY_KEYWORDS.items():
        if any(w in msg_txt for w in words):
            return category

    # 其次 error 名
    for category, words in _CATEGORY_KEYWORDS.items():
        if any(w in err_txt for w in words):
            return category

    return "unknown"