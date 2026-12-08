# -*- coding: utf-8 -*-
"""
資料源：全台灣公共圖書館（總館、國立館 ＋ 鄉鎮市區分館與村里社區圖書室）平行採集器
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}

LIB_INCLUDE_KEYWORDS = [
    "說故事", "繪本", "親子", "閱讀", "講座", "手作", "DIY", "展覽", "書展",
    "電影", "劇場", "故事屋", "共讀", "夏令營", "冬令營", "體驗", "活動",
    "禮袋", "嬰幼兒", "寶寶", "童書", "工作坊", "導覽", "市集", "節"
]

LIB_EXCLUDE_KEYWORDS = [
    "休館", "閉館", "系統維護", "暫停服務", "借閱證", "還書", "逾期", "館藏查詢",
    "志工招募", "徵才", "招標", "決標", "採購", "預算", "法規", "隱私權",
    "得獎名單", "錄取名單", "成績公布", "停電", "消毒", "施工", "網路中斷"
]

# 分館名稱 -> (鄉鎮市區, 村里, 精確門牌地址) 精準對照庫
BRANCH_LOCATION_MAP = {
    # 新竹縣 13 鄉鎮市完整圖書館門牌（含村里）
    "新竹縣政府文化局圖書館": ("竹北市", "斗崙里", "新竹縣竹北市縣政九路146號"),
    "竹北市立圖書館": ("竹北市", "竹仁里", "新竹縣竹北市文化街15號"),
    "竹北分館": ("竹北市", "竹仁里", "新竹縣竹北市文化街15號"),
    "芎林鄉立圖書館": ("芎林鄉", "文林村", "新竹縣芎林鄉文昌街51號"),
    "芎林分館": ("芎林鄉", "文林村", "新竹縣芎林鄉文昌街51號"),
    "新埔鎮立圖書館": ("新埔鎮", "新民里", "新竹縣新埔鎮民生街152號"),
    "關西鎮立圖書館": ("關西鎮", "東興里", "新竹縣關西鎮正義路95號"),
    "竹東鎮立圖書館": ("竹東鎮", "榮樂里", "新竹縣竹東鎮環山路1號"),
    "湖口鄉立圖書館": ("湖口鄉", "仁勢村", "新竹縣湖口鄉中正路一段132號"),
    "新豐鄉立圖書館": ("新豐鄉", "重興村", "新竹縣新豐鄉建興路一段201巷3號"),
    "橫山鄉立圖書館": ("橫山鄉", "大肚村", "新竹縣橫山鄉新興街141巷10號"),
    "北埔鄉立圖書館": ("北埔鄉", "北埔村", "新竹縣北埔鄉慈天街26號"),
    "寶山鄉立圖書館": ("寶山鄉", "雙溪村", "新竹縣寶山鄉雙園路二段325號"),
    "峨眉鄉立圖書館": ("峨眉鄉", "峨眉村", "新竹縣峨眉鄉峨眉街105號"),
    "尖石鄉立圖書館": ("尖石鄉", "嘉樂村", "新竹縣尖石鄉嘉樂村2鄰70號"),
    "五峰鄉立圖書館": ("五峰鄉", "大隘村", "新竹縣五峰鄉大隘村6鄰95號"),

    # 新竹市各分館
    "動物園分館": ("東區", "公園里", "新竹市東區博愛街111號"),
    "金山分館": ("東區", "金山里", "新竹市東區光復路一段163巷53弄1-4號"),
    "香山分館": ("香山區", "牛埔里", "新竹市香山區牛埔東路260號"),
    "南寮分館": ("北區", "南寮里", "新竹市北區中光路17號"),
    "鹽水分館": ("香山區", "鹽水里", "新竹市香山區長興街262巷38號"),
    "龍山分館": ("東區", "龍山里", "新竹市東區科學園路162巷36號"),
    "關東分館": ("東區", "關東里", "新竹市東區關東路23巷1-1號"),

    # 國立館與六都重點親子分館
    "國立臺灣圖書館": ("中和區", "中安里", "新北市中和區中安街85號"),
    "親子資料中心": ("中和區", "中安里", "新北市中和區中安街85號"),
    "國立公共資訊圖書館": ("南區", "和平里", "台中市南區五權南路100號"),
    "黎明分館": ("南屯區", "黎明里", "台中市南屯區博愛街97號"),
    "中興分館": ("中興新村", "光榮里", "南投縣南投市光華路123號"),
    "李科永紀念圖書館": ("士林區", "福林里", "台北市士林區中正路15號"),
    "北投分館": ("北投區", "林泉里", "台北市北投區光明路251號"),
    "林口分館": ("林口區", "仁愛里", "新北市林口區忠孝二路55號"),
    "板橋江子翠分館": ("板橋區", "江翠里", "新北市板橋區莊敬路62號"),
    "青埔分館": ("中壢區", "青埔里", "桃園市中壢區青商路306號"),
    "平鎮分館": ("平鎮區", "新富里", "桃園市平鎮區環南路三段88號"),
    "龍潭分館": ("龍潭區", "中正里", "桃園市龍潭區中正路210號"),
    "楊梅分館": ("楊梅區", "楊梅里", "桃園市楊梅區光華街26號"),
    "大東藝術圖書館": ("鳳山區", "三民里", "高雄市鳳山區光遠路161號"),
}

LIBRARIES_CATALOG = [
    # 國立圖書館
    ("國立臺灣圖書館（含親子資料中心）", "新北市", "中和區", "新北市中和區中安街85號", "https://www.ntl.edu.tw/wSite/lp?ctNode=1672&mp=1&idPath=1503_1672", True, "ct?xItem="),
    ("國立公共資訊圖書館（總館）", "台中市", "南區", "台中市南區五權南路100號", "https://www.nlpi.edu.tw/ActivityListC001100.aspx", True, "ActivityDetail"),
    ("國家圖書館", "台北市", "中正區", "台北市中正區中山南路20號", "https://www.ncl.edu.tw/activityhistorylist_238.html", True, "activityhistory_"),

    # 北部公共圖書館（總館＋鄉鎮分館）
    ("基隆市公共圖書館（總館及各區分館）", "基隆市", None, None, "https://kllib.klccab.gov.tw/Activities", True, ""),
    ("臺北市立圖書館（總館及各區分館）", "台北市", None, None, "https://tpml.gov.taipei/News.aspx?n=4F66F55F388033A7&sms=72544237BBE4C5F6", True, "News_Content"),
    ("新北市立圖書館（總館及29區分館）", "新北市", None, None, "https://www.library.ntpc.gov.tw/singlehtml/event", True, ""),
    ("桃園市立圖書館（總館及13區分館）", "桃園市", None, None, "https://www.typl.gov.tw/zh-tw/Activity", True, "/Activity/"),
    ("新竹市公共圖書館（總館及各分館）", "新竹市", None, None, "https://library.hccg.gov.tw/news", True, ""),
    ("新竹縣公共圖書館（文化局及13鄉鎮市圖書館）", "新竹縣", None, None, "https://www.hcchb.gov.tw/News.aspx?n=42&sms=9035", True, "News_Content"),
    ("竹北市立圖書館（鄉鎮公所館）", "新竹縣", "竹北市", "新竹縣竹北市文化街15號", "https://www.zhubei.gov.tw/iframeless/index.php?m=99&m1=3&m2=13", True, ""),
    ("芎林鄉立圖書館（鄉鎮公所館）", "新竹縣", "芎林鄉", "新竹縣芎林鄉文昌街51號", "https://www.cyonglin.gov.tw/News.aspx?n=1596&sms=9765", True, "News_Content"),
    ("苗栗縣立圖書館（總館及18鄉鎮市圖書館）", "苗栗縣", None, None, "https://lib.miaoli.gov.tw/wSite/lp?ctNode=388&mp=1", True, "ct?xItem="),

    # 中部公共圖書館（總館＋鄉鎮分館）
    ("臺中市立圖書館（總館及29區分館）", "台中市", None, None, "https://www.library.taichung.gov.tw/public/activity/index.asp", True, ""),
    ("彰化縣公共圖書館（文化局及26鄉鎮市圖書館）", "彰化縣", None, None, "https://www.bocach.gov.tw/News.aspx?n=19&sms=9967", True, "News_Content"),
    ("南投縣政府文化局圖書館（及13鄉鎮市圖書館）", "南投縣", None, None, "https://www.nthcc.gov.tw/A3_2/content/102", True, ""),
    ("雲林縣公共圖書館（文化處及20鄉鎮市圖書館）", "雲林縣", None, None, "https://library.ylccb.gov.tw/", True, ""),
    ("嘉義市政府文化局圖書館（及世賢/黃賓分館）", "嘉義市", None, None, "https://www.cabcy.gov.tw/web/NewsListC001100.aspx", True, ""),
    ("嘉義縣公共圖書館（及18鄉鎮市圖書館）", "嘉義縣", None, None, "https://www.cycab.gov.tw/News.aspx?n=30&sms=9045", True, "News_Content"),

    # 南部公共圖書館（總館＋鄉鎮分館）
    ("臺南市立圖書館（新總館及37區分館）", "台南市", None, None, "https://www.tnpl.tn.edu.tw/news/index.php", True, ""),
    ("高雄市立圖書館（總館及38區分館）", "高雄市", None, None, "https://www.ksml.edu.tw/main/News.aspx?n=603&sms=10523", True, "News_Content"),
    ("屏東縣立圖書館總館（及33鄉鎮市圖書館）", "屏東縣", None, None, "https://www.cultural.pthg.gov.tw/News.aspx?n=58672B7A3B03953D&sms=2484776E362229F6", True, "News_Content"),

    # 東部與離島公共圖書館（總館＋鄉鎮分館）
    ("宜蘭縣政府文化局圖書館（及12鄉鎮市圖書館）", "宜蘭縣", None, None, "https://ilccb.e-land.gov.tw/News.aspx?n=9096B61E76822A22&sms=9096B61E76822A22", True, "News_Content"),
    ("花蓮縣文化局圖書館（及13鄉鎮市圖書館）", "花蓮縣", None, None, "https://www.hccc.gov.tw/zh-tw/Activity", True, ""),
    ("臺東縣政府文化處圖書館（及16鄉鎮市圖書館）", "台東縣", None, None, "https://lib.taitung.gov.tw/", True, ""),
    ("澎湖縣圖書館（及鄉市圖書館）", "澎湖縣", None, None, "https://www.phhcc.gov.tw/home.jsp?id=42", True, ""),
    ("金門縣文化局圖書館（及鄉鎮分館）", "金門縣", None, None, "https://cabkc.kinmen.gov.tw/activity", True, ""),
    ("連江縣公共圖書館（及四鄉五島分館）", "連江縣", None, None, "https://www.matsucc.gov.tw/News.aspx?n=27&sms=9030", True, "News_Content"),
]


def _curl_get(url: str, timeout: int = 16, referer: str = "") -> str:
    cmd = [
        "curl", "-sL", "-k", "--max-time", str(timeout),
        "-A", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "-H", "Accept-Language: zh-TW,zh;q=0.9,en;q=0.8",
    ]
    if referer:
        cmd.extend(["-e", referer])
    cmd.append(url)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 4)
        return res.stdout or ""
    except Exception:
        return ""


def _safe_get(url: str, timeout: int = 15, use_curl: bool = True, referer: str = "") -> str:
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


def _fetch_detail_text(url: str, timeout: int = 12, use_curl: bool = True, referer: str = "") -> str:
    html = _safe_get(url, timeout=timeout, use_curl=use_curl, referer=referer)
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        main_block = soup.select_one(
            "main, article, .content, .detail, .news-detail, #content, .editor, .view-content, .page-content, .cp"
        ) or soup.body
        text = main_block.get_text(" ", strip=True) if main_block else ""
        return re.sub(r"\s+", " ", text)[:2400]
    except Exception:
        return ""


def _match_branch_location(city: str, full_text: str):
    norm_city = city.replace("台", "臺")
    for branch_name, (b_town, b_village, b_addr) in BRANCH_LOCATION_MAP.items():
        if branch_name in full_text and (b_addr.startswith(norm_city) or b_addr.startswith(city)):
            return branch_name, b_town, b_village, b_addr

    m_branch = re.search(r"([\u4e00-\u9fa5]{2,4}(?:鄉立圖書館|鎮立圖書館|市立圖書館|區分館|分館|社區圖書室|村圖書室|里圖書室))", full_text)
    if m_branch:
        b_name = m_branch.group(1)
        m_t = re.match(r"([\u4e00-\u9fa5]{2,3}[鄉鎮市區])", b_name)
        return b_name, (m_t.group(1) if m_t else None), None, None

    return None, None, None, None


def _scrape_single_library(lib_cfg) -> Tuple[str, List[Dict], str]:
    lib_name, city, preset_town, preset_addr, list_url, use_curl, hint = lib_cfg
    try:
        html = _safe_get(list_url, timeout=16, use_curl=use_curl, referer=list_url)
        if not html:
            return f"圖書館_{lib_name}", [], "EMPTY_HTML"

        soup = BeautifulSoup(html, "html.parser")
        base_domain = urllib.parse.urlparse(list_url).netloc
        candidates = []

        for a in soup.find_all("a", href=True):
            raw_href = a["href"].strip()
            if not raw_href or raw_href.startswith(("javascript:", "mailto:", "tel:", "#")):
                continue
            href = urllib.parse.urljoin(list_url, raw_href)
            if href == list_url or urllib.parse.urlparse(href).netloc != base_domain:
                continue

            title = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            if not title:
                title = (a.get("title") or a.get("aria-label") or "").strip()

            if len(title) < 5 or any(x in title for x in LIB_EXCLUDE_KEYWORDS):
                continue

            if hint and hint in href:
                candidates.append((title, href))
            elif any(k in title for k in LIB_INCLUDE_KEYWORDS):
                candidates.append((title, href))

        items = []
        seen = set()
        for title, href in candidates:
            if href in seen:
                continue
            seen.add(href)

            detail_text = _fetch_detail_text(href, timeout=12, use_curl=use_curl, referer=list_url)
            if len(detail_text) < 40:
                continue

            combined = f"{title} {detail_text}"
            if any(x in title for x in LIB_EXCLUDE_KEYWORDS):
                continue
            if not re.search(r"(202\d|11[4-9]|\d{1,2}[/月]\d{1,2})", combined):
                continue

            branch_name, b_town, b_village, b_addr = _match_branch_location(city, combined)
            final_town = b_town or preset_town
            final_addr = b_addr or preset_addr
            final_loc = branch_name or lib_name.split("（")[0]

            default_tags = ["親子", "藝文"]
            if any(k in combined for k in ["展覽", "書展"]):
                default_tags = ["親子", "展覽"]
            elif any(k in combined for k in ["市集"]):
                default_tags = ["親子", "市集"]

            items.append({
                "source_name": lib_name,
                "venue_category": "圖書館",
                "city": city,
                "preset_township": final_town,
                "preset_village": b_village,
                "preset_address": final_addr,
                "preset_location": final_loc,
                "preset_tags": default_tags,
                "raw_title": title[:95],
                "raw_description": detail_text,
                "raw_start_date": "",
                "raw_end_date": "",
                "raw_location": final_loc,
                "raw_address": final_addr or detail_text,
                "source_url": href,
                "organizer": final_loc,
            })
            if len(items) >= 5:
                break

        return f"圖書館_{lib_name}", items, f"OK ({len(items)} 筆)"
    except Exception as e:
        return f"圖書館_{lib_name}", [], f"WARN: {type(e).__name__}"


def fetch_all_libraries() -> Tuple[List[Dict], Dict[str, str]]:
    """6 執行緒平行採集全台公共圖書館（總館、國立館 ＋ 鄉鎮市區分館與村里圖書室）"""
    all_items = []
    status_log = {}

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(_scrape_single_library, cfg): cfg[0] for cfg in LIBRARIES_CATALOG}
        for future in as_completed(futures):
            key, rows, status = future.result()
            all_items.extend(rows)
            status_log[key] = status
            if rows:
                print(f"[OK] {key}: 取得 {len(rows)} 筆")

    print(f"[INFO] 公共圖書館採集完畢：共掃描 {len(LIBRARIES_CATALOG)} 個圖書館系統（含鄉鎮分館），取得 {len(all_items)} 筆候選活動")
    return all_items, status_log
