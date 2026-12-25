"""uba —— 基于大数据的用户行为分析系统（选题 03）。

包入口只暴露版本号；具体能力见各子模块：
    schema     字段定义、清洗规则码与口径常量（全项目单一事实来源）
    generator  合成事件流生成器（含受控脏数据注入）
    cleaner    清洗与隔离区
    dedupe     去重规则 D1/D2
    metrics    DAU / 留存 / 会话 / 漏斗
    sql_engine DuckDB SQL 独立实现（交叉校验用）
    pipeline   端到端编排
    dashboard  HTML 看板与图表
"""

__version__ = "1.0.0"
