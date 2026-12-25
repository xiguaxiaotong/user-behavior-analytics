"""命令行入口：python -m uba <gen|run|verify>"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from . import __version__
from .generator import GenConfig, write_dataset
from .pipeline import compare_dau, load_raw, run_pipeline, sha256_of
from .schema import REASON_DESC, REASON_ORDER
from .sql_engine import dau_by_day


def _print_run_report(input_csv: Path, res) -> None:
    s = res.stats
    t = res.meta["timings_sec"]
    size_mb = input_csv.stat().st_size / 1024 / 1024
    print(f"uba v{__version__}  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  python {res.meta['python']} / pandas {res.meta['pandas']} / duckdb {res.meta['duckdb']}")
    print()
    print(f"[1/4] 读取原始数据  {input_csv}")
    print(f"      {s['rows_in']:,} 行  |  {size_mb:.1f} MB  |  sha256 {res.meta['input_sha256'][:16]}…  |  {t['load']:.2f}s")
    print("[2/4] 清洗与隔离    R1 时间解析 → R2 窗口 → R3 事件类型 → R4 用户归属 → R5 机器人 → R6/R7 去重")
    print(f"      {s['rows_in']:,} → {s['rows_clean']:,} 条有效 ({s['valid_ratio'] * 100:.2f}%)  |  {s['rows_quarantined']:,} 条隔离  |  {t['clean']:.2f}s")
    for code in REASON_ORDER:
        print(f"      {code:<22}{s['by_reason'][code]:>8,}   {REASON_DESC[code][:28]}")
    dau = pd.read_csv(res.outputs["dau"])
    ret = pd.read_csv(res.outputs["retention"])
    fun = pd.read_csv(res.outputs["funnel"])
    print(f"[3/4] 指标计算      {len(dau)} 天  |  会话切分 {t['sessionize']:.2f}s  |  指标 {t['metrics']:.2f}s")
    peak = dau.loc[dau["dau"].idxmax()]
    print(f"      DAU 区间 {dau['dau'].min():,} ~ {dau['dau'].max():,}（峰值 {peak['event_date']}）  |  平均 {dau['dau'].mean():,.0f}")
    print(f"      D1 平均留存 {ret['d1_rate'].dropna().mean() * 100:.1f}%  |  浏览→下单转化 {fun.loc[fun['step'] == 'order', 'conv_from_view'].iloc[0] * 100:.1f}%")
    p = res.parity
    print("[4/4] SQL 交叉校验  DuckDB 独立实现（清洗+去重+归日 一条 SQL）")
    if p["checked"]:
        mark = "一致 ✓" if p["matched"] else f"不一致 ✗（{len(p['mismatches'])} 天有差异）"
        print(f"      {p['days']}/{p['days']} 天  DAU 与事件数 {mark}  |  SQL 耗时 {t.get('sql', 0):.2f}s")
    else:
        print("      已跳过（--no-sql）")
    if "dashboard" in res.outputs:
        print(f"看板  {res.outputs['dashboard'].as_posix()}  |  总耗时 {t['total']:.1f}s")


def cmd_gen(args: argparse.Namespace) -> int:
    cfg = GenConfig(seed=args.seed, n_users=args.users, bots=args.bots)
    m = write_dataset(Path(args.out), cfg)
    print(f"已生成 {Path(args.out) / 'events.csv'}")
    print(f"  seed={m['seed']}  users={cfg.n_users:,}  days={cfg.days}  bots={m['bot_events']:,} 行")
    print(f"  总行数 {m['total_rows']:,}  |  {m['file_bytes'] / 1024 / 1024:.1f} MB  |  sha256 {m['sha256']}")
    print("  注入清单:", ", ".join(f"{k}={v:,}" for k, v in m["injections"].items()))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    input_csv = Path(args.input)
    if not input_csv.exists():
        print(f"输入文件不存在: {input_csv}（先执行 python -m uba gen）", file=sys.stderr)
        return 2
    res = run_pipeline(input_csv, Path(args.outdir), sql_check=not args.no_sql,
                       with_dashboard=not args.no_dashboard)
    _print_run_report(input_csv, res)
    return 0 if res.parity["matched"] in (True, None) else 1


def cmd_verify(args: argparse.Namespace) -> int:
    input_csv = Path(args.input)
    outdir = Path(args.outdir)
    # 先确认给定输入与上次运行的数据一致，避免“拿 A 的数据比 B 的结果”
    meta = {}
    if (outdir / "meta.json").exists():
        import json
        meta = json.loads((outdir / "meta.json").read_text(encoding="utf-8"))
    digest = sha256_of(input_csv)
    if meta and meta.get("input_sha256") not in (None, digest):
        print(f"输入文件 sha256 与 {outdir}/meta.json 记录不一致：数据已变更，请先重新运行 uba run", file=sys.stderr)
        return 2
    pd_daily = pd.read_csv(outdir / "dau.csv")
    sql_daily = dau_by_day(input_csv)
    r = compare_dau(pd_daily, sql_daily)
    print(f"verify: {r['days']} 天逐日比对 -> {'一致 ✓' if r['matched'] else '不一致 ✗'}")
    for m in r["mismatches"]:
        print(f"  {m['event_date']}: pandas dau={m['dau_pd']} sql dau={m['dau_sql']} | events {m['events_pd']} vs {m['events_sql']}")
    return 0 if r["matched"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="uba", description="基于大数据的用户行为分析系统")
    p.add_argument("--version", action="version", version=f"uba {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gen", help="生成合成事件流与注入清单")
    g.add_argument("--out", default="data/raw")
    g.add_argument("--seed", type=int, default=20261012)
    g.add_argument("--users", type=int, default=24000)
    g.add_argument("--bots", type=int, default=60)
    g.set_defaults(func=cmd_gen)

    r = sub.add_parser("run", help="运行完整流水线并生成看板")
    r.add_argument("--input", default="data/raw/events.csv")
    r.add_argument("--outdir", default="outputs")
    r.add_argument("--no-sql", action="store_true")
    r.add_argument("--no-dashboard", action="store_true")
    r.set_defaults(func=cmd_run)

    v = sub.add_parser("verify", help="仅做 SQL 交叉校验")
    v.add_argument("--input", default="data/raw/events.csv")
    v.add_argument("--outdir", default="outputs")
    v.set_defaults(func=cmd_verify)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
