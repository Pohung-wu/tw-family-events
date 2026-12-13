# -*- coding: utf-8 -*-
"""
自我驗證閘門（Validation Gate - 場地申請/電子書/常態空間/系統上線公告全攔截＋乾淨合併摘要版）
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
    r"(?:"
    r"BOT案|招商說明會|公聽會|招標|決標|採購案|標租|促參|委外經營|評選結果|開標|流標|廢標|徵才|人事異動|政令宣導|預算書|決算書"
    r"|獎助申請|獎助要點|論文獎助|獎學金|補助申請|補助計畫|徵件簡章|計畫申請|申請展覽場地|展覽場地申請|場地申請"
    r"|樓層介紹|園區介紹|館舍介紹|設施介紹|環境與設備|設備升級|空間改造|閉館整修|休館公告|休園公告|施工公告|團體預約"
    r"|節目取消|演出取消|活動取消|取消公告|延期公告"
    r"|保養日|設施保養|纜車保養|例行保養|歲修|暫停演|暫停開放|暫停服務|營運異動|營業異動|營業時間異動"
    r"|颱風|停班停課|停班公告|緊急休園|防颱"
    r"|婚宴|會議專案|工商會議|尾牙春酒|特約店家|特約商店|合作店家|場地租借|代辦生日蛋糕|客製化活動規劃"
    r"|友善寵物|商場須知|入園須知|票價表|營業時間|交通指引|年度行事曆|會員招募"
    r"|會員登入|會員註冊|帳號管理|會員權益|會員資格|資格確認|專屬網頁|限購\s*\d+\s*張|歡迎您使用|線上訂票"
    r"|購票教學|教學影片|系統服務費|退票手續費|取票地點|現場售票服務台|使用注意事項|退券辦理|票券使用說明"
    r"|身高滿\d+公分|暢玩的設施|全自動借書站|設置緣由|服務據點|雙語詞彙|詞彙表"
    r"|電子書|年鑑|數位典藏|線上閱讀|光影閱讀|好讀點|正式上線|另開視窗"
    r"|定點解說|導覽服務|小檔案|小故事|使用指南"
    r"|動物見面會|皇家魔幻奇緣|從夢幻到璀璨|魔法星光饗宴|(?:表演|遊行|水舞秀?|燈光秀?|劇場)\s*(?:時間|時刻)表?"
    r"|現場購票|購票優惠總整理|最新專屬優惠|鄉親作伙玩|鄉親帶你玩|居民優惠|市民優惠|壽星優惠|刷卡優惠|國旅卡|國民旅遊卡"
    r"|園區內接駁|接駁服務|接駁車時刻|無障礙服務|常見問題|FAQ|聯絡我們|關於我們|網站導覽|隱私權|版權宣告"
    r"|華山文旅學|下一頁\s*>|<\s*上一頁|消息列表|News\s*List"
    r")",
    re.IGNORECASE,
)

VALID_EVENT_POSITIVE_REGEX = re.compile(
    r"(?:"
    r"節|展|劇|季|祭|秀|會|賽|營|課|講|演|舞|樂|歌|戲|影|片"
    r"|市集|快閃|派對|嘉年華|音樂會|演唱會|演奏會|舞台劇|兒童劇|故事屋|說故事|繪本|工作坊|手作|體驗|DIY|導覽遊"
    r"|優惠|專案|一泊|假期|住房|住宿|方案|特惠|折扣|早鳥|春節|年菜|圍爐|聖誕|耶誕|跨年|元旦|寒假|暑假|賞花|櫻花|螢火蟲|燈會|光藝"
    r")"
)

MENU_TITLE_EXACT_REGEX = re.compile(
    r"^(?:"
    r"more\s*[>＞»]?|更多詳情\s*[>＞»]?|看更多|詳細內容|了解更多|回列表|回首頁|返回列表|回上頁|更多活動|詳細介紹"
    r"|查看所有[^\s]{2,15}"
    r"|中文\s*[\(（]?(?:繁體|簡體)[\)）]?|繁體中文|簡體中文|English|日本語|한국어|EN|TW|CN|JP|KR"
    r"|公告及活動|活動內容|活動訊息(?:\(報名\))?|活動[、,／/]研習報名|最新消息|最新公告|活動資訊|藝文活動|活動總覽|活動行事曆"
    r"|衛武營主合辦節目|主合辦節目|文化禮金節目專區|[^\s]{2,12}節目專區"
    r"|寬宏售票系統|年代售票系統|年代售票ERA\s*Ticket|OPENTIX兩廳院文化生活"
    r"|購票\s*[-–—]\s*[^\s]{2,15}"
    r"|回[^\s]{1,12}首頁"
    r"|(?:認識|走進|探索|關於)[^\s]{2,18}"
    r"|[^\s]{2,12}公告\s*[\(（]\d+[\)）]"
    r"|[^\s]{2,18}(?:博物館|美術館|文化中心|演藝廳|圖書館|紀念館)\s*(?:\d+[F樓]|B\d+)?"
    r"|[^\s]{2,18}(?:簡介|沿革|組織架構|交通資訊|參觀資訊|開放時間|票價資訊|樓層介紹|園區介紹)"
    r")$",
    re.IGNORECASE,
)

RULE_ITEM_PREFIX_REGEX = re.compile(r"^(?:[a-zA-Z]\.|[0-9]{1,2}[.、．])\s*(?:取票|購票|退票|入場|注意)")
PARK_LODGING_OR_RAIL_NOISE_REGEX = re.compile(r"(?:訂房|住宿|營地車|會館|國旅聯票|高鐵聯票|平日限定)")
HOTEL_ROOM_OR_SHOP_NOISE_REGEX = re.compile(r"(?:客房|套房|池房|房型介紹|房型一覽|伴手禮|禮盒|官網|官方網站|注意事項|退券|客製化)")
HOTEL_PROMO_REQUIRED_REGEX = re.compile(r"(?:優惠|專案|一泊|假期|住房|住宿|方案|特惠|折扣|加贈|早鳥|春節|年菜|圍爐|聖誕|跨年|連假|暑假|寒假|親子遊|套票)")
FAKE_TOWNSHIP_REGEX = re.compile(r"(?:內容區|跳到|導覽|選單|首頁|網站|無障礙|主要|中央|^年|^市|^或|專區)")
HOTEL_KEYWORD_REGEX = re.compile(r"(?:飯店|親子飯店|酒店|親子旅館|旅店|渡假村|度假村|露營區|六福莊|行館|山莊|住宿專案|一泊二食|住房專案)")

_LEADING_MDY_IN_TITLE = re.compile(r"^(?:\d{1,2}/\d{1,2}\s+20\d{2}|1[01]\d[./-]\d{1,2}[./-]\d{1,2})\s*")
_DATE_RANGE_IN_TITLE = re.compile(
    r"(?:20\d{2}[./-]\d{1,2}[./-]\d{1,2}\s*[~～\-–—]\s*(?:20\d{2}[./-])?\d{1,2}[./-]\d{1,2}|20\d{2}[./-]\d{1,2}[./-]\d{1,2})"
)
_TIME_IN_TITLE = re.compile(r"[🕒⏰]?\s*\d{1,2}:\d{2}(?:\s*/\s*\d{1,2}:\d{2})*\s*演?")
_TAIL_NOISE_IN_TITLE = re.compile(
    r"(?:\s*[|｜]\s*發布日期[:：].*$|\s+(?:表演藝術科|視覺藝術科|展覽演出科|推廣教育科)\b.*$|\s+《[^》]{1,12}\.\.\.\s*活動$|\s+(?:其他活動|親子活動|藝文活動)\s*(?:總館|分館)?$|\s+活動$)"
)
_TITLE_EXPLICIT_YM_REGEX = re.compile(r"(?:(11[0-9]|12\d)\s*年|(20\d{2})\s*年)\s*(\d{1,2})\s*月")

_SUMMARY_BOILERPLATE_REGEX = re.compile(
    r"(?:"
    r":::\s*(?:目前位置[:：]?\s*)?(?:首頁\s*[>＞/]\s*)?(?:[^\s>＞]{1,12}\s*[>＞/]\s*){1,4}"
    r"|現在位置\s*[:：]?\s*(?:首頁\s*[>＞/]\s*)?(?:[^\s>＞]{1,12}\s*[>＞/]\s*){1,4}"
    r"|關於本局\s+本局簡介(?:\s+[^\s]{2,10}){1,12}"
    r"|跳到主要內容區?|略過字型大小切換|友善列印|回上一頁|暫停|往下捲動"
    r"|[^\s]{0,4}\s*手機版選單\s*search\s*搜尋\s*進階搜尋|分享\s*(?:Facebook|Line|Plurk|Twitter)"
    r"|Language\s*EN\s*TW|警示訊息\s*網站導覽\s*回首頁\s*Menu"
    r"|^(?:其他活動|親子活動|藝文活動)\s+"
    r"|【[^】]+】\s*"
    r"|20\d{2}[./-]\d{1,2}[./-]\d{1,2}\s*[~～\-–—]\s*(?:20\d{2}[./-])?\d{1,2}[./-]\d{1,2}(?:\s*[🕒⏰]?\s*\d{1,2}:\d{2})?"
    r"|\s*[|｜]\s*(?:更新|發布)日期[:：].*$"
    r")",
    re.IGNORECASE,
)

KNOWN_VENUE_ADDRESSES = {
    "東興圳": "新竹縣竹北市文興路一段236號",
    "東興圳公園": "新竹縣竹北市文興路一段236號",
    "六福村": "新竹縣關西鎮仁安里拱子溝60號",
    "六福莊": "新竹縣關西鎮仁安里拱子溝60號",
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
    "煙波大飯店新竹湖濱館": "新竹市東區明湖路773號",
    "臺北市立動物園": "台北市文山區新光路二段30號",
    "兒童新樂園": "台北市士林區承德路五段55號",
    "科教館": "台北市士林區士商路189號",
    "華山1914": "台北市中正區八德路一段1號",
    "松山文創園區": "台北市信義區光復南路133號",
    "淡水福容": "新北市淡水區觀海路83號",
    "板橋凱撒": "新北市板橋區縣民大道二段8號",
    "Xpark": "桃園市中壢區春德路105號",
    "華泰名品城": "桃園市中壢區春德路189號",
    "小人國": "桃園市龍潭區高原路891號",
    "名人堂花園大飯店": "桃園市龍潭區民生路141巷150號",
    "大溪笠復威斯汀": "桃園市大溪區日新路166號",
    "尚順君樂飯店": "苗栗縣頭份市中央路103號",
    "享沐時光": "苗栗縣苑裡鎮錦山八鄰8-1號",
    "麗寶樂園": "台中市后里區福容路8號",
    "麗寶福容": "台中市后里區福容路88號",
    "台中鳳凰酒店": "台中市中區民權路162號",
    "科博館": "台中市北區館前路1號",
    "自然科學博物館": "台中市北區館前路1號",
    "雲品溫泉酒店": "南投縣魚池鄉中正路23號",
    "溪頭米堤": "南投縣鹿谷鄉內湖村米堤街1號",
    "嘉義新悦花園酒店": "嘉義市東區保順路69號",
    "故宮博物院": "嘉義縣太保市故宮大道888號",
    "奇美博物館": "台南市仁德區文華路二段66號",
    "和逸飯店台南西門館": "台南市中西區西門路一段658之2號",
    "台南晶英酒店": "台南市中西區和意路1號",
    "駁二": "高雄市鹽埕區大勇路1號",
    "衛武營": "高雄市鳳山區三多一路1號",
    "科工館": "高雄市三民區九如一路720號",
    "義大皇家酒店": "高雄市大樹區學城路一段153號",
    "義大天悅飯店": "高雄市大樹區義大八街100號",
    "海生館": "屏東縣車城鄉後灣路2號",
    "墾丁悠活": "屏東縣恆春鎮萬里路27-8號",
    "墾丁凱撒": "屏東縣恆春鎮墾丁路6號",
    "蘭城晶英": "宜蘭縣宜蘭市民權路二段36號",
    "長榮鳳凰酒店": "宜蘭縣礁溪鄉健康路77號",
    "礁溪老爺": "宜蘭縣礁溪鄉大忠村五峰路69號",
    "遠雄海洋公園": "花蓮縣壽豐鄉鹽寮村福德189號",
    "遠雄悅來": "花蓮縣壽豐鄉山嶺18號",
    "瑞穗天合": "花蓮縣瑞穗鄉溫泉路二段368號",
    "知本老爺": "台東縣卑南鄉龍泉路113巷23號",
    "台東桂田喜來登": "台東縣台東市正氣路316號",
}


def is_valid_strict_address(addr: str) -> bool:
    if not addr or not isinstance(addr, str):
        return False
    addr = addr.strip()
    if len(addr) < 6:
        return False
    return bool(STRICT_ADDRESS_REGEX.search(addr))


def _enrich_known_address(ev: Dict) -> None:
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


def _clean_event_fields(ev: Dict) -> None:
    raw_title = (ev.get("title") or "").strip()

    venue_prefix = ""
    m_vp = re.match(r"^(【[^】]+】)\s*(.*)$", raw_title)
    if m_vp:
        venue_prefix = m_vp.group(1) + " "
        raw_title = m_vp.group(2).strip()

    time_m = _TIME_IN_TITLE.search(raw_title)
    if time_m:
        extracted_time = re.sub(r"[🕒⏰演\s]", "", time_m.group(0)).replace("/", " / ")
        if not ev.get("time"):
            ev["time"] = extracted_time
        raw_title = _TIME_IN_TITLE.sub(" ", raw_title)

    raw_title = _LEADING_MDY_IN_TITLE.sub("", raw_title)
    raw_title = _DATE_RANGE_IN_TITLE.sub(" ", raw_title)
    raw_title = _TAIL_NOISE_IN_TITLE.sub("", raw_title)
    raw_title = re.sub(r"^[🕒⏰演\s]+", "", raw_title)
    raw_title = re.sub(r"\s{2,}", " ", raw_title).strip(" -–—|｜:：")
    ev["title"] = f"{venue_prefix}{raw_title}".strip()

    cat = (ev.get("category") or ev.get("venue_type") or "").strip()
    if not cat:
        cat = "特展"
    ev["category"] = cat

    city = (ev.get("city") or "").strip()
    town = (ev.get("township") or "").strip()
    if town:
        if FAKE_TOWNSHIP_REGEX.search(town) or town == city or len(town) > 5 or not town.endswith(("區", "鄉", "鎮", "市")):
            ev["township"] = None

    loc = (ev.get("location_name") or "").strip()
    if loc.startswith("或"):
        loc = loc.lstrip("或").strip()
    if loc in ("總館活動", "分館活動", "其他活動"):
        loc = (ev.get("source_name") or "").split("（")[0].strip() or city
    ev["location_name"] = loc

    raw_sum = (ev.get("summary") or "").strip()
    if raw_sum:
        raw_sum = _SUMMARY_BOILERPLATE_REGEX.sub(" ", raw_sum)
        raw_sum = re.sub(r"^[🕒⏰演\s]+", "", raw_sum)
        raw_sum = re.sub(r"\s{2,}", " ", raw_sum).strip(" >＞|:：-")
        norm_sum = _normalize_dedup_title(raw_sum)
        norm_ttl = _normalize_dedup_title(ev["title"])
        if not norm_sum or norm_sum == norm_ttl or (norm_ttl and norm_sum.startswith(norm_ttl)):
            raw_sum = ""
        ev["summary"] = raw_sum

    age_str = str(ev.get("age_range") or "")
    age_num_m = re.search(r"(\d+)\s*歲", age_str)
    if age_num_m and int(age_num_m.group(1)) > 18:
        ev["age_range"] = None

    combined_text = f"{ev.get('location_name', '')} {ev.get('title', '')}"
    if HOTEL_KEYWORD_REGEX.search(combined_text) and ev.get("category") != "樂園動物園":
        ev["category"] = "親子飯店"
        tags = list(ev.get("tags") or [])
        if "住宿" not in tags:
            tags.append("住宿")
        ev["tags"] = tags


def _is_title_month_expired(title: str, today: datetime.date) -> bool:
    m = _TITLE_EXPLICIT_YM_REGEX.search(title)
    if not m:
        return False
    roc_y, ad_y, month_s = m.groups()
    year = (int(roc_y) + 1911) if roc_y else int(ad_y)
    month = int(month_s)
    if not (1 <= month <= 12):
        return False
    if year < today.year or (year == today.year and month < today.month):
        return True
    return False


def _is_garbage_title(ev: Dict) -> bool:
    title = ev.get("title", "")
    core = re.sub(r"^【[^】]+】\s*", "", title).strip()
    if len(core) < 4:
        return True
    if ">" in core or "＞" in core or "»" in core:
        return True
    if RULE_ITEM_PREFIX_REGEX.match(core):
        return True
    if re.fullmatch(r"[\d\s<>＞＜\-–—./]+", core):
        return True
    if MENU_TITLE_EXACT_REGEX.match(core):
        return True

    if not VALID_EVENT_POSITIVE_REGEX.search(core):
        return True

    if ev.get("category") == "樂園動物園":
        if PARK_LODGING_OR_RAIL_NOISE_REGEX.search(core):
            return True

    if ev.get("category") == "親子飯店":
        if HOTEL_ROOM_OR_SHOP_NOISE_REGEX.search(core):
            return True
        if not HOTEL_PROMO_REQUIRED_REGEX.search(f"{core} {ev.get('summary', '')}"):
            return True

    loc = (ev.get("location_name") or "").strip()
    norm_core = re.sub(r"[\s()（）【】]", "", core)
    norm_loc = re.sub(r"[\s()（）【】]", "", loc)
    if norm_loc and norm_core == norm_loc:
        return True
    return False


def _parse_date(date_str: str):
    if not date_str:
        return None
    try:
        return datetime.date.fromisoformat(str(date_str)[:10])
    except ValueError:
        return None


def _normalize_dedup_title(title: str) -> str:
    t = re.sub(r"^【[^】]+】\s*", "", title or "").strip()
    t = re.sub(r"^[🕒⏰演\s]+", "", t)
    t = re.sub(r"[《〈「『]?\s*LIVE\s*[》〉」』]?", "", t, flags=re.IGNORECASE)
    t = re.sub(r"20\d{2}", "", t)
    t = t.replace("臺灣", "台灣")
    return re.sub(r"[\W_]+", "", t)


def _merge_event_list(events_pool: List[Dict]) -> List[Dict]:
    merged: Dict[str, Dict] = {}
    for ev in events_pool:
        item = dict(ev)
        item["title"] = re.sub(r"^(【[^】]+】\s*)?[🕒⏰演\s]+", r"\1", item.get("title", "")).strip()
        norm_title = _normalize_dedup_title(item.get("title", ""))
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

            if not existing.get("time") and item.get("time"):
                existing["time"] = item["time"]
            if not existing.get("age_range") and item.get("age_range"):
                existing["age_range"] = item["age_range"]
            if len(item.get("title", "")) < len(existing.get("title", "")):
                existing["title"] = item["title"]

            existing["_session_count"] = existing.get("_session_count", 1) + 1
        else:
            item["_session_count"] = 1
            merged[dedup_key] = item

    result: List[Dict] = []
    for item in merged.values():
        cnt = item.pop("_session_count", 1)
        if cnt > 1:
            summary = item.get("summary") or ""
            tag = f"全檔期共 {cnt} 場次"
            if tag not in summary:
                item["summary"] = f"{tag}・{summary}".strip("・")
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
                for e in old_payload.get("events", []):
                    if "_demo" in str(e.get("id", "")):
                        continue
                    if ADMIN_NOISE_REGEX.search(f"{e.get('title', '')} {e.get('summary', '')}"):
                        continue
                    _clean_event_fields(e)
                    if not _is_garbage_title(e) and not _is_title_month_expired(e.get("title", ""), today):
                        previous_events.append(e)
        except Exception:
            previous_events = []

    raw_valid_events = []

    for ev in new_events:
        if ADMIN_NOISE_REGEX.search(f"{ev.get('title', '')} {ev.get('summary', '')}"):
            audit_metrics["dropped_admin_noise"] += 1
            continue

        _clean_event_fields(ev)
        if _is_garbage_title(ev):
            audit_metrics["dropped_admin_noise"] += 1
            continue

        if _is_title_month_expired(ev.get("title", ""), today):
            audit_metrics["dropped_expired"] += 1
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
