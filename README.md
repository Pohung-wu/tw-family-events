# 台灣親子與週末活動雷達（第一版）

## 1. 快速預覽親友端網頁（免設定即可測試）
專案內已附帶一組測試資料 `docs/activities.json`，執行以下指令即可在手機或電腦瀏覽器預覽：
```bash
cd family_events_radar/docs
python3 -m http.server 8000
```
開啟 `http://localhost:8000` 即可測試多標籤篩選、縣市切換、自動倒數天數，以及「有門牌地址才顯示 Google Maps 連結」的嚴格邏輯。

## 2. 安裝相依套件與執行真實資料抓取
```bash
pip install requests beautifulsoup4
```

### 選擇全免費 LLM 清洗引擎（二選一）
1. **Google AI Studio 免費額度（推薦，免綁信用卡）**
   ```bash
   export LLM_PROVIDER="gemini_free"
   export GEMINI_API_KEY="你的免費API_KEY"
   python3 run_pipeline.py
   ```
2. **本機 Ollama 離線模型（100% 免費無速率上限）**
   ```bash
   ollama pull qwen2.5:7b
   export LLM_PROVIDER="ollama"
   python3 run_pipeline.py
   ```

## 3. 驗證抓取正確性
每次執行完 `run_pipeline.py` 後，請用瀏覽器開啟 `logs/audit_report.html`：
- **各縣市健康度狀態**：確認首波 8 縣市是否正常抓取；若某站改版回傳 0 筆，會自動觸發黃燈回退保護，沿用昨日未過期資料。
- **Google Maps 精確地址抽查**：對照解析出的地址與原文句子，確認無誤判。
- **官方年齡限制抽查**：對照擷取出的歲數限制與原文句子，確認零腦補。

## 4. NAS / 電腦全自動排程部署
1. 將 `family_events_radar` 推上你的 GitHub 倉庫，並在 Netlify 或 GitHub Pages 將發布目錄指向 `docs/`。
2. 在 Synology NAS「任務排程表」或電腦排程設定每日凌晨執行 `bash /路徑/family_events_radar/run_daily.sh`，即可全自動抓取、驗證並推送更新。
