# -*- coding: utf-8 -*-
"""
清洗層：全免費 LLM 結構化萃取 + 本地規則日期、行政區（縣市/鄉鎮市區/村里）與場館圖書館門牌整合
v12 修復重點：
- 修復跨年日期解析（支援 11/28-2027/1/3 混搭格式，及無年份跨年區間結束日自動 +1 年）
- 無門牌地址時維持 address=None 防幻覺，但自動以「縣市+場館地標」生成 map_url 方便手機導航
- 升級快取版本鍵值為 tw_v12_crossyear_fix，換上新 API Key 後自動重算
"""
import datetime
import hashlib
import json
import os
import re
import time
import urllib.parse
import requests
from typing import Dict, List, Optional
from config import (
    LLM_PROVIDER, GEMINI_API_KEY, GEMINI_MODEL, GEMINI_FALLBACK_MODELS,
    OLLAMA_URL, OLLAMA_MODEL, ALLOWED_TAGS, CACHE_FILE
)


SYSTEM_PROMPT = f"""你是一個嚴謹的台灣旅遊與親子活動資料結構化引擎。請將輸入的官方活動原始資料轉換為單一 JSON 物件（不要輸出陣列）。
必須嚴格遵守以下規則：

1. tags：從以下清單挑選 1~3 個最貼切的標籤：{ALLOWED_TAGS}。
2. summary：用繁體中文撰寫 45 字以內的活動亮點摘要，語氣簡潔客觀。
3. start_date / end_date：輸出 YYYY-MM-DD 格式。若只有單日則兩者相同；若無法判斷則回傳 null。
4. time_desc：條列活動日期與開放時間（例如「12/19(六) 10:00-11:30」）。若原文無具體幾點幾分則回傳 null。
5. township：活動所在的「鄉、鎮、市、區」（例如「芎林鄉」、「竹北市」、「大安區」、「中和區」）。若原文無法判斷且無預設值則回傳 null，嚴禁猜測。
6. village：活動所在的「村、里」（例如「上山村」、「文林村」、「東平里」）。只有原文或地址明確出現村里名稱時才填入，否則一律回傳 null。
7. location_name：活動場地或圖書館分館名稱（例如「芎林鄉立圖書館」、「六福村主題遊樂園」）。
8. address（極度嚴格）：
  - 若輸入資料已提供 preset_address，請直接使用該地址；否則只有當原文明確出現「具體門牌地址（必須包含路/街/大道/段/巷/弄 以及 號）」時才填入。
  - 若只有地標名稱、無門牌號碼，一律回傳 null！嚴禁自行補齊或猜測門牌。
9. recommended_age（極度嚴格）：
  - 只有當原始資料明確出現歲數（如「0-3歲」、「3-12歲」、「12歲以下免費」、「6歲以上」）、學齡（如「幼幼班」、「國小學童」、「學齡前」、「嬰幼兒」）或明確年齡/身高限制時才填入。
  - 若原文完全沒有提及年齡限制，一律回傳 null！
10. audit_evidence：
  - address_snippet：摘錄原文中提到地點、分館、鄉鎮村里與地址的完整句子。
  - age_snippet：摘錄原文中提到年齡限制的完整句子；若無則填 "原文未提及年齡限制"。

請只輸出合法的單一 JSON 物件，不要包含 Markdown 標記或額外文字。"""


def _normalize_parsed_obj(obj) -> Optional[Dict]:
    """確保解析結果為 dict；若 LLM 回傳 [{...}] 則自動取出首個 dict 元素"""
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                return item
    return None


def _compute_hash(raw_item: Dict) -> str:
    payload = json.dumps({
        "v": "tw_v12_crossyear_fix",
        "city": raw_item.get("city"),
        "title": raw_item.get("raw_title"),
        "desc": raw_item.get("raw_description"),
        "start": raw_item.get("raw_start_date"),
        "end": raw_item.get("raw_end_date"),
        "loc": raw_item.get("raw_location"),
        "addr": raw_item.get("raw_address"),
    }, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def load_cache() -> Dict[str, Dict]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def save_cache(cache: Dict[str, Dict]) -> None:
    out_dir = os.path.dirname(CACHE_FILE)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def _build_endpoint_urls(api_key: str, model_name: str) -> List[str]:
    if api_key.startswith("AQ."):
        return [
            f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model_name}:generateContent?key={api_key}",
            f"https://aiplatform.googleapis.com/v1beta1/publishers/google/models/{model_name}:generateContent?key={api_key}",
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
        ]
    return [
        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
    ]


