# LINE Bot - 語音與文字筆記助手

一個 LINE Bot，可以將語音訊息轉文字、摘要文字內容，並自動儲存到 Notion。

## 功能

- **文字摘要**：傳送文字訊息，自動摘要並儲存到 Notion（類型：文字摘要）
- **語音轉文字**：傳送語音訊息，使用 OpenAI Whisper 轉成文字，摘要後儲存到 Notion（類型：語音筆記）
- **網頁摘要**：傳送網址，自動爬取網頁內容並摘要儲存到 Notion（類型：網頁摘要）
- **Facebook 貼文**：傳送 Facebook 貼文網址，透過 Apify 爬取內容並摘要（類型：Facebook 貼文）
- **Threads 貼文**：傳送 Threads 貼文網址，透過 Apify 爬取內容並摘要（類型：Threads 貼文）
- **圖片儲存**：傳送圖片，自動上傳至 Google Drive 並記錄到 Notion（類型：圖片靈感）
- **Notion 整合**：所有筆記自動儲存到指定的 Notion 資料庫

## 環境需求

- Python 3.10+
- [uv](https://github.com/astral-sh/uv) 套件管理器

## 安裝

```bash
# 安裝依賴
uv sync
```

## 設定

1. 複製 `.env.example` 為 `.env`：
   ```bash
   cp .env.example .env
   ```

2. 填入以下環境變數：
   ```
   LINE_CHANNEL_ACCESS_TOKEN=你的_LINE_Channel_Access_Token
   LINE_CHANNEL_SECRET=你的_LINE_Channel_Secret
   OPENAI_API_KEY=你的_OpenAI_API_Key
   NOTION_API_KEY=你的_Notion_API_Key
   NOTION_DATABASE_ID=你的_Notion_資料庫_ID
   APIFY_API_TOKEN=你的_Apify_API_Token（用於 Facebook/Threads 爬取）
   ```

## Notion 資料庫設定

請確保你的 Notion 資料庫包含以下欄位：

| 欄位名稱 | 類型 |
|---------|------|
| 標題 | Title |
| 內容 | Rich text |
| 摘要 | Rich text |
| 類型 | Select |
| 時間 | Date |
| 圖片連結 | URL |

## 啟動伺服器

```bash
uv run python main.py
```

伺服器將在 `http://localhost:8000` 啟動。

## LINE Webhook 設定

將 LINE Webhook URL 設定為：
```
https://你的網域/callback
```

若在本地開發，可使用 ngrok 建立公開網址：
```bash
ngrok http 8000
```

## 技術架構

- **Flask** - Web 框架
- **LINE Bot SDK v3** - LINE 訊息處理
- **OpenAI Whisper** - 語音轉文字
- **OpenAI GPT-4o-mini** - 文字摘要
- **Notion API** - 筆記儲存
- **Google Drive API** - 圖片儲存
- **Apify** - Facebook/Threads 貼文爬取
- **BeautifulSoup** - 網頁內容解析
