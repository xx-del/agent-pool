"""任务签名 _task_signature 的纯函数测试。"""

from generator import _task_signature


def test_same_step_different_date_same_signature():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261202 的 dianli.txt 备份")
    b = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261203 的 dianli.txt 备份")
    assert a == b


def test_different_steps_differ():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_1)")
    b = _task_signature("## 步骤: 删除旧输出 (ID: root_电力数据_step_2)")
    assert a != b
    # 同一 step ID、不同步骤名也必须区分（身份由步骤名承担，不由 ID 承担）
    c = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)")
    d = _task_signature("## 步骤: 删除旧输出 (ID: root_电力数据_step_2)")
    assert c != d


def test_whitespace_is_normalized():
    assert _task_signature("步骤:  备份\n\n旧文件") == _task_signature("步骤: 备份 旧文件")


def test_signature_is_16_hex_chars():
    s = _task_signature("任意任务描述")
    assert len(s) == 16 and all(c in "0123456789abcdef" for c in s)