def _call_gemini_free(user_prompt: str) -> Dict:
    api_key = GEMINI_API_KEY.strip()
    if not api_key:
        raise RuntimeError("未設定 GEMINI_API_KEY")

    candidate_models = [GEMINI_MODEL] + [m for m in GEMINI_FALLBACK_MODELS if m != GEMINI_MODEL]
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json"
        }
    }

    last_error = None
    for model_name in candidate_models:
        urls = _build_endpoint_urls(api_key, model_name)
        for url in urls:
            for attempt in range(2):
                try:
                    resp = requests.post(url, json=payload, timeout=25)
                    if resp.status_code in (400, 401, 403, 404):
                        last_error = f"HTTP {resp.status_code} ({url.split('?')[0]})"
                        break
                    if resp.status_code in (429, 500, 502, 503, 504):
                        last_error = f"HTTP {resp.status_code} ({model_name})"
                        time.sleep(2 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = _normalize_parsed_obj(json.loads(text))
                    if parsed is None:
                        raise ValueError("LLM 回傳非物件 JSON 結構")
                    return parsed
                except Exception as e:
                    last_error = e
                    break

    raise RuntimeError(f"Gemini API 無法解析: {last_error}")


def _call_ollama(user_prompt: str) -> Dict:
    payload = {
        "model": OLLAMA_MODEL,
        "system": SYSTEM_PROMPT,
        "prompt": user_prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1}
    }
    resp = requests.post(OLLAMA_URL, json=payload, timeout=60)
    resp.raise_for_status()
    parsed = _normalize_parsed_obj(json.loads(resp.json()["response"]))
    if parsed is None:
        raise ValueError("Ollama 回傳非物件 JSON 結構")
    return parsed


def _extract_dates_from_text(full_text: str):
    today = datetime.date.today()

    # 1. 優先處理「無年份起日 ~ 有年份迄日」的跨年混搭格式，例如 11/28-2027/1/3
    m_mix = re.search(
        r"(?<!\d)(\d{1,2})\s*[/月]\s*(\d{1,2})日?\s*[~～至\-–—]+\s*(202\d)\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})日?",
        full_text
    )
    if m_mix:
        sm, sd, ey, em, ed = map(int, m_mix.groups())
        if 1 <= sm <= 12 and 1 <= sd <= 31 and 1 <= em <= 12 and 1 <= ed <= 31:
            sy = ey - 1 if sm > em else ey
            return f"{sy}-{sm:02d}-{sd:02d}", f"{ey}-{em:02d}-{ed:02d}"

    # 2. 標準西元年月日
    norm_dates = []
    for y, m, d in re.findall(r"(202\d)\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})日?", full_text):
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
            norm_dates.append(f"{y}-{int(m):02d}-{int(d):02d}")

    # 3. 民國年月日
    if not norm_dates:
        for ry, m, d in re.findall(r"(11[4-9])\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})日?", full_text):
            if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
                norm_dates.append(f"{int(ry)+1911}-{int(m):02d}-{int(d):02d}")

    if norm_dates:
        norm_dates.sort()
        return norm_dates[0], norm_dates[-1]

    # 4. 無年份區間（如 11/28-1/3 或 12/5-12/31）
    m_range = re.search(
        r"(?<!\d)(\d{1,2})\s*[/月]\s*(\d{1,2})日?\s*[~～至\-–—]+\s*(\d{1,2})\s*[/月]\s*(\d{1,2})日?",
        full_text
    )
    if m_range:
        sm, sd, em, ed = map(int, m_range.groups())
        if 1 <= sm <= 12 and 1 <= sd <= 31 and 1 <= em <= 12 and 1 <= ed <= 31:
            sy = today.year + (1 if sm < today.month - 2 else 0)
            ey = sy + 1 if (em < sm or (em == sm and ed < sd)) else sy
            return f"{sy}-{sm:02d}-{sd:02d}", f"{ey}-{em:02d}-{ed:02d}"

    # 5. 無年份單一日期
    single_dates = []
    for m, d in re.findall(r"(?<!\d)(\d{1,2})\s*[/月]\s*(\d{1,2})日?", full_text):
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
            yr = today.year + (1 if int(m) < today.month - 2 else 0)
            single_dates.append(f"{yr}-{int(m):02d}-{int(d):02d}")

    if not single_dates:
        return None, None
    single_dates.sort()
    return single_dates[0], single_dates[-1]


