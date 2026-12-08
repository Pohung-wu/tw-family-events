# -*- coding: utf-8 -*-
"""
本機資料正確性稽核報表產生器（全台 22 縣市＋鄉鎮村里版）
"""
import html
import os
from typing import Dict, List
from config import AUDIT_HTML


def generate_audit_html(events: List[Dict], metrics: Dict, portal_status: Dict[str, str]) -> None:
    os.makedirs(os.path.dirname(AUDIT_HTML), exist_ok=True)

    city_rows = ""
    for city, info in metrics.get("city_health", {}).items():
        badge_color = "#16a34a" if info["status"] == "OK" else ("#d97706" if "WARN" in info["status"] else "#94a3b8")
        city_rows += f"""
        <tr>
            <td><strong>{html.escape(city)}</strong></td>
            <td><span style="background:{badge_color};color:#fff;padding:2px 8px;border-radius:12px;font-size:12px;">{info['status']}</span></td>
            <td>{info['count']} 筆</td>
            <td>{html.escape(info['note'])}</td>
        </tr>"""

    portal_rows = "".join(
        f"<li><strong>{html.escape(k)}</strong>: {html.escape(v)}</li>"
        for k, v in sorted(portal_status.items())
    )

    addr_events = [e for e in events if e.get("address")]
    town_events = [e for e in events if e.get("township") or e.get("village")]
    age_events = [e for e in events if e.get("recommended_age")]

    addr_rows = "".join(f"""
        <tr>
            <td>{html.escape(e['city'])} {html.escape(e.get('township') or '')} {html.escape(e.get('village') or '')}</td>
            <td>{html.escape(e['title'])}</td>
            <td><a href="{html.escape(e['map_url'])}" target="_blank">{html.escape(e['address'])}</a></td>
            <td style="font-size:12px;color:#475569;">{html.escape(e.get('audit_evidence', {}).get('address_snippet', ''))}</td>
        </tr>""" for e in addr_events[:60])

    age_rows = "".join(f"""
        <tr>
            <td>{html.escape(e['city'])}</td>
            <td>{html.escape(e['title'])}</td>
            <td><strong>{html.escape(e['recommended_age'])}</strong></td>
            <td style="font-size:12px;color:#475569;">{html.escape(e.get('audit_evidence', {}).get('age_snippet', ''))}</td>
        </tr>""" for e in age_events[:60])

    doc = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8">
<title>全台 22 縣市資料抓取自我驗證報告</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  h1, h2 {{ color: #1e293b; }}
  .summary-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 24px; }}
  .card {{ background: #fff; padding: 16px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
  .num {{ font-size: 24px; font-weight: 700; color: #2563eb; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; margin-bottom: 24px; border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 600; }}
</style>
</head>
<body>
  <h1>親子旅遊雷達 — 全台 22 縣市資料自我驗證報告</h1>
  <p>執行時間：{metrics['run_timestamp']} ｜ 基準日期：{metrics['today']}</p>

  <div class="summary-grid">
    <div class="card"><div>有效上架活動</div><div class="num">{len(events)} 筆</div></div>
    <div class="card"><div>含鄉鎮村里標註</div><div class="num">{len(town_events)} 筆</div></div>
    <div class="card"><div>含精確門牌地址</div><div class="num">{len(addr_events)} 筆</div></div>
    <div class="card"><div>含官方年齡標註</div><div class="num">{len(age_events)} 筆</div></div>
    <div class="card"><div>自動過濾已過期</div><div class="num">{metrics['dropped_expired']} 筆</div></div>
  </div>

  <h2>1. 全台 22 縣市健康度狀態</h2>
  <table>
    <thead><tr><th>縣市</th><th>狀態</th><th>有效筆數</th><th>說明</th></tr></thead>
    <tbody>{city_rows}</tbody>
  </table>

  <h2>2. 地方觀光網爬蟲狀態（22 縣市）</h2>
  <div class="card"><ul>{portal_rows}</ul></div>

  <h2>3. Google Maps 精確地址抽查（共 {len(addr_events)} 筆通過門牌正則驗證）</h2>
  <table>
    <thead><tr><th>行政區（縣市/鄉鎮/村里）</th><th>活動名稱</th><th>解析地址（點擊測試地圖）</th><th>原文證據片段</th></tr></thead>
    <tbody>{addr_rows or '<tr><td colspan="4">本次無符合嚴格門牌格式之活動</td></tr>'}</tbody>
  </table>

  <h2>4. 官方年齡限制抽查（共 {len(age_events)} 筆明確標註）</h2>
  <table>
    <thead><tr><th>縣市</th><th>活動名稱</th><th>擷取歲數限制</th><th>原文證據片段</th></tr></thead>
    <tbody>{age_rows or '<tr><td colspan="4">本次無明確標註年齡限制之活動</td></tr>'}</tbody>
  </table>
</body>
</html>"""

    with open(AUDIT_HTML, "w", encoding="utf-8") as f:
        f.write(doc)
