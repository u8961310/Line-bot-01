import os
import re
import tempfile
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from dotenv import load_dotenv
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    MessagingApiBlob,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent, AudioMessageContent, ImageMessageContent
from linebot.v3.exceptions import InvalidSignatureError
from openai import OpenAI
from notion_client import Client as NotionClient
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

load_dotenv()

app = Flask(__name__)

CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "2f33d6e3e98d807ea9b0cac59e3601b3")
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "token.json")
GOOGLE_DRIVE_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID")
GOOGLE_DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]

# Apify settings
APIFY_API_TOKEN = os.getenv("APIFY_API_TOKEN")
APIFY_FACEBOOK_ACTOR_ID = "apify~facebook-posts-scraper"
APIFY_THREADS_ACTOR_ID = "curious_coder~threads-scraper"

if not CHANNEL_ACCESS_TOKEN or not CHANNEL_SECRET:
    raise ValueError("Please set LINE_CHANNEL_ACCESS_TOKEN and LINE_CHANNEL_SECRET in .env file")

if not OPENAI_API_KEY:
    raise ValueError("Please set OPENAI_API_KEY in .env file")

if not NOTION_API_KEY:
    raise ValueError("Please set NOTION_API_KEY in .env file")

configuration = Configuration(access_token=CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(CHANNEL_SECRET)
openai_client = OpenAI(api_key=OPENAI_API_KEY)
notion_client = NotionClient(auth=NOTION_API_KEY)


def show_loading_animation(user_id: str, loading_seconds: int = 20):
    """Show loading animation to user while processing."""
    url = "https://api.line.me/v2/bot/chat/loading/start"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {CHANNEL_ACCESS_TOKEN}",
    }
    data = {
        "chatId": user_id,
        "loadingSeconds": loading_seconds,
    }
    try:
        requests.post(url, json=data, headers=headers, timeout=5)
    except Exception:
        pass  # Ignore errors for loading animation

def get_google_drive_service():
    """Get Google Drive service with OAuth2 credentials."""
    creds = None

    # Load existing token
    if os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, GOOGLE_DRIVE_SCOPES)

    # Refresh or get new token
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(GOOGLE_CREDENTIALS_FILE):
                return None
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDENTIALS_FILE, GOOGLE_DRIVE_SCOPES)
            creds = flow.run_local_server(port=0)

        # Save token for future use
        with open(GOOGLE_TOKEN_FILE, "w") as token:
            token.write(creds.to_json())

    return build("drive", "v3", credentials=creds)


# Initialize Google Drive service
drive_service = get_google_drive_service()


@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)

    return "OK"


@handler.add(MessageEvent, message=TextMessageContent)
def handle_text_message(event: MessageEvent):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)

        user_text = event.message.text
        user_id = event.source.user_id

        # Show loading animation while processing
        show_loading_animation(user_id)

        try:
            # Check if text contains URL
            if is_url(user_text):
                url = extract_url(user_text)

                # Check if it's Facebook or Threads URL - use Apify
                if is_facebook_url(url):
                    title, content = fetch_apify_content(url, "facebook")
                    summary = summarize_text(content)
                    notion_url = save_to_notion(
                        content=f"網址：{url}\n\n{content}",
                        summary=summary,
                        note_type="Facebook 貼文",
                        image_url=url
                    )
                    reply_text = f"✅ Facebook 貼文已摘要並儲存\n\n🔗 網址：{url}\n\n👤 {title}\n\n📋 摘要：{summary}"

                elif is_threads_url(url):
                    title, content = fetch_apify_content(url, "threads")
                    summary = summarize_text(content)
                    notion_url = save_to_notion(
                        content=f"網址：{url}\n\n{content}",
                        summary=summary,
                        note_type="Threads 貼文",
                        image_url=url
                    )
                    reply_text = f"✅ Threads 貼文已摘要並儲存\n\n🔗 網址：{url}\n\n👤 {title}\n\n📋 摘要：{summary}"

                else:
                    # Regular webpage - use BeautifulSoup
                    title, content = fetch_webpage_content(url)
                    summary = summarize_text(content)
                    notion_url = save_to_notion(
                        content=f"網址：{url}\n\n標題：{title}\n\n內容節錄：{content[:1000]}...",
                        summary=summary,
                        note_type="網頁摘要",
                        image_url=url
                    )
                    reply_text = f"✅ 網頁已摘要並儲存\n\n🔗 網址：{url}\n\n📰 標題：{title}\n\n📋 摘要：{summary}"
            else:
                # Regular text - summarize with OpenAI
                summary = summarize_text(user_text)

                # Save to Notion as 文字摘要
                notion_url = save_to_notion(user_text, summary, note_type="文字摘要")

                reply_text = f"✅ 已儲存到 Notion\n\n📝 原文：{user_text[:200]}{'...' if len(user_text) > 200 else ''}\n\n📋 摘要：{summary}"
        except Exception as e:
            reply_text = f"處理失敗: {str(e)}"

        line_bot_api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)],
            )
        )


