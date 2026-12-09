# -*- coding: utf-8 -*-
"""
資料源 1E：全台廣域全自動探索引擎（免手動補丁、全台灣 22 縣市最大化覆蓋率）
包含：
1. 交通部觀光署「全國觀光活動開放資料」API
2. 台南市政府資料開放平台「台南旅遊網活動訊息」官方 JSON（補齊台南旅遊網）
3. OPENTIX 兩廳院文化生活 Sitemap + SSR 節目頁直抓（補齊全台售票兒童劇團與演出）
4. 全台 23 大百貨商場公開檔期自動追蹤
5. 全台 22 縣市在地活動公開新聞與情報自動採集
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import html
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
import urllib3
import requests
from typing import List, Dict, Tuple

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, application/xml, text/xml, text/html, */*",
}

NOISE_FILTER = re.compile(
    r"(?:事故|車禍|火災|警消|通緝|詐騙|判決|股價|營收|財報|法說會|徵才|招標|決標|停水|停電|地震|颱風停班|疫情|確診|死亡|凶殺|竊盜)"
)

MALL_TARGETS = [
    ("遠東百貨竹北店", "新竹縣", "竹北市", "新竹縣竹北市莊敬北路18號"),
    ("Big City 遠東巨城", "新竹市", "東區", "新竹市東區中央路229號"),
    ("新竹SOGO", "新竹市", "東區", "新竹市東區中央路239號"),
    ("竹北享平方", "新竹縣", "竹北市", "新竹縣竹北市自強南路36號"),
    ("台北101", "台北市", "信義區", "台北市信義區信義路五段7號"),
    ("新光三越 信義新天地", "台北市", "信義區", "台北市信義區松壽路11號"),
    ("SOGO 忠孝復興館", "台北市", "大安區", "台北市大安區忠孝東路四段45號"),
    ("誠品生活松菸", "台北市", "信義區", "台北市信義區菸廠路88號"),
    ("美麗華百樂園", "台北市", "中山區", "台北市中山區敬業三路20號"),
    ("新北耶誕城 板橋大遠百", "新北市", "板橋區", "新北市板橋區新站路28號"),
    ("宏匯廣場", "新北市", "新莊區", "新北市新莊區新北大道四段3號"),
    ("台茂購物中心", "桃園市", "蘆竹區", "桃園市蘆竹區南崁路一段112號"),
    ("大江國際購物中心", "桃園市", "中壢區", "桃園市中壢區中園路二段501號"),
    ("桃園遠東百貨", "桃園市", "桃園區", "桃園市桃園區中正路20號"),
    ("中友百貨", "台中市", "北區", "台中市北區三民路三段161號"),
    ("台中大遠百", "台中市", "西屯區", "台中市西屯區臺灣大道三段251號"),
    ("新光三越 台中中港店", "台中市", "西屯區", "台中市西屯區臺灣大道三段301號"),
    ("勤美誠品綠園道", "台中市", "西區", "台中市西區公益路68號"),
    ("南紡購物中心", "台南市", "東區", "台南市東區中華東路一段366號"),
    ("新光三越 台南新天地", "台南市", "中西區", "台南市中西區西門路一段658號"),
    ("漢神巨蛋購物廣場", "高雄市", "左營區", "高雄市左營區博愛二路777號"),
    ("夢時代購物中心", "高雄市", "前鎮區", "高雄市前鎮區中華五路789號"),
    ("義享時尚廣場", "高雄市", "鼓山區", "高雄市鼓山區大順一路115號"),
]

REGIONAL_DISCOVERY_QUERIES = [
    ("新竹縣", "新竹縣 親子 活動 市集 點燈"),
    ("新竹縣", "竹北 市集 親子 活動 展覽"),
    ("新竹市", "新竹市 親子 活動 市集 展覽"),
    ("台北市", "台北 親子 活動 市集 快閃展"),
    ("新北市", "新北 親子 活動 市集 耶誕"),
    ("桃園市", "桃園 親子 活動 市集 展覽"),
    ("苗栗縣", "苗栗 親子 活動 市集 節慶"),
    ("台中市", "台中 親子 活動 市集 展覽"),
    ("彰化縣", "彰化 親子 活動 市集 節慶"),
    ("南投縣", "南投 親子 活動 花季 節慶"),
    ("雲林縣", "雲林 親子 活動 市集 節慶"),
    ("嘉義市", "嘉義市 親子 活動 市集 展覽"),
    ("嘉義縣", "嘉義縣 親子 活動 節慶 展覽"),
    ("台南市", "台南 親子 活動 市集 展覽"),
    ("高雄市", "高雄 親子 活動 市集 展覽"),
    ("屏東縣", "屏東 親子 活動 燈會 市集"),
    ("宜蘭縣", "宜蘭 親子 活動 市集 節慶"),
    ("花蓮縣", "花蓮 親子 活動 市集 節慶"),
    ("台東縣", "台東 親子 活動 市集 節慶"),
    ("基隆市", "基隆 親子 活動 市集 展覽"),
    ("澎湖縣", "澎湖 活動 節慶 市集"),
    ("金門縣", "金門 活動 節慶 親子"),
    ("連江縣", "馬祖 連江 活動 節慶"),
]


def fetch_tourism_bureau_activities() -> Tuple[List[Dict], str]:
    """串接交通部觀光署「全國觀光活動開放資料」JSON 接口"""
    urls = [
        "https://media.taiwan.net.tw/XMLReleaseALL_public/activity_C_f.json",
        "https://gis.taiwan.net.tw/XMLReleaseALL_public/activity_C_f.json",
    ]
    today_str = datetime.date.today().isoformat()
    items = []

    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=22, verify=False)
            resp.raise_for_status()
            text = resp.content.decode("utf-8-sig", errors="ignore")
            data = json.loads(text)
            infos = data.get("XML_Head", {}).get("Infos", {}).get("Info", [])
            if not infos:
                continue

            for info in infos:
                title = (info.get("Name") or "").strip()
                if not title or NOISE_FILTER.search(title):
                    continue

                s_date = (info.get("Start") or "")[:10]
                e_date = (info.get("End") or s_date)[:10]
                if e_date and e_date < today_str:
                    continue

                addr = (info.get("Add") or info.get("Location") or "").strip()
                region = (info.get("Region") or "").strip().replace("臺", "台")
                town = (info.get("Town") or "").strip()

                if not region:
                    m = re.search(
                        r"(基隆市|臺北市|台北市|新北市|桃園市|新竹市|新竹縣|苗栗縣|臺中市|台中市|彰化縣|南投縣|雲林縣|嘉義市|嘉義縣|臺南市|台南市|高雄市|屏東縣|宜蘭縣|花蓮縣|臺東縣|台東縣|澎湖縣|金門縣|連江縣)",
                        addr
                    )
                    if m:
                        region = m.group(1).replace("臺", "台")
                if not region:
                    continue

                desc = (info.get("Description") or info.get("Toldescribe") or "").strip()
                org = (info.get("Org") or info.get("Charge") or "交通部觀光署").strip()
                website = (info.get("Website") or "").strip()

                items.append({
                    "source_name": f"{region}觀光活動（觀光署）",
                    "venue_category": "縣市官方觀光",
                    "city": region,
                    "preset_township": town,
                    "preset_address": addr,
                    "preset_location": (info.get("Location") or title)[:40],
                    "preset_tags": ["節慶", "親子", "戶外"],
                    "raw_title": title[:95],
                    "raw_description": f"{desc} 地點：{addr}".strip()[:2500],
                    "raw_start_date": s_date,
                    "raw_end_date": e_date,
                    "raw_location": (info.get("Location") or addr or region)[:50],
                    "raw_address": addr,
                    "source_url": website,
                    "organizer": org[:40],
                })

            return items, f"OK ({len(items)} 筆)"
        except Exception:
            continue

    return [], "WARN: 觀光署 JSON 暫無回應"


def fetch_tainan_opendata() -> Tuple[List[Dict], str]:
    """台南市政府資料開放平台 - 台南旅遊網活動訊息官方 JSON"""
    urls = [
        "https://www.twtainan.net/data/activity_zh-tw.json",
        "https://opengov.tainan.gov.tw/api/3/action/datastore_search?resource_id=34e53e6e-6b4b-4b6b-9f1a-0c8e8a8d9e2f&limit=100",
    ]
    today_str = datetime.date.today().isoformat()
    items = []
    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=18, verify=False)
            resp.raise_for_status()
            text = resp.content.decode("utf-8-sig", errors="ignore")
            data = json.loads(text)
            records = data if isinstance(data, list) else data.get("result", {}).get("records", data.get("data", []))
            if not records:
                continue
            for r in records:
                title = (r.get("title") or r.get("name") or r.get("活動名稱") or "").strip()
                if not title or NOISE_FILTER.search(title):
                    continue
                s_date = (r.get("start_time") or r.get("start") or r.get("開始時間") or "")[:10].replace("/", "-")
                e_date = (r.get("end_time") or r.get("end") or r.get("結束時間") or s_date)[:10].replace("/", "-")
                if e_date and e_date < today_str:
                    continue
                addr = (r.get("address") or r.get("location") or r.get("活動地點") or "").strip()
                town_m = re.search(r"台南市([\u4e00-\u9fa5]{1,3}區)", addr.replace("臺", "台"))
                items.append({
                    "source_name": "台南旅遊網（官方OpenData）",
                    "venue_category": "縣市官方觀光",
                    "city": "台南市",
                    "preset_township": town_m.group(1) if town_m else "",
                    "preset_address": addr,
                    "preset_location": (r.get("location") or title)[:40],
                    "preset_tags": ["親子", "節慶", "戶外"],
                    "raw_title": title[:95],
                    "raw_description": re.sub(r"<[^>]+>", " ", str(r.get("description") or r.get("content") or title))[:2500],
                    "raw_start_date": s_date,
                    "raw_end_date": e_date,
                    "raw_location": (r.get("location") or addr or "台南市")[:50],
                    "raw_address": addr,
                    "source_url": r.get("url") or "https://www.twtainan.net/",
                    "organizer": "台南市政府觀光旅遊局",
                })
            if items:
                return items, f"OK ({len(items)} 筆)"
        except Exception:
            continue
    return [], "WARN: 台南 OpenData 暫無回應"


def fetch_opentix_sitemap_shows() -> Tuple[List[Dict], str]:
    """直接解析 OPENTIX 官方公開 sitemap 與 SSR 節目頁，抓出全台售票兒童劇團與演藝廳節目"""
    sitemap_candidates = [
        "https://www.opentix.life/sitemap.xml",
        "https://www.opentix.life/sitemap_index.xml",
    ]
    event_urls = []
    for sm_url in sitemap_candidates:
        try:
            resp = requests.get(sm_url, headers=HEADERS, timeout=15, verify=False)
            if resp.status_code != 200:
                continue
            sub_maps = re.findall(r"<loc>(https://www\.opentix\.life/[^<]*event[^<]*\.xml)</loc>", resp.text)
            event_urls.extend(re.findall(r"<loc>(https://www\.opentix\.life/event/\d+)</loc>", resp.text))
            for sm in sub_maps[:4]:
                try:
                    r2 = requests.get(sm, headers=HEADERS, timeout=15, verify=False)
                    event_urls.extend(re.findall(r"<loc>(https://www\.opentix\.life/event/\d+)</loc>", r2.text))
                except Exception:
                    continue
            if event_urls:
                break
        except Exception:
            continue

    if not event_urls:
        return [], "WARN: OPENTIX sitemap 暫無清單"

    target_urls = sorted(set(event_urls), reverse=True)[:100]
    items = []

    def _parse_opentix_page(ev_url: str):
        try:
            r = requests.get(ev_url, headers=HEADERS, timeout=12, verify=False)
            if r.status_code != 200:
                return None
            html_txt = r.text
            t_m = re.search(r"<title[^>]*>([^<]+)</title>", html_txt)
            d_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html_txt)
            title = html.unescape(t_m.group(1)).replace("｜OPENTIX兩廳院文化生活", "").strip() if t_m else ""
            desc = html.unescape(d_m.group(1)).strip() if d_m else ""
            combined = f"{title} {desc}"

            if not re.search(r"(親子|兒童|劇團|寶寶|故事|繪本|小豬探|紙風車|巧虎|演藝廳|文化局|音樂廳)", combined):
                return None

            city_m = re.search(
                r"(基隆市|臺北市|台北市|新北市|桃園市|新竹市|新竹縣|苗栗縣|臺中市|台中市|彰化縣|南投縣|雲林縣|嘉義市|嘉義縣|臺南市|台南市|高雄市|屏東縣|宜蘭縣|花蓮縣|臺東縣|台東縣|澎湖縣|金門縣|連江縣|竹北)",
                combined
            )
            city = city_m.group(1).replace("臺", "台") if city_m else "台北市"
            if city == "竹北":
                city = "新竹縣"

            return {
                "source_name": "OPENTIX 兩廳院售票",
                "venue_category": "百貨文創",
                "city": city,
                "preset_township": "竹北市" if "竹北" in combined else "",
                "preset_address": "",
                "preset_location": city,
                "preset_tags": ["親子", "藝文"],
                "raw_title": title[:95],
                "raw_description": f"{title}。{desc}"[:2500],
                "raw_start_date": "",
                "raw_end_date": "",
                "raw_location": city,
                "raw_address": "",
                "source_url": ev_url,
                "organizer": "OPENTIX 兩廳院文化生活",
            }
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_parse_opentix_page, target_urls):
            if res:
                items.append(res)

    return items, f"OK ({len(items)} 筆)"


def _query_google_news_rss(query: str, max_items: int = 12) -> List[Dict]:
    encoded_q = urllib.parse.quote(f"{query} when:60d")
    rss_url = f"https://news.google.com/rss/search?q={encoded_q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    results = []
    try:
        resp = requests.get(rss_url, headers=HEADERS, timeout=14, verify=False)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for item in root.findall(".//item")[:max_items]:
            raw_title = (item.findtext("title") or "").strip()
            clean_title = re.sub(r"\s+[-–—|]\s+[^-–—|]+$", "", raw_title).strip()
            if not clean_title or NOISE_FILTER.search(clean_title):
                continue

            raw_desc = item.findtext("description") or ""
            clean_desc = re.sub(r"<[^>]+>", " ", html.unescape(raw_desc))
            clean_desc = re.sub(r"\s+", " ", clean_desc).strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()

            results.append({
                "title": clean_title,
                "desc": clean_desc,
                "link": link,
                "pub_date": pub_date,
            })
    except Exception:
        pass
    return results


def _fetch_single_mall_news(mall_cfg) -> List[Dict]:
    mall_name, city, township, fixed_addr = mall_cfg
    rows = _query_google_news_rss(f"{mall_name} 活動 OR 市集 OR 快閃 OR 聖誕 OR 展覽", max_items=8)
    out = []
    for r in rows:
        combined = f"{r['title']} {r['desc']}"
        short_key = mall_name.split()[-1][:3]
        if short_key not in combined and mall_name[:3] not in combined:
            continue
        out.append({
            "source_name": f"{mall_name}（商場動態）",
            "venue_category": "百貨文創",
            "city": city,
            "preset_township": township,
            "preset_address": fixed_addr,
            "preset_location": mall_name,
            "preset_tags": ["購物", "親子", "快閃", "節慶"],
            "raw_title": f"【{mall_name}】{r['title']}"[:95],
            "raw_description": f"{r['title']}。{r['desc']}（發布時間：{r['pub_date']}）"[:2500],
            "raw_start_date": "",
            "raw_end_date": "",
            "raw_location": mall_name,
            "raw_address": fixed_addr,
            "source_url": r["link"],
            "organizer": mall_name,
        })
    return out


def _fetch_regional_discovery(reg_cfg) -> List[Dict]:
    city, query = reg_cfg
    rows = _query_google_news_rss(query, max_items=10)
    out = []
    city_short = city[:2]
    for r in rows:
        combined = f"{r['title']} {r['desc']}"
        if city_short not in combined and "竹北" not in combined and "馬祖" not in combined:
            continue
        if not re.search(
            r"(活動|市集|點燈|聖誕|耶誕|展覽|特展|嘉年華|音樂會|親子|體驗|快閃|登場|開跑|開幕|劇團|演出)",
            combined
        ):
            continue

        tags = ["親子"]
        if "市集" in combined:
            tags.append("市集")
        if any(k in combined for k in ["點燈", "聖誕", "耶誕", "跨年", "燈會"]):
            tags.append("節慶")
        if any(k in combined for k in ["展", "快閃"]):
            tags.append("展覽")

        out.append({
            "source_name": f"{city}在地活動情報（全網探索）",
            "venue_category": "縣市官方觀光",
            "city": city,
            "preset_township": "竹北市" if "竹北" in combined else "",
            "preset_address": "",
            "preset_location": city,
            "preset_tags": tags[:4],
            "raw_title": r["title"][:95],
            "raw_description": f"{r['title']}。{r['desc']}（發布時間：{r['pub_date']}）"[:2500],
            "raw_start_date": "",
            "raw_end_date": "",
            "raw_location": city,
            "raw_address": "",
            "source_url": r["link"],
            "organizer": f"{city}活動情報",
        })
    return out


def fetch_all_broad_discovery() -> Tuple[List[Dict], Dict[str, str]]:
    """平行執行觀光署 ＋ 台南OpenData ＋ OPENTIX售票 ＋ 全台23大百貨 ＋ 22縣市全網探索"""
    all_items = []
    status_log = {}

    tb_items, tb_status = fetch_tourism_bureau_activities()
    all_items.extend(tb_items)
    status_log["交通部觀光署開放資料"] = tb_status
    print(f"[INFO] 交通部觀光署全國觀光活動：{tb_status}")

    tn_items, tn_status = fetch_tainan_opendata()
    all_items.extend(tn_items)
    status_log["台南旅遊網OpenData"] = tn_status
    print(f"[INFO] 台南旅遊網官方 OpenData：{tn_status}")

    op_items, op_status = fetch_opentix_sitemap_shows()
    all_items.extend(op_items)
    status_log["OPENTIX售票演出"] = op_status
    print(f"[INFO] OPENTIX 兩廳院售票演出：{op_status}")

    mall_items = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = [ex.submit(_fetch_single_mall_news, cfg) for cfg in MALL_TARGETS]
        for fut in as_completed(futures):
            mall_items.extend(fut.result())
    all_items.extend(mall_items)
    status_log["全台百貨商場動態"] = f"OK ({len(mall_items)} 筆)"
    print(f"[INFO] 全台 {len(MALL_TARGETS)} 大百貨商場自動追蹤：取得 {len(mall_items)} 筆候選活動")

    reg_items = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(_fetch_regional_discovery, cfg) for cfg in REGIONAL_DISCOVERY_QUERIES]
        for fut in as_completed(futures):
            reg_items.extend(fut.result())
    all_items.extend(reg_items)
    status_log["全台22縣市全網探索"] = f"OK ({len(reg_items)} 筆)"
    print(f"[INFO] 全台 22 縣市公開活動全網探索：取得 {len(reg_items)} 筆候選活動")

    return all_items, status_log
