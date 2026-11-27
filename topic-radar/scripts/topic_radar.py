#!/usr/bin/env python3
"""Score topic opportunities from normalized platform and competitor evidence."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


WEIGHTS = {
    "demand_score": 0.25,
    "growth_score": 0.20,
    "competitor_anomaly_score": 0.20,
    "fit_score": 0.15,
    "cross_platform_score": 0.10,
    "supply_gap_score": 0.10,
}
SIGNAL_LABELS = {
    "demand_score": "需求热度",
    "growth_score": "增长速度",
    "competitor_anomaly_score": "对标异常",
    "fit_score": "账号适配",
    "cross_platform_score": "跨平台共振",
    "supply_gap_score": "供给缺口",
}
SOURCE_PLATFORM = "platform_hotspot"
SOURCE_COMPETITOR = "competitor_account"
VALID_SOURCE_TYPES = {SOURCE_PLATFORM, SOURCE_COMPETITOR}
WINDOW_HOURS = {"24小时": 24, "7天": 24 * 7, "30天": 24 * 30}


def bounded_score(value: Any) -> float | None:
    if value is None or value == "":
        return None
    number = float(value)
    return round(max(0.0, min(100.0, number)), 2)


def ratio_score(ratio: float | None, *, anomaly: bool = False) -> float | None:
    if ratio is None:
        return None
    if anomaly:
        if ratio >= 8:
            return 100.0
        if ratio >= 4:
            return 80.0
        if ratio >= 2:
            return 60.0
        if ratio >= 1:
            return 40.0
        return 20.0
    if ratio >= 4:
        return 100.0
    if ratio >= 2:
        return 80.0
    if ratio >= 1:
        return 60.0
    if ratio >= 0.5:
        return 40.0
    return 20.0


def normalized_topic(value: Any) -> str:
    return "".join(str(value or "").casefold().split())


def same_age_baseline(post: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any] | None:
    if post.get("baseline"):
        return dict(post["baseline"])
    snapshots = post.get("snapshots") or []
    if not snapshots or not post.get("account_id"):
        return None
    target_age = max(float(item.get("age_hours", 0)) for item in snapshots)
    tolerance = max(2.0, target_age * 0.25)
    values: list[float] = []
    for item in history:
        if any(item.get(field) != post.get(field) for field in ("platform", "account_id", "content_type")):
            continue
        candidates = item.get("snapshots") or []
        if not candidates:
            continue
        nearest = min(candidates, key=lambda value: abs(float(value.get("age_hours", 0)) - target_age))
        if abs(float(nearest.get("age_hours", 0)) - target_age) <= tolerance:
            values.append(float(nearest.get("engagement", 0)))
    if len(values) < 5:
        return None
    median = float(statistics.median(values))
    mad = float(statistics.median(abs(value - median) for value in values))
    return {
        "same_age_median": round(median, 2),
        "same_age_mad": round(mad, 2),
        "sample_size": len(values),
        "age_hours": target_age,
    }


def robust_z_score(value: float | None) -> float | None:
    if value is None:
        return None
    if value >= 10:
        return 100.0
    if value >= 5:
        return 80.0
    if value >= 3:
        return 60.0
    if value >= 1:
        return 40.0
    return 20.0


def post_signals(post: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    snapshots = sorted(post.get("snapshots") or [], key=lambda item: float(item.get("age_hours", 0)))
    baseline = same_age_baseline(post, history) or {}
    median = baseline.get("same_age_median")
    current = snapshots[-1] if snapshots else None
    relative_r = None
    if current and median not in (None, 0):
        relative_r = float(current.get("engagement", 0)) / float(median)

    robust_z = None
    mad = baseline.get("same_age_mad")
    if current and median is not None and mad not in (None, 0):
        robust_z = 0.6745 * (float(current.get("engagement", 0)) - float(median)) / float(mad)

    velocity_ratio = None
    if len(snapshots) >= 2 and median not in (None, 0):
        previous, latest = snapshots[-2], snapshots[-1]
        hours = float(latest.get("age_hours", 0)) - float(previous.get("age_hours", 0))
        latest_age = float(latest.get("age_hours", 0))
        if hours > 0 and latest_age > 0:
            observed_velocity = (
                float(latest.get("engagement", 0)) - float(previous.get("engagement", 0))
            ) / hours
            baseline_velocity = float(median) / latest_age
            if baseline_velocity > 0:
                velocity_ratio = observed_velocity / baseline_velocity

    anomaly_score = ratio_score(relative_r, anomaly=True) if post.get("is_competitor") else None
    mad_score = robust_z_score(robust_z) if post.get("is_competitor") else None
    if anomaly_score is not None and mad_score is not None:
        anomaly_score = min(anomaly_score, mad_score)
    return {
        **post,
        "baseline": baseline or None,
        "relative_r": round(relative_r, 2) if relative_r is not None else None,
        "robust_z": round(robust_z, 2) if robust_z is not None else None,
        "velocity_ratio": round(velocity_ratio, 2) if velocity_ratio is not None else None,
        "growth_score": ratio_score(velocity_ratio),
        "anomaly_score": anomaly_score,
    }


def weighted_opportunity(signals: dict[str, float | None]) -> tuple[float, float, list[str]]:
    numerator = 0.0
    available_weight = 0.0
    missing: list[str] = []
    for field, weight in WEIGHTS.items():
        value = signals.get(field)
        if value is None:
            missing.append(SIGNAL_LABELS[field])
            continue
        numerator += float(value) * weight
        available_weight += weight
    score = numerator / available_weight if available_weight else 0.0
    return round(score, 1), round(available_weight, 2), missing


def breakout_level(score: float, confidence: float) -> str:
    if confidence < 0.5:
        return "证据不足"
    if score >= 75:
        return "高"
    if score >= 55:
        return "中"
    return "低"


def score_stream(
    topic_defs: dict[str, dict[str, Any]],
    scored_posts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for post in scored_posts:
        grouped[str(post.get("topic", "未聚类"))].append(post)

    results: list[dict[str, Any]] = []
    for topic_name, evidence in grouped.items():
        definition = topic_defs.get(topic_name, {})
        platforms = sorted({str(item.get("platform")) for item in evidence if item.get("platform")})
        accounts = sorted({str(item.get("account_name")) for item in evidence if item.get("account_name")})
        growth_values = [float(item["growth_score"]) for item in evidence if item.get("growth_score") is not None]
        anomaly_values = [float(item["anomaly_score"]) for item in evidence if item.get("anomaly_score") is not None]
        platform_growth = {
            platform: any(
                item.get("growth_score") is not None and float(item["growth_score"]) >= 60
                for item in evidence if item.get("platform") == platform
            )
            for platform in platforms
        }
        if len(platforms) >= 2:
            cross_platform_score = 100.0 if all(platform_growth.values()) else (70.0 if any(platform_growth.values()) else 50.0)
        elif platforms:
            cross_platform_score = 30.0 if any(platform_growth.values()) else 20.0
        else:
            cross_platform_score = None
        signals = {
            "demand_score": bounded_score(definition.get("demand_score")),
            "growth_score": round(max(growth_values), 2) if growth_values else None,
            "competitor_anomaly_score": round(max(anomaly_values), 2) if anomaly_values else None,
            "fit_score": bounded_score(definition.get("fit_score")),
            "cross_platform_score": cross_platform_score,
            "supply_gap_score": bounded_score(definition.get("supply_gap_score")),
        }
        opportunity, confidence, missing = weighted_opportunity(signals)
        max_r = max((float(item["relative_r"]) for item in evidence if item.get("relative_r") is not None), default=None)
        results.append({
            "topic": topic_name,
            **signals,
            "opportunity_score": opportunity,
            "breakout_level": breakout_level(opportunity, confidence),
            "confidence": confidence,
            "missing_evidence": missing,
            "platforms": platforms,
            "accounts": accounts,
            "evidence_count": len(evidence),
            "max_relative_r": round(max_r, 2) if max_r is not None else None,
            "latest_published_at": max(
                (str(item["published_at"]) for item in evidence if item.get("published_at")),
                default=None,
            ),
            "evidence_titles": [str(item.get("title", "")) for item in evidence[:5]],
        })
    results.sort(key=lambda item: (-item["opportunity_score"], -item["confidence"], item["topic"]))
    return results


def score_topics(payload: dict[str, Any]) -> dict[str, Any]:
    topic_defs = {str(item["topic"]): item for item in payload.get("topics", []) if item.get("topic")}
    alias_map: dict[str, str] = {}
    for topic_name, definition in topic_defs.items():
        for alias in [topic_name, *(definition.get("aliases") or [])]:
            alias_map[normalized_topic(alias)] = topic_name
    history = list(payload.get("history") or [])
    run = payload.get("run") or {}
    coverage = dict(run.get("coverage") or {})
    window_hours = WINDOW_HOURS.get(str(coverage.get("time_window", "")))
    sampled_at = datetime.fromisoformat(str(run.get("sampled_at"))) if window_hours else None
    scored_posts = []
    dropped_outside_window = 0
    for item in payload.get("posts", []):
        canonical = alias_map.get(normalized_topic(item.get("topic")), str(item.get("topic", "未聚类")))
        source_type = item.get("source_type")
        if source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"invalid source_type: {source_type!r}")
        if source_type == SOURCE_PLATFORM:
            if not item.get("source_query"):
                raise ValueError("platform_hotspot requires source_query")
            if window_hours:
                if not item.get("published_at"):
                    raise ValueError("platform_hotspot requires published_at when time_window is set")
                published_at = datetime.fromisoformat(str(item["published_at"]))
                age_hours = (sampled_at - published_at).total_seconds() / 3600 if sampled_at else 0
                if age_hours < 0 or age_hours > window_hours:
                    dropped_outside_window += 1
                    continue
        scored_posts.append(post_signals({**item, "topic": canonical, "source_type": source_type}, history))

    platform_posts = [item for item in scored_posts if item["source_type"] == SOURCE_PLATFORM]
    competitor_posts = [item for item in scored_posts if item["source_type"] == SOURCE_COMPETITOR]
    platform_topics = score_stream(topic_defs, platform_posts)
    competitor_topics = score_stream(topic_defs, competitor_posts)

    coverage["accepted_posts"] = len(scored_posts)
    coverage["dropped_outside_window"] = dropped_outside_window
    return {
        "keyword_cluster": run.get("keyword_cluster", ""),
        "sampled_at": run.get("sampled_at", ""),
        "coverage": coverage,
        "platform_topics": platform_topics,
        "competitor_topics": competitor_topics,
        "posts": scored_posts,
        "feishu_rows": {
            "全平台热点": [platform_topic_to_feishu(item, run) for item in platform_topics],
            "对标账号选题": [competitor_topic_to_feishu(item, run) for item in competitor_topics],
            "内容证据": [post_to_feishu(item, run) for item in scored_posts],
            "运行记录": [run_to_feishu(run, len(platform_topics) + len(competitor_topics))],
        },
    }


def platform_topic_to_feishu(topic: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    platform_labels = {"xiaohongshu": "小红书", "bilibili": "B站"}
    return {
        "选题": topic["topic"],
        "关键词簇": run.get("keyword_cluster", ""),
        "雷达分": topic["opportunity_score"],
        "起爆等级": topic["breakout_level"],
        "置信度": topic["confidence"],
        "需求热度": topic["demand_score"],
        "增长速度": topic["growth_score"],
        "账号适配": topic["fit_score"],
        "跨平台共振": topic["cross_platform_score"],
        "供给缺口": topic["supply_gap_score"],
        "覆盖平台": [platform_labels.get(value, value) for value in topic["platforms"]],
        "证据数量": topic["evidence_count"],
        "证据缺口": "、".join(topic["missing_evidence"]),
        "时间窗口": (run.get("coverage") or {}).get("time_window", "24小时"),
        "最新内容时间": topic["latest_published_at"],
        "更新时间": run.get("sampled_at", ""),
        "处理状态": "待评估",
    }


def competitor_topic_to_feishu(topic: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    platform_labels = {"xiaohongshu": "小红书", "bilibili": "B站"}
    return {
        "选题": topic["topic"],
        "关键词簇": run.get("keyword_cluster", ""),
        "机会分": topic["opportunity_score"],
        "起爆等级": topic["breakout_level"],
        "置信度": topic["confidence"],
        "对标账号": "、".join(topic["accounts"]),
        "平台": [platform_labels.get(value, value) for value in topic["platforms"]],
        "对标异常": topic["competitor_anomaly_score"],
        "最高相对表现R": topic["max_relative_r"],
        "增长速度": topic["growth_score"],
        "证据数量": topic["evidence_count"],
        "证据缺口": "、".join(topic["missing_evidence"]),
        "更新时间": run.get("sampled_at", ""),
        "处理状态": "待评估",
    }


def post_to_feishu(post: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    snapshots = post.get("snapshots") or []
    latest = max(snapshots, key=lambda item: float(item.get("age_hours", 0))) if snapshots else {}
    return {
        "证据键": f"{post.get('platform', '')}:{post.get('post_id', '')}",
        "选题": post.get("topic", ""),
        "平台": post.get("platform", ""),
        "作品ID": post.get("post_id", ""),
        "标题": post.get("title", ""),
        "作品链接": post.get("post_url", ""),
        "账号": post.get("account_name", ""),
        "是否对标": bool(post.get("is_competitor")),
        "来源类型": post.get("source_type"),
        "采样小时": latest.get("age_hours"),
        "互动值": latest.get("engagement"),
        "相对表现R": post.get("relative_r"),
        "增长倍率": post.get("velocity_ratio"),
        "采样时间": run.get("sampled_at", ""),
    }


def run_to_feishu(run: dict[str, Any], topic_count: int) -> dict[str, Any]:
    coverage = run.get("coverage") or {}
    return {
        "运行键": f"{run.get('sampled_at', '')}:{run.get('keyword_cluster', '')}",
        "关键词簇": run.get("keyword_cluster", ""),
        "运行时间": run.get("sampled_at", ""),
        "查询数量": coverage.get("queries"),
        "账号数量": coverage.get("accounts"),
        "作品数量": coverage.get("posts"),
        "选题数量": topic_count,
        "失败数量": coverage.get("failures"),
        "覆盖说明": json.dumps(coverage, ensure_ascii=False, sort_keys=True),
    }


def render_report(result: dict[str, Any]) -> str:
    lines = [
        "# 热点选题雷达",
        "",
        f"- 关键词簇：{result.get('keyword_cluster') or '—'}",
        f"- 采样时间：{result.get('sampled_at') or '—'}",
        f"- 覆盖：{json.dumps(result.get('coverage', {}), ensure_ascii=False, sort_keys=True)}",
        "",
        "| 排名 | 选题 | 机会分 | 等级 | 置信度 | 平台 | 证据缺口 |",
        "|---:|---|---:|---|---:|---|---|",
    ]
    for section, key in (("全平台热点", "platform_topics"), ("对标账号选题", "competitor_topics")):
        lines.extend([f"|  | **{section}** |  |  |  |  |  |"])
        for index, item in enumerate(result.get(key, []), start=1):
            lines.append(
                f"| {index} | {item['topic'].replace('|', '\\|')} | {item['opportunity_score']:.1f} | {item['breakout_level']} | "
                f"{item['confidence']:.2f} | {', '.join(item['platforms']) or '—'} | "
                f"{'、'.join(item['missing_evidence']) or '—'} |"
            )
    lines.extend([
        "",
        "> 机会分用于排序，不是经过校准的爆款概率；必须结合覆盖范围和证据缺口阅读。",
        "",
    ])
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="标准化雷达输入 JSON")
    parser.add_argument("--output", type=Path, required=True, help="评分结果 JSON")
    parser.add_argument("--report", type=Path, help="可选 Markdown 报告")
    parser.add_argument("--feishu-dir", type=Path, help="可选飞书分表 JSON 输出目录")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    result = score_topics(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(render_report(result), encoding="utf-8")
    if args.feishu_dir:
        args.feishu_dir.mkdir(parents=True, exist_ok=True)
        for table_name, rows in result["feishu_rows"].items():
            (args.feishu_dir / f"{table_name}.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    print(json.dumps({
        "platform_topics": len(result["platform_topics"]),
        "competitor_topics": len(result["competitor_topics"]),
        "posts": len(result["posts"]),
        "top_platform_topic": result["platform_topics"][0]["topic"] if result["platform_topics"] else None,
        "top_competitor_topic": result["competitor_topics"][0]["topic"] if result["competitor_topics"] else None,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