def summarize_text(text: str) -> str:
    """Use OpenAI to summarize the transcribed text."""
    response = openai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "你是一個摘要助手。請用繁體中文簡潔地摘要以下內容，保留重點。"},
            {"role": "user", "content": text},
        ],
        max_tokens=500,
    )
    return response.choices[0].message.content


def is_url(text: str) -> bool:
    """Check if text contains a URL."""
    url_pattern = r'https?://[^\s]+'
    return bool(re.search(url_pattern, text.strip()))


def extract_url(text: str) -> str:
    """Extract the first URL from text."""
    url_pattern = r'https?://[^\s]+'
    match = re.search(url_pattern, text.strip())
    return match.group(0) if match else None


def is_facebook_url(url: str) -> bool:
    """Check if URL is a Facebook URL."""
    facebook_patterns = [
        r'facebook\.com',
        r'fb\.com',
        r'fb\.watch',
        r'www\.facebook\.com',
        r'm\.facebook\.com',
    ]
    return any(re.search(pattern, url, re.IGNORECASE) for pattern in facebook_patterns)


def is_threads_url(url: str) -> bool:
    """Check if URL is a Threads URL."""
    threads_patterns = [
        r'threads\.net',
        r'www\.threads\.net',
    ]
    return any(re.search(pattern, url, re.IGNORECASE) for pattern in threads_patterns)


def fetch_apify_content(url: str, platform: str) -> tuple[str, str]:
    """
    Fetch content from Facebook or Threads using Apify API.
    Returns (title, content).
    """
    if not APIFY_API_TOKEN:
        raise ValueError("請設定 APIFY_API_TOKEN 環境變數")

    # Select actor based on platform
    if platform == "facebook":
        actor_id = APIFY_FACEBOOK_ACTOR_ID
        input_data = {
            "startUrls": [{"url": url}],
            "resultsLimit": 1,
        }
    elif platform == "threads":
        actor_id = APIFY_THREADS_ACTOR_ID
        input_data = {
            "startUrls": [url],
            "resultsLimit": 1,
        }
    else:
        raise ValueError(f"不支援的平台: {platform}")

    # Call Apify API - run actor synchronously and get dataset items
    api_url = f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items"
    headers = {
        "Content-Type": "application/json",
    }
    params = {
        "token": APIFY_API_TOKEN,
        "timeout": 120,  # 2 minutes timeout
    }

    response = requests.post(api_url, json=input_data, headers=headers, params=params, timeout=180)
    response.raise_for_status()

    items = response.json()

    if not items:
        raise ValueError(f"Apify 未能取得 {platform} 內容")

    # Parse result based on platform
    item = items[0]

    if platform == "facebook":
        title = item.get("pageName") or item.get("userName") or "Facebook 貼文"
        text_content = item.get("text") or item.get("postText") or ""
        timestamp = item.get("time") or item.get("timestamp") or ""
        likes = item.get("likes") or item.get("likesCount") or 0
        comments = item.get("comments") or item.get("commentsCount") or 0
        shares = item.get("shares") or item.get("sharesCount") or 0

        content = f"發布者：{title}\n"
        if timestamp:
            content += f"時間：{timestamp}\n"
        content += f"\n{text_content}\n"
        content += f"\n👍 {likes} | 💬 {comments} | 🔄 {shares}"

    elif platform == "threads":
        username = item.get("ownerUsername") or item.get("username") or "Unknown"
        title = f"@{username} 的 Threads"
        text_content = item.get("text") or item.get("caption") or ""
        timestamp = item.get("timestamp") or item.get("takenAt") or ""
        likes = item.get("likesCount") or item.get("likeCount") or 0
        replies = item.get("repliesCount") or item.get("replyCount") or 0

        content = f"發布者：@{username}\n"
        if timestamp:
            content += f"時間：{timestamp}\n"
        content += f"\n{text_content}\n"
        content += f"\n❤️ {likes} | 💬 {replies}"

    return title, content


