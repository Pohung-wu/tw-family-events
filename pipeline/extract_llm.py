# -*- coding: utf-8 -*-
"""
第 2 層：Batch LLM 語意過濾與結構化萃取引擎
- 每 25 筆打包為 1 次 Gemini API 請求，大幅降低 API 呼叫次數與 Token 消耗
- 內建語意過濾（is_valid_event），直接辨識並剔除網站導覽、雙語詞彙表、設施保養、取消公告、購票須知、純房型介紹
- 命中快取者不重複呼叫 API；若無 API Key 或網路異常則無縫降級規則保底
"""
import datetime
import hashlib
import json
import os
import re
from typing import Dict, List, Optional
import requests
from config import (
    ALLOWED_TAGS,
    CACHE_FILE,
    CITY_NORMALIZE,
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODELS,
    GEMINI_MODEL,
)

BATCH_SIZE = 25
CACHE_VERSION = "tw_v13_batch_semantic"

BATCH_SYSTEM_PROMPT = f"""你是台灣活動與旅遊資料的嚴格語意過濾與結構化引擎。
請針對輸入的 JSON 陣列（每筆含 idx, title, venue, city, text），逐筆判斷並輸出對應的 JSON 陣列（只輸出合法 JSON 陣列，不要 Markdown 標記）。

每筆輸出物件欄位如下：
1. "idx": 對應輸入的整數 idx。
2. "is_valid_event": 布林值（true 或 false）。
   - 設為 false 的情況（非真實對外舉辦的活動/展覽/演出/市集/課程/住宿優惠專案）：
     * 網站按鈕或選單（如 more、更多詳情、查看所有專案、雙語詞彙表、會員登入/註冊、帳號管理、首頁 > 行事曆、認識XXX、專區名稱）。
     * 設施保養、纜車歲修、暫停演出、營運異動、颱風休園、節目取消公告。
     * 購票教學、系統服務費、取票地點規定、限購張數、票券退費說明、國旅卡/刷卡支付說明。
     * 飯店純房型介紹（如 XX客房、XX套房）、伴手禮介紹、或樂園常態設施高度限制/日常水舞時刻表。
   - 設為 true 的情況：真正有舉辦期間的節慶、展覽、演唱會、舞台劇、兒童劇、市集、講座課程、DIY體驗、或飯店/樂園期間限定優惠專案。
3. "clean_title": 去除開頭日期、尾端「其他活動 總館」等分類標籤、以及孤立「演 」字後的乾淨活動名稱（保留【場館】前綴若原本有）。
4. "tags": 從 {ALLOWED_TAGS} 挑選 1~3 個最貼切標籤（一般演唱會/講座勿硬貼「親子」，有兒童/家庭/樂園/親子住宿再貼「親子」）。
5. "summary": 45 字以內繁體中文亮點摘要（不得重複標題或包含「手機版選單/目前位置」等網頁導覽字眼；若無額外資訊則回傳 null）。
6. "start_date" / "end_date": YYYY-MM-DD 格式（若僅單日則兩者相同；若完全無日期資訊則回傳 null）。
7. "time_desc": 具體時段（如「17:30-21:30」），無則 null。
8. "township": 台灣合法鄉鎮市區（如「竹北市」、「關西鎮」），不確定則 null。
9. "village": 村里名稱（原文明確出現才填），否則 null。
10. "location_name": 活動場地名稱。
11. "address": 原文明確出現含「路/街/大道/段/巷/弄」與「號」的完整門牌才填，否則 null。
12. "recommended_age": 原文明確提及年齡或學齡限制才填，否則 null。"""


