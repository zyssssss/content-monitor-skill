#!/bin/zsh
# account-content-monitor.sh
# 每天 08:00 运行：监控 X/小红书重要账号的 7 天选题/写作角度
#
# 依赖: opencli (v1.8+), lark-cli, accounts/monitored-accounts.md
# 输出: 飞书电子表格 "选题监控日报" (token: HjOBsbi5xhmwCQt9r1PcO1gSnrb)
#       飞书私信摘要

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$SCRIPT_DIR" || exit 1

ACCOUNTS_FILE="accounts/monitored-accounts.md"
SHEET_URL="https://my.feishu.cn/sheets/HjOBsbi5xhmwCQt9r1PcO1gSnrb"
SHEET_ID="803a73"
BATCH_TAG=$(date '+%Y-%m-%d')
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

log() { echo "[$(date '+%H:%M:%S')] $*"; }

# Verify opencli
log "=== 选题监控 $BATCH_TAG ==="
if ! opencli doctor 2>&1 | grep -q "Extension: connected"; then
    log "ERROR: opencli extension not connected, aborting."
    exit 1
fi

# ============================================================
# Step 1: Parse monitored-accounts.md → JSON
# ============================================================
log "Parsing $ACCOUNTS_FILE..."
ACCOUNTS_JSON=$(python3 <<'PYEOF'
import json, re

accounts = []
current_platform = None
current_name = None

with open("accounts/monitored-accounts.md") as f:
    for line in f:
        line = line.rstrip()
        stripped = line.strip()
        
        # Skip comments/empty
        if not stripped or stripped.startswith("# ") or stripped.startswith(">"):
            continue
            
        # Detect platform headers
        if re.match(r'^##\s+(X|Twitter)', stripped):
            current_platform = "x"
            continue
        if re.match(r'^##\s+小红书', stripped):
            current_platform = "xiaohongshu"
            continue
        
        # Detect account name line: "- [ ] name — note"
        m = re.match(r'-\s*\[\s*\]\s+(.+?)\s*[\u2014\u2013\-]\s*(.+)', stripped)
        if m:
            current_name = m.group(1).strip()
            continue
        
        # Detect URL or user_id
        m_url = re.match(r'url:\s*(.+)', stripped)
        m_id = re.match(r'user_id:\s*(.+)', stripped)
        
        if m_url and current_platform and current_name:
            accounts.append({
                "platform": current_platform,
                "name": current_name,
                "identifier": m_url.group(1).strip().rstrip("/"),
                "note": ""
            })
            current_name = None
        elif m_id and current_platform and current_name:
            accounts.append({
                "platform": current_platform,
                "name": current_name,
                "identifier": m_id.group(1).strip(),
                "note": ""
            })
            current_name = None

print(json.dumps(accounts, ensure_ascii=False))
PYEOF
)

ACCOUNT_COUNT=$(echo "$ACCOUNTS_JSON" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")
log "Found $ACCOUNT_COUNT active accounts"

# ============================================================
# Step 2: Fetch content for each account
# ============================================================
echo '[]' > /tmp/xh_monitor_allrows.json
ALL_ROWS='[]'
SUMMARY_LINES=()

for row in $(echo "$ACCOUNTS_JSON" | python3 -c "
import json, sys
data = json.load(sys.stdin)
for i, a in enumerate(data):
    print(f'{i}|{a[\"platform\"]}|{a[\"name\"]}|{a[\"identifier\"]}')
"); do

    IFS='|' read -r idx platform name identifier <<< "$row"
    log "[$((idx+1))/$ACCOUNT_COUNT] $platform: $name"
    
    if [[ "$platform" == "x" ]]; then
        # Extract handle from URL
        handle="${identifier##*/}"
        handle="${handle%%\?*}"
        log "  Fetching X @${handle}..."
        OUTFILE=$(mktemp /tmp/xh_monitor_x_XXXX.json)
        opencli twitter tweets "${handle}" --limit 50 -f json 2>/dev/null > "$OUTFILE" || {
            log "  WARN: fetch failed for @${handle}"
            rm -f "$OUTFILE"
            continue
        }
        FILTERED=$(mktemp /tmp/xh_monitor_xf_XXXX.json)
        python3 -c "
import json
data = json.load(open('$OUTFILE'))
originals = [t for t in data if not t.get('is_retweet') and not t.get('is_reply')]
json.dump(originals[:20], open('$FILTERED','w'))
print(f'  Got {len(data)} tweets → {len(originals[:20])} originals')
"
        rm -f "$OUTFILE"
        
    elif [[ "$platform" == "xiaohongshu" ]]; then
        log "  Fetching 小红书 $name..."
        OUTFILE=$(mktemp /tmp/xh_monitor_xhs_XXXX.json)
        opencli xiaohongshu user "${identifier}" --limit 20 -f json 2>/dev/null > "$OUTFILE" || {
            log "  WARN: fetch failed for $name"
            rm -f "$OUTFILE"
            continue
        }
        FILTERED=$(mktemp /tmp/xh_monitor_xhsf_XXXX.json)
        python3 -c "
import json
data = json.load(open('$OUTFILE')) if open('$OUTFILE').read().strip() else []
json.dump(data[:15], open('$FILTERED','w'))
print(f'  Got {len(data)} notes → top {min(15,len(data))}')
"
        rm -f "$OUTFILE"
    fi
    
    # Convert to rows with topic summaries and writing angle suggestions
    python3 scripts/analyze_content.py "$platform" "$FILTERED" "$BATCH_TAG" "$TIMESTAMP" "$name" > /tmp/xh_monitor_new_rows.json
    rm -f "$FILTERED"
    
    NEW_COUNT=$(python3 -c "import json;print(len(json.load(open('/tmp/xh_monitor_new_rows.json'))))" 2>/dev/null || echo 0)
    if [[ "$NEW_COUNT" -gt 0 ]]; then
        python3 scripts/merge_rows.py /tmp/xh_monitor_allrows.json /tmp/xh_monitor_new_rows.json
        ALL_ROWS=$(cat /tmp/xh_monitor_allrows.json)
        SUMMARY_LINES+=("  $name: $NEW_COUNT 条")
    fi
done
rm -f /tmp/xh_monitor_new_rows.json

# ============================================================
# Step 3: Append to Feishu sheet
# ============================================================
COUNT=$(python3 -c "import json; print(len(json.load(open('/tmp/xh_monitor_allrows.json'))))" 2>/dev/null || echo 0)

if [[ "$COUNT" -gt 0 ]]; then
    log "Appending $COUNT rows to Feishu sheet..."
    RESULT=$(lark-cli sheets +append --url "$SHEET_URL" --sheet-id "$SHEET_ID" \
        --values "$(cat /tmp/xh_monitor_allrows.json)" 2>&1)
    if echo "$RESULT" | grep -q '"ok": true'; then
        log "✅ Sheet: $COUNT rows appended"
    else
        log "ERROR: $RESULT"
    fi
else
    log "No data to append"
fi

# ============================================================
# Step 4: Send summary to Feishu
# ============================================================
SUMMARY_TEXT="📊 选题监控日报 $BATCH_TAG\n"
for s in "${SUMMARY_LINES[@]}"; do
    SUMMARY_TEXT+="$s\n"
done
SUMMARY_TEXT+="\n共 $COUNT 条记录 → <$SHEET_URL|查看表格>"

# Use openclaw to send the message via the current session
echo -e "$SUMMARY_TEXT"

log "=== 选题监控完成 ==="
