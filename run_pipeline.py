# -*- coding: utf-8 -*-
"""
主執行管線：
1A. 全台灣 22 縣市官方觀光網採集
1B. 全台遊樂園、動物園、農場、百貨文創、Outlet、特展、親子飯店採集
1C. 全台公共圖書館（總館、國立館 ＋ 鄉鎮市區分館與村里圖書室）採集
1F. Playwright 無頭瀏覽器動態網頁採集（年代售票親子專區、如果兒童劇團、Klook、動態飯店專案）
2. 結構化清洗（含縣市、鄉鎮市區、村里與精確門牌）
3. 自我驗證閘門 -> 輸出正式 JSON 與稽核報告
"""
import datetime
import json
import os
import re
from config import OUTPUT_JSON
from sources.tourism_opendata import fetch_opendata_events
from sources.local_portals import fetch_all_local_portals
from sources.venues_and_parks import fetch_all_venues_and_parks
from sources.libraries import fetch_all_libraries
from sources.dynamic_playwright import fetch_dynamic_sources
from pipeline.extract_llm import extract_structured_events
from pipeline.validate import validate_and_merge
from pipeline.build_report import generate_audit_html


def _norm_key(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text or ""))


def _tag_raw_defaults(items, default_cat: str, default_tags=None):
    for it in items:
        if not it.get("source_category") and not it.get("category"):
            it["source_category"] = default_cat
        if default_tags and not it.get("hint_tags") and not it.get("tags"):
            it["hint_tags"] = list(default_tags)
    return items


def main():
    raw_events = []
    portal_status = {}

    print("=== 1A. 開始平行採集全台灣 22 縣市官方觀光網 ===")
    od_events = _tag_raw_defaults(fetch_opendata_events(), "縣市官方觀光", ["親子", "戶外"])
    raw_events.extend(od_events)
    local_events, local_status = fetch_all_local_portals()
    raw_events.extend(_tag_raw_defaults(local_events, "縣市官方觀光", ["親子", "節慶"]))
    portal_status.update(local_status)

    print("=== 1B. 開始平行採集全台遊樂園、動物園、農場、百貨文創、Outlet、特展、親子飯店 ===")
    venue_events, venue_status = fetch_all_venues_and_parks()
    raw_events.extend(venue_events)
    portal_status.update(venue_status)

    print("=== 1C. 開始平行採集全台公共圖書館（總館 ＋ 鄉鎮市村分館） ===")
    lib_events, lib_status = fetch_all_libraries()
    raw_events.extend(_tag_raw_defaults(lib_events, "圖書館", ["親子", "藝文"]))
    portal_status.update(lib_status)

    print("=== 1F. 開始採集動態網頁（年代售票親子專區、如果兒童劇團、Klook、親子飯店） ===")
    try:
        dyn_events, dyn_status = fetch_dynamic_sources()
        raw_events.extend(dyn_events)
        portal_status.update(dyn_status)
    except Exception as exc:
        print(f"    [1F] 動態採集發生異常，已自動略過以確保主流程不中斷：{exc}")
        portal_status["Playwright動態層"] = f"ERROR ({str(exc)[:60]})"

    # 使用 URL 與正規化標題建立多重索引，避免 extract_llm 回傳時遺失 id
    by_url = {}
    by_title = {}
    for r in raw_events:
        u = (r.get("source_url") or r.get("url") or "").strip()
        if u:
            by_url[u] = r
        t_raw = r.get("raw_title") or r.get("title") or ""
        t_core = re.sub(r"^【[^】]+】\s*", "", t_raw).strip()
        if _norm_key(t_raw):
            by_title[_norm_key(t_raw)] = r
        if _norm_key(t_core):
            by_title[_norm_key(t_core)] = r

    print("=== 2. 進行結構化欄位萃取（含縣市、鄉鎮市區、村里與門牌地址） ===")
    structured = extract_structured_events(raw_events)

    for ev in structured:
        u = (ev.get("source_url") or ev.get("url") or "").strip()
        t_ev = ev.get("title") or ""
        t_ev_core = re.sub(r"^【[^】]+】\s*", "", t_ev).strip()
        orig = by_url.get(u) or by_title.get(_norm_key(t_ev)) or by_title.get(_norm_key(t_ev_core))
        if not orig:
            continue

        orig_cat = (orig.get("source_category") or orig.get("category") or "").strip()
        if orig_cat and (not ev.get("category") or ev.get("category") == "特展"):
            ev["category"] = orig_cat
        if not ev.get("city") and orig.get("hint_city"):
            ev["city"] = orig["hint_city"]
        if not ev.get("township") and orig.get("hint_township"):
            ev["township"] = orig["hint_township"]
        if not ev.get("location_name") and orig.get("hint_venue"):
            ev["location_name"] = orig["hint_venue"]
        if not ev.get("address") and orig.get("hint_address"):
            ev["address"] = orig["hint_address"]
        if (not ev.get("start_date") or ev.get("start_date") < "2026-01-01") and orig.get("start_date"):
            ev["start_date"] = orig["start_date"]
        if (not ev.get("end_date") or ev.get("end_date") < "2026-12-12") and orig.get("end_date"):
            ev["end_date"] = orig["end_date"]
        if not ev.get("tags") and (orig.get("hint_tags") or orig.get("tags")):
            ev["tags"] = list(orig.get("hint_tags") or orig.get("tags"))

    print("=== 3. 執行自我驗證閘門 ===")
    valid_events, metrics = validate_and_merge(structured)

    os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
    public_events = []
    for e in valid_events:
        item = {k: v for k, v in e.items() if k != "audit_evidence"}
        public_events.append(item)

    output_payload = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_count": len(public_events),
        "events": public_events
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print("=== 4. 產出本機稽核報告 ===")
    generate_audit_html(valid_events, metrics, portal_status)
    print(f"[DONE] 正式資料已寫入 {OUTPUT_JSON}（共 {len(public_events)} 筆）")
    print("[DONE] 請開啟 logs/audit_report.html 檢視資料抓取正確性")


if __name__ == "__main__":
    main()