def load_cache() -> Dict[str, Dict]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def save_cache(cache: Dict[str, Dict]) -> None:
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def _compute_hash(raw_item: Dict) -> str:
    payload = json.dumps(
        {
            "v": CACHE_VERSION,
            "title": raw_item.get("raw_title") or raw_item.get("title", ""),
            "url": raw_item.get("url") or raw_item.get("source_url", ""),
            "text": (raw_item.get("raw_text") or "")[:500],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def _call_gemini_batch(batch_inputs: List[Dict], api_key: str) -> Optional[List[Dict]]:
    models = [GEMINI_MODEL] + [m for m in (GEMINI_FALLBACK_MODELS or []) if m != GEMINI_MODEL]
    user_payload = json.dumps(batch_inputs, ensure_ascii=False)

    for model_name in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        body = {
            "systemInstruction": {"parts": [{"text": BATCH_SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_payload}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            resp = requests.post(url, json=body, timeout=45)
            if resp.status_code == 200:
                data = resp.json()
                raw_out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_out).strip()
                parsed = json.loads(raw_out)
                if isinstance(parsed, list):
                    return parsed
            elif resp.status_code in (401, 403):
                print(f"    [WARN] Gemini API 金鑰驗證失敗 (HTTP {resp.status_code})，改用規則保底")
                return None
        except Exception:
            continue
    return None


def _fallback_parse_single(raw_item: Dict) -> Dict:
    today = datetime.date.today()
    title = (raw_item.get("raw_title") or raw_item.get("title") or "").strip()
    city = CITY_NORMALIZE.get(raw_item.get("hint_city") or raw_item.get("city") or "台北市", raw_item.get("hint_city") or raw_item.get("city") or "台北市")
    return {
        "is_valid_event": True,
        "clean_title": title,
        "tags": list(raw_item.get("hint_tags") or raw_item.get("tags") or ["藝文"]),
        "summary": (raw_item.get("summary") or "")[:120],
        "start_date": raw_item.get("start_date") or today.isoformat(),
        "end_date": raw_item.get("end_date") or (today + datetime.timedelta(days=30)).isoformat(),
        "time_desc": raw_item.get("time"),
        "township": raw_item.get("hint_township") or raw_item.get("township"),
        "village": raw_item.get("village"),
        "location_name": raw_item.get("hint_venue") or raw_item.get("location_name") or city,
        "address": raw_item.get("hint_address") or raw_item.get("address"),
        "recommended_age": raw_item.get("age_range"),
    }


def _build_structured_record(raw_item: Dict, parsed: Dict) -> Dict:
    city_raw = parsed.get("city") or raw_item.get("hint_city") or raw_item.get("city") or "台北市"
    city = CITY_NORMALIZE.get(city_raw, city_raw)
    tags = [t for t in (parsed.get("tags") or []) if t in ALLOWED_TAGS]
    if not tags:
        tags = list(raw_item.get("hint_tags") or raw_item.get("tags") or ["藝文"])

    return {
        "id": raw_item.get("id") or _compute_hash(raw_item)[:12],
        "title": (parsed.get("clean_title") or raw_item.get("title") or raw_item.get("raw_title") or "").strip(),
        "category": (raw_item.get("source_category") or raw_item.get("category") or "特展").strip(),
        "city": city,
        "township": parsed.get("township") or raw_item.get("hint_township") or raw_item.get("township"),
        "village": parsed.get("village") or raw_item.get("village"),
        "location_name": parsed.get("location_name") or raw_item.get("hint_venue") or raw_item.get("location_name") or city,
        "address": raw_item.get("hint_address") or parsed.get("address") or raw_item.get("address"),
        "tags": tags,
        "start_date": parsed.get("start_date") or raw_item.get("start_date"),
        "end_date": parsed.get("end_date") or raw_item.get("end_date"),
        "time": parsed.get("time_desc") or raw_item.get("time"),
        "age_range": parsed.get("recommended_age") or raw_item.get("age_range"),
        "summary": (parsed.get("summary") or "").strip(),
        "source_name": raw_item.get("source_name") or "",
        "source_url": raw_item.get("source_url") or raw_item.get("url") or "",
    }


def extract_structured_events(raw_events: List[Dict]) -> List[Dict]:
    cache = load_cache()
    api_key = (os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY or "").strip()

    item_hashes = [_compute_hash(it) for it in raw_events]
    uncached_indices = [i for i, h in enumerate(item_hashes) if h not in cache]

    new_llm_calls = 0
    if uncached_indices and api_key:
        for start in range(0, len(uncached_indices), BATCH_SIZE):
            chunk_indices = uncached_indices[start : start + BATCH_SIZE]
            batch_payload = []
            for local_idx, orig_idx in enumerate(chunk_indices):
                it = raw_events[orig_idx]
                batch_payload.append({
                    "idx": local_idx,
                    "title": (it.get("raw_title") or it.get("title") or "")[:120],
                    "venue": (it.get("hint_venue") or it.get("location_name") or "")[:40],
                    "city": it.get("hint_city") or it.get("city") or "",
                    "text": re.sub(r"\s+", " ", it.get("raw_text") or it.get("summary") or "")[:360],
                })

            batch_res = _call_gemini_batch(batch_payload, api_key)
            if batch_res is None:
                break
            new_llm_calls += 1
            res_by_idx = {r.get("idx"): r for r in batch_res if isinstance(r, dict)}
            for local_idx, orig_idx in enumerate(chunk_indices):
                parsed = res_by_idx.get(local_idx)
                if parsed:
                    cache[item_hashes[orig_idx]] = parsed

    structured_results: List[Dict] = []
    filtered_by_llm = 0

    for i, raw_item in enumerate(raw_events):
        h = item_hashes[i]
        parsed = cache.get(h)
        if parsed is None:
            parsed = _fallback_parse_single(raw_item)
        else:
            if parsed.get("is_valid_event") is False:
                filtered_by_llm += 1
                continue

        structured_results.append(_build_structured_record(raw_item, parsed))

    save_cache(cache)
    print(
        f"[INFO] 結構化完成：輸入 {len(raw_events)} 筆 -> 保留 {len(structured_results)} 筆"
        f"（LLM 語意過濾剔除 {filtered_by_llm} 筆非活動雜訊，本次新增批次呼叫 {new_llm_calls} 次）"
    )
    return structured_results
