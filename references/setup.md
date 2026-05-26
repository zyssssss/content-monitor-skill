# Setup

## Prerequisites

```bash
# Install opencli
npm install -g @jackwener/opencli

# Install lark-cli
npm install -g @larksuite/cli

# Verify
opencli doctor     # must show Extension: connected
lark-cli version   # >= 1.0.37
```

## First-time setup

### 1. Create Feishu sheet

```bash
lark-cli sheets +create --title "选题监控日报" \
  --headers '["日期","平台","账号","标题","主题/观点","写作角度建议","互动数据","来源链接","监控批次"]'
```

Save the returned `spreadsheet_token` and `sheet_id`.

### 2. Create accounts file

`accounts/monitored-accounts.md`:

```markdown
# 选题监控账号列表
> 每天 08:00 自动抓取

## X / Twitter

- [ ] @dotey — 宝玉 (AI/Agent)
  url: https://x.com/dotey

## 小红书

- [ ] Gilbert🍃 — 宝玉 (AI工具/Vibe Coding)
  user_id: 634c09340000000012025f9e
```

### 3. Configure sheet token

Edit `scripts/account-content-monitor.sh`:

```bash
SHEET_URL="https://my.feishu.cn/sheets/YOUR_TOKEN"
SHEET_ID="your_sheet_id"
```

### 4. Register cron (OpenClaw)

```bash
openclaw cron add \
  --name "account-content-monitor" \
  --schedule '{"kind":"cron","expr":"0 8 * * *","tz":"Asia/Shanghai"}' \
  --session isolated \
  --payload '{"kind":"agentTurn","message":"cd /path/to/workspace && ./scripts/account-content-monitor.sh","toolsAllow":["exec","read"],"timeoutSeconds":300}'
```

## Chrome login requirements

| Site | Required for |
|------|-------------|
| x.com | `opencli twitter tweets` |
| xiaohongshu.com | `opencli xiaohongshu user` |

Log into both in Chrome before first run. If XHS session expires, you'll see:
`Malformed Xiaohongshu user snapshot: user store was not found`
→ Just re-open xiaohongshu.com in Chrome.