def _extract_time_slot(full_text: str):
    m = re.search(
        r"((?:上午|下午|晚上)?\s*\d{1,2}\s*[:：點時]\s*(?:\d{2}分?)?\s*(?:[~～至-]\s*(?:上午|下午|晚上)?\s*\d{1,2}\s*[:：點時]\s*(?:\d{2}分?)?)?)",
        full_text
    )
    if m and any(ch in m.group(1) for ch in [":", "：", "點", "時"]):
        return m.group(1).strip()
    return None


def _extract_admin_division(city: str, full_text: str):
    township = None
    village = None

    alt_city = city.replace("台", "臺")
    pattern_full = re.compile(
        rf"(?:{re.escape(city)}|{re.escape(alt_city)})\s*([\u4e00-\u9fa5]{{1,3}}[鄉鎮市區])(?:\s*([\u4e00-\u9fa5]{{1,3}}[村里]))?"
    )
    m_full = pattern_full.search(full_text)
    if m_full:
        township = m_full.group(1)
        village = m_full.group(2)
    else:
        m_tv = re.search(r"([\u4e00-\u9fa5]{2,3}[鄉鎮區])([\u4e00-\u9fa5]{1,3}[村里])", full_text)
        if m_tv:
            township = m_tv.group(1)
            village = m_tv.group(2)
        else:
            for cand in re.findall(r"([\u4e00-\u9fa5]{2,3}[鄉鎮區])", full_text):
                if cand not in ("市區", "園區", "風景區", "溫泉區", "遊樂區", "特區", "展區", "服務區", "休息區", "行政區", "偏鄉"):
                    township = cand
                    break

    return township, village


def _rule_based_fallback(raw_item: Dict) -> Dict:
    city = raw_item.get("city", "")
    title = raw_item.get("raw_title", "")
    desc = raw_item.get("raw_description", "")
    full_text = f"{title} {desc}"

    tags = list(raw_item.get("preset_tags") or [])
    if any(k in full_text for k in ["親子", "兒童", "小孩", "氣墊", "故事", "繪本", "DIY", "童趣", "寶寶"]) and "親子" not in tags:
        tags.append("親子")
    if any(k in full_text for k in ["市集", "文創", "攤位", "農民市場"]) and "市集" not in tags:
        tags.append("市集")
    if any(k in full_text for k in ["快閃", "限定"]) and "快閃" not in tags:
        tags.append("快閃")
    if any(k in full_text for k in ["購物", "百貨", "優惠", "商圈", "Outlet"]) and "購物" not in tags:
        tags.append("購物")
    if any(k in full_text for k in ["展覽", "特展", "書展", "美術館", "博物館"]) and "展覽" not in tags:
        tags.append("展覽")
    if any(k in full_text for k in ["燈會", "嘉年華", "祭", "節", "跨年", "花季", "聖誕", "耶誕"]) and "節慶" not in tags:
        tags.append("節慶")
    if not tags:
        tags.append("戶外")

    township = raw_item.get("preset_township")
    village = raw_item.get("preset_village")
    fb_t, fb_v = _extract_admin_division(city, f"{raw_item.get('preset_address', '')} {full_text}")
    if not township:
        township = fb_t
    if not village:
        village = fb_v

    strict_addr = raw_item.get("preset_address")
    if not strict_addr:
        addr_candidate = raw_item.get("raw_address", "") or desc
        addr_match = re.search(
            r"([\u4e00-\u9fa5]{2,3}[市縣][\u4e00-\u9fa5]{1,3}[區鄉鎮市](?:[\u4e00-\u9fa5]{1,3}[村里])?[\u4e00-\u9fa50-9]+?[路街道段巷弄][\u4e00-\u9fa50-9\-之]+?號)",
            addr_candidate
        )
        strict_addr = addr_match.group(1) if addr_match else None

    age_match = re.search(
        r"((?:限|適合|對象[：:]?)?\s*(?:\d+\s*[~～至-]\s*\d+\s*歲|\d+\s*歲以上|\d+\s*歲以下(?:免費)?|學齡前|幼幼班|國小學童|嬰幼兒))",
        full_text
    )
    strict_age = age_match.group(1).strip() if age_match else None

    s_date = raw_item.get("raw_start_date") or None
    e_date = raw_item.get("raw_end_date") or None
    if not s_date:
        s_date, e_date = _extract_dates_from_text(full_text)

    time_slot = _extract_time_slot(full_text)
    clean_desc = re.sub(r"\s+", " ", desc).strip()
    summary = clean_desc[:45] + ("..." if len(clean_desc) > 45 else "")

    return {
        "tags": tags[:3],
        "summary": summary or title,
        "start_date": s_date,
        "end_date": e_date or s_date,
        "time_desc": time_slot,
        "township": township,
        "village": village,
        "location_name": raw_item.get("preset_location") or raw_item.get("raw_location") or city,
        "address": strict_addr,
        "recommended_age": strict_age,
        "audit_evidence": {
            "address_snippet": strict_addr or f"行政區偵測: {city} {township or ''} {village or ''}".strip(),
            "age_snippet": age_match.group(0) if age_match else "原文未提及年齡限制"
        }
    }


