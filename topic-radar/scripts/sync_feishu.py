#!/usr/bin/env python3
"""Preview or synchronize topic-radar rows to a Feishu Base."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


TABLES = {
    "全平台热点": ("platform_topic_table", "选题"),
    "对标账号选题": ("competitor_topic_table", "选题"),
    "内容证据": ("evidence_table", "证据键"),
    "运行记录": ("run_table", "运行键"),
}
HUMAN_OWNED_FIELDS = {
    "全平台热点": {"处理状态"},
    "对标账号选题": {"处理状态"},
}
SELECT_FIELDS = {
    "全平台热点": {"起爆等级", "时间窗口", "覆盖平台", "处理状态"},
    "对标账号选题": {"起爆等级", "平台", "处理状态"},
    "内容证据": {"平台", "来源类型"},
}
DUPLICATE_METRICS = {
    "全平台热点": {"雷达分", "置信度", "需求热度", "增长速度", "账号适配", "跨平台共振", "供给缺口", "证据数量", "证据缺口", "起爆等级", "最新内容时间", "更新时间"},
    "对标账号选题": {"机会分", "置信度", "对标异常", "最高相对表现R", "增长速度", "证据数量", "证据缺口", "起爆等级", "更新时间"},
    "内容证据": {"采样小时", "互动值", "相对表现R", "增长倍率", "采样时间"},
    "运行记录": {"查询数量", "账号数量", "作品数量", "选题数量", "失败数量", "覆盖说明"},
}


def normalized_row(table_name: str, row: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in row.items() if value is not None}
    for field in SELECT_FIELDS.get(table_name, set()):
        if isinstance(result.get(field), str):
            result[field] = [result[field]]
    return result


def field_value_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return field_value_text(value[0]) if value else ""
    if isinstance(value, dict):
        for key in ("text", "name", "value", "link", "url"):
            if key in value:
                result = field_value_text(value[key])
                if result:
                    return result
        return ""
    return str(value).strip()


class LarkCli:
    def __init__(self, base_token: str):
        self.base_token = base_token

    def run(self, arguments: list[str]) -> dict[str, Any]:
        env = os.environ.copy()
        env["LARKSUITE_CLI_NO_UPDATE_NOTIFIER"] = "1"
        env["LARKSUITE_CLI_NO_SKILLS_NOTIFIER"] = "1"
        for attempt in range(3):
            completed = subprocess.run(
                ["lark-cli", *arguments],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            if not completed.returncode:
                return json.loads(completed.stdout)
            message = (completed.stderr.strip() or completed.stdout.strip()).replace(self.base_token, "<redacted>")
            if "TLS handshake timeout" not in message or attempt == 2:
                raise RuntimeError(message[:1200])
            time.sleep(attempt + 1)
        raise RuntimeError("飞书连接重试耗尽")


def existing_records(client: LarkCli, table_id: str, key_field: str) -> dict[str, str]:
    found: dict[str, str] = {}
    offset = 0
    while True:
        result = client.run([
            "base", "+record-list", "--as", "user",
            "--base-token", client.base_token,
            "--table-id", table_id,
            "--field-id", key_field,
            "--offset", str(offset), "--limit", "200", "--format", "json",
        ])
        data = result.get("data") or {}
        fields = data.get("fields") or [key_field]
        rows = data.get("data") or []
        record_ids = data.get("record_id_list") or []
        for index, row in enumerate(rows):
            mapped = row if isinstance(row, dict) else dict(zip(fields, row))
            key = field_value_text(mapped.get(key_field))
            if key and index < len(record_ids):
                found.setdefault(key, record_ids[index])
        if not data.get("has_more") or not rows:
            break
        offset += len(rows)
    return found


def sync_table(
    client: LarkCli,
    table_name: str,
    table_id: str,
    key_field: str,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    existing = existing_records(client, table_id, key_field)
    creates: list[dict[str, Any]] = []
    updates: list[tuple[str, dict[str, Any]]] = []
    for row in rows:
        key = field_value_text(row.get(key_field))
        if not key:
            continue
        if key in existing:
            patch = {k: v for k, v in normalized_row(table_name, row).items()
                     if k in DUPLICATE_METRICS[table_name] and k not in HUMAN_OWNED_FIELDS.get(table_name, set())}
            if patch:
                updates.append((existing[key], patch))
        else:
            creates.append(normalized_row(table_name, row))

    for start in range(0, len(updates), 200):
        batch = updates[start : start + 200]
        client.run([
            "base", "+record-batch-update", "--as", "user",
            "--base-token", client.base_token,
            "--table-id", table_id,
            "--json", json.dumps({"update_records": dict(batch)}, ensure_ascii=False),
        ])

    create_batch_size = 1 if table_name == "内容证据" else 200
    for start in range(0, len(creates), create_batch_size):
        batch = creates[start : start + create_batch_size]
        client.run([
            "base", "+record-batch-create", "--as", "user",
            "--base-token", client.base_token,
            "--table-id", table_id,
            "--json", json.dumps({"create_records": batch}, ensure_ascii=False),
        ])
    return {"created": len(creates), "updated": len(updates)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--base-token", default=os.getenv("TOPIC_RADAR_BASE_TOKEN", ""))
    parser.add_argument("--platform-topic-table", default=os.getenv("TOPIC_RADAR_PLATFORM_TOPIC_TABLE_ID", ""))
    parser.add_argument("--competitor-topic-table", default=os.getenv("TOPIC_RADAR_COMPETITOR_TOPIC_TABLE_ID", ""))
    parser.add_argument("--evidence-table", default=os.getenv("TOPIC_RADAR_EVIDENCE_TABLE_ID", ""))
    parser.add_argument("--run-table", default=os.getenv("TOPIC_RADAR_RUN_TABLE_ID", ""))
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    missing = [
        name for name, value in (
            ("base token", args.base_token),
            ("platform topic table", args.platform_topic_table),
            ("competitor topic table", args.competitor_topic_table),
            ("evidence table", args.evidence_table),
            ("run table", args.run_table),
        ) if not value
    ]
    if missing:
        parser.error("缺少 " + "、".join(missing))
    return args


def main() -> int:
    args = parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    rows_by_table = payload.get("feishu_rows") or {}
    preview = {name: len(rows_by_table.get(name) or []) for name in TABLES}
    if not args.write:
        print(json.dumps({"mode": "preview", "tables": preview}, ensure_ascii=False))
        return 0
    if not shutil.which("lark-cli"):
        raise SystemExit("lark-cli is required for --write")

    client = LarkCli(args.base_token)
    summary: dict[str, dict[str, int]] = {}
    for table_name, (argument_name, key_field) in TABLES.items():
        table_id = getattr(args, argument_name)
        summary[table_name] = sync_table(
            client,
            table_name,
            table_id,
            key_field,
            list(rows_by_table.get(table_name) or []),
        )
    print(json.dumps({"mode": "write", "tables": summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        raise SystemExit(f"飞书同步失败：{exc}")
