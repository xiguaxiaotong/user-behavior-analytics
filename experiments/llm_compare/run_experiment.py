# -*- coding: utf-8 -*-
"""同一任务在三个候选上的实测对比。

候选 A：qwen2.5:7b（本地 Ollama，免费离线，单轮直出）
候选 B：deepseek-chat（DeepSeek 官方 API，按 token 计费，单轮直出）
候选 C：本项目实际使用的编码智能体（多轮对话 + 读写文件/运行测试等工具 + 人工审查）

用法：python experiments/llm_compare/run_experiment.py
输出：raw/*.txt（原始回复）、raw/code_*.py（抽取的代码）、results.json、results.md
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from cases import CASES  # noqa: E402
from evaluator import evaluate_code, evaluate_function, extract_code  # noqa: E402

PROMPT = (HERE / "task_prompt.md").read_text(encoding="utf-8").rsplit("\n---\n", 1)[-1].strip()
SYSTEM = "你是严谨的 Python 工程师，严格按需求实现，只输出代码。"


def _http_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 600) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_ollama(model: str) -> dict:
    t0 = time.perf_counter()
    out = _http_json("http://127.0.0.1:11434/api/chat", {
        "model": model,
        "stream": False,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": PROMPT}],
        "options": {"temperature": 0, "num_predict": 1800, "num_ctx": 4096},
    })
    return {
        "text": out.get("message", {}).get("content", ""),
        "latency_sec": round(time.perf_counter() - t0, 2),
        "tokens": {"prompt": out.get("prompt_eval_count"), "completion": out.get("eval_count")},
    }


def _deepseek_key() -> tuple[str, str]:
    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        env = Path(r"D:\ai-diagnosis-mvp\.env")
        if env.exists():
            for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("DEEPSEEK_API_KEY="):
                    key = line.split("=", 1)[1].strip()
                if line.startswith("DEEPSEEK_BASE_URL="):
                    base = line.split("=", 1)[1].strip().rstrip("/")
    return base.rstrip("/"), key


def call_deepseek(model: str) -> dict:
    base, key = _deepseek_key()
    if not key:
        raise RuntimeError("未找到 DEEPSEEK_API_KEY（环境变量或 D:\\ai-diagnosis-mvp\\.env）")
    t0 = time.perf_counter()
    out = _http_json(f"{base}/chat/completions", {
        "model": model,
        "temperature": 0,
        "max_tokens": 2000,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": PROMPT}],
    }, headers={"Authorization": f"Bearer {key}"})
    return {
        "text": out["choices"][0]["message"]["content"],
        "latency_sec": round(time.perf_counter() - t0, 2),
        "tokens": {"prompt": out.get("usage", {}).get("prompt_tokens"),
                   "completion": out.get("usage", {}).get("completion_tokens")},
    }


def builtin_candidate():
    """候选 C：直接调用本仓库的真实实现（清洗 R1–R7 + 指标 DAU）。"""
    import pandas as pd
    from uba.cleaner import EmptyInputError, clean_events
    from uba.metrics import daily_metrics, sessionize
    from uba.schema import RAW_COLUMNS

    def dau_by_day(rows):
        if not rows:
            return {}
        df = pd.DataFrame(rows, columns=list(RAW_COLUMNS)).astype("string")
        try:
            res = clean_events(df)
        except EmptyInputError:
            return {}
        if res.clean.empty:
            return {}
        daily = daily_metrics(sessionize(res.clean))
        return {str(d): int(v) for d, v in zip(daily["event_date"], daily["dau"])}

    return dau_by_day


def main() -> int:
    raw_dir = HERE / "raw"
    raw_dir.mkdir(exist_ok=True)
    results = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "cases": len(CASES), "candidates": []}

    # ---------- A. 本地 qwen2.5:7b ----------
    try:
        r = call_ollama("qwen2.5:7b")
        (raw_dir / "qwen25_7b.txt").write_text(r["text"], encoding="utf-8")
        code = extract_code(r["text"])
        ev = evaluate_code(code) if code else {"runnable": False, "passed": 0, "total": len(CASES),
                                               "error": "回复中未找到代码块", "details": []}
        if code:
            (raw_dir / "code_qwen25_7b.py").write_text(code, encoding="utf-8")
        results["candidates"].append({
            "id": "qwen2.5:7b", "vendor": "阿里通义（本地 Ollama）", "mode": "单轮直出",
            "latency_sec": r["latency_sec"], "tokens": r["tokens"], "extract_ok": bool(code), **ev,
        })
        print(f"[A] qwen2.5:7b  {ev['passed']}/{ev['total']}  {r['latency_sec']}s  tokens={r['tokens']}")
    except Exception as exc:
        print(f"[A] qwen2.5:7b 调用失败: {exc}")

    # ---------- B. deepseek-chat ----------
    try:
        r = call_deepseek("deepseek-chat")
        (raw_dir / "deepseek_chat.txt").write_text(r["text"], encoding="utf-8")
        code = extract_code(r["text"])
        ev = evaluate_code(code) if code else {"runnable": False, "passed": 0, "total": len(CASES),
                                               "error": "回复中未找到代码块", "details": []}
        if code:
            (raw_dir / "code_deepseek_chat.py").write_text(code, encoding="utf-8")
        results["candidates"].append({
            "id": "deepseek-chat", "vendor": "DeepSeek", "mode": "单轮直出",
            "latency_sec": r["latency_sec"], "tokens": r["tokens"], "extract_ok": bool(code), **ev,
        })
        print(f"[B] deepseek-chat {ev['passed']}/{ev['total']}  {r['latency_sec']}s  tokens={r['tokens']}")
    except Exception as exc:
        print(f"[B] deepseek-chat 调用失败: {exc}")

    # ---------- C. 内置编码智能体（本仓库真实实现） ----------
    t0 = time.perf_counter()
    ev = evaluate_function(builtin_candidate())
    results["candidates"].append({
        "id": "WorkBuddy 内置模型（多轮+工具）", "vendor": "腾讯 WorkBuddy", "mode": "多轮对话 + 读写文件/跑测试等工具调用 + 人工审查",
        "latency_sec": None, "tokens": None, "extract_ok": True, **ev,
        "note": "产出为本仓库 src/uba 的真实实现（清洗+去重+指标），经 49 例单元测试与 SQL 交叉校验",
    })
    print(f"[C] 内置智能体  {ev['passed']}/{ev['total']}  (本地回放 {time.perf_counter() - t0:.2f}s)")

    (HERE / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- results.md ----------
    lines = ["# 大模型同任务对比实验结果", "",
             f"生成时间：{results['generated_at']} ｜ 统一用例：{len(CASES)} 个（`cases.py`）", "",
             "| 候选 | 厂商 | 协作方式 | 单次耗时 | tokens(入/出) | 可执行 | 通过用例 | 失败用例 |",
             "|---|---|---|---|---|---|---|---|"]
    for c in results["candidates"]:
        tok = c["tokens"] or {}
        tok_s = f"{tok.get('prompt')}/{tok.get('completion')}" if tok else "—"
        lat = f"{c['latency_sec']}s" if c.get("latency_sec") else "多轮协作，不计单次"
        fails = [d["name"].split(" ")[0] for d in c["details"] if not d["ok"]]
        lines.append(f"| {c['id']} | {c['vendor']} | {c['mode']} | {lat} | {tok_s} | {'是' if c['runnable'] else '否'} | "
                     f"{c['passed']}/{c['total']} | {', '.join(fails) if fails else '—'} |")
    lines.append("")
    for c in results["candidates"]:
        bad = [d for d in c["details"] if not d["ok"]]
        if bad:
            lines.append(f"## {c['id']} 失败明细")
            for d in bad:
                lines.append(f"- **{d['name']}**：{d['msg']}")
            lines.append("")
    (HERE / "results.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
