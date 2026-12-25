# 基于大数据的用户行为分析系统（uba）

> 大数据综合实训 · 选题 03 · 江西水利电力大学 信息工程学院
> 董小烔（2023102464）

离线用户行为分析流水线：合成事件流 → 清洗隔离 → 三层去重 → 按北京时间自然日统计 DAU / 留存 / 漏斗 → 质量报告与可视化看板，并用 DuckDB SQL 独立实现做逐日交叉校验。

## 快速开始

```bash
python -m pip install -r requirements.txt
set PYTHONPATH=src            # PowerShell: $env:PYTHONPATH="src"
python -m uba gen             # 生成 data/raw/events.csv（确定性，seed=20261012）
python -m uba run             # 清洗 + 指标 + SQL 校验 + 看板 -> outputs/
python -m pytest -q           # 运行测试
```

## 目录

| 路径 | 说明 |
|---|---|
| `src/uba/` | 流水线源码（generator / cleaner / dedupe / metrics / sql_engine / pipeline / dashboard / cli） |
| `tests/` | 单元测试、异常测试、回归测试、SQL 交叉校验 |
| `docs/` | 需求规格、总体设计、详细设计、过程记录（AI 决策、里程碑、测试记录、代码审查等） |
| `experiments/llm_compare/` | 同一任务在多个大模型上的对比实验脚本与结果 |
| `data/` | `raw/` 为生成数据（不入库），`samples/` 为可读样例 |
| `outputs/` | 运行产物：指标 CSV、质量报告、隔离区、看板 |

详细口径见 `docs/00-需求规格.md`，设计与复现步骤见 `docs/design/` 与 `docs/process/`。
