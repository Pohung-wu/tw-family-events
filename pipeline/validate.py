# -*- coding: utf-8 -*-
"""
自我驗證閘門（Validation Gate - 全台 22 縣市＋知名場館地址補全＋行政標案精準攔截＋同檔期多場次合併版）
"""
import datetime
import json
import os
import re
import urllib.parse
from typing import Dict, List, Tuple
from config import OUTPUT_JSON, CITY_ORDER

STRICT_ADDRESS_REGEX = re.compile(
    r"(?:路|街|大道|段|巷|弄).*?\d+.*?(?:號|樓)"
)

ADMIN_NOISE_REGEX = re.compile(
    r"(?:BOT案|招商說明會|公聽會|招標|決標|採購案|標租|促參|委外經營|評選結果|開標|流標|廢標|徵才|人事異動|政令宣導|預算書|決算書)"
)

# 全台常見親子場館／百貨／公園地標門牌補全表（當官網未寫門牌時自動補齊）
KNOWN_VENUE_ADDRESSES = {
    "六福村": "新竹縣關西鎮仁安里拱子溝60號",
    "小叮噹科學主題樂園": "新竹縣新豐鄉康和路199號",
    "綠世界": "新竹縣北埔鄉大湖村7鄰20號",
    "遠東巨城": "新竹市東區中央路229號",
    "Big City": "新竹市東區中央路229號",
    "遠東百貨竹北": "新竹縣竹北市莊敬北路18號",
    "遠百竹北": "新竹縣竹北市莊敬北路18號",
    "新竹縣政府文化局": "新竹縣竹北市縣政九路146號",
    "新瓦屋": "新竹縣竹北市文興路一段123號",
    "新竹市立動物園": "新竹市東區食品路66號",
    "新竹水道取水口展示館": "新竹市東區東勢街4號",
    "青草湖": "新竹市東區明湖路775巷",
    "南寮漁港": "新竹市北區南寮街261號",
    "新竹漁港": "新竹市北區南寮街261號",
    "臺北市立動物園": "台北市文山區新光路二段30號",
    "兒童新樂園": "台北市士林區承德路五段55號",
    "科教館": "台北市士林區士商路189號",
    "華山1914": "台北市中正區八德路一段1號",
    "松山文創園區": "台北市信義區光復南路133號",
    "Xpark": "桃園市中壢區春德路105號",
    "華泰名品城": "桃園市中壢區春德路189號",
    "小人國": "桃園市龍潭區高原路891號",
    "麗寶樂園": "台中市后里區福容路8號",
    "科博館": "台中市北區館前路1號",
    "自然科學博物館": "台中市北區館前路1號",
    "奇美博物館": "台南市仁德區文華路二段66號",
    "駁二": "高雄市鹽埕區大勇路1號",
    "衛武營": "高雄市鳳山區三多一路1號",
    "科工館": "高雄市三民區九如一路720號",
    "海生館": "屏東縣車城鄉後灣路2號",
    "遠雄海洋公園": "花蓮縣壽豐鄉鹽寮村福德189號",
}


def is_valid_strict_address(addr: str) -> bool:
    if not addr or not isinstance(addr, str):
        return False
    addr = addr.strip()
    if len(addr) < 6:
        return False
    return bool(STRICT_ADDRESS_REGEX.search(addr))


def _enrich_known_address(ev: Dict) -> None:
    """若缺門牌地址，嘗試從知名場館字典自動補齊；無門牌時仍保留場館地圖搜尋連結"""
    raw_addr = ev.get("address")
    if raw_addr and is_valid_strict_address(raw_addr):
        if not ev.get("map_url"):
            ev["map_url"] = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(raw_addr)}"
        return

    haystack = f"{ev.get('location_name', '')} {ev.get('title', '')}"
    for venue_key, fixed_addr in KNOWN_VENUE_ADDRESSES.items():
        if venue_key in haystack:
            ev["address"] = fixed_addr
            ev["map_url"] = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(fixed_addr)}"
            return

    ev["address"] = None
    loc_name = (ev.get("location_name") or "").strip()
    city = (ev.get("city") or "").strip()
    if loc_name and loc_name != city:
        query = f"{city} {loc_name}".strip()
        ev["map_url"] = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(query)}"
    else:
        ev["map_url"] = None


def _parse_date(date_str: str):
    if not date_str:
        return None
    try:
        return datetime.date.fromisoformat(str(date_str)[:10])
    except ValueError:
        return None


def _merge_event_list(events_pool: List[Dict]) -> List[Dict]:
    """將同縣市＋同標題的多日多場次活動合併為單一區間卡片"""
    merged: Dict[str, Dict] = {}
    for ev in events_pool:
        item = dict(ev)
        norm_title = re.sub(r"[\W_]+", "", item.get("title", ""))
        dedup_key = f"{item.get('city', '')}_{norm_title}"

        if dedup_key in merged:
            existing = merged[dedup_key]
            old_s = _parse_date(existing.get("start_date"))
            old_e = _parse_date(existing.get("end_date")) or old_s
            new_s = _parse_date(item.get("start_date"))
            new_e = _parse_date(item.get("end_date")) or new_s

            if old_s and new_s and new_s < old_s:
                existing["start_date"] = new_s.isoformat()
            if old_e and new_e and new_e > old_e:
                existing["end_date"] = new_e.isoformat()

            existing["_session_count"] = existing.get("_session_count", 1) + 1
        else:
            item["_session_count"] = 1
            merged[dedup_key] = item

    result: List[Dict] = []
    for item in merged.values():
        cnt = item.pop("_session_count", 1)
        if cnt > 1:
            summary = item.get("summary") or ""
            tag = f"（全檔期共 {cnt} 場次）"
            if tag not in summary:
                item["summary"] = f"{tag} {summary}".strip()
        result.append(item)
    return result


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

    raw_valid_events = []

    for ev in new_events:
        if ADMIN_NOISE_REGEX.search(f"{ev.get('title', '')} {ev.get('summary', '')}"):
            audit_metrics["dropped_admin_noise"] += 1
            continue

        s_date = _parse_date(ev.get("start_date"))
        e_date = _parse_date(ev.get("end_date")) or s_date

        if not s_date or not e_date or e_date < s_date:
            audit_metrics["dropped_invalid_date"] += 1
            continue

        if e_date < today or (e_date - today).days > 180:
            audit_metrics["dropped_expired"] += 1
            continue

        orig_addr = ev.get("address")
        _enrich_known_address(ev)
        if orig_addr and ev.get("address") is None:
            audit_metrics["stripped_fake_addresses"].append({
                "title": ev["title"],
                "rejected_address": orig_addr
            })

        ev["start_date"] = s_date.isoformat()
        ev["end_date"] = e_date.isoformat()
        raw_valid_events.append(ev)

    valid_events = _merge_event_list(raw_valid_events)

    for city in CITY_ORDER:
        curr_count = sum(1 for e in valid_events if e["city"] == city)
        prev_city_raw = []
        for e in previous_events:
            if e.get("city") != city:
                continue
            pe = _parse_date(e.get("end_date")) or today
            if today <= pe and (pe - today).days <= 180:
                prev_city_raw.append(e)

        prev_city_events = _merge_event_list(prev_city_raw)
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
