# -*- coding: utf-8 -*-
"""
1F 動態網頁採集層（Playwright 無頭瀏覽器：年代售票親子專區、如果兒童劇團、Klook、指標親子飯店專案）
"""
import datetime
import hashlib
import re
import urllib.parse
from typing import Dict, List, Optional, Tuple

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

_DATE_PAIR_RE = re.compile(
    r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?\s*[~～\-–—至到]\s*(?:(20\d{2})[./年-])?(\d{1,2})[./月-](\d{1,2})日?"
)
_SINGLE_DATE_RE = re.compile(r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?")

CITY_NAMES = [
    "基隆市", "台北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣",
    "台南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣",
    "澎湖縣", "金門縣", "連江縣"
]

DYNAMIC_TARGETS = [
    # (名稱, 網址, 預設場域, 預設縣市, 預設地址, 預設標籤, 等待選擇器, 目標連結特徵)
    (
        "年代售票 ERA Ticket",
        "https://ticket.com.tw/application/UTK01/UTK0101_.aspx",
        "特展",
        "台北市",
        None,
        ["親子", "藝文"],
        "a[href*='UTK0201_']",
        "UTK0201_",
    ),
    (
        "如果兒童劇團",
        "https://www.ifkids.com.tw/calendar",
        "特展",
        "台北市",
        None,
        ["親子", "藝文"],
        "a",
        "ifkids.com.tw",
    ),
    (
        "Klook 台灣親子精選",
        "https://www.klook.com/zh-TW/experiences/cate/15-family-friendly/?country_id=20",
        "樂園動物園",
        "台北市",
        None,
        ["親子", "戶外"],
        "a[href*='/activity/']",
        "/activity/",
    ),
    (
        "煙波大飯店新竹湖濱館",
        "https://hsinchu.lakeshore.com.tw/latest-news/offer-room/",
        "親子飯店",
        "新竹市",
        "新竹市東區明湖路773號",
        ["親子", "住宿", "室內"],
        "a[href*='offer-room']",
        "offer-room/",
    ),
    (
        "蘭城晶英酒店",
        "https://www.silksplace-yilan.com.tw/n/offer.html",
        "親子飯店",
        "宜蘭縣",
        "宜蘭縣宜蘭市民權路二段36號",
        ["親子", "住宿", "室內"],
        "a",
        "offer",
    ),
    (
        "和逸飯店台南西門館",
        "https://hotelcozzi.com/%E5%8F%B0%E5%8D%97%E8%A5%BF%E9%96%80%E9%A4%A8/%E5%84%AA%E6%83%A0%E5%B0%88%E6%A1%88/",
        "親子飯店",
        "台南市",
        "台南市中西區西門路一段658之2號",
        ["親子", "住宿", "室內"],
        "a",
        "hotelcozzi.com",
    ),
    (
        "淡水福容大飯店",
        "https://www.fullon-hotels.com.tw/fw/tw/offer/",
        "親子飯店",
        "新北市",
        "新北市淡水區觀海路83號",
        ["親子", "住宿", "戶外"],
        "a[href*='offer']",
        "offer",
    ),
    (
        "麗寶福容大飯店",
        "https://www.fullon-hotels.com.tw/ym/tw/offer/",
        "親子飯店",
        "台中市",
        "台中市后里區福容路88號",
        ["親子", "住宿", "戶外"],
        "a[href*='offer']",
        "offer",
    ),
]


def _detect_city(text: str, default_city: str) -> str:
    norm = text.replace("臺", "台")
    for c in CITY_NAMES:
        if c in norm or c[:2] in norm:
            return c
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

    return today.isoformat(), (today + datetime.timedelta(days=30)).isoformat()


def _abort_heavy_assets(route):
    if route.request.resource_type in ("image", "media", "font", "stylesheet"):
        route.abort()
    else:
        route.continue_()


def fetch_dynamic_sources() -> Tuple[List[Dict], Dict[str, str]]:
    if not PLAYWRIGHT_AVAILABLE:
        print("    [1F] 略過動態採集：環境尚未安裝 playwright（執行 pip install playwright && playwright install chromium 即可啟用）")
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
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()
        page.route("**/*", _abort_heavy_assets)

        for target in DYNAMIC_TARGETS:
            venue_name, list_url, category, default_city, address, tags, wait_sel, href_filter = target
            target_items: List[Dict] = []
            seen_urls = set()

            try:
                page.goto(list_url, wait_until="domcontentloaded", timeout=20000)
                try:
                    page.wait_for_selector(wait_sel, timeout=6000)
                except Exception:
                    pass
                page.wait_for_timeout(1200)

                # 若為年代售票首頁，嘗試點擊「親子」分類按鈕觸發動態更新
                if "ticket.com.tw" in list_url:
                    kid_tab = page.locator("text=親子").first
                    if kid_tab.count() > 0:
                        kid_tab.click()
                        page.wait_for_timeout(1500)

                anchors = page.locator("a[href]").all()
                for a in anchors:
                    href = (a.get_attribute("href") or "").strip()
                    if not href or href.startswith(("javascript:", "#", "mailto:", "tel:")):
                        continue
                    full_url = urllib.parse.urljoin(list_url, href)
                    if full_url == list_url or full_url in seen_urls:
                        continue
                    if href_filter and href_filter not in full_url:
                        continue

                    # 取得卡片容器文字（包含日期與副標）與連結標題
                    title_txt = re.sub(r"\s+", " ", a.inner_text() or "").strip()
                    card_txt = title_txt
                    try:
                        parent_txt = a.locator("xpath=..").inner_text() or ""
                        if 10 <= len(parent_txt) <= 300:
                            card_txt = re.sub(r"\s+", " ", parent_txt).strip()
                    except Exception:
                        pass

                    if len(title_txt) < 5 or len(title_txt) > 100:
                        continue

                    seen_urls.add(full_url)
                    city = _detect_city(f"{title_txt} {card_txt}", default_city=default_city)
                    s_date, e_date = _extract_dates(card_txt, today)
                    uid = hashlib.md5(f"dyn_{venue_name}_{title_txt}_{full_url}".encode("utf-8")).hexdigest()[:12]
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
                        "hint_tags": list(tags),
                        "title": full_title,
                        "category": category,
                        "city": city,
                        "township": None,
                        "location_name": venue_name,
                        "address": address,
                        "tags": list(tags),
                        "start_date": s_date,
                        "end_date": e_date,
                        "time": None,
                        "age_range": "全齡" if category == "親子飯店" else "3歲以上",
                        "summary": card_txt[:160],
                        "source_name": f"{venue_name}（動態採集）",
                        "source_url": full_url,
                    })

                    if len(target_items) >= 8:
                        break

                collected.extend(target_items)
                status_map[f"動態_{venue_name}"] = f"OK ({len(target_items)} 筆)"
            except Exception as exc:
                status_map[f"動態_{venue_name}"] = f"ERROR ({str(exc)[:60]})"

        browser.close()

    print(f"    [1F] Playwright 動態採集完成：共 {len(DYNAMIC_TARGETS)} 個動態入口，取得 {len(collected)} 筆資料")
    return collected, status_map
