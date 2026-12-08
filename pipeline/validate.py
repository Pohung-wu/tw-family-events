# -*- coding: utf-8 -*-
"""
自我驗證閘門（Validation Gate - 全台 22 縣市＋鄉鎮村里＋行政標案攔截版）
"""
import datetime
import json
import os
import re
from typing import Dict, List, Tuple
from config import OUTPUT_JSON, CITY_ORDER

STRICT_ADDRESS_REGEX = re.compile(
    r"(?:路|街|大道|段|巷|弄).*?\d+.*?(?:號|樓)"
)

ADMIN_NOISE_REGEX = re.compile(
    r"(?:BOT|招商|說明會|公聽會|招標|決標|採購|標租|促參|委外|評選|開標|流標|廢標|徵才|人事|政令|預算|決算)"
)


def is_valid_strict_address(addr: str) -> bool:
    if not addr or not isinstance(addr, str):
        return False
    addr = addr.strip()
    if len(addr) < 6:
        return False
    return bool(STRICT_ADDRESS_REGEX.search(addr))


def _parse_date(date_str: str):
    if not date_str:
        return None
    try:
        return datetime.date.fromisoformat(date_str[:10])
    except ValueError:
        return None


def validate_and_merge(new_events: List[Dict]) -> Tuple[List[Dict], Dict]:
    today = datetime.date.today()
    audit_metrics = {
        "run_timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "today": today.isoformat(),
        "dropped_expired": 0,
        "dropped_invalid_date": 0,
        "dropped_admin_noise": 0,
        "stripped_fake_addresses": [],
        "city_health": {},
        "fallback_used_cities": []
    }

    previous_events = []
    if os.path.exists(OUTPUT_JSON):
        try:
            with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
                old_payload = json.load(f)
                previous_events = [
                    e for e in old_payload.get("events", [])
                    if "_demo" not in str(e.get("id", ""))
                    and not ADMIN_NOISE_REGEX.search(f"{e.get('title', '')} {e.get('summary', '')}")
                ]
        except Exception:
            previous_events = []

    valid_events = []
    seen_keys = set()

    for ev in new_events:
        # 雙重攔截政府 BOT / 招商 / 說明會 / 招標等非旅遊活動公告
        if ADMIN_NOISE_REGEX.search(f"{ev.get('title', '')} {ev.get('summary', '')}"):
            audit_metrics["dropped_admin_noise"] += 1
            continue

        s_date = _parse_date(ev.get("start_date"))
        e_date = _parse_date(ev.get("end_date")) or s_date

        if not s_date or not e_date or e_date < s_date:
            audit_metrics["dropped_invalid_date"] += 1
            continue

        if e_date < today:
            audit_metrics["dropped_expired"] += 1
            continue

        raw_addr = ev.get("address")
        if raw_addr and not is_valid_strict_address(raw_addr):
            audit_metrics["stripped_fake_addresses"].append({
                "title": ev["title"],
                "rejected_address": raw_addr
            })
            ev["address"] = None
            ev["map_url"] = None

        norm_title = re.sub(r"[\W_]+", "", ev["title"])
        dedup_key = f"{ev['city']}_{norm_title}_{s_date.isoformat()}"
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        ev["start_date"] = s_date.isoformat()
        ev["end_date"] = e_date.isoformat()
        valid_events.append(ev)

    for city in CITY_ORDER:
        curr_count = sum(1 for e in valid_events if e["city"] == city)
        prev_city_events = [
            e for e in previous_events
            if e["city"] == city and (_parse_date(e.get("end_date")) or today) >= today
        ]
        prev_count = len(prev_city_events)

        if curr_count == 0 and prev_count > 0:
            valid_events.extend(prev_city_events)
            audit_metrics["fallback_used_cities"].append(city)
            audit_metrics["city_health"][city] = {
                "status": "WARN_FALLBACK",
                "count": prev_count,
                "note": f"今日抓取 0 筆，已自動沿用昨日未過期資料 ({prev_count} 筆)"
            }
        elif curr_count == 0:
            audit_metrics["city_health"][city] = {
                "status": "EMPTY",
                "count": 0,
                "note": "目前無進行中活動或來源未回傳資料"
            }
        else:
            audit_metrics["city_health"][city] = {
                "status": "OK",
                "count": curr_count,
                "note": "正常"
            }

    valid_events.sort(key=lambda x: (x["end_date"], x["start_date"]))
    return valid_events, audit_metrics
