# -*- coding: utf-8 -*-
"""评测器：从模型回复里抽取代码块 → 在隔离命名空间执行 → 跑 13 个用例。"""
from __future__ import annotations

import copy
import re
import traceback

from cases import CASES


def extract_code(text: str) -> str | None:
    """抽取第一个 ```python / ``` 代码块；没有代码块时返回 None。"""
    if not text:
        return None
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    if m:
        return m.group(1)
    return None


def _norm(d) -> dict[str, int]:
    if not isinstance(d, dict):
        raise TypeError(f"返回值应为 dict，实际为 {type(d).__name__}")
    return {str(k): int(v) for k, v in d.items()}


def evaluate_code(code: str) -> dict:
    """执行候选代码并逐例评测，返回可写入结果表的字典。"""
    result = {"runnable": False, "error": None, "passed": 0, "total": len(CASES), "details": []}
    ns: dict = {}
    try:
        exec(compile(code, "<candidate>", "exec"), ns)
    except Exception as exc:  # 语法错误 / import 错误 / 顶层异常
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["details"] = [{"name": c["name"], "ok": False, "msg": "代码无法执行"} for c in CASES]
        return result
    fn = ns.get("dau_by_day")
    if not callable(fn):
        result["error"] = "未定义函数 dau_by_day"
        result["details"] = [{"name": c["name"], "ok": False, "msg": "缺少入口函数"} for c in CASES]
        return result
    result["runnable"] = True
    for c in CASES:
        try:
            got = _norm(fn(copy.deepcopy(c["rows"])))
            ok = got == c["expected"]
            msg = "" if ok else f"期望 {c['expected']} 实际 {got}"
        except Exception as exc:
            ok, msg = False, f"{type(exc).__name__}: {exc}"
        result["details"].append({"name": c["name"], "ok": ok, "msg": msg})
        if ok:
            result["passed"] += 1
    return result


def evaluate_function(fn) -> dict:
    """直接评测一个 Python 可调用对象（用于内置智能体的真实工程实现）。"""
    result = {"runnable": True, "error": None, "passed": 0, "total": len(CASES), "details": []}
    for c in CASES:
        try:
            got = _norm(fn(copy.deepcopy(c["rows"])))
            ok = got == c["expected"]
            msg = "" if ok else f"期望 {c['expected']} 实际 {got}"
        except Exception as exc:
            ok, msg = False, f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=1)}"
        result["details"].append({"name": c["name"], "ok": ok, "msg": msg})
        if ok:
            result["passed"] += 1
    return result
