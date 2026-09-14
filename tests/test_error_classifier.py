import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from error_classifier import classify_error


def test_timeout():
    assert classify_error("TimeoutError", "timed out after 30s") == "timeout"
    assert classify_error("", "执行超时") == "timeout"
    assert classify_error("ReadTimeout", "") == "timeout"


def test_network():
    assert classify_error("ConnectionError", "connection refused") == "network"
    assert classify_error("", "Network is unreachable") == "network"
    assert classify_error("socket.gaierror", "Name or service not known") == "network"


def test_auth():
    assert classify_error("", "401 Unauthorized") == "auth"
    assert classify_error("InvalidCredentials", "登录失败 凭证无效") == "auth"
    assert classify_error("", "Permission denied (publickey)") == "auth"
    assert classify_error("", "username or password is incorrect") == "auth"
    assert classify_error("", "Password is incorrect") == "auth"


def test_tool_missing():
    assert classify_error("FileNotFoundError", "No such file or directory") == "tool_missing"
    assert classify_error("", "command not found: nmap") == "tool_missing"
    assert classify_error("ModuleNotFoundError", "") == "tool_missing"
    assert classify_error("FileNotFoundError", "") == "tool_missing"


def test_permission():
    assert classify_error("PermissionError", "chmod: cannot access") == "permission"
    assert classify_error("", "operation not permitted") == "permission"


def test_parse():
    assert classify_error("json.JSONDecodeError", "Expecting value") == "parse"
    assert classify_error("", "解析失败") == "parse"
    assert classify_error("ValueError", "invalid literal for int()") == "parse"


def test_empty_and_unknown():
    assert classify_error("", "") == "unknown"
    assert classify_error(None, None) == "unknown"
    assert classify_error("SomeWeirdError", "随机业务错误 xyz") == "unknown"


def test_error_message_wins_for_plain_error():
    assert classify_error("Error", "timeout while waiting") == "timeout"
    assert classify_error("TimeoutError", "permission denied") == "permission"


def test_generic_error_names_stay_unknown():
    assert classify_error("ValueError", "some business failure") == "unknown"
    assert classify_error("RuntimeError", "") == "unknown"
def test_chinese_file_not_found():
    """中文"没有那个文件或目录"应归类为 tool_missing。"""
    assert classify_error(None, "cat: /x: 没有那个文件或目录") == "tool_missing"
    assert classify_error(None, "ls: 没有那个文件") == "tool_missing"
