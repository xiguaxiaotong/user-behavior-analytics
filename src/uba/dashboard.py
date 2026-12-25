# -*- coding: utf-8 -*-
"""看板生成：matplotlib 出图 + 单文件 HTML 汇总（离线可打开）。"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .schema import REASON_DESC, REASON_ORDER  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

BLUE = "#2563eb"
AMBER = "#d97706"
GREEN = "#059669"
SLATE = "#64748b"
RED = "#dc2626"
GRID = "#e5e7eb"


def _style(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cbd5e1")
    ax.spines["bottom"].set_color("#cbd5e1")
    ax.tick_params(colors="#334155", labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_dau(daily: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.4, 3.4), dpi=160)
    x = range(len(daily))
    ax.bar(x, daily["dau"], color=BLUE, width=0.62, label="DAU（去重活跃用户）")
    ax.set_xticks(list(x))
    ax.set_xticklabels([d[5:] for d in daily["event_date"]], fontsize=8.5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_ylim(0, daily["dau"].max() * 1.22)
    for i, v in enumerate(daily["dau"]):
        ax.text(i, v + daily["dau"].max() * 0.015, f"{v:,}", ha="center", va="bottom", fontsize=7.5, color="#334155")
    ax2 = ax.twinx()
    ax2.plot(list(x), daily["new_users"], color=AMBER, marker="o", markersize=3.5, linewidth=1.6, label="新用户")
    ax2.set_ylim(0, daily["new_users"].max() * 1.25)
    ax2.spines["top"].set_visible(False)
    ax2.tick_params(colors="#92400e", labelsize=8.5)
    ax2.set_ylabel("新用户", color="#92400e", fontsize=9)
    ax.set_ylabel("DAU", color="#1e3a8a", fontsize=9)
    _style(ax)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8.5, frameon=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_quality(stats: dict, path: Path) -> Path:
    by = stats["by_reason"]
    labels = [c.split("_", 1)[0] + " " + c.split("_", 1)[1] for c in REASON_ORDER][::-1]
    vals = [by[c] for c in REASON_ORDER][::-1]
    fig, ax = plt.subplots(figsize=(6.2, 3.4), dpi=160)
    colors = [SLATE if c.startswith(("R1", "R2")) else AMBER if c.startswith(("R3", "R4", "R5")) else RED for c in REASON_ORDER][::-1]
    ax.barh(labels, vals, color=colors, height=0.6)
    for i, v in enumerate(vals):
        ax.text(v + (max(vals) or 1) * 0.01, i, f"{v:,}", va="center", fontsize=8, color="#334155")
    span = max(vals) or 1
    ax.set_xlim(0, span * 1.18)
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.tick_params(labelsize=8.5)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_retention(ret: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(6.2, 3.4), dpi=160)
    d = ret.dropna(subset=["d1_rate"])
    x = range(len(d))
    w = 0.27
    for k, (col, color, name) in enumerate([("d1_rate", BLUE, "次日留存 D1"), ("d3_rate", AMBER, "3 日留存 D3"), ("d7_rate", GREEN, "7 日留存 D7")]):
        vals = d[col].fillna(0) * 100
        ax.bar([i + (k - 1) * w for i in x], vals, width=w, color=color, label=name)
    ax.set_xticks(list(x))
    ax.set_xticklabels([c[5:] for c in d["cohort_date"]], fontsize=8)
    ax.set_ylabel("留存率 (%)", fontsize=9)
    ax.legend(fontsize=8, frameon=False, ncol=3, loc="upper right")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_funnel(fun: pd.DataFrame, path: Path) -> Path:
    names = {"view": "浏览 view", "click": "点击 click", "cart": "加购 cart", "order": "下单 order"}
    fig, ax = plt.subplots(figsize=(8.4, 2.5), dpi=160)
    y = list(range(len(fun)))[::-1]
    vals = fun["users"].tolist()
    colors = [BLUE, "#3b82f6", AMBER, GREEN]
    ax.barh(y, vals, color=colors, height=0.62)
    for yy, v, conv in zip(y, vals, fun["conv_from_view"].tolist()):
        label = f"{v:,} 人" if abs(conv - 1.0) < 1e-9 else f"{v:,} 人（占浏览 {conv * 100:.1f}%）"
        ax.text(v + (max(vals) or 1) * 0.012, yy, label, va="center", fontsize=8.5, color="#334155")
    ax.set_yticks(y)
    ax.set_yticklabels([names[s] for s in fun["step"]], fontsize=9)
    ax.set_xlim(0, (max(vals) or 1) * 1.30)
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def _fmt(n: int) -> str:
    return f"{n:,}"


def build_dashboard(outdir: str | Path, stats: dict, daily: pd.DataFrame, ret: pd.DataFrame,
                    fun: pd.DataFrame, meta: dict) -> Path:
    outdir = Path(outdir)
    charts = outdir / "charts"
    if daily.empty or fun.empty:
        # 全部事件被隔离时：不出图，只给对账说明，避免图表在空数据上抛错
        rows = "".join(
            f"<tr><td><code>{c}</code></td><td>{REASON_DESC[c]}</td><td style='text-align:right'>{_fmt(stats['by_reason'][c])}</td></tr>"
            for c in REASON_ORDER
        )
        html = ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>用户行为分析看板</title></head>"
                "<body style=\"font-family:'Microsoft YaHei',sans-serif;padding:28px;color:#0f172a\">"
                "<h2>用户行为分析看板</h2><p style='color:#b45309'>本次运行没有有效事件（全部被隔离），不生成趋势图。"
                f"原始 {_fmt(stats['rows_in'])} 行，隔离 {_fmt(stats['rows_quarantined'])} 行。</p>"
                "<table border='0' cellspacing='0' cellpadding='6' style='font-size:13px;border-collapse:collapse'>"
                f"<tr style='color:#64748b'><th align='left'>原因码</th><th align='left'>规则说明</th><th align='right'>行数</th></tr>{rows}</table>"
                "</body></html>")
        html_path = outdir / "dashboard.html"
        html_path.write_text(html, encoding="utf-8")
        return html_path
    charts.mkdir(parents=True, exist_ok=True)
    p_dau = chart_dau(daily, charts / "dau_trend.png")
    p_q = chart_quality(stats, charts / "quality.png")
    p_r = chart_retention(ret, charts / "retention.png")
    p_f = chart_funnel(fun, charts / "funnel.png")

    avg_dau = int(daily["dau"].mean())
    peak = daily.loc[daily["dau"].idxmax()]
    d1 = ret["d1_rate"].dropna().mean() * 100 if ret["d1_rate"].notna().any() else 0.0
    order_rate = fun.loc[fun["step"] == "order", "conv_from_view"].iloc[0] * 100 if len(fun) else 0.0

    rows = "".join(
        f"<tr><td><code>{c}</code></td><td>{REASON_DESC[c]}</td><td style='text-align:right'>{_fmt(stats['by_reason'][c])}</td>"
        f"<td style='text-align:right'>{stats['by_reason'][c] / stats['rows_in'] * 100:.2f}%</td></tr>"
        for c in REASON_ORDER
    )
    timings = meta.get("timings_sec", {})
    parity = meta.get("parity", {})
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>用户行为分析看板 · 2026-09-01 ~ 2026-09-14</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #f1f5f9; font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif; color: #0f172a; }}
  .wrap {{ width: 1180px; margin: 0 auto; padding: 26px 0 34px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 18px; }}
  h1 {{ font-size: 22px; margin: 0 0 6px; letter-spacing: .5px; }}
  .sub {{ color: #64748b; font-size: 12.5px; }}
  .badge {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .cards {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 16px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; }}
  .card .k {{ color: #64748b; font-size: 12px; margin-bottom: 6px; }}
  .card .v {{ font-size: 24px; font-weight: 700; color: #0f172a; font-variant-numeric: tabular-nums; }}
  .card .d {{ color: #94a3b8; font-size: 11.5px; margin-top: 5px; }}
  .card.hl .v {{ color: {BLUE}; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }}
  .panel {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; }}
  .panel h2 {{ font-size: 13.5px; margin: 0 0 8px; color: #334155; font-weight: 600; }}
  .panel img {{ width: 100%; display: block; }}
  .full {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th {{ text-align: left; color: #64748b; font-weight: 600; padding: 6px 8px; border-bottom: 1px solid #e2e8f0; }}
  td {{ padding: 6px 8px; border-bottom: 1px solid #f1f5f9; }}
  code {{ background: #f1f5f9; padding: 1px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 12px; }}
  footer {{ color: #94a3b8; font-size: 11.5px; line-height: 1.9; margin-top: 8px; }}
  footer code {{ font-size: 11px; }}
</style></head>
<body><div class="wrap">
  <header>
    <div>
      <h1>用户行为分析看板</h1>
      <div class="sub">数据窗口 2026-09-01 ~ 2026-09-14（北京时间自然日）· 合成事件流 · seed=20261012</div>
    </div>
    <div class="badge">SQL 交叉校验 {('通过 ' + str(parity.get('days', 0)) + '/14 天') if parity.get('matched') else '未通过'}</div>
  </header>
  <div class="cards">
    <div class="card hl"><div class="k">平均 DAU</div><div class="v">{_fmt(avg_dau)}</div><div class="d">14 天均值（去重用户）</div></div>
    <div class="card"><div class="k">峰值 DAU</div><div class="v">{_fmt(int(peak['dau']))}</div><div class="d">{peak['event_date']}（活动日）</div></div>
    <div class="card"><div class="k">有效事件</div><div class="v">{_fmt(stats['rows_clean'])}</div><div class="d">原始 {_fmt(stats['rows_in'])} 行 · 有效 {stats['valid_ratio'] * 100:.2f}%</div></div>
    <div class="card"><div class="k">隔离脏数据</div><div class="v">{_fmt(stats['rows_quarantined'])}</div><div class="d">重复率 {stats['duplicate_ratio'] * 100:.2f}%</div></div>
    <div class="card"><div class="k">次日留存 / 下单转化</div><div class="v">{d1:.1f}%</div><div class="d">下单用户占浏览 {order_rate:.1f}%</div></div>
  </div>
  <div class="full"><h2>① 按日活跃用户（DAU）与新用户</h2><img src="charts/dau_trend.png"></div>
  <div class="full"><h2>② 去重用户转化漏斗</h2><img src="charts/funnel.png"></div>
  <div class="grid">
    <div class="panel"><h2>③ 按首活日分组的留存率</h2><img src="charts/retention.png"></div>
    <div class="panel"><h2>④ 隔离区构成（脏数据原因码）</h2><img src="charts/quality.png"></div>
  </div>
  <div class="full"><h2>⑤ 清洗对账明细（每条原因码的规则说明）</h2>
    <table><tr><th style="width:170px">原因码</th><th>规则说明</th><th style="text-align:right;width:90px">行数</th><th style="text-align:right;width:80px">占比</th></tr>
    {rows}
    <tr><td><b>保留</b></td><td>通过全部规则的有效事件（进入指标计算）</td><td style="text-align:right"><b>{_fmt(stats['rows_clean'])}</b></td><td style="text-align:right"><b>{stats['valid_ratio'] * 100:.2f}%</b></td></tr>
    </table>
  </div>
  <footer>
    数据 sha256 <code>{meta.get('input_sha256', '')}</code><br>
    uba {meta.get('version', '')} · pandas {meta.get('pandas', '')} · duckdb {meta.get('duckdb', '')} · 耗时 加载 {timings.get('load', 0)}s / 清洗 {timings.get('clean', 0)}s / 指标 {timings.get('metrics', 0)}s / SQL {timings.get('sql', 0)}s / 合计 {timings.get('total', 0)}s
  </footer>
</div></body></html>"""
    html_path = outdir / "dashboard.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path
