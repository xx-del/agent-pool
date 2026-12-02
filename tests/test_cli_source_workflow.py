#!/usr/bin/env python3
"""K2 回归：CLI 的 execute / execute-batch / execute-full 支持 --source-workflow。

背景：生产库 15,415 个 agent 的 source_workflow 全为 NULL，因为 CLI 从未暴露
该参数；matcher 的工作流隔离分支因此是死代码。本测试锁定三件事：
  a) 三个子命令都能解析 --source-workflow；
  b) execute / execute-full 把值传给 orchestrator.execute(source_workflow=...)，
     execute-batch 把它注入每个 task dict 后交给 batch_execute；
  c) 不传时为 None / 不改动 task dict（保持旧行为）。

隔离策略：bin/agent-pool 无 .py 后缀，用 importlib 从路径加载；orchestrator
与 batch 用的 Orchestrator 全部替换为捕获替身，测试不碰生产库。
"""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
CLI_PATH = ROOT / "bin" / "agent-pool"

sys.path.insert(0, str(ROOT / "src"))

import config as app_config  # noqa: E402
import database  # noqa: E402


def _load_cli():
    # bin/agent-pool 无 .py 后缀，spec_from_file_location 返回 None，需显式 loader。
    name = "agent_pool_cli_k2"
    loader = SourceFileLoader(name, str(CLI_PATH))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class _FakeOrchestrator:
    """替换 bin 模块内的 orchestrator 单例，捕获 execute 调用。"""

    def __init__(self):
        self.calls = []

    def execute(self, description, **kwargs):
        self.calls.append({"description": description, "kwargs": kwargs})
        return {
            "success": True,
            "type": "execution_plan",
            "agent_id": "agent-x",
            "task_id": "task-x",
            "strategy": "plan",
            "execution": {"type": "tool_call_request", "params": {"goal": "步骤: 备份"}},
            "pending_instructions": [],
        }


class _FakeBatchOrchestrator:
    """替换 orchestrator 模块的 Orchestrator，捕获 batch_execute 入参。"""

    last = None

    def __init__(self, *args, **kwargs):
        pass

    def batch_execute(self, tasks, parallel=True, match_only=False):
        _FakeBatchOrchestrator.last = {"tasks": tasks}
        return {"tool": "delegate_task", "parallel": parallel, "params": {"tasks": tasks}}


@pytest.fixture()
def cli(tmp_path, monkeypatch):
    # 双保险：即使替身漏了某条路径，DB 也指向临时目录而不是生产库。
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(app_config, "DB_PATH", db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)
    monkeypatch.setattr(app_config, "POOL_DIR", tmp_path)
    monkeypatch.setattr(database, "POOL_DIR", tmp_path)
    database.reset_db_connection()

    mod = _load_cli()
    fake = _FakeOrchestrator()
    monkeypatch.setattr(mod, "orchestrator", fake)
    monkeypatch.setattr(sys.modules["orchestrator"], "Orchestrator", _FakeBatchOrchestrator)
    _FakeBatchOrchestrator.last = None
    return mod, fake


def _run(cli_mod, monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["agent-pool"] + argv)
    cli_mod.main()


def test_three_subcommands_parse_source_workflow(cli, monkeypatch):
    """a) 三个子命令都能解析 --source-workflow 并在分发后拿到该值。"""
    mod, fake = cli

    # execute
    _run(mod, monkeypatch, ["execute", "步骤: 备份", "--source-workflow", "电力数据", "--json"])
    assert fake.calls[-1]["kwargs"].get("source_workflow") == "电力数据"

    # execute-full
    _run(mod, monkeypatch, ["execute-full", "步骤: 备份", "--source-workflow", "电力数据"])
    assert fake.calls[-1]["kwargs"].get("source_workflow") == "电力数据"

    # execute-batch：CLI 级 --source-workflow 注入每个 task dict
    tasks = '[{"description": "步骤: 备份"}, {"description": "步骤: 校验"}]'
    _run(mod, monkeypatch, ["execute-batch", "--tasks", tasks,
                            "--source-workflow", "电力数据", "--json"])
    sent = _FakeBatchOrchestrator.last["tasks"]
    assert [t.get("source_workflow") for t in sent] == ["电力数据", "电力数据"]


def test_execute_passes_source_workflow_to_orchestrator(cli, monkeypatch):
    """b) execute 以关键字参数 source_workflow= 传给 orchestrator（不是塞进 description）。"""
    mod, fake = cli
    _run(mod, monkeypatch, ["execute", "步骤: 备份", "--source-workflow", "电力数据", "--json"])
    call = fake.calls[-1]
    assert call["description"] == "步骤: 备份"
    assert call["kwargs"]["source_workflow"] == "电力数据"


def test_default_without_flag_stays_none(cli, monkeypatch):
    """c) 不传 --source-workflow：kwargs 为 None，batch 的 task dict 不被改写。"""
    mod, fake = cli

    _run(mod, monkeypatch, ["execute", "步骤: 备份", "--json"])
    assert fake.calls[-1]["kwargs"]["source_workflow"] is None

    _run(mod, monkeypatch, ["execute-full", "步骤: 备份"])
    assert fake.calls[-1]["kwargs"]["source_workflow"] is None

    tasks = '[{"description": "步骤: 备份"}]'
    _run(mod, monkeypatch, ["execute-batch", "--tasks", tasks, "--json"])
    sent = _FakeBatchOrchestrator.last["tasks"]
    assert "source_workflow" not in sent[0]
