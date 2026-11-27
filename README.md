# 内容监控与选题雷达

把公开内容的有限采样，整理成可追溯的选题队列与飞书记录。这里包括两条可独立使用的路径：

- 原有账号监控 Skill：[SKILL.md](SKILL.md)，原脚本继续保留在 `scripts/`。
- 新增选题雷达：[topic-radar/README.md](topic-radar/README.md)，包含标准化数据评分、证据缺口与飞书分表同步工具。

项目由个人需求驱动，使用 AI 编程助手辅助实现与迭代。代码或文档存在不等于已有商业客户、增长效果或经过校准的预测能力。

## 快速体验

无需平台登录、密钥或安装第三方 Python 包，可以用仓库中的虚构样本运行离线处理：

```bash
python3 topic-radar/scripts/topic_radar.py \
  --input topic-radar/tests/fixtures/sample.json \
  --output /tmp/topic-radar-demo.json \
  --report /tmp/topic-radar-demo.md
python3 -m unittest discover -s topic-radar/tests -v
```

真实采集需要用户可用的官方或已授权入口，当前脚本不内置小红书/B站自动登录采集。飞书写入需要用户自己的 `lark-cli`、授权与表结构；离线示例不会联网写入。

## 最新整理

2026-11-28：整理已有选题雷达评分与同步代码，加入可运行的虚构样本和8项现有回归测试。只发布通用代码、说明和测试，不包含真实用户内容库、账号配置、密钥、简历或客户资料。
