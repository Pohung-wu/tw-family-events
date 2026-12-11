# -*- coding: utf-8 -*-
"""
1B 固定場館來源（多執行緒平行採集版：全台遊樂園、動物園、水族館、休閒農場、百貨文創、文化局演藝廳、Outlet、全台指標親子飯店）
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
import re
import urllib.parse
from typing import Dict, List, Optional, Tuple
import requests
from bs4 import BeautifulSoup
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}

VENUES_CATALOG = [
    # === 1. 全台遊樂園、動物園、水族館 ===
    ("臺北市立動物園", "樂園動物園", "台北市", "文山區", "台北市文山區新光路二段30號", ["親子", "戶外"], "https://www.zoo.gov.taipei/News.aspx?n=27AD5961273A080C&sms=72544237BBE4C5F6", True, "News_Content"),
    ("兒童新樂園", "樂園動物園", "台北市", "士林區", "台北市士林區承德路五段55號", ["親子", "戶外"], "https://www.tcap.taipei/News.aspx?n=1554368A6E7E3A85&sms=72544237BBE4C5F6", True, "News_Content"),
    ("Xpark 都會型水生公園", "樂園動物園", "桃園市", "中壢區", "桃園市中壢區春德路105號", ["親子", "展覽"], "https://www.xpark.com.tw/news.php", True, "news"),
    ("小人國主題樂園", "樂園動物園", "桃園市", "龍潭區", "桃園市龍潭區高原路891號", ["親子", "戶外"], "https://www.wow.com.tw/news/", True, "/news/"),
    ("新竹市立動物園", "樂園動物園", "新竹市", "東區", "新竹市東區食品路66號", ["親子", "戶外"], "https://zoo-info.hccg.gov.tw/news", True, "news"),
    ("小叮噹科學主題樂園", "樂園動物園", "新竹縣", "新豐鄉", "新竹縣新豐鄉康和路199號", ["親子", "戶外"], "https://www.ding-dong.com.tw/news", True, "news"),
    ("六福村主題遊樂園", "樂園動物園", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["親子", "戶外", "節慶"], "https://www.leofoovillage.com.tw/Events/", True, "/Events/"),
    ("六福村主題遊樂園", "樂園動物園", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["親子", "戶外", "節慶"], "https://www.leofoovillage.com.tw/Infos/News/", True, "/Infos/News/"),
    ("尚順育樂世界", "樂園動物園", "苗栗縣", "頭份市", "苗栗縣頭份市育樂街6-6號", ["親子", "室內"], "https://www.ss-plaza.com.tw/news.php", True, "news"),
    ("麗寶樂園渡假區", "樂園動物園", "台中市", "后里區", "台中市后里區福容路8號", ["親子", "戶外"], "https://www.lihpaoresort.com/LihpaolandApp/News/List", True, "News"),
    ("九族文化村", "樂園動物園", "南投縣", "魚池鄉", "南投縣魚池鄉金天巷45號", ["親子", "戶外"], "https://www.nine.com.tw/page/news/index.aspx", True, "news"),
    ("九九峰動物樂園", "樂園動物園", "南投縣", "草屯鎮", "南投縣草屯鎮富頂路一段726巷99號", ["親子", "戶外"], "https://www.jojozootopia.com.tw/news/", True, "/news/"),
    ("劍湖山世界", "樂園動物園", "雲林縣", "古坑鄉", "雲林縣古坑鄉永光村大湖口67號", ["親子", "戶外"], "https://www.janfusun.com.tw/news.php", True, "news"),
    ("頑皮世界野生動物園", "樂園動物園", "台南市", "學甲區", "台南市學甲區三慶里頂洲75-25號", ["親子", "戶外"], "https://www.wanpiworld.com.tw/news.php", True, "news"),
    ("壽山動物園", "樂園動物園", "高雄市", "鼓山區", "高雄市鼓山區萬壽路350號", ["親子", "戶外"], "https://zoo.kcg.gov.tw/zh-tw/news", True, "news"),
    ("義大遊樂世界", "樂園動物園", "高雄市", "大樹區", "高雄市大樹區學城路一段10號", ["親子", "戶外"], "https://www.edathemepark.com.tw/News", True, "News"),
    ("國立海洋生物博物館", "樂園動物園", "屏東縣", "車城鄉", "屏東縣車城鄉後灣路2號", ["親子", "展覽"], "https://www.nmmba.gov.tw/News.aspx?n=71C236C12D0E675C&sms=9127160511622354", True, "News_Content"),
    ("遠雄海洋公園", "樂園動物園", "花蓮縣", "壽豐鄉", "花蓮縣壽豐鄉鹽寮村福德189號", ["親子", "戶外"], "https://www.farglory-oceanpark.com.tw/news/", True, "/news/"),

    # === 2. 農場類型 ===
    ("埔心牧場", "休閒農場", "桃園市", "楊梅區", "桃園市楊梅區幼獅路一段439號", ["親子", "戶外"], "https://www.pushin-ranch.com/news", True, "news"),
    ("綠世界生態農場", "休閒農場", "新竹縣", "北埔鄉", "新竹縣北埔鄉大湖村7鄰20號", ["親子", "戶外"], "https://www.green-world.com.tw/news.php", True, "news"),
    ("飛牛牧場", "休閒農場", "苗栗縣", "通霄鎮", "苗栗縣通霄鎮南和里166號", ["親子", "戶外"], "https://www.flyingcow.com.tw/news", False, ""),
    ("武陵農場", "休閒農場", "台中市", "和平區", "台中市和平區武陵路3-1號", ["戶外", "節慶"], "https://www.wuling-farm.com.tw/news/index.php", True, "news"),
    ("福壽山農場", "休閒農場", "台中市", "和平區", "台中市和平區福壽路29號", ["戶外", "節慶"], "https://www.fushoushan.com.tw/news/index.php", True, "news"),
    ("清境農場", "休閒農場", "南投縣", "仁愛鄉", "南投縣仁愛鄉仁和路170號", ["親子", "戶外"], "https://www.cingjing.gov.tw/news/index.php", True, "news"),
    ("台一生態休閒農場", "休閒農場", "南投縣", "埔里鎮", "南投縣埔里鎮中山路一段176號", ["親子", "戶外"], "https://www.taii.com.tw/news/", True, "news"),
    ("三隻小豬觀光農場", "休閒農場", "嘉義縣", "民雄鄉", "嘉義縣民雄鄉民新路369號", ["親子", "戶外"], "https://www.threepigs.com.tw/news/", True, "news"),
    ("走馬瀨農場", "休閒農場", "台南市", "大內區", "台南市大內區二溪里唭子瓦60號", ["親子", "戶外"], "https://www.farm.com.tw/news", True, "news"),
    ("新光兆豐休閒農場", "休閒農場", "花蓮縣", "鳳林鎮", "花蓮縣鳳林鎮永福街20號", ["親子", "戶外"], "https://www.skcf.com.tw/news/", True, "news"),
    ("初鹿牧場", "休閒農場", "台東縣", "卑南鄉", "台東縣卑南鄉明峰村牧場1號", ["親子", "戶外"], "https://www.chuluranch.com.tw/news/", True, "news"),

    # === 3. 百貨、文創園區與地方文化局演藝廳 ===
    ("華山1914文化創意產業園區", "百貨文創", "台北市", "中正區", "台北市中正區八德路一段1號", ["展覽", "市集", "快閃"], "https://www.huashan1914.com/w/huashan1914/exhibition", True, "exhibition"),
    ("松山文創園區", "百貨文創", "台北市", "信義區", "台北市信義區光復南路133號", ["展覽", "市集", "快閃"], "https://www.songshanculturalpark.org/exhibition", True, "exhibition"),
    ("中原文創園區", "百貨文創", "桃園市", "中壢區", "桃園市中壢區忠仁路33號", ["展覽", "市集", "親子"], "https://cycc.tycg.gov.tw/News.aspx?n=12558&sms=15295", True, "News_Content"),
    ("Big City 遠東巨城購物中心", "百貨文創", "新竹市", "東區", "新竹市東區中央路229號", ["購物", "快閃", "親子", "節慶"], "https://www.fecityonline.com/BigCity/event", True, "event"),
    ("新竹市文化局藝文活動", "百貨文創", "新竹市", "北區", "新竹市北區東大路二段15巷1號", ["藝文", "親子", "展覽"], "https://culture.hccg.gov.tw/ch/home.jsp?id=285&parentpath=0,3", True, "cont.jsp"),
    ("遠東百貨竹北店", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市莊敬北路18號", ["購物", "親子", "快閃", "節慶"], "https://www.feds.com.tw/tw/72/Event", True, "Event"),
    ("新竹縣政府文化局（最新公告）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "市集"], "https://www.hchcc.gov.tw/News.aspx?n=45&sms=9042", True, "News_Content"),
    ("新竹縣政府文化局演藝廳", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=1", True, "ActDetail"),
    ("新竹縣政府文化局演藝廳", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=2", True, "ActDetail"),
    ("新竹竹北LIFE（週末在地活動）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市", ["親子", "市集", "藝文", "節慶"], "https://hsinchu-zhubei-life.tw/", False, ""),
    ("審計新村文創聚落", "百貨文創", "台中市", "西區", "台中市西區民生路368巷", ["市集", "藝文"], "https://www.shenji368.com.tw/news/", True, "news"),
    ("藍晒圖文創園區", "百貨文創", "台南市", "南區", "台南市南區西門路一段689巷12號", ["市集", "藝文"], "https://bcp.culture.tainan.gov.tw/news", True, "news"),
    ("駁二藝術特區", "百貨文創", "高雄市", "鹽埕區", "高雄市鹽埕區大勇路1號", ["展覽", "市集", "藝文"], "https://pier2.org/exhibition/", True, "exhibition"),
    ("衛武營國家藝術文化中心", "百貨文創", "高雄市", "鳳山區", "高雄市鳳山區三多一路1號", ["藝文", "親子", "市集"], "https://www.npac-weiwuying.org/programs", True, "programs"),
    ("花蓮文化創意產業園區", "百貨文創", "花蓮縣", "花蓮市", "花蓮縣花蓮市中華路144號", ["展覽", "市集"], "https://www.hualien1913.com.tw/events", True, "events"),

    # === 4. 全台 8 大 Outlet ===
    ("MITSUI OUTLET PARK 林口", "Outlet", "新北市", "林口區", "新北市林口區文化三路一段356號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/linkou/tw/event.html", True, "event"),
    ("GLORIA OUTLETS 華泰名品城", "Outlet", "桃園市", "中壢區", "桃園市中壢區春德路189號", ["購物", "快閃", "親子"], "https://www.gloriaoutlets.com/chi/news/", True, "news"),
    ("MITSUI OUTLET PARK 台中港", "Outlet", "台中市", "梧棲區", "台中市梧棲區臺灣大道十段168號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/taichungport/tw/event.html", True, "event"),
    ("Mitsui Shopping Park LaLaport 台中", "Outlet", "台中市", "東區", "台中市東區進德路600號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/lalaport/taichung/tw/event.html", True, "event"),
    ("麗寶 OUTLET MALL", "Outlet", "台中市", "后里區", "台中市后里區福容路201號", ["購物", "親子"], "https://www.lihpaooutlet.com.tw/News", True, "News"),
    ("MITSUI OUTLET PARK 台南", "Outlet", "台南市", "歸仁區", "台南市歸仁區歸仁大道101號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/tainan/tw/event.html", True, "event"),
    ("SKM Park Outlets 高雄草衙", "Outlet", "高雄市", "前鎮區", "高雄市前鎮區中安路1-1號", ["購物", "親子", "快閃"], "https://www.skmpark.com/news", True, "news"),
    ("義大世界購物廣場", "Outlet", "高雄市", "大樹區", "高雄市大樹區學城路一段12號", ["購物", "親子"], "https://www.edamall.com.tw/EventList.aspx", True, "Event"),

    # === 5. 全台指標親子飯店與度假村 ===
    ("關西六福莊生態度假旅館", "親子飯店", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["親子", "住宿", "戶外"], "https://www.leofooresort.com.tw/zh-TW/News", False, "/News"),
    ("煙波大飯店新竹湖濱館", "親子飯店", "新竹市", "東區", "新竹市東區明湖路773號", ["親子", "住宿", "室內"], "https://hsinchu.lakeshore.com.tw/latest-news/news-event/", False, "news-event"),
    ("桃園名人堂花園大飯店", "親子飯店", "桃園市", "龍潭區", "桃園市龍潭區民生路141巷150號", ["親子", "住宿", "戶外"], "https://hotel.fhgh.com.tw/news", False, "/news"),
    ("桃園大溪笠復威斯汀度假酒店", "親子飯店", "桃園市", "大溪區", "桃園市大溪區日新路166號", ["親子", "住宿", "戶外"], "https://www.lifutashee.com.tw/news", False, "/news"),
    ("尚順君樂飯店", "親子飯店", "苗栗縣", "頭份市", "苗栗縣頭份市中央路103號", ["親子", "住宿", "室內"], "https://www.groyalhotel.com.tw/news.php", False, "news"),
    ("享沐時光莊園渡假酒店", "親子飯店", "苗栗縣", "苑裡鎮", "苗栗縣苑裡鎮錦山八鄰8-1號", ["親子", "住宿", "戶外"], "https://www.shine-mood.com.tw/news/", False, "/news/"),
    ("淡水福容大飯店", "親子飯店", "新北市", "淡水區", "新北市淡水區觀海路83號", ["親子", "住宿", "戶外"], "https://www.fullon-hotels.com.tw/fw/tw/news/", False, "/news/"),
    ("板橋凱撒大飯店", "親子飯店", "新北市", "板橋區", "新北市板橋區縣民大道二段8號", ["親子", "住宿"], "https://banqiao.caesarpark.com.tw/news", False, "/news"),
    ("麗寶福容大飯店", "親子飯店", "台中市", "后里區", "台中市后里區福容路88號", ["親子", "住宿", "戶外"], "https://www.fullon-hotels.com.tw/ym/tw/news/", False, "/news/"),
    ("台中鳳凰酒店", "親子飯店", "台中市", "中區", "台中市中區民權路162號", ["親子", "住宿", "室內"], "https://www.hotelphoenix.com.tw/news/", False, "/news/"),
    ("雲品溫泉酒店日月潭", "親子飯店", "南投縣", "魚池鄉", "南投縣魚池鄉中正路23號", ["親子", "住宿", "戶外"], "https://www.fleurdechinehotel.com/tw/news.php", False, "news"),
    ("嘉義新悦花園酒店", "親子飯店", "嘉義市", "東區", "嘉義市東區保順路69號", ["親子", "住宿"], "https://www.hsinhotel.com.tw/news/", False, "/news/"),
    ("和逸飯店台南西門館", "親子飯店", "台南市", "中西區", "台南市中西區西門路一段658之2號", ["親子", "住宿", "室內"], "https://hotelcozzi.com/台南西門館/最新消息/", False, ""),
    ("台南晶英酒店", "親子飯店", "台南市", "中西區", "台南市中西區和意路1號", ["親子", "住宿"], "https://tainan.silksplace.com/tw/news", False, "/news"),
    ("高雄義大皇家酒店", "親子飯店", "高雄市", "大樹區", "高雄市大樹區學城路一段153號", ["親子", "住宿", "戶外"], "https://www.edaroyal.com.tw/news/", False, "/news/"),
    ("墾丁凱撒大飯店", "親子飯店", "屏東縣", "恆春鎮", "屏東縣恆春鎮墾丁路6號", ["親子", "住宿", "戶外"], "https://kenting.caesarpark.com.tw/news", False, "/news"),
    ("蘭城晶英酒店", "親子飯店", "宜蘭縣", "宜蘭市", "宜蘭縣宜蘭市民權路二段36號", ["親子", "住宿", "室內"], "https://www.silksplace-yilan.com.tw/n/news.html", False, "news"),
    ("礁溪長榮鳳凰酒店", "親子飯店", "宜蘭縣", "礁溪鄉", "宜蘭縣礁溪鄉健康路77號", ["親子", "住宿", "戶外"], "https://jiaosi.evergreen-hotels.com/news.jsp", False, "news"),
    ("花蓮遠雄悅來大飯店", "親子飯店", "花蓮縣", "壽豐鄉", "花蓮縣壽豐鄉山嶺18號", ["親子", "住宿", "戶外"], "https://www.farglory-hotel.com.tw/news/", False, "/news/"),
    ("瑞穗天合國際觀光酒店", "親子飯店", "花蓮縣", "瑞穗鄉", "花蓮縣瑞穗鄉溫泉路二段368號", ["親子", "住宿", "戶外"], "https://www.grandcosmos.com.tw/news/", False, "/news/"),
]

_DATE_PAIR_RE = re.compile(
    r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?\s*[~～\-–—至到]\s*(?:(20\d{2})[./年-])?(\d{1,2})[./月-](\d{1,2})日?"
)
_SINGLE_DATE_RE = re.compile(r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?")
_ROC_DATE_RE = re.compile(r"(11[4-9]|12\d)[./年-](\d{1,2})[./月-](\d{1,2})日?")
_AGE_RE = re.compile(r"(\d{1,2}\s*歲以上|\d{1,2}\s*[~～-]\s*\d{1,2}\s*歲|親子共學|全齡)")
_PAGINATION_TEXT_RE = re.compile(
    r"^(?:下一頁|上一頁|第一頁|最後一頁|more|看更多|詳細內容|了解更多|回列表|消息列表|[\d\s<>＞＜\-–—./]+)$",
    re.IGNORECASE,
)


def _extract_dates(text: str, fallback_today: datetime.date) -> Tuple[str, str]:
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

    for roc_y, m, d in _ROC_DATE_RE.findall(text):
        try:
            dates.append(datetime.date(int(roc_y) + 1911, int(m), int(d)))
        except ValueError:
            continue

    future_or_recent = [dt for dt in dates if (dt - fallback_today).days >= -30]
    if len(future_or_recent) >= 2:
        future_or_recent.sort()
        return future_or_recent[0].isoformat(), future_or_recent[-1].isoformat()
    if len(future_or_recent) == 1:
        dt = future_or_recent[0]
        return dt.isoformat(), (dt + datetime.timedelta(days=14)).isoformat()

    return fallback_today.isoformat(), (fallback_today + datetime.timedelta(days=21)).isoformat()


def _extract_age(text: str) -> Optional[str]:
    m = _AGE_RE.search(text)
    if not m:
        return None
    val = m.group(1).replace(" ", "")
    num_m = re.match(r"^(\d+)", val)
    if num_m and int(num_m.group(1)) > 18:
        return None
    return val


def _fetch_html(url: str, timeout: int = 6) -> Optional[str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, verify=False)
        if resp.status_code == 200:
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
    except Exception:
        return None
    return None


def _scrape_single_venue(venue_tuple, today: datetime.date) -> List[Dict]:
    venue_name, category, city, township, address, tags, list_url, follow_links, link_filter = venue_tuple
    html = _fetch_html(list_url, timeout=6)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    candidates: List[Tuple[str, str]] = []
    seen_urls = set()

    for a in soup.find_all("a", href=True):
        raw_href = a["href"].strip()
        if not raw_href or raw_href.startswith(("javascript:", "#", "mailto:", "tel:")):
            continue

        full_url = urllib.parse.urljoin(list_url, raw_href)
        if full_url == list_url or full_url in seen_urls:
            continue

        if link_filter and link_filter not in full_url:
            continue

        title_text = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(title_text) < 4 or len(title_text) > 120:
            continue
        if _PAGINATION_TEXT_RE.match(title_text):
            continue

        seen_urls.add(full_url)
        candidates.append((title_text, full_url))
        if len(candidates) >= 6:
            break

    items: List[Dict] = []
    for raw_title, detail_url in candidates:
        detail_text = raw_title
        if follow_links:
            d_html = _fetch_html(detail_url, timeout=5)
            if d_html:
                d_soup = BeautifulSoup(d_html, "html.parser")
                for bad in d_soup(["script", "style", "nav", "header", "footer"]):
                    bad.decompose()
                body_txt = re.sub(r"\s+", " ", d_soup.get_text(" ", strip=True))
                detail_text = f"{raw_title} {body_txt[:1200]}"

        s_date, e_date = _extract_dates(detail_text, today)
        age_range = _extract_age(detail_text)
        summary_clean = re.sub(r"\s+", " ", detail_text).strip()[:160]
        uid = hashlib.md5(f"{venue_name}_{raw_title}_{detail_url}".encode("utf-8")).hexdigest()[:12]
        full_title = f"【{venue_name}】 {raw_title}"

        items.append({
            "id": f"venue_{uid}",
            "raw_title": full_title,
            "raw_text": detail_text,
            "url": detail_url,
            "source_category": category,
            "hint_city": city,
            "hint_township": township,
            "hint_venue": venue_name,
            "hint_address": address,
            "hint_tags": list(tags),
            "title": full_title,
            "category": category,
            "city": city,
            "township": township,
            "location_name": venue_name,
            "address": address,
            "tags": list(tags),
            "start_date": s_date,
            "end_date": e_date,
            "time": None,
            "age_range": age_range,
            "summary": summary_clean,
            "source_name": f"{venue_name}（{category}）",
            "source_url": detail_url,
        })

    return items


def fetch_venues_and_parks() -> Tuple[List[Dict], Dict]:
    today = datetime.date.today()
    collected: List[Dict] = []
    status_map: Dict = {}

    with ThreadPoolExecutor(max_workers=16) as executor:
        future_to_venue = {executor.submit(_scrape_single_venue, v, today): v[0] for v in VENUES_CATALOG}
        for fut in as_completed(future_to_venue):
            v_name = future_to_venue[fut]
            try:
                res = fut.result()
                collected.extend(res)
                status_map[v_name] = {"status": "OK", "count": len(res)}
            except Exception as exc:
                status_map[v_name] = {"status": "ERROR", "count": 0, "error": str(exc)}

    print(f"    [1B] 平行採集完成：共 {len(VENUES_CATALOG)} 個場館/飯店入口，取得 {len(collected)} 筆資料")
    return collected, status_map


fetch_all_venues_and_parks = fetch_venues_and_parks
