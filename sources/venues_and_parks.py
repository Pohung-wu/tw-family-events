# -*- coding: utf-8 -*-
"""
1B 固定場館與多元平台來源（多執行緒平行採集版：所有飯店統一抓優惠專案頁＋所有樂園統一抓期間限定活動＋新竹縣文化局節慶專網＋售票平台全活動）
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
import re
import urllib.parse
import xml.etree.ElementTree as ET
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
    # === 1. 全台遊樂園、動物園、水族館（僅抓最新消息／期間限定檔期，排除常態設施介紹） ===
    ("臺北市立動物園", "樂園動物園", "台北市", "文山區", "台北市文山區新光路二段30號", ["親子", "戶外"], "https://www.zoo.gov.taipei/News.aspx?n=27AD5961273A080C&sms=72544237BBE4C5F6", True, "News_Content"),
    ("兒童新樂園", "樂園動物園", "台北市", "士林區", "台北市士林區承德路五段55號", ["親子", "戶外"], "https://www.tcap.taipei/News.aspx?n=1554368A6E7E3A85&sms=72544237BBE4C5F6", True, "News_Content"),
    ("Xpark 都會型水生公園", "樂園動物園", "桃園市", "中壢區", "桃園市中壢區春德路105號", ["親子", "展覽"], "https://www.xpark.com.tw/news.php", True, "news"),
    ("小人國主題樂園", "樂園動物園", "桃園市", "龍潭區", "桃園市龍潭區高原路891號", ["親子", "戶外"], "https://www.wow.com.tw/news/", True, "/news/"),
    ("新竹市立動物園", "樂園動物園", "新竹市", "東區", "新竹市東區食品路66號", ["親子", "戶外"], "https://zoo-info.hccg.gov.tw/news", True, "news"),
    ("小叮噹科學主題樂園", "樂園動物園", "新竹縣", "新豐鄉", "新竹縣新豐鄉康和路199號", ["親子", "戶外"], "https://www.ding-dong.com.tw/news", True, "news"),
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

    # === 2. 農場類型（僅抓最新消息／期間限定檔期） ===
    ("埔心牧場", "休閒農場", "桃園市", "楊梅區", "桃園市楊梅區幼獅路一段439號", ["親子", "戶外"], "https://www.pushin-ranch.com/news", True, "news"),
    ("綠世界生態農場", "休閒農場", "新竹縣", "北埔鄉", "新竹縣北埔鄉大湖村7鄰20號", ["親子", "戶外"], "https://www.green-world.com.tw/news.php", True, "news"),
    ("飛牛牧場", "休閒農場", "苗栗縣", "通霄鎮", "苗栗縣通霄鎮南和里166號", ["親子", "戶外"], "https://www.flyingcow.com.tw/news", True, "/news/"),
    ("武陵農場", "休閒農場", "台中市", "和平區", "台中市和平區武陵路3-1號", ["戶外", "節慶"], "https://www.wuling-farm.com.tw/news/index.php", True, "news"),
    ("福壽山農場", "休閒農場", "台中市", "和平區", "台中市和平區福壽路29號", ["戶外", "節慶"], "https://www.fushoushan.com.tw/news/index.php", True, "news"),
    ("清境農場", "休閒農場", "南投縣", "仁愛鄉", "南投縣仁愛鄉仁和路170號", ["親子", "戶外"], "https://www.cingjing.gov.tw/news/index.php", True, "news"),
    ("台一生態休閒農場", "休閒農場", "南投縣", "埔里鎮", "南投縣埔里鎮中山路一段176號", ["親子", "戶外"], "https://www.taii.com.tw/news/", True, "news"),
    ("三隻小豬觀光農場", "休閒農場", "嘉義縣", "民雄鄉", "嘉義縣民雄鄉民新路369號", ["親子", "戶外"], "https://www.threepigs.com.tw/news/", True, "news"),
    ("走馬瀨農場", "休閒農場", "台南市", "大內區", "台南市大內區二溪里唭子瓦60號", ["親子", "戶外"], "https://www.farm.com.tw/news", True, "news"),
    ("新光兆豐休閒農場", "休閒農場", "花蓮縣", "鳳林鎮", "花蓮縣鳳林鎮永福街20號", ["親子", "戶外"], "https://www.skcf.com.tw/news/", True, "news"),
    ("初鹿牧場", "休閒農場", "台東縣", "卑南鄉", "台東縣卑南鄉明峰村牧場1號", ["親子", "戶外"], "https://www.chuluranch.com.tw/news/", True, "news"),

    # === 3. 百貨、文創園區、地方文化局演藝廳與重磅節慶專網 ===
    ("華山1914文化創意產業園區", "百貨文創", "台北市", "中正區", "台北市中正區八德路一段1號", ["展覽", "市集", "快閃"], "https://www.huashan1914.com/w/huashan1914/exhibition", True, "exhibition"),
    ("松山文創園區", "百貨文創", "台北市", "信義區", "台北市信義區光復南路133號", ["展覽", "市集", "快閃"], "https://www.songshanculturalpark.org/exhibition", True, "exhibition"),
    ("中原文創園區", "百貨文創", "桃園市", "中壢區", "桃園市中壢區忠仁路33號", ["展覽", "市集", "親子"], "https://cycc.tycg.gov.tw/News.aspx?n=12558&sms=15295", True, "News_Content"),
    ("Big City 遠東巨城購物中心", "百貨文創", "新竹市", "東區", "新竹市東區中央路229號", ["購物", "快閃", "親子", "節慶"], "https://www.fecityonline.com/BigCity/event", True, "event"),
    ("新竹市文化局藝文活動", "百貨文創", "新竹市", "北區", "新竹市北區東大路二段15巷1號", ["藝文", "親子", "展覽"], "https://culture.hccg.gov.tw/ch/home.jsp?id=285&parentpath=0,3", True, "cont.jsp"),
    ("遠東百貨竹北店", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市莊敬北路18號", ["購物", "親子", "快閃", "節慶"], "https://www.feds.com.tw/tw/72/Event", True, "Event"),
    ("新竹縣政府文化局演藝廳", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=1", True, "ActDetail"),
    ("新竹縣政府文化局演藝廳", "百貨文創", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["藝文", "親子", "展覽"], "https://www.hchcc.gov.tw/Tw/ArtMuseum/ActList?filter=8961630F-BD1B-4576-A844-2A4C1E2D49B4&page=2", True, "ActDetail"),
    ("新竹縣政府文化局", "縣市官方觀光", "新竹縣", "竹北市", "新竹縣竹北市縣政九路146號", ["親子", "節慶", "展覽"], "https://www.hchcc.gov.tw/", True, ".hchcc.gov.tw"),
    ("2026 東興圳光藝節", "縣市官方觀光", "新竹縣", "竹北市", "新竹縣竹北市文興路一段236號", ["親子", "節慶", "展覽", "戶外"], "https://dongxinglight.hchcc.gov.tw/info", True, "dongxinglight.hchcc.gov.tw"),
    ("審計新村文創聚落", "百貨文創", "台中市", "西區", "台中市西區民生路368巷", ["市集", "藝文"], "https://www.shenji368.com.tw/news/", True, "news"),
    ("藍晒圖文創園區", "百貨文創", "台南市", "南區", "台南市南區西門路一段689巷12號", ["市集", "藝文"], "https://bcp.culture.tainan.gov.tw/news", True, "news"),
    ("駁二藝術特區", "百貨文創", "高雄市", "鹽埕區", "高雄市鹽埕區大勇路1號", ["展覽", "市集", "藝文"], "https://pier2.org/exhibition/", True, "exhibition"),
    ("衛武營國家藝術文化中心", "百貨文創", "高雄市", "鳳山區", "高雄市鳳山區三多一路1號", ["藝文", "親子", "市集"], "https://www.npac-weiwuying.org/programs/", True, "programs/"),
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

    # === 5. 全台指標親子飯店與度假村（統一抓優惠專案頁 offer/news，不抓房型一覽頁） ===
    ("關西六福莊生態度假旅館", "親子飯店", "新竹縣", "關西鎮", "新竹縣關西鎮仁安里拱子溝60號", ["住宿", "戶外"], "https://www.leofooresort.com.tw/zh-TW/News", True, "/News/"),
    ("煙波大飯店新竹湖濱館", "親子飯店", "新竹市", "東區", "新竹市東區明湖路773號", ["住宿", "室內"], "https://hsinchu.lakeshore.com.tw/latest-news/offer-room/", True, "offer-room/"),
    ("桃園名人堂花園大飯店", "親子飯店", "桃園市", "龍潭區", "桃園市龍潭區民生路141巷150號", ["住宿", "戶外"], "https://hotel.fhgh.com.tw/offer", True, "offer"),
    ("桃園大溪笠復威斯汀度假酒店", "親子飯店", "桃園市", "大溪區", "桃園市大溪區日新路166號", ["住宿", "戶外"], "https://www.lifutashee.com.tw/offer", True, "offer"),
    ("尚順君樂飯店", "親子飯店", "苗栗縣", "頭份市", "苗栗縣頭份市中央路103號", ["住宿", "室內"], "https://www.groyalhotel.com.tw/news.php", True, "news"),
    ("享沐時光莊園渡假酒店", "親子飯店", "苗栗縣", "苑裡鎮", "苗栗縣苑裡鎮錦山八鄰8-1號", ["住宿", "戶外"], "https://www.shine-mood.com.tw/news/", True, "/news/"),
    ("淡水福容大飯店", "親子飯店", "新北市", "淡水區", "新北市淡水區觀海路83號", ["住宿", "戶外"], "https://www.fullon-hotels.com.tw/fw/tw/offer/", True, "offer"),
    ("板橋凱撒大飯店", "親子飯店", "新北市", "板橋區", "新北市板橋區縣民大道二段8號", ["住宿"], "https://banqiao.caesarpark.com.tw/offer", True, "offer"),
    ("麗寶福容大飯店", "親子飯店", "台中市", "后里區", "台中市后里區福容路88號", ["住宿", "戶外"], "https://www.fullon-hotels.com.tw/ym/tw/offer/", True, "offer"),
    ("台中鳳凰酒店", "親子飯店", "台中市", "中區", "台中市中區民權路162號", ["住宿", "室內"], "https://www.hotelphoenix.com.tw/news/", True, "/news/"),
    ("雲品溫泉酒店日月潭", "親子飯店", "南投縣", "魚池鄉", "南投縣魚池鄉中正路23號", ["住宿", "戶外"], "https://www.fleurdechinehotel.com/tw/offer.php", True, "offer"),
    ("嘉義新悦花園酒店", "親子飯店", "嘉義市", "東區", "嘉義市東區保順路69號", ["住宿"], "https://www.hsinhotel.com.tw/news/", True, "/news/"),
    ("和逸飯店台南西門館", "親子飯店", "台南市", "中西區", "台南市中西區西門路一段658之2號", ["住宿", "室內"], "https://hotelcozzi.com/台南西門館/優惠專案/", True, "優惠專案"),
    ("台南晶英酒店", "親子飯店", "台南市", "中西區", "台南市中西區和意路1號", ["住宿"], "https://tainan.silksplace.com/tw/offer", True, "offer"),
    ("高雄義大皇家酒店", "親子飯店", "高雄市", "大樹區", "高雄市大樹區學城路一段153號", ["住宿", "戶外"], "https://www.edaroyal.com.tw/offer/", True, "offer"),
    ("墾丁凱撒大飯店", "親子飯店", "屏東縣", "恆春鎮", "屏東縣恆春鎮墾丁路6號", ["住宿", "戶外"], "https://kenting.caesarpark.com.tw/offer", True, "offer"),
    ("蘭城晶英酒店", "親子飯店", "宜蘭縣", "宜蘭市", "宜蘭縣宜蘭市民權路二段36號", ["住宿", "室內"], "https://www.silksplace-yilan.com.tw/n/offer.html", True, "offer"),
    ("礁溪長榮鳳凰酒店", "親子飯店", "宜蘭縣", "礁溪鄉", "宜蘭縣礁溪鄉健康路77號", ["住宿", "戶外"], "https://jiaosi.evergreen-hotels.com/offer.jsp", True, "offer"),
    ("花蓮遠雄悅來大飯店", "親子飯店", "花蓮縣", "壽豐鄉", "花蓮縣壽豐鄉山嶺18號", ["住宿", "戶外"], "https://www.farglory-hotel.com.tw/offer/", True, "offer"),
    ("瑞穗天合國際觀光酒店", "親子飯店", "花蓮縣", "瑞穗鄉", "花蓮縣瑞穗鄉溫泉路二段368號", ["住宿", "戶外"], "https://www.grandcosmos.com.tw/offer/", True, "offer"),
]

# 聚合補給查詢（限定具體節目頁網址，避免撈到購票平台首頁與條款頁）
RSS_AGGREGATOR_FEEDS = [
    ("年代售票 ERA Ticket", "特展", ["藝文"], "site:ticket.com.tw/application/UTK02/UTK0201_ 演唱會 OR 舞台劇 OR 親子 OR 展覽"),
    ("OPENTIX 兩廳院文化生活", "特展", ["藝文"], "site:opentix.life/event 戲劇 OR 音樂會 OR 親子 OR 舞蹈"),
    ("寬宏售票 KHAM", "特展", ["藝文", "展覽"], "site:kham.com.tw/application/UTK02/UTK0201_ 展覽 OR 演唱會 OR 舞台劇 OR 親子"),
    ("文化部全國藝文活動網", "特展", ["藝文", "展覽"], "site:event.culture.tw/mocweb/reg 展覽 OR 戲劇 OR 音樂會 OR 親子 OR 市集"),
    ("如果兒童劇團", "特展", ["親子", "藝文"], "site:ifkids.com.tw 演出 OR 劇場 -教學影片 -套票"),
    ("Klook 台灣精選活動", "樂園動物園", ["戶外"], "site:klook.com/zh-TW/activity 台灣 樂園 OR 展覽 OR 農場 OR 體驗"),
    ("全台飯店住宿專案", "親子飯店", ["住宿"], "飯店 住宿專案 一泊二食 2026 OR 2027 台灣"),
    ("煙波・晶英・福容住宿專案", "親子飯店", ["住宿"], "(煙波大飯店 OR 蘭城晶英 OR 福容大飯店 OR 雲品溫泉酒店) 住房專案"),
    ("和逸・凱撒・悅來住宿專案", "親子飯店", ["住宿"], "(和逸飯店 OR 墾丁凱撒 OR 遠雄悅來 OR 瑞穗天合 OR 名人堂花園大飯店) 專案"),
]

_DATE_PAIR_RE = re.compile(
    r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?(?:\s*\([一二三四五六日]\))?\s*[~～\-–—至到]\s*(?:(20\d{2})[./年-])?(\d{1,2})[./月-](\d{1,2})日?"
)
_SINGLE_DATE_RE = re.compile(r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?")
_ROC_DATE_RE = re.compile(r"(11[4-9]|12\d)[./年-](\d{1,2})[./月-](\d{1,2})日?")
_AGE_RE = re.compile(r"(\d{1,2}\s*歲以上|\d{1,2}\s*[~～-]\s*\d{1,2}\s*歲|親子共學|全齡)")
_KIDS_KEYWORD_RE = re.compile(r"(?:親子|兒童|巧虎|寶寶|幼兒|童話|小英雄|佩佩豬|波力|卡通|動漫)")
_PAGINATION_TEXT_RE = re.compile(
    r"^(?:下一頁|上一頁|第一頁|最後一頁|more|看更多|詳細內容|了解更多|回列表|消息列表|優惠專案|最新消息|[\d\s<>＞＜\-–—./]+)$",
    re.IGNORECASE,
)

CITY_NAMES = [
    "基隆市", "台北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣",
    "台南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣",
    "澎湖縣", "金門縣", "連江縣"
]


def _detect_city(text: str, default_city: str = "台北市") -> str:
    norm = text.replace("臺", "台")
    for c in CITY_NAMES:
        if c in norm or c[:2] in norm:
            return c
    if "墾丁" in norm or "恆春" in norm or "車城" in norm or "小琉球" in norm:
        return "屏東縣"
    if "日月潭" in norm or "清境" in norm or "溪頭" in norm:
        return "南投縣"
    if "礁溪" in norm or "羅東" in norm:
        return "宜蘭縣"
    if "瑞穗" in norm or "太魯閣" in norm or "壽豐" in norm:
        return "花蓮縣"
    if "關西" in norm or "竹北" in norm or "東興圳" in norm:
        return "新竹縣"
    if "苗北" in norm or "頭份" in norm:
        return "苗栗縣"
    if "衛武營" in norm or "駁二" in norm:
        return "高雄市"
    return default_city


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

    return fallback_today.isoformat(), (fallback_today + datetime.timedelta(days=30)).isoformat()


def _extract_age(text: str) -> Optional[str]:
    m = _AGE_RE.search(text)
    if not m:
        return None
    val = m.group(1).replace(" ", "")
    num_m = re.match(r"^(\d+)", val)
    if num_m and int(num_m.group(1)) > 18:
        return None
    return val


def _fetch_html(url: str, timeout: int = 7) -> Optional[str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, verify=False)
        if resp.status_code == 200:
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
    except Exception:
        return None
    return None


def _build_item(
    uid_prefix: str,
    venue_name: str,
    raw_title: str,
    detail_text: str,
    detail_url: str,
    category: str,
    city: str,
    township: Optional[str],
    address: Optional[str],
    tags: List[str],
    s_date: str,
    e_date: str,
    age_range: Optional[str],
    source_name: str,
) -> Dict:
    summary_clean = re.sub(r"\s+", " ", detail_text).strip()[:160]
    uid = hashlib.md5(f"{venue_name}_{raw_title}_{detail_url}".encode("utf-8")).hexdigest()[:12]
    full_title = f"【{venue_name}】 {raw_title}" if venue_name not in raw_title else raw_title

    return {
        "id": f"{uid_prefix}_{uid}",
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
        "source_name": source_name,
        "source_url": detail_url,
    }


def _scrape_single_venue(venue_tuple, today: datetime.date) -> List[Dict]:
    venue_name, category, city, township, address, tags, list_url, follow_links, link_filter = venue_tuple
    html = _fetch_html(list_url, timeout=7)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "nav", "header", "footer"]):
        bad.decompose()

    # 單一節慶專網（如 2026 東興圳光藝節）：直接擷取專網本身展期、點燈時間與免費入場資訊
    if "dongxinglight.hchcc.gov.tw" in list_url:
        body_txt = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        s_date, e_date = _extract_dates(body_txt, today)
        time_m = re.search(r"(\d{1,2}:\d{2}\s*[-–~～]\s*\d{1,2}:\d{2})", body_txt)
        ev_time = time_m.group(1) if time_m else "17:30-21:30"
        item = _build_item(
            uid_prefix="fest",
            venue_name="東興圳公園（竹北市文興路）",
            raw_title="2026 東興圳光藝節",
            detail_text=f"點燈時間每日 {ev_time}，免費入場。{body_txt[:220]}",
            detail_url=list_url,
            category="縣市官方觀光",
            city="新竹縣",
            township="竹北市",
            address="新竹縣竹北市文興路一段236號",
            tags=["親子", "節慶", "展覽", "戶外"],
            s_date=s_date,
            e_date=e_date,
            age_range="全齡",
            source_name="新竹縣政府文化局（東興圳光藝節專網）",
        )
        item["time"] = ev_time
        return [item]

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

        parsed = urllib.parse.urlparse(full_url)
        if parsed.path.rstrip("/").endswith(("/news", "/offer", "/events", "/event", "/programs", "/exhibition", "/offer-room")):
            if not parsed.query:
                continue

        title_text = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(title_text) < 5 or len(title_text) > 120:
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
        item_tags = list(tags)
        if _KIDS_KEYWORD_RE.search(detail_text) and "親子" not in item_tags:
            item_tags.insert(0, "親子")

        items.append(
            _build_item(
                uid_prefix="venue",
                venue_name=venue_name,
                raw_title=raw_title,
                detail_text=detail_text,
                detail_url=detail_url,
                category=category,
                city=city,
                township=township,
                address=address,
                tags=item_tags,
                s_date=s_date,
                e_date=e_date,
                age_range=age_range,
                source_name=f"{venue_name}（{category}）",
            )
        )

    return items


def _scrape_era_ticket(today: datetime.date) -> List[Dict]:
    url = "https://ticket.com.tw/application/UTK01/UTK0101_.aspx"
    html = _fetch_html(url, timeout=8)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "nav", "header", "footer"]):
        bad.decompose()

    items: List[Dict] = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "UTK0201_" not in href:
            continue
        full_url = urllib.parse.urljoin(url, href)
        if full_url in seen:
            continue
        title_text = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(title_text) < 4 or len(title_text) > 100:
            continue
        seen.add(full_url)
        parent_txt = re.sub(r"\s+", " ", a.parent.get_text(" ", strip=True) if a.parent else title_text)
        combined = f"{title_text} {parent_txt}"
        city = _detect_city(combined, default_city="台北市")
        s_date, e_date = _extract_dates(combined, today)
        tags = ["藝文"]
        if _KIDS_KEYWORD_RE.search(combined):
            tags.insert(0, "親子")
        items.append(
            _build_item(
                uid_prefix="era",
                venue_name="年代售票 ERA Ticket",
                raw_title=title_text,
                detail_text=parent_txt,
                detail_url=full_url,
                category="特展",
                city=city,
                township=None,
                address=None,
                tags=tags,
                s_date=s_date,
                e_date=e_date,
                age_range=_extract_age(combined),
                source_name="年代售票 ERA Ticket",
            )
        )
        if len(items) >= 15:
            break
    return items


def _scrape_moc_culture(today: datetime.date) -> List[Dict]:
    url = "https://event.culture.tw/mocweb/reg/XCT/Query.init.ctr"
    html = _fetch_html(url, timeout=8)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "nav", "header", "footer"]):
        bad.decompose()

    items: List[Dict] = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "Detail" not in href and "Act" not in href:
            continue
        full_url = urllib.parse.urljoin(url, href)
        if full_url in seen:
            continue
        title_text = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(title_text) < 5 or len(title_text) > 100:
            continue
        if _PAGINATION_TEXT_RE.match(title_text):
            continue
        seen.add(full_url)
        parent_txt = re.sub(r"\s+", " ", a.parent.get_text(" ", strip=True) if a.parent else title_text)
        combined = f"{title_text} {parent_txt}"
        city = _detect_city(combined, default_city="台北市")
        s_date, e_date = _extract_dates(combined, today)
        tags = ["藝文", "展覽"]
        if _KIDS_KEYWORD_RE.search(combined):
            tags.insert(0, "親子")
        items.append(
            _build_item(
                uid_prefix="moc",
                venue_name="文化部藝文活動網",
                raw_title=title_text,
                detail_text=parent_txt,
                detail_url=full_url,
                category="特展",
                city=city,
                township=None,
                address=None,
                tags=tags,
                s_date=s_date,
                e_date=e_date,
                age_range=_extract_age(combined),
                source_name="文化部全國藝文活動資訊網",
            )
        )
        if len(items) >= 15:
            break
    return items


def _scrape_rss_feed(feed_tuple, today: datetime.date) -> List[Dict]:
    source_label, default_cat, base_tags, query = feed_tuple
    rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    xml_txt = _fetch_html(rss_url, timeout=8)
    if not xml_txt:
        return []

    items: List[Dict] = []
    try:
        root = ET.fromstring(xml_txt)
    except Exception:
        return []

    for item_el in root.findall(".//item")[:10]:
        raw_t = (item_el.findtext("title") or "").strip()
        link = (item_el.findtext("link") or "").strip()
        desc = re.sub(r"<[^>]+>", " ", item_el.findtext("description") or "")
        desc = re.sub(r"\s+", " ", desc).strip()
        if not raw_t or not link:
            continue

        clean_t = re.sub(r"\s+[-–—|｜]\s+[^-–—|｜]{2,20}$", "", raw_t).strip()
        if len(clean_t) < 6:
            continue

        combined = f"{clean_t} {desc}"
        city = _detect_city(combined, default_city="台北市")
        s_date, e_date = _extract_dates(combined, today)
        tags = list(base_tags)
        if _KIDS_KEYWORD_RE.search(combined) and "親子" not in tags:
            tags.insert(0, "親子")

        items.append(
            _build_item(
                uid_prefix="agg",
                venue_name=source_label,
                raw_title=clean_t,
                detail_text=desc or clean_t,
                detail_url=link,
                category=default_cat,
                city=city,
                township=None,
                address=None,
                tags=tags,
                s_date=s_date,
                e_date=e_date,
                age_range=_extract_age(combined),
                source_name=source_label,
            )
        )
    return items


def fetch_venues_and_parks() -> Tuple[List[Dict], Dict[str, str]]:
    today = datetime.date.today()
    collected: List[Dict] = []
    status_map: Dict[str, str] = {}

    with ThreadPoolExecutor(max_workers=16) as executor:
        future_map = {}
        for v in VENUES_CATALOG:
            future_map[executor.submit(_scrape_single_venue, v, today)] = v[0]
        future_map[executor.submit(_scrape_era_ticket, today)] = "年代售票_ERA"
        future_map[executor.submit(_scrape_moc_culture, today)] = "文化部全國藝文活動網"
        for feed in RSS_AGGREGATOR_FEEDS:
            future_map[executor.submit(_scrape_rss_feed, feed, today)] = f"{feed[0]}_{feed[3][:10]}"

        for fut in as_completed(future_map):
            name = future_map[fut]
            try:
                res = fut.result()
                collected.extend(res)
                status_map[name] = f"OK ({len(res)} 筆)"
            except Exception as exc:
                status_map[name] = f"ERROR ({exc})"

    print(f"    [1B] 平行採集完成：共 {len(future_map)} 個場館/售票網/飯店/Klook 入口，取得 {len(collected)} 筆資料")
    return collected, status_map


fetch_all_venues_and_parks = fetch_venues_and_parks