def extract_structured_events(raw_events: List[Dict]) -> List[Dict]:
    cache = load_cache()
    structured_list = []
    llm_calls = 0
    api_disabled_for_run = False

    for raw in raw_events:
        item_hash = _compute_hash(raw)
        cached_obj = _normalize_parsed_obj(cache.get(item_hash))

        if cached_obj is not None:
            parsed = cached_obj
        else:
            user_prompt = json.dumps(raw, ensure_ascii=False)
            try:
                if LLM_PROVIDER == "ollama":
                    parsed = _call_ollama(user_prompt)
                    llm_calls += 1
                    cache[item_hash] = parsed
                elif LLM_PROVIDER == "gemini_free" and GEMINI_API_KEY.strip() and not api_disabled_for_run:
                    parsed = _call_gemini_free(user_prompt)
                    llm_calls += 1
                    cache[item_hash] = parsed
                    time.sleep(0.5)
                else:
                    parsed = _rule_based_fallback(raw)
            except Exception as e:
                print(f"[WARN] LLM 解析失敗 ({raw.get('raw_title')[:20]}): {e}，改用規則保底")
                if "HTTP 400" in str(e) or "HTTP 401" in str(e) or "HTTP 403" in str(e) or "HTTP 404" in str(e):
                    api_disabled_for_run = True
                parsed = _rule_based_fallback(raw)

        parsed = _normalize_parsed_obj(parsed) or _rule_based_fallback(raw)

        township = parsed.get("township") or raw.get("preset_township")
        village = parsed.get("village") or raw.get("preset_village")
        if not township or not village:
            fb_t, fb_v = _extract_admin_division(
                raw["city"],
                f"{raw.get('preset_address', '')} {raw.get('raw_title', '')} {raw.get('raw_description', '')}"
            )
            township = township or fb_t
            village = village or fb_v

        addr = parsed.get("address") or raw.get("preset_address")
        loc_name = parsed.get("location_name") or raw.get("preset_location") or raw["city"]
        map_query = addr if addr else (f"{raw['city']} {loc_name}" if loc_name != raw["city"] else None)
        map_url = (
            f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(map_query)}"
            if map_query else None
        )

        merged_tags = []
        raw_tags = parsed.get("tags") if isinstance(parsed.get("tags"), list) else []
        for t in (raw.get("preset_tags") or []) + raw_tags:
            if t in ALLOWED_TAGS and t not in merged_tags:
                merged_tags.append(t)
        if not merged_tags:
            merged_tags = ["戶外"]

        audit_ev = parsed.get("audit_evidence") if isinstance(parsed.get("audit_evidence"), dict) else {}

        structured_list.append({
            "id": f"{raw['city']}_{item_hash}",
            "city": raw["city"],
            "township": township or None,
            "village": village or None,
            "venue_category": raw.get("venue_category") or "縣市官方觀光",
            "title": raw["raw_title"],
            "tags": merged_tags[:3],
            "summary": parsed.get("summary", ""),
            "start_date": parsed.get("start_date"),
            "end_date": parsed.get("end_date"),
            "time_desc": parsed.get("time_desc") or "",
            "location_name": loc_name,
            "address": addr,
            "map_url": map_url,
            "recommended_age": parsed.get("recommended_age"),
            "source_name": raw.get("source_name", ""),
            "source_url": raw.get("source_url", ""),
            "audit_evidence": audit_ev
        })

    save_cache(cache)
    print(f"[INFO] 結構化完成：共 {len(structured_list)} 筆（本次新呼叫解析 {llm_calls} 筆，其餘命中快取）")
    return structured_list
