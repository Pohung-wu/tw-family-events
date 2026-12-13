# -*- coding: utf-8 -*-
"""
1F 動態網頁採集層（Playwright 無頭瀏覽器渲染採集版：納入東興圳光藝節專網、Accupass、OPENTIX、KKTIX、年代/寬宏、Klook 與親子飯店）
"""
import datetime
import hashlib
import re
import urllib.parse
from typing import Dict, List, Tuple

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

_DATE_PAIR_RE = re.compile(
    r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?(?:\s*\([一二三四五六日]\))?\s*[~～\-–—至到]\s*(?:(20\d{2})[./年-])?(\d{1,2})[./月-](\d{1,2})日?"
)
_SINGLE_DATE_RE = re.compile(r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?")

_NAV_NOISE_RE = re.compile(
    r"(?:登入|登出|註冊|帳號|行事曆|會員權益|關於如果|最新消息|線上訂票|更多詳情|more|首頁|網站導覽|寬宏售票系統|年代售票系統|限購\s*\d+\s*張)",
    re.IGNORECASE,
)

_KIDS_KEYWORD_RE = re.compile(r"(?:親子|兒童|巧虎|寶寶|幼兒|童話|小英雄|佩佩豬|波力|卡通|動漫|樂園|牧場)")

CITY_NAMES = [
    "基隆市", "台北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣",
    "台南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣",
    "澎湖縣", "金門縣", "連江縣"
]

DYNAMIC_TARGETS = [
    # (名稱, 網址, 預設場域, 預設縣市, 預設地址, 基礎標籤, 目標連結特徵)
    (
        "Accupass 活動通",
        "https://www.accupass.com/search?q=%E5%B1%95%E8%A6%BD%20%E5%B8%82%E9%9B%86%20%E8%A6%AA%E5%AD%90",
        "特展",
        "台北市",
        None,
        ["市集", "展覽"],
        "/event/",
    ),
    (
        "OPENTIX 兩廳院文化生活",
        "https://www.opentix.life/search",
        "特展",
        "台北市",
        None,
        ["藝文"],
        "/event/",
    ),
    (
        "年代售票 ERA Ticket",
        "https://ticket.com.tw/application/UTK01/UTK0101_.aspx",
        "特展",
        "台北市",
        None,
        ["藝文"],
        "UTK02",
    ),
    (
        "寬宏售票 KHAM",
        "https://kham.com.tw/application/UTK01/UTK0101_.aspx",
        "特展",
        "台北市",
        None,
        ["藝文", "展覽"],
        "UTK02",
    ),
    (
        "如果兒童劇團",
        "https://www.ifkids.com.tw/",
        "特展",
        "台北市",
        None,
        ["親子", "藝文"],
        "/news/",
    ),
    (
        "Klook 台灣精選活動",
        "https://www.klook.com/zh-TW/experiences/cate/15-family-friendly/?country_id=20",
        "樂園動物園",
        "台北市",
        None,
        ["戶外"],
        "/activity/",
    ),
    (
        "煙波大飯店新竹湖濱館",
        "https://hsinchu.lakeshore.com.tw/latest-news/offer-room/",
        "親子飯店",
        "新竹市",
        "新竹市東區明湖路773號",
        ["住宿", "室內"],
        "offer-room/",
    ),
    (
        "蘭城晶英酒店",
        "https://www.silksplace-yilan.com.tw/n/offer.html",
        "親子飯店",
        "宜蘭縣",
        "宜蘭縣宜蘭市民權路二段36號",
        ["住宿", "室內"],
        "offer",
    ),
    (
        "和逸飯店台南西門館",
        "https://hotelcozzi.com/%E5%8F%B0%E5%8D%97%E8%A5%BF%E9%96%80%E9%A4%A8/%E5%84%AA%E6%83%A0%E5%B0%88%E6%A1%88/",
        "親子飯店",
        "台南市",
        "台南市中西區西門路一段658之2號",
        ["住宿", "室內"],
        "hotelcozzi.com",
    ),
    (
        "淡水福容大飯店",
        "https://www.fullon-hotels.com.tw/fw/tw/offer/",
        "親子飯店",
        "新北市",
        "新北市淡水區觀海路83號",
        ["住宿", "戶外"],
        "offer",
    ),
    (
        "麗寶福容大飯店",
        "https://www.fullon-hotels.com.tw/ym/tw/offer/",
        "親子飯店",
        "台中市",
        "台中市后里區福容路88號",
        ["住宿", "戶外"],
        "offer",
    ),
    (
        "高雄義大皇家酒店",
        "https://www.edaroyal.com.tw/offer/",
        "親子飯店",
        "高雄市",
        "高雄市大樹區學城路一段153號",
        ["住宿", "戶外"],
        "offer",
    ),
    (
        "墾丁凱撒大飯店",
        "https://kenting.caesarpark.com.tw/offer",
        "親子飯店",
        "屏東縣",
        "屏東縣恆春鎮墾丁路6號",
        ["住宿", "戶外"],
        "offer",
    ),
    (
        "花蓮遠雄悅來大飯店",
        "https://www.farglory-hotel.com.tw/offer/",
        "親子飯店",
        "花蓮縣",
        "花蓮縣壽豐鄉山嶺18號",
        ["住宿", "戶外"],
        "offer",
    ),
]


def _detect_city(text: str, default_city: str) -> str:
    norm = text.replace("臺", "台")
    for c in CITY_NAMES:
        if c in norm or c[:2] in norm:
            return c
    if "墾丁" in norm or "恆春" in norm:
        return "屏東縣"
    if "日月潭" in norm or "清境" in norm:
        return "南投縣"
    if "礁溪" in norm or "羅東" in norm:
        return "宜蘭縣"
    if "關西" in norm or "竹北" in norm or "東興圳" in norm:
        return "新竹縣"
    if "小琉球" in norm:
        return "屏東縣"
    return default_city


def _extract_dates(text: str, today: datetime.date) -> Tuple[str, str]:
    m_pair = _DATE_PAIR_RE.search(text)
    if m_pair:
        y1, m1, d1, y2, m2, d2 = m_pair.groups()
        y2 = y2 or y1
        try:
            s = datetime.date(int(y1), int(m1), int(d1))
            e = datetime.date(int(y2), int(m2), int(d2))
            if e >= s:
                return s.isoformat(), e.isoformat()
        except ValueError:
            pass

    dates: List[datetime.date] = []
    for y, m, d in _SINGLE_DATE_RE.findall(text):
        try:
            dates.append(datetime.date(int(y), int(m), int(d)))
        except ValueError:
            continue

    valid = sorted([dt for dt in dates if (dt - today).days >= -15])
    if len(valid) >= 2:
        return valid[0].isoformat(), valid[-1].isoformat()
    if len(valid) == 1:
        return valid[0].isoformat(), (valid[0] + datetime.timedelta(days=14)).isoformat()

    return today.isoformat(), (today + datetime.timedelta(days=45)).isoformat()


def _infer_tags(base_tags: List[str], full_text: str) -> List[str]:
    tags = list(base_tags)
    if _KIDS_KEYWORD_RE.search(full_text) and "親子" not in tags:
        tags.insert(0, "親子")
    if ("展覽" in full_text or "特展" in full_text) and "展覽" not in tags:
        tags.append("展覽")
    if ("市集" in full_text) and "市集" not in tags:
        tags.append("市集")
    if ("演唱會" in full_text or "音樂會" in full_text or "舞台劇" in full_text) and "藝文" not in tags:
        tags.append("藝文")
    return tags


def _abort_heavy_assets(route):
    if route.request.resource_type in ("image", "media", "font"):
        route.abort()
    else:
        route.continue_()


def _fetch_dongxing_festival(page, today: datetime.date) -> List[Dict]:
    """透過真實無頭瀏覽器渲染並抓取新竹縣政府文化局『2026 東興圳光藝節』專網"""
    url = "https://dongxinglight.hchcc.gov.tw/info"
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(1500)
        body_txt = re.sub(r"\s+", " ", page.inner_text("body") or "").strip()
        s_date, e_date = _extract_dates(body_txt, today)
        if "12.05" in body_txt and "12.27" in body_txt:
            s_date, e_date = "2026-12-05", "2026-12-27"
        time_m = re.search(r"(\d{1,2}:\d{2}\s*[-–~～]\s*\d{1,2}:\d{2})", body_txt)
        ev_time = time_m.group(1) if time_m else "17:30-21:30"

        return [{
            "id": "fest_dongxing_2026",
            "raw_title": "2026 東興圳光藝節",
            "raw_text": f"2026 東興圳光藝節，點燈時間每日 {ev_time}，地點東興圳公園（竹北市文興路），免費入場。{body_txt[:220]}",
            "url": url,
            "source_category": "縣市官方觀光",
            "hint_city": "新竹縣",
            "hint_township": "竹北市",
            "hint_venue": "東興圳公園（竹北市文興路）",
            "hint_address": "新竹縣竹北市文興路一段236號",
            "hint_tags": ["親子", "節慶", "展覽", "戶外"],
            "title": "2026 東興圳光藝節",
            "category": "縣市官方觀光",
            "city": "新竹縣",
            "township": "竹北市",
            "location_name": "東興圳公園（竹北市文興路）",
            "address": "新竹縣竹北市文興路一段236號",
            "tags": ["親子", "節慶", "展覽", "戶外"],
            "start_date": s_date,
            "end_date": e_date,
            "time": ev_time,
            "age_range": "全齡",
            "summary": f"點燈時間每日 {ev_time}，免費入場，竹北東興圳公園夜間光影藝術裝置展演。",
            "source_name": "新竹縣政府文化局（東興圳光藝節專網）",
            "source_url": url,
        }]
    except Exception:
        return []


def fetch_dynamic_sources() -> Tuple[List[Dict], Dict[str, str]]:
    if not PLAYWRIGHT_AVAILABLE:
        print("    [1F] 略過動態採集：環境尚未安裝 playwright")
        return [], {"Playwright動態層": "SKIPPED (未安裝)"}

    today = datetime.date.today()
    collected: List[Dict] = []
    status_map: Dict[str, str] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            locale="zh-TW",
            viewport={"width": 1366, "height": 900},
            ignore_https_errors=True,
        )
        page = context.new_page()
        page.route("**/*", _abort_heavy_assets)

        # 優先抓取新竹縣重磅節慶專網（2026 東興圳光藝節）
        dx_items = _fetch_dongxing_festival(page, today)
        if dx_items:
            collected.extend(dx_items)
            status_map["動態_2026東興圳光藝節"] = f"OK ({len(dx_items)} 筆)"

        for target in DYNAMIC_TARGETS:
            venue_name, list_url, category, default_city, address, base_tags, href_filter = target
            target_items: List[Dict] = []
            seen_titles = set()

            try:
                page.goto(list_url, wait_until="domcontentloaded", timeout=22000)
                page.wait_for_timeout(1500)

                for _ in range(2):
                    page.evaluate("window.scrollBy(0, 900)")
                    page.wait_for_timeout(700)

                page.evaluate("""() => {
                    document.querySelectorAll('nav, header, footer, .navbar, .menu, .breadcrumb').forEach(el => el.remove());
                }""")

                anchors = page.locator("a[href]").all()
                for a in anchors:
                    href = (a.get_attribute("href") or "").strip()
                    if not href or href.startswith(("javascript:", "#", "mailto:", "tel:")):
                        continue
                    full_url = urllib.parse.urljoin(list_url, href)
                    if full_url == list_url:
                        continue
                    if href_filter and href_filter not in full_url:
                        continue

                    raw_link_txt = re.sub(r"\s+", " ", a.inner_text() or "").strip()
                    card_txt = raw_link_txt
                    try:
                        parent_txt = a.locator("xpath=..").inner_text() or ""
                        if 8 <= len(parent_txt) <= 350:
                            card_txt = re.sub(r"\s+", " ", parent_txt).strip()
                    except Exception:
                        pass

                    title_txt = raw_link_txt
                    if len(title_txt) < 5 or _NAV_NOISE_RE.search(title_txt):
                        lines = [ln.strip() for ln in card_txt.split("\n") if len(ln.strip()) >= 5 and not _NAV_NOISE_RE.search(ln)]
                        if lines:
                            title_txt = lines[0]

                    title_txt = re.sub(r"20\d{2}[./-]\d{1,2}[./-]\d{1,2}.*$", "", title_txt).strip()
                    if len(title_txt) < 5 or len(title_txt) > 95 or title_txt in seen_titles:
                        continue
                    if _NAV_NOISE_RE.search(title_txt) or ">" in title_txt or "＞" in title_txt:
                        continue

                    seen_titles.add(title_txt)
                    combined = f"{title_txt} {card_txt}"
                    city = _detect_city(combined, default_city=default_city)
                    s_date, e_date = _extract_dates(card_txt, today)
                    tags = _infer_tags(base_tags, combined)
                    uid = hashlib.md5(f"dyn_{venue_name}_{title_txt}".encode("utf-8")).hexdigest()[:12]
                    full_title = f"【{venue_name}】 {title_txt}" if venue_name not in title_txt else title_txt

                    target_items.append({
                        "id": f"dyn_{uid}",
                        "raw_title": full_title,
                        "raw_text": card_txt,
                        "url": full_url,
                        "source_category": category,
                        "hint_city": city,
                        "hint_township": None,
                        "hint_venue": venue_name,
                        "hint_address": address,
                        "hint_tags": tags,
                        "title": full_title,
                        "category": category,
                        "city": city,
                        "township": None,
                        "location_name": venue_name,
                        "address": address,
                        "tags": tags,
                        "start_date": s_date,
                        "end_date": e_date,
                        "time": None,
                        "age_range": None,
                        "summary": card_txt[:160],
                        "source_name": f"{venue_name}（動態採集）",
                        "source_url": full_url,
                    })

                    if len(target_items) >= 15:
                        break

                collected.extend(target_items)
                status_map[f"動態_{venue_name}"] = f"OK ({len(target_items)} 筆)"
            except Exception as exc:
                status_map[f"動態_{venue_name}"] = f"ERROR ({str(exc)[:60]})"

        browser.close()

    print(f"    [1F] Playwright 動態採集完成：共 {len(DYNAMIC_TARGETS) + 1} 個動態入口，取得 {len(collected)} 筆資料")
    return collected, status_map