def fetch_webpage_content(url: str) -> tuple[str, str]:
    """Fetch and extract text content from a webpage. Returns (title, content)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    response = requests.get(url, headers=headers, timeout=10)
    response.raise_for_status()
    response.encoding = response.apparent_encoding

    soup = BeautifulSoup(response.text, "html.parser")

    # Remove script and style elements
    for element in soup(["script", "style", "nav", "footer", "header"]):
        element.decompose()

    # Get title
    title = soup.title.string if soup.title else url

    # Get main content
    # Try to find article or main content
    main_content = soup.find("article") or soup.find("main") or soup.find("body")

    if main_content:
        text = main_content.get_text(separator="\n", strip=True)
    else:
        text = soup.get_text(separator="\n", strip=True)

    # Clean up text - remove excessive newlines
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    content = "\n".join(lines)

    # Limit content length for API
    if len(content) > 8000:
        content = content[:8000] + "..."

    return title.strip(), content


def save_to_notion(content: str, summary: str, note_type: str = "語音筆記", image_url: str = None) -> str:
    """Save note to Notion database."""
    now = datetime.now().isoformat()

    properties = {
        "標題": {"title": [{"text": {"content": f"{note_type} - {datetime.now().strftime('%Y/%m/%d %H:%M')}"}}]},
        "內容": {"rich_text": [{"text": {"content": content[:2000]}}]},
        "摘要": {"rich_text": [{"text": {"content": summary[:2000]}}]},
        "類型": {"select": {"name": note_type}},
        "時間": {"date": {"start": now}},
    }

    if image_url:
        properties["圖片連結"] = {"url": image_url}

    page = notion_client.pages.create(
        parent={"database_id": NOTION_DATABASE_ID},
        properties=properties,
    )
    return page["url"]


def upload_to_google_drive(file_path: str, file_name: str) -> str:
    """Upload file to Google Drive and return the shareable link."""
    global drive_service
    if not drive_service:
        drive_service = get_google_drive_service()
    if not drive_service:
        raise ValueError("Google Drive 未設定。請先執行 python auth_google.py 進行授權")

    file_metadata = {"name": file_name}
    if GOOGLE_DRIVE_FOLDER_ID:
        file_metadata["parents"] = [GOOGLE_DRIVE_FOLDER_ID]

    media = MediaFileUpload(file_path, mimetype="image/jpeg")
    file = drive_service.files().create(
        body=file_metadata,
        media_body=media,
        fields="id"
    ).execute()

    file_id = file.get("id")

    # Set file to be viewable by anyone with the link
    drive_service.permissions().create(
        fileId=file_id,
        body={"type": "anyone", "role": "reader"}
    ).execute()

    return f"https://drive.google.com/file/d/{file_id}/view"


@handler.add(MessageEvent, message=AudioMessageContent)
def handle_audio_message(event: MessageEvent):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        blob_api = MessagingApiBlob(api_client)

        # Show loading animation while processing
        show_loading_animation(event.source.user_id)

        # Download audio from LINE
        audio_content = blob_api.get_message_content(event.message.id)

        # Save to temp file and transcribe with Whisper
        with tempfile.NamedTemporaryFile(suffix=".m4a", delete=False) as temp_file:
            temp_file.write(audio_content)
            temp_file_path = temp_file.name

        try:
            # Transcribe audio
            with open(temp_file_path, "rb") as audio_file:
                transcription = openai_client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                )
            transcribed_text = transcription.text

            # Summarize with OpenAI
            summary = summarize_text(transcribed_text)

            # Save to Notion
            notion_url = save_to_notion(transcribed_text, summary)

            reply_text = f"✅ 已儲存到 Notion\n\n📝 內容：{transcribed_text}\n\n📋 摘要：{summary}"
        except Exception as e:
            reply_text = f"處理失敗: {str(e)}"
        finally:
            os.unlink(temp_file_path)

        line_bot_api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)],
            )
        )


@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image_message(event: MessageEvent):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        blob_api = MessagingApiBlob(api_client)

        # Show loading animation while processing
        show_loading_animation(event.source.user_id)

        # Download image from LINE
        image_content = blob_api.get_message_content(event.message.id)

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"LINE_image_{timestamp}.jpg"

        # Save to temp file
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp_file:
            temp_file.write(image_content)
            temp_file_path = temp_file.name

        try:
            # Upload to Google Drive
            drive_url = upload_to_google_drive(temp_file_path, file_name)

            # Save to Notion
            notion_url = save_to_notion(
                content=f"圖片檔案：{file_name}",
                summary=f"已上傳至 Google Drive",
                note_type="圖片靈感",
                image_url=drive_url
            )

            reply_text = f"✅ 圖片已儲存\n\n🖼️ Google Drive：{drive_url}\n\n📝 Notion：{notion_url}"
        except Exception as e:
            reply_text = f"處理失敗: {str(e)}"
        finally:
            os.unlink(temp_file_path)

        line_bot_api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)],
            )
        )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
