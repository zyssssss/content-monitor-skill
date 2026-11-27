# 选题雷达：从内容采样到可追溯决策

## 解决的问题

浏览多个内容平台时，容易把累计播放当作增长、把对标账号当成平台整体趋势，或者在自动同步时覆盖人工处理状态。这个工具将数据处理、排序、证据说明和飞书同步拆开。

## 工作流

1. 通过可用的授权入口采样公开内容元数据；保留标题、来源、发布时间、互动及采样时间。
2. 用统一 JSON 输入，区分关键词热点 `platform_hotspot` 与对标账号 `competitor_account`。
3. 过滤时间窗以外的内容，用显式别名合并主题；对标记录在历史足够时计算同龄内容中位数、MAD和相对表现。
4. 组合需求、增长、对标异常、账号适配、跨平台和供给缺口信号；缺失信号保留为缺失，并显示证据权重覆盖度。
5. 输出 Markdown 与四张飞书表的记录：全平台热点、对标账号选题、内容证据、运行记录。
6. 同步时按主题或证据键查找记录，新增记录与指标更新分别处理，不覆盖人工“处理状态”。

## AI 与脚本分别做什么

- AI/Agent：理解需求、辅助构造主题定义、基于证据解释候选、协助维护工作流。
- Python：结构化处理、时间过滤、确定性评分、记录同步。
- 人工：登录与授权、核对采样、判断选题价值及发布。

脚本不是大模型训练、RAG引擎或经过验证的爆款预测器。`confidence` 反映可用信号权重，不是统计置信概率；机会分不能称为起爆概率。单次快照无法证明增长，跨平台出现也不自动证明共同增长。部分信号来自输入，不是脚本自动发现。

## 运行

Python 3.10+，离线处理仅用标准库。从仓库根目录：

```bash
python3 topic-radar/scripts/topic_radar.py \
  --input topic-radar/tests/fixtures/sample.json \
  --output /tmp/topic-radar-demo.json \
  --report /tmp/topic-radar-demo.md \
  --feishu-dir /tmp/topic-radar-feishu-demo
python3 -m unittest discover -s topic-radar/tests -v
```

`tests/fixtures/sample.json` 全部为虚构测试数据，用于检验算法分支，不是抓取到的真实账号、真实指标或实际业务结果。测试覆盖分流、缺失增长、历史基线、时间过滤、非法来源、飞书预览及人工状态保护。

飞书同步默认预览，需要自行提供以下环境变量和相应表结构：

- `TOPIC_RADAR_BASE_TOKEN`
- `TOPIC_RADAR_PLATFORM_TOPIC_TABLE_ID`
- `TOPIC_RADAR_COMPETITOR_TOPIC_TABLE_ID`
- `TOPIC_RADAR_EVIDENCE_TABLE_ID`
- `TOPIC_RADAR_RUN_TABLE_ID`

```bash
python3 topic-radar/scripts/sync_feishu.py --input /tmp/topic-radar-demo.json
# 核对目标和预览后，由使用者显式选择 --write；运行前需配置自己的授权。
```

表字段可参照 `topic_radar.py` 的四个 `*_to_feishu` 映射函数及同步脚本的 `TABLES`。真实环境的字段类型、时区、同批重复键、并发与失败重试还需要结合目标表验证；这里的8项测试不证明所有场景已覆盖。

## 实际使用与公开复现的边界

本地运行记录证明该流程已用于个人选题研究，包含小红书/B站有限采样、候选过滤、选题分析及飞书记录。浏览器采样仍有人工/Agent参与，不能称为无人值守全平台抓取。真实账户、内容样本和飞书配置未随本次更新公开，因此这里可复现的是离线处理和测试，而非某次完整线上采集。

本项目用 AI 编程助手辅助实现；公开代码是实现证据，不单独证明作者独立手写全部代码、外部用户规模、效率提升或商业收益。
