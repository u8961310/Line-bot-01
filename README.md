# LINE Bot - 語音與文字筆記助手

一個 LINE Bot，可以將語音訊息轉文字、摘要文字內容，並自動儲存到 Notion。

## 功能

- **文字摘要**：傳送文字訊息，自動摘要並儲存到 Notion（類型：文字摘要）
- **語音轉文字**：傳送語音訊息，使用 OpenAI Whisper 轉成文字，摘要後儲存到 Notion（類型：語音筆記）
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
