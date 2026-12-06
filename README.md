# 🇯🇵 每日日文練習 LINE 推播機器人（初學者版）

專為**五十音與簡單日常對話初學者**設計的每日日文推播系統，全程使用免費服務，每天早上自動從日本最新**時事（NHK）**、**動漫（Comic Natalie / Anime! Anime!）**與**娛樂（音樂・電影 Natalie / ORICON）**新聞中挑選 10 則，改寫成適合初學者的短句並附上**漢字、平假名、羅馬拼音、中文翻譯、重點單字與慢速語音朗讀**，直接推播到你的 LINE！

---

## ✨ 特色設計

* **完全免費、不爆 LINE 額度**：
  LINE 官方帳號免費方案每月有 200 則推播額度，採「每次 API 請求 × 接收人數」計費。本系統把 **10 張橫向滑動學習卡片（Flex Carousel）＋ 2 段原生 LINE 語音朗讀（第 1～5 則、第 6～10 則）** 全部打包成**單次推播請求**，每天只扣 **1 則額度**（一個月僅約 30 則）。
* **初學者友善語音**：
  使用免費 Microsoft Edge Neural TTS（`ja-JP-NanamiNeural`）並將語速調慢至 `-15%`，自動轉成 LINE 原生可播放的 `.m4a` 音檔。
* **互動式單句練習網頁（GitHub Pages 免費託管）**：
  點擊 LINE 卡片下方的「🔊 單句慢速發音」，即可開啟手機版學習頁，支援**單句循環跟讀**、**0.75x 語速調整**，以及**隱藏羅馬拼音／隱藏平假名**自我測驗！
* **30 天新聞去重 + 7 天自動清理**：
  自動紀錄已推播過的新聞連結避免重複，並定時清理超過 7 天的舊音檔，保持倉庫輕量。

---

## 🚀 只要 4 步就能免費上線（免開電腦）

### 步驟 1：取得 LINE Messaging API 金鑰（約 3 分鐘）
> ⚠️ 傳統的 LINE Notify 已停止服務，請使用免費的 LINE 官方帳號（Messaging API）。

1. 前往 [LINE Developers Console](https://developers.line.biz/console/) 登入你的 LINE 帳號。
2. 建立一個 **Provider**（名稱隨意，例如 `MyJapaneseBot`）。
3. 在該 Provider 底下點選 **Create a Messaging API channel**（建立官方帳號，填寫名稱如「每日日文小老師」）。
4. 建立完成後：
   * 到 **Basic settings** 分頁最下方，複製 **`Your user ID`**（`U` 開頭的字串）→ 這就是 `LINE_USER_ID`。
   * 到 **Messaging API** 分頁：
     * 用手機 LINE 掃描上面的 **QR Code**，把這個機器人**加為好友**（非常重要，沒加好友會收不到推播！）。
     * 拉到最下方找到 **Channel access token (long-lived)**，點 **Issue** 產生並複製 → 這就是 `LINE_CHANNEL_ACCESS_TOKEN`。

### 步驟 2：取得免費 Google Gemini API Key（約 1 分鐘）
1. 前往 [Google AI Studio API Key](https://aistudio.google.com/apikey)。
2. 點選 **Create API key** 並複製 → 這就是 `GEMINI_API_KEY`。
   （每天只呼叫 1 次，完全在免費額度內！）

### 步驟 3：上傳到 GitHub 並開啟 GitHub Pages
1. 在 GitHub 建立一個 **Public（公開）** 倉庫（例如命名為 `daily-japanese-line`）。
   > 💡 為什麼要設為 Public？因為免費版 GitHub Pages 需要公開倉庫，LINE App 才能透過 HTTPS 讀取 `.m4a` 語音檔播放。你的 API Key 都會安全存放在 GitHub Secrets，不會公開外洩！
2. 將本資料夾的程式碼推送到 GitHub：
   ```bash
   git init
   git add .
   git commit -m "feat: initial daily Japanese LINE bot"
   git branch -M main
   git remote add origin https://github.com/<你的帳號>/daily-japanese-line.git
   git push -u origin main
   ```
3. 到 GitHub 倉庫的 **Settings → Pages**：
   * **Source** 選擇 `Deploy from a branch`
   * **Branch** 選擇 `main`，資料夾選擇 **`/docs`**，點選 **Save**。

### 步驟 4：設定 3 個 Secrets 並手動測試推播
1. 到 GitHub 倉庫的 **Settings → Secrets and variables → Actions → New repository secret**，依序新增這 3 個 Secret：
   * `LINE_CHANNEL_ACCESS_TOKEN`
   * `LINE_USER_ID`
   * `GEMINI_API_KEY`
2. 到 GitHub 倉庫的 **Actions** 分頁 → 左側點選 **Daily Japanese LINE Push** → 按右上角 **Run workflow** 馬上測試！
3. 約 1～2 分鐘後，你的 LINE 就會收到 10 張滑動日文學習卡片＋2 段慢速日文語音朗讀 🎉。
4. 之後每天台灣時間**早上 08:00**（可在 `.github/workflows/daily_push.yml` 的 `cron` 修改時間）就會自動推播！

---

## 💻 本機測試指令（選用）

```bash
# 安裝依賴
pip3 install -r requirements.txt

# 1. 免 API Key 離線預覽（產生範例網頁 docs/daily/YYYY-MM-DD.html 與 LINE JSON）
python3 main.py --sample --skip-audio --dry-run

# 2. 複製環境變數範本並填入自己的金鑰後，本機完整試跑（不真的發送 LINE）
cp .env.example .env
python3 main.py --dry-run

# 3. 真的發送一次推播到 LINE
python3 main.py
```

---

## 📁 專案結構

```text
.
├── main.py                              # 主程式入口
├── config.py                            # RSS 新聞來源、分類配額與環境設定
├── requirements.txt                     # Python 套件清單
├── .env.example                         # 環境變數範本
├── .github/workflows/daily_push.yml     # GitHub Actions 每日定時排程
├── src/
│   ├── models.py                        # 資料結構定義
│   ├── rss_fetcher.py                   # 日本新聞 RSS 抓取與 30 天去重
│   ├── lesson_generator.py              # Gemini API 初學者教材生成器
│   ├── audio_generator.py               # Edge Neural TTS 慢速語音與 .m4a 合併
│   ├── web_player.py                    # GitHub Pages 互動單句練習網頁生成
│   └── line_sender.py                   # LINE Flex Carousel＋語音推播
├── tests/
│   └── test_pipeline.py                 # 單元測試（驗證 LINE 規格與流程）
└── docs/                                # GitHub Pages 發布目錄（網頁與 .m4a 音檔）
```
