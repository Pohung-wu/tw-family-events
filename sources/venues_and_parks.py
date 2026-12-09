# -*- coding: utf-8 -*-
"""
資料源：全台五大類固定實體場館與園區 ＋ 全國文化藝文活動平行採集器
涵蓋：
1. 全台遊樂園、動物園、水族館（含六福村 /Events/ 與 /Infos/News/ 雙路徑）
2. 休閒農場、高山農場、生態牧場
3. 指標文創園區、大型百貨檔期、各縣市文化局演藝廳展演系統（含竹北演藝廳 ArtMuseum/ActDetail）
4. 全台 8 大 Outlet 購物中心
5. 科博館、美術館與主流特展
6. 文化部全國藝文活動資訊系統多分類接口（9 大分類並逐場展開巡迴場次）
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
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

EXCLUDE_KEYWORDS = [
    "維修", "保養", "休園", "暫停開放", "票價表", "營業時間", "交通指引",
    "徵才", "招募", "招標", "決標", "採購", "公告欄", "隱私權", "會員條款",
    "遺失物", "失物招領", "防疫", "地震", "颱風停班", "常見問題", "聯絡我們",
    "關於我們", "組織架構", "政令宣導", "網站導覽", "雙語詞彙"
]

VENUES_CATALOG = [
    # === 1. 全台遊樂園、動物園、水族館 ===
    ("臺北市立動物園", "樂園動物園", "台北市", "文山區", "台北市文山區新光路二段30號", ["親子", "戶外"], "https://www.zoo.gov.taipei/News.aspx?n=27AD558132B7838B&sms=72544237BBE4C5F6", True, "News_Content"),
    ("兒童新樂園", "樂園動物園", "台北市", "士林區", "台北市士林區承德路五段55號", ["親子", "戶外"], "https://www.tcap.taipei/News.aspx?n=7B2574C821C3A166&sms=72544237BBE4C5F6", True, "News_Content"),
    ("Xpark 都會型水生公園", "樂園動物園", "桃園市", "中壢區", "桃園市中壢區春德路105號", ["親子", "展覽"], "https://www.xpark.com.tw/news", True, "/news/"),
    ("小人國主題樂園", "樂園動物園", "桃園市", "龍潭區", "桃園市龍潭區高原路891號", ["親子", "戶外"], "https://www.wow.com.tw/news/", False, "/news/"),
    ("新竹市立動物園", "樂園動物園", "新竹市", "東區", "新竹市東區食品路66號", ["親子", "戶外"], "https://zoo-info.hccg.gov.tw/news", True, ""),
    ("小叮噹科學主題樂園", "樂園動物園", "新竹縣", "新豐鄉", "新竹縣新豐鄉康和路199號", ["親子", "戶外"], "https://www.ding-dong.com.tw/news", False, ""),
    ("六福村主題遊樂園", "樂園動物園", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["親子", "戶外", "節慶"], "https://www.leofoovillage.com.tw/Events/", True, "/Events/"),
    ("六福村主題遊樂園（最新檔期）", "樂園動物園", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["親子", "戶外", "節慶"], "https://www.leofoovillage.com.tw/Infos/News/", True, "/Infos/News/"),
    ("尚順育樂世界", "樂園動物園", "苗栗縣", "頭份市", "苗栗縣頭份市育樂街6-6號", ["親子", "室內"], "https://www.ss-plaza.com.tw/news.php", False, ""),
    ("麗寶樂園渡假區", "樂園動物園", "台中市", "后里區", "台中市后里區福容路8號", ["親子", "戶外"], "https://www.lihpaoresort.com/LihpaolandApp/News/List", True, "/News/"),
    ("九族文化村", "樂園動物園", "南投縣", "魚池鄉", "南投縣魚池鄉金天巷45號", ["親子", "戶外"], "https://www.nine.com.tw/page/news/index.aspx", False, ""),
    ("九九峰動物樂園", "樂園動物園", "南投縣", "草屯鎮", "南投縣草屯鎮富頂路一段726巷99號", ["親子", "戶外"], "https://www.jojozootopia.com.tw/news", False, ""),
    ("劍湖山世界", "樂園動物園", "雲林縣", "古坑鄉", "雲林縣古坑鄉永光村大湖口67號", ["親子", "戶外"], "https://www.janfusun.com.tw/news.php", False, ""),
    ("頑皮世界野生動物園", "樂園動物園", "台南市", "學甲區", "台南市學甲區三慶里頂洲75-25號", ["親子", "戶外"], "https://www.wanpiworldzoo.com.tw/news", False, ""),
    ("壽山動物園", "樂園動物園", "高雄市", "鼓山區", "高雄市鼓山區萬壽路350號", ["親子", "戶外"], "https://zoo.kcg.gov.tw/zh-tw/news", True, ""),
    ("義大遊樂世界", "樂園動物園", "高雄市", "大樹區", "高雄市大樹區學城路一段10號", ["親子", "戶外"], "https://www.edathemepark.com.tw/News/List", True, ""),
    ("國立海洋生物博物館", "樂園動物園", "屏東縣", "車城鄉", "屏東縣車城鄉後灣路2號", ["親子", "展覽"], "https://www.nmmba.gov.tw/News.aspx?n=2367&sms=9121", True, "News_Content"),
    ("遠雄海洋公園", "樂園動物園", "花蓮縣", "壽豐鄉", "花蓮縣壽豐鄉鹽寮村福德189號", ["親子", "戶外"], "https://www.farglory-oceanpark.com.tw/news", True, ""),

    # === 2. 農場類型 ===
    ("埔心牧場", "休閒農場", "桃園市", "楊梅區", "桃園市楊梅區幼獅路一段439號", ["親子", "戶外"], "https://www.pushin-ranch.com/news", False, ""),
    ("綠世界生態農場", "休閒農場", "新竹縣", "北埔鄉", "新竹縣北埔鄉大湖村7鄰20號", ["親子", "戶外"], "https://www.green-world.com.tw/news.php", False, ""),
    ("飛牛牧場", "休閒農場", "苗栗縣", "通霄鎮", "苗栗縣通霄鎮南和里166號", ["親子", "戶外"], "https://www.flyingcow.com.tw/news", False, ""),
    ("武陵農場", "休閒農場", "台中市", "和平區", "台中市和平區武陵路3-1號", ["戶外", "節慶"], "https://www.wuling-farm.com.tw/tw/news/index.php", False, ""),
    ("福壽山農場", "休閒農場", "台中市", "和平區", "台中市和平區福壽路29號", ["戶外", "節慶"], "https://www.fushoushan.com.tw/news/index.php", False, ""),
    ("清境農場", "休閒農場", "南投縣", "仁愛鄉", "南投縣仁愛鄉仁和路170號", ["親子", "戶外"], "https://www.cingjing.gov.tw/news/index.php", False, ""),
    ("台一生態休閒農場", "休閒農場", "南投縣", "埔里鎮", "南投縣埔里鎮中山路一段176號", ["親子", "戶外"], "https://www.taii.com.tw/news", False, ""),
    ("三隻小豬觀光農場", "休閒農場", "嘉義縣", "民雄鄉", "嘉義縣民雄鄉民新路369號", ["親子", "戶外"], "https://www.threepigs.com.tw/news", False, ""),
    ("走馬瀨農場", "休閒農場", "台南市", "大內區", "台南市大內區二溪里唭子瓦60號", ["親子", "戶外"], "https://www.farm.com.tw/news", False, ""),
    ("新光兆豐休閒農場", "休閒農場", "花蓮縣", "鳳林鎮", "花蓮縣鳳林鎮永福街20號", ["親子", "戶外"], "https://www.skcf.com.tw/news", False, ""),
    ("初鹿牧場", "休閒農場", "台東縣", "卑南鄉", "台東縣卑南鄉明峰村牧場1號", ["親子", "戶外"], "https://www.chuluranch.com.tw/news", False, ""),

    # === 3. 百貨、文創園區與地方文化局演藝廳 ===
    ("華山1914文化創意產業園區", "百貨文創", "台北市", "中正區", "台北市中正區八德路一段1號", ["展覽", "市集", "快閃"], "https://www.huashan1914.com/w/huashan1914/exhibition", True, "/exhibition/"),
    ("松山文創園區", "百貨文創", "台北市", "信義區", "台北市信義區光復南路133號", ["展覽", "市集", "快閃"], "https://www.songshanculturalpark.org/exhibition", True, "/exhibition/"),
    ("中原文創園區", "百貨文創", "桃園市", "中壢區", "桃園市中壢區忠仁路33號", ["展覽", "市集", "親子"], "https://cycc.tycg.gov.tw/News.aspx?n=15537&sms=17263", True, "News_Content"),
    ("Big City 遠東巨城購物中心", "百貨文創", "新竹市", "東區", "新竹市東區中央路229號", ["購物", "快閃", "親子", "節慶"], "https://www.febigcity.com/events", True, ""),
    ("新竹市文化局藝文活動", "百貨文創", "新竹市", "北區", "新竹市北區東大路二段15巷1號", ["藝文", "親子", "展覽"], "https://culture.hccg.gov.tw/ch/home.jsp?id=14&parentpath=0,3", True, "display"),
    ("遠東百貨竹北店", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市莊敬北路18號", ["購物", "親子", "快閃", "節慶"], "https://www.feds.com.tw/tw/55/Event", True, ""),
    ("新竹縣政府文化局（最新公告）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "市集"], "https://www.hchcc.gov.tw/News.aspx?n=45&sms=9042", True, "News_Content"),
    ("新竹縣政府文化局演藝廳（近期節目）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=1", True, "ActDetail"),
    ("新竹縣政府文化局演藝廳（檔期預告）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=2", True, "ActDetail"),
    ("新竹竹北LIFE（週末在地活動）", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市", ["親子", "市集", "藝文", "節慶"], "https://hsinchu-zhubei-life.tw/", True, ""),
    ("審計新村文創聚落", "百貨文創", "台中市", "西區", "台中市西區民生路368巷", ["市集", "藝文"], "https://www.shenji368.com.tw/news", False, ""),
    ("藍晒圖文創園區", "百貨文創", "台南市", "南區", "台南市南區西門路一段689巷12號", ["市集", "藝文"], "https://bcp.culture.tainan.gov.tw/news", False, ""),
    ("駁二藝術特區", "百貨文創", "高雄市", "鹽埕區", "高雄市鹽埕區大勇路1號", ["展覽", "市集", "藝文"], "https://pier2.org/exhibition/", True, "/exhibition/"),
    ("衛武營國家藝術文化中心", "百貨文創", "高雄市", "鳳山區", "高雄市鳳山區三多一路1號", ["藝文", "親子", "市集"], "https://www.npac-weiwuying.org/programs", True, "/programs/"),
    ("花蓮文化創意產業園區", "百貨文創", "花蓮縣", "花蓮市", "花蓮縣花蓮市中華路144號", ["展覽", "市集"], "https://www.hualien1913.com.tw/events", False, ""),

    # === 4. 全台 8 大 Outlet ===
    ("MITSUI OUTLET PARK 林口", "Outlet", "新北市", "林口區", "新北市林口區文化三路一段356號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/linkou/tw/event.html", True, ""),
    ("GLORIA OUTLETS 華泰名品城", "Outlet", "桃園市", "中壢區", "桃園市中壢區春德路189號", ["購物", "快閃", "親子"], "https://www.gloriaoutlets.com/chi/news/", True, ""),
    ("MITSUI OUTLET PARK 台中港", "Outlet", "台中市", "梧棲區", "台中市梧棲區臺灣大道十段168號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/taichungport/tw/event.html", True, ""),
    ("Mitsui Shopping Park LaLaport 台中", "Outlet", "台中市", "東區", "台中市東區進德路600號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/lalaport/taichung/tw/event.html", True, ""),
    ("麗寶 OUTLET MALL", "Outlet", "台中市", "后里區", "台中市后里區福容路201號", ["購物", "親子"], "https://www.lihpaooutlet.com.tw/Event/List", True, ""),
    ("MITSUI OUTLET PARK 台南", "Outlet", "台南市", "歸仁區", "台南市歸仁區歸仁大道101號", ["購物", "快閃", "親子"], "https://www.mitsui-shopping-park.com.tw/mop/tainan/tw/event.html", True, ""),
    ("SKM Park Outlets 高雄草衙", "Outlet", "高雄市", "前鎮區", "高雄市前鎮區中安路1-1號", ["購物", "親子", "快閃"], "https://www.skmpark.com/events", True, ""),
    ("義大世界購物廣場", "Outlet", "高雄市", "大樹區", "高雄市大樹區學城路一段12號", ["購物", "親子"], "https://www.edamall.com.tw/Event/List", True, ""),

    # === 5. 主流特展館所 ===
    ("國立臺灣科學教育館（科教館）", "特展", "台北市", "士林區", "台北市士林區士商路189號", ["展覽", "親子"], "https://www.ntsec.gov.tw/article/list.aspx?a=24", True, "detail"),
    ("臺北市立美術館（北美館）", "特展", "台北市", "中山區", "台北市中山區中山北路三段181號", ["展覽", "藝文"], "https://www.tfam.museum/Exhibition/Exhibition.aspx?ddlLang=zh-tw", True, "Exhibition_page"),
    ("國立故宮博物院（北部院區）", "特展", "台北市", "士林區", "台北市士林區至善路二段221號", ["展覽", "藝文"], "https://www.npm.gov.tw/Exhibition-Current.aspx?sno=03000060&l=1", True, "Exhibition-Content"),
    ("國立自然科學博物館（科博館）", "特展", "台中市", "北區", "台中市北區館前路1號", ["展覽", "親子"], "https://www.nmns.edu.tw/ch/exhibitions/special-exhibitions/", True, "/special-exhibitions/"),
    ("國立臺灣美術館（國美館）", "特展", "台中市", "西區", "台中市西區五權西路一段2號", ["展覽", "藝文"], "https://www.ntmofa.gov.tw/exhibitionlist_206.html", True, ""),
    ("奇美博物館", "特展", "台南市", "仁德區", "台南市仁德區文華路二段66號", ["展覽", "藝文", "親子"], "https://www.chimeimuseum.org/exhibition-event", True, ""),
    ("國立故宮博物院（南部院區）", "特展", "嘉義縣", "太保市", "嘉義縣太保市故宮大道888號", ["展覽", "藝文"], "https://south.npm.gov.tw/ExhibitionsListC003110.aspx", True, ""),
    ("國立科學工藝博物館（科工館）", "特展", "高雄市", "三民區", "高雄市三民區九如一路720號", ["展覽", "親子"], "https://www.nstm.gov.tw/Exhibition/SpecialExhibition.htm", True, ""),
    ("高雄市立美術館（高美館）", "特展", "高雄市", "鼓山區", "高雄市鼓山區美術館路80號", ["展覽", "藝文"], "https://www.kmfa.gov.tw/ExhibitionListC001100.aspx", True, ""),
]

CULTURE_TAGS_KEYWORDS = {
    "親子": ["親子", "兒童", "寶寶", "幼兒", "故事", "繪本", "劇團", "闖關", "體驗", "營隊", "小豬探", "紙風車", "巧虎"],
    "市集": ["市集", "文創", "攤位", "農夫", "餐車"],
    "展覽": ["展", "特展", "美術館", "博物館", "裝置", "光影"],
    "節慶": ["聖誕", "耶誕", "跨年", "燈會", "元宵", "春節", "端午", "中秋", "節", "慶"],
    "戶外": ["廣場", "公園", "戶外", "草坪", "健行", "路跑", "生態"],
    "藝文": ["音樂", "劇場", "戲劇", "舞蹈", "講座", "導覽", "演出", "劇"],
}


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


def _safe_get(url: str, timeout: int = 14, use_curl: bool = False, referer: str = "") -> str:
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


def _fetch_detail_text(url: str, timeout: int = 12, use_curl: bool = False, referer: str = "") -> str:
    html = _safe_get(url, timeout=timeout, use_curl=use_curl, referer=referer)
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        alt_notes = []
        for img in soup.find_all("img", alt=True):
            alt_txt = re.sub(r"\s+", " ", img.get("alt", "")).strip()
            if len(alt_txt) >= 6:
                alt_notes.append(alt_txt)

        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        main_block = soup.select_one(
            "main, article, .content, .detail, .news-detail, #content, .editor, .view-content, .page-content, .exhibition-content, .entry-content"
        ) or soup.body
        text = main_block.get_text(" ", strip=True) if main_block else ""
        merged = f"{text} {' '.join(alt_notes[:8])}".strip()
        return re.sub(r"\s+", " ", merged)[:2500]
    except Exception:
        return ""


def _extract_anchor_title_and_card(a_tag) -> Tuple[str, str]:
    title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
    if len(title) < 5:
        title = (a_tag.get("title") or a_tag.get("aria-label") or "").strip()
    if len(title) < 5:
        img = a_tag.find("img", alt=True)
        if img:
            title = re.sub(r"\s+", " ", img.get("alt", "")).strip()

    card_text = ""
    parent = a_tag.find_parent(["li", "article", "tr", "div"])
    if parent:
        card_text = re.sub(r"\s+", " ", parent.get_text(" ", strip=True))[:450]
        if len(title) < 5:
            heading = parent.find(["h1", "h2", "h3", "h4", "strong"])
            if heading:
                title = re.sub(r"\s+", " ", heading.get_text(" ", strip=True))

    return title, card_text


def _scrape_single_venue(venue_cfg) -> Tuple[str, List[Dict], str]:
    venue_name, category, city, township, fixed_addr, default_tags, list_url, use_curl, hint = venue_cfg
    try:
        html = _safe_get(list_url, timeout=16, use_curl=use_curl, referer=list_url)
        if not html:
            return f"{category}_{venue_name}", [], "EMPTY_HTML"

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

            title, card_text = _extract_anchor_title_and_card(a)
            if len(title) < 5 or any(x in title for x in EXCLUDE_KEYWORDS):
                continue

            if not hint or hint in href:
                candidates.append((title, href, card_text))

        items = []
        seen = set()
        for title, href, card_text in candidates:
            if href in seen:
                continue
            seen.add(href)

            detail_text = _fetch_detail_text(href, timeout=11, use_curl=use_curl, referer=list_url)
            merged_desc = detail_text if len(detail_text) >= 35 else card_text
            if len(merged_desc) < 12:
                continue

            if not re.search(r"(202\d|11[4-9]|\d{1,2}[/月]\d{1,2})", f"{title} {merged_desc}"):
                continue

            full_title = title if venue_name[:3] in title else f"【{venue_name}】{title}"
            items.append({
                "source_name": f"{venue_name}（{category}）",
                "venue_category": category,
                "city": city,
                "preset_township": township,
                "preset_address": fixed_addr,
                "preset_location": venue_name,
                "preset_tags": default_tags,
                "raw_title": full_title[:95],
                "raw_description": f"{card_text} {merged_desc}".strip()[:2500],
                "raw_start_date": "",
                "raw_end_date": "",
                "raw_location": venue_name,
                "raw_address": fixed_addr,
                "source_url": href,
                "organizer": venue_name,
            })
            if len(items) >= 12:
                break

        return f"{category}_{venue_name}", items, f"OK ({len(items)} 筆)"
    except Exception as e:
        return f"{category}_{venue_name}", [], f"WARN: {type(e).__name__}"


def fetch_moc_culture_opendata() -> Tuple[List[Dict], str]:
    """串接文化部全國藝文 OpenData 9 大分類接口並逐場展開巡迴場次"""
    categories = [1, 2, 3, 4, 5, 6, 8, 11, 15]
    today_str = datetime.date.today().strftime("%Y/%m/%d")
    raw_records = []
    seen_uids = set()

    def _fetch_cat(cat_id: int):
        url = f"https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category={cat_id}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20, verify=False)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else []
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=5) as ex:
        for batch in ex.map(_fetch_cat, categories):
            for rec in batch:
                uid = rec.get("UID") or f"{rec.get('title')}_{rec.get('startDate')}"
                if uid not in seen_uids:
                    seen_uids.add(uid)
                    raw_records.append(rec)

    items = []
    for rec in raw_records:
        title = (rec.get("title") or "").strip()
        if not title or any(x in title for x in EXCLUDE_KEYWORDS):
            continue

        show_infos = rec.get("showInfo") or []
        if not show_infos:
            continue

        for info in show_infos:
            start_raw = (info.get("time") or rec.get("startDate") or "")[:10].replace("-", "/")
            end_raw = (info.get("endTime") or rec.get("endDate") or start_raw)[:10].replace("-", "/")
            if end_raw and end_raw < today_str:
                continue

            location = (info.get("location") or "").strip()
            location_name = (info.get("locationName") or "").strip()
            full_loc_text = f"{location} {location_name}"

            city_match = re.search(
                r"(基隆市|臺北市|台北市|新北市|桃園市|新竹市|新竹縣|苗栗縣|臺中市|台中市|彰化縣|南投縣|雲林縣|嘉義市|嘉義縣|臺南市|台南市|高雄市|屏東縣|宜蘭縣|花蓮縣|臺東縣|台東縣|澎湖縣|金門縣|連江縣)",
                full_loc_text
            )
            if not city_match:
                continue
            city = city_match.group(1).replace("臺", "台")

            town_match = re.search(r"(?:市|縣)([\u4e00-\u9fa5]{1,3}[鄉鎮市區])", location)
            township = town_match.group(1) if town_match else ""

            desc = re.sub(r"<[^>]+>", " ", rec.get("descriptionFilterHtml") or rec.get("description") or "")
            desc = re.sub(r"\s+", " ", desc).strip()
            combined_text = f"{title} {desc} {location_name}"

            matched_tags = []
            for tag_name, kws in CULTURE_TAGS_KEYWORDS.items():
                if any(k in combined_text for k in kws):
                    matched_tags.append(tag_name)
            if not matched_tags:
                matched_tags = ["藝文"]

            venue_cat = "特展" if "展覽" in matched_tags else "百貨文創"
            source_url = (rec.get("sourceWebPromote") or rec.get("webSales") or "").strip()
            unit_name = (rec.get("masterUnit") or ["文化部全國藝文網"])[0] if isinstance(rec.get("masterUnit"), list) else "文化部全國藝文網"

            items.append({
                "source_name": f"{unit_name}（全國藝文）",
                "venue_category": venue_cat,
                "city": city,
                "preset_township": township,
                "preset_address": location,
                "preset_location": location_name or location,
                "preset_tags": matched_tags[:4],
                "raw_title": title[:95],
                "raw_description": f"{desc} 場次時間：{info.get('time', '')} ~ {info.get('endTime', '')}".strip()[:2500],
                "raw_start_date": start_raw.replace("/", "-"),
                "raw_end_date": end_raw.replace("/", "-"),
                "raw_location": location_name or location,
                "raw_address": location,
                "source_url": source_url,
                "organizer": unit_name,
            })

    return items, f"OK ({len(items)} 筆，涵蓋 {len(categories)} 大藝文分類)"


def fetch_all_venues_and_parks() -> Tuple[List[Dict], Dict[str, str]]:
    """6 執行緒平行採集全台遊樂園、動物園、農場、百貨文創、Outlet、特展 ＋ 文化部全國藝文 OpenData"""
    all_items = []
    status_log = {}

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(_scrape_single_venue, cfg): cfg[0] for cfg in VENUES_CATALOG}
        for future in as_completed(futures):
            key, rows, status = future.result()
            all_items.extend(rows)
            status_log[key] = status
            if rows:
                print(f"[OK] {key}: 取得 {len(rows)} 筆")

    moc_items, moc_status = fetch_moc_culture_opendata()
    all_items.extend(moc_items)
    status_log["全國藝文活動OpenData"] = moc_status
    print(f"[INFO] 文化部全國藝文 OpenData：{moc_status}")

    print(f"[INFO] 場館園區採集完畢：共掃描 {len(VENUES_CATALOG)} 個據點＋全國藝文網，取得 {len(all_items)} 筆候選活動")
    return all_items, status_log
