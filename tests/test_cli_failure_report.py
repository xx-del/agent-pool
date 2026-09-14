import json
import subprocess
import sys
import os

CLI = os.path.expanduser("~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool")


def _run(*args):
    p = subprocess.run([sys.executable, CLI, *args], capture_output=True, text=True, timeout=120)
    return p


def test_cleanup_tasks_report_mode_is_readonly():
    p = _run("cleanup-tasks", "--mode", "report")
    assert p.returncode == 0, p.stderr[:300]
    out = p.stdout[p.stdout.find("{"):]
    data = json.loads(out)
    assert "stale_running" in data


def test_failure_report_runs_and_prints_json():
    p = _run("failure-report", "--json")
    assert p.returncode == 0, p.stderr[:300]
    out = p.stdout[p.stdout.find("{"):]
    data = json.loads(out)
    assert "stats" in data and "by_category" in data and "weaknesses" in data


def test_failure_report_human_readable_no_crash():
    """人类可读分支（无 --json）冒烟：退出码 0 且输出非空。"""
    p = _run("failure-report")
    assert p.returncode == 0, p.stderr[:300]
    assert p.stdout.strip(), "人类可读分支应输出报表内容"


def test_failure_report_import_error_exits_nonzero(tmp_path):
    """failure_clusterer 未就绪时必须非零退出。

    审查点 P2-2：旧实现打印 JSON 后 return（exit 0），按返回码判定的自动化
    会把"未就绪"降级误判为成功。这里用 wrapper 打补丁 builtins.__import__，
    使 import failure_clusterer 抛 ImportError，再 runpy 执行 CLI 本体。
    """
    wrapper = tmp_path / "run_cli_missing_clusterer.py"
    wrapper.write_text(
        "import builtins, runpy, sys\n"
        f"CLI = {CLI!r}\n"
        "orig = builtins.__import__\n"
        "def patched(name, *a, **k):\n"
        "    if name.split('.')[0] == 'failure_clusterer':\n"
        "        raise ImportError('simulated missing failure_clusterer')\n"
        "    return orig(name, *a, **k)\n"
        "builtins.__import__ = patched\n"
        "sys.argv = [CLI, 'failure-report', '--json']\n"
        "runpy.run_path(CLI, run_name='__main__')\n"
    )
    p = subprocess.run(
        [sys.executable, str(wrapper)], capture_output=True, text=True, timeout=120
    )
    assert p.returncode != 0, f"降级不应 exit 0，stdout={p.stdout[:300]}"
    assert "failure_clusterer" in (p.stderr + p.stdout)


def test_cleanup_tasks_days_flag_is_passed_through():
    """--days 必须透传到 report_stale（旧实现恒用默认 7 天）。"""
    p = _run("cleanup-tasks", "--mode", "report", "--days", "30")
    assert p.returncode == 0, p.stderr[:300]
    data = json.loads(p.stdout[p.stdout.find("{"):])
    assert data["days"] == 30
