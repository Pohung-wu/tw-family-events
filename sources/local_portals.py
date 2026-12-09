# -*- coding: utf-8 -*-
"""
資料源：全台灣 22 縣市（本島 19 縣市＋澎湖、金門、連江）官方觀光網智慧平行採集器
v7 升級重點：
1. 基隆市、宜蘭縣：修復連線錯誤（改為強制 curl + 完整 Referer 標頭 + HTTP/HTTPS 容錯）
2. 台北、桃園、新竹市、高雄、花蓮、台東、金門、馬祖：針對這 8 個先前 0 筆站點的專屬網址結構與 JSON/HTML 列表規則強化萃取
3. 全台 22 縣市維持 5 執行緒平行採集與內頁全文抽取（供鄉鎮市區與村里級定位）
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import subprocess
import urllib.parse
import urllib3
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Tuple

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
}

EVENT_KEYWORDS = [
    "活動", "市集", "節", "展", "快閃", "親子", "嘉年華", "燈會",
    "音樂", "體驗", "導覽", "園遊會", "季", "慶典", "祭", "演出", "遊程", "觀光", "賽事", "路跑"
]
EXCLUDE_KEYWORDS = [
    "招標", "決標", "人事", "徵才", "政令", "會議", "採購", "預算",
    "法規", "隱私權", "網站導覽", "English", "日本語", "한국어", "登入", "下載", "常見問題", "意見信箱"
]


def _curl_get(url: str, timeout: int = 20, referer: str = "") -> str:
    cmd = [
        "curl", "-sL", "-k", "--max-time", str(timeout),
        "-A", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "-H", "Accept-Language: zh-TW,zh;q=0.9,en;q=0.8",
    ]
    if referer:
        cmd.extend(["-e", referer])
    cmd.append(url)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
        return res.stdout or ""
    except Exception:
        return ""


def _safe_get(url: str, timeout: int = 16, use_curl: bool = False, referer: str = "") -> str:
    if use_curl:
        html = _curl_get(url, timeout=timeout, referer=referer)
        if html:
            return html
    try:
        hdrs = dict(HEADERS)
        if referer:
            hdrs["Referer"] = referer
        resp = requests.get(url, headers=hdrs, timeout=timeout, verify=False)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except Exception:
        return _curl_get(url, timeout=timeout, referer=referer)


def _fetch_detail_snippet(url: str, timeout: int = 12, use_curl: bool = False, referer: str = "") -> str:
    if not url or not url.startswith("http"):
        return ""
    html = _safe_get(url, timeout=timeout, use_curl=use_curl, referer=referer)
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        main_block = soup.select_one(
            "main, article, .content, .detail, .news-detail, #content, .editor, .view-content, .page-content, .info-content"
        ) or soup.body
        text = main_block.get_text(" ", strip=True) if main_block else ""
        return re.sub(r"\s+", " ", text)[:2400]
    except Exception:
        return ""


def _discover_and_scrape(
    home_url: str,
    city: str,
    source_name: str,
    organizer: str,
    max_items: int = 8,
    use_curl: bool = False,
    direct_list_urls: List[str] = None,
    detail_url_hint: str = "",
    relaxed_match: bool = False
) -> List[Dict]:
    home_html = _safe_get(home_url, timeout=20, use_curl=use_curl, referer=home_url)
    list_pages = list(direct_list_urls or [])

    if not home_html and not list_pages:
        raise RuntimeError(f"無法讀取網頁 ({home_url})")

    base_domain = urllib.parse.urlparse(home_url).netloc
    candidate_links = []

    def _collect_links(page_soup, base_u):
        for a in page_soup.find_all("a", href=True):
            raw_href = a["href"].strip()
            if not raw_href or raw_href.startswith(("javascript:", "mailto:", "tel:", "#")):
                continue
            href = urllib.parse.urljoin(base_u, raw_href)
            if urllib.parse.urlparse(href).netloc != base_domain:
                continue

            text = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            if not text:
                text = (a.get("title") or a.get("aria-label") or "").strip()

            if any(k in text for k in ["最新活動", "活動情報", "活動訊息", "近期活動", "焦點活動", "活動月曆", "觀光活動", "最新消息", "節慶活動", "活動資訊"]):
                if href != home_url and href not in list_pages and len(list_pages) < 4:
                    list_pages.append(href)

            if any(x in text for x in EXCLUDE_KEYWORDS):
                continue

            if detail_url_hint and detail_url_hint in href and len(text) >= 4:
                candidate_links.append((text, href))
            elif relaxed_match and len(text) >= 6 and any(p in href.lower() for p in ["news", "event", "activity", "detail", "content", "article", "info"]):
                candidate_links.append((text, href))
            elif len(text) >= 5 and any(k in text for k in EVENT_KEYWORDS):
                candidate_links.append((text, href))

    if home_html:
        _collect_links(BeautifulSoup(home_html, "html.parser"), home_url)

    for lp in list_pages:
        list_html = _safe_get(lp, timeout=18, use_curl=use_curl, referer=home_url)
        if list_html:
            _collect_links(BeautifulSoup(list_html, "html.parser"), lp)

    items = []
    seen_urls = set()
    skip_urls = {home_url, *list_pages}

    for title, href in candidate_links:
        if href in seen_urls or href in skip_urls:
            continue
        seen_urls.add(href)

        detail_text = _fetch_detail_snippet(href, timeout=14, use_curl=use_curl, referer=home_url)
        if len(detail_text) < 40:
            continue

        items.append({
            "source_name": source_name,
            "city": city,
            "raw_title": title[:90],
            "raw_description": detail_text,
            "raw_start_date": "",
            "raw_end_date": "",
            "raw_location": "",
            "raw_address": detail_text,
            "source_url": href,
            "organizer": organizer,
        })
        if len(items) >= max_items:
            break

    return items


def _fetch_taipei_special() -> List[Dict]:
    rss_url = "https://www.travel.taipei/open-api/zh-tw/Events/Activity?page=1"
    raw = _curl_get(rss_url, timeout=18, referer="https://www.travel.taipei/")
    items = []
    if raw and raw.strip().startswith("{"):
        try:
            data = json.loads(raw)
            for row in data.get("data", [])[:10]:
                title = (row.get("title") or "").strip()
                if not title:
                    continue
                body = BeautifulSoup(row.get("description") or "", "html.parser").get_text(" ", strip=True)
                addr = (row.get("address") or "").strip()
                items.append({
                    "source_name": "台北旅遊網",
                    "city": "台北市",
                    "raw_title": title[:90],
                    "raw_description": f"{body} {addr}".strip()[:2200] or title,
                    "raw_start_date": (row.get("begin") or "")[:10],
                    "raw_end_date": (row.get("end") or "")[:10],
                    "raw_location": (row.get("district") or "").strip(),
                    "raw_address": addr or body,
                    "source_url": row.get("url") or "https://www.travel.taipei/zh-tw/event-calendar",
                    "organizer": "台北市政府觀光傳播局",
                })
        except Exception:
            pass
    if items:
        return items
    return _discover_and_scrape(
        "https://www.travel.taipei/zh-tw/event-calendar", "台北市", "台北旅遊網", "台北市政府觀光傳播局",
        max_items=8, use_curl=True,
        direct_list_urls=["https://www.travel.taipei/zh-tw/news", "https://www.travel.taipei/zh-tw/event-calendar"],
        detail_url_hint="/details/", relaxed_match=True
    )


def _fetch_kaohsiung_special() -> List[Dict]:
    return _discover_and_scrape(
        "https://khh.travel/zh-tw", "高雄市", "高雄旅遊網", "高雄市政府觀光局",
        max_items=8, use_curl=True,
        direct_list_urls=["https://khh.travel/zh-tw/event/calendars", "https://khh.travel/zh-tw/event/news"],
        detail_url_hint="/event/", relaxed_match=True
    )


ALL_TAIWAN_PORTALS = [
    ("基隆市_基隆旅遊網", "基隆市", "基隆旅遊網", "基隆市政府觀光及城市行銷處", "https://tour.klcg.gov.tw/zh-hant/", True, ["https://tour.klcg.gov.tw/zh-hant/news/", "https://tour.klcg.gov.tw/zh-hant/event/"], "", True),
    ("台北市_台北旅遊網", None, None, None, None, True, [], "", True),
    ("新北市_新北市觀光旅遊網", "新北市", "新北市觀光旅遊網", "新北市政府觀光旅遊局", "https://newtaipei.travel/", True, ["https://newtaipei.travel/zh-tw/calendar/list"], "", False),
    ("桃園市_桃園觀光導覽網", "桃園市", "桃園觀光導覽網", "桃園市政府觀光旅遊局", "https://travel.tycg.gov.tw/zh-tw", True, ["https://travel.tycg.gov.tw/zh-tw/event/calendars", "https://travel.tycg.gov.tw/zh-tw/event/news"], "/event/", True),
    ("新竹市_新竹市觀光旅遊網", "新竹市", "新竹市觀光旅遊網", "新竹市政府城市行銷處", "https://tourism.hccg.gov.tw/", True, ["https://tourism.hccg.gov.tw/news", "https://tourism.hccg.gov.tw/activity"], "", True),
    ("新竹縣_新竹縣旅遊網", "新竹縣", "新竹縣旅遊網", "新竹縣政府交通旅遊處", "https://travel.hsinchu.gov.tw/", False, [], "", False),
    ("苗栗縣_苗栗文化觀光旅遊網", "苗栗縣", "苗栗文化觀光旅遊網", "苗栗縣政府文化觀光局", "https://miaolitravel.net/", False, [], "", False),
    ("台中市_大玩台中", "台中市", "大玩台中", "台中市政府觀光旅遊局", "https://travel.taichung.gov.tw/zh-tw/event/activitylist", True, [], "/activitydetail/", False),
    ("彰化縣_彰化旅遊資訊網", "彰化縣", "彰化旅遊資訊網", "彰化縣政府城市暨觀光發展處", "https://tourism.chcg.gov.tw/", False, [], "", False),
    ("南投縣_南投旅遊網", "南投縣", "南投旅遊網", "南投縣政府觀光處", "https://travel.nantou.gov.tw/", False, [], "", False),
    ("雲林縣_慢遊雲林", "雲林縣", "慢遊雲林", "雲林縣政府文化觀光處", "https://tour.yunlin.gov.tw/", False, [], "", False),
    ("嘉義市_嘉義市觀光旅遊網", "嘉義市", "嘉義市觀光旅遊網", "嘉義市政府觀光新聞處", "https://travel.chiayi.gov.tw/", False, [], "", False),
    ("嘉義縣_慢遊嘉義", "嘉義縣", "慢遊嘉義", "嘉義縣文化觀光局", "https://tbocc.cyhg.gov.tw/", False, [], "", False),
    ("台南市_台南旅遊網", "台南市", "台南旅遊網", "台南市政府觀光旅遊局", "https://www.twtainan.net/zh-tw/event/activity", False, [], "", False),
    ("高雄市_高雄旅遊網", None, None, None, None, True, [], "", True),
    ("屏東縣_屏東旅遊網", "屏東縣", "屏東旅遊網", "屏東縣政府交通旅遊處", "https://www.i-pingtung.com/", False, [], "", False),
    ("宜蘭縣_宜蘭勁好玩", "宜蘭縣", "宜蘭勁好玩", "宜蘭縣政府工商旅遊處", "https://travel.yilan.tw/zh-tw", True, ["https://travel.yilan.tw/zh-tw/event/calendars", "https://travel.yilan.tw/zh-tw/news"], "", True),
    ("花蓮縣_花蓮觀光資訊網", "花蓮縣", "花蓮觀光資訊網", "花蓮縣政府觀光處", "https://tour-hualien.hl.gov.tw/", True, ["https://tour-hualien.hl.gov.tw/News_Content.aspx", "https://tour-hualien.hl.gov.tw/cp.aspx?n=96"], "News", True),
    ("台東縣_台東觀光旅遊網", "台東縣", "台東觀光旅遊網", "台東縣政府交通及觀光發展處", "https://tour.taitung.gov.tw/zh-tw", True, ["https://tour.taitung.gov.tw/zh-tw/event-calendar", "https://tour.taitung.gov.tw/zh-tw/news"], "/event-calendar/", True),
    ("澎湖縣_澎湖Travel", "澎湖縣", "澎湖Travel", "澎湖縣政府旅遊處", "https://penghutravel.com/", False, [], "", False),
    ("金門縣_金門觀光旅遊網", "金門縣", "金門觀光旅遊網", "金門縣政府觀光處", "https://kinmen.travel/zh-tw", True, ["https://kinmen.travel/zh-tw/event-calendar", "https://kinmen.travel/zh-tw/news"], "/event-calendar/", True),
    ("連江縣_馬祖卡蹓趣", "連江縣", "馬祖卡蹓趣", "連江縣政府交通旅遊局", "https://www.matsu-nsa.gov.tw/", True, ["https://www.matsu-nsa.gov.tw/Articles.aspx?a=2533&l=1", "https://www.matsu-nsa.gov.tw/News.aspx?a=2532&l=1"], "Article", True),
]


def _run_single_portal(portal_cfg) -> Tuple[str, List[Dict], str]:
    name, city, source_name, organizer, home_url, use_curl, list_urls, hint, relaxed = portal_cfg
    try:
        if name == "台北市_台北旅遊網":
            rows = _fetch_taipei_special()
        elif name == "高雄市_高雄旅遊網":
            rows = _fetch_kaohsiung_special()
        else:
            rows = _discover_and_scrape(
                home_url=home_url,
                city=city,
                source_name=source_name,
                organizer=organizer,
                max_items=8,
                use_curl=use_curl,
                direct_list_urls=list_urls,
                detail_url_hint=hint,
                relaxed_match=relaxed,
            )
        return name, rows, f"OK ({len(rows)} 筆)"
    except Exception as e:
        return name, [], f"ERROR: {type(e).__name__} - {str(e)[:80]}"


def fetch_all_local_portals() -> Tuple[List[Dict], Dict[str, str]]:
    all_items = []
    status_log = {}

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(_run_single_portal, cfg): cfg[0] for cfg in ALL_TAIWAN_PORTALS}
        for future in as_completed(futures):
            name, rows, status = future.result()
            all_items.extend(rows)
            status_log[name] = status
            if status.startswith("OK"):
                print(f"[OK] {name}: 取得 {len(rows)} 筆")
            else:
                print(f"[WARN] {name}: {status}")

    return all_items, status_log
