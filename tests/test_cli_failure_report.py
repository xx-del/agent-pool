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