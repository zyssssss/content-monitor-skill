---
name: content-monitor
description: "Monitor X/Twitter and Xiaohongshu accounts daily for topic themes, writing angles, and content insights. Fetches via opencli, summarizes via classifier, outputs to Feishu sheets."
metadata:
  requires:
    bins: ["opencli"]
    tools: ["opencli", "lark-cli"]
---

# Content Monitor

Track important accounts' 7-day content themes and writing angles automatically.

## Flow

1. **Account list** → `accounts/monitored-accounts.md` (editable markdown)
2. **Fetch** → `opencli twitter tweets` / `opencli xiaohongshu user`
3. **Analyze** → Python classifier extracts topic + writing angle from content
4. **Store** → Append to Feishu sheet via `lark-cli sheets +append`
5. **Schedule** → Daily 08:00 Asia/Shanghai via OpenClaw cron

## Files

| File | Purpose |
|------|---------|
| `scripts/account-content-monitor.sh` | Main entrypoint: parse accounts → fetch → analyze → sheet |
| `scripts/analyze_content.py` | Classifier: extract topic summary and writing angle suggestion from X/XHS content |
| `scripts/merge_rows.py` | JSON merge helper (avoid shell quoting issues) |
| `references/setup.md` | Account file format, Feishu sheet creation, cron registration |

## Account list format (`accounts/monitored-accounts.md`)

```markdown
## X / Twitter

- [ ] @username — Display Name (tags)
  url: https://x.com/username

## 小红书

- [ ] DisplayName — 备注
  user_id: xiaohongshu_user_id_hex
```

## Usage

```bash
# One-time run
cd /path/to/workspace
./scripts/account-content-monitor.sh

# In isolated cron (OpenClaw):
# cron job ID registered, runs daily at 08:00
```

## Constraints

- `opencli` Browser Bridge extension must be connected (`opencli doctor`)
- Chrome must be logged into target sites (X, Xiaohongshu)
- `lark-cli` configured for Feishu sheet access
- Accounts file at `accounts/monitored-accounts.md` relative to workspace root
