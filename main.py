import os
import tempfile
from datetime import datetime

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
from linebot.v3.webhooks import MessageEvent, TextMessageContent, AudioMessageContent
from linebot.v3.exceptions import InvalidSignatureError
from openai import OpenAI
from notion_client import Client as NotionClient

load_dotenv()

app = Flask(__name__)

CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "2f33d6e3e98d807ea9b0cac59e3601b3")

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

        try:
            # Summarize with OpenAI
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


def save_to_notion(content: str, summary: str, note_type: str = "語音筆記") -> str:
    """Save note to Notion database."""
    now = datetime.now().isoformat()

    page = notion_client.pages.create(
        parent={"database_id": NOTION_DATABASE_ID},
        properties={
            "標題": {"title": [{"text": {"content": f"{note_type} - {datetime.now().strftime('%Y/%m/%d %H:%M')}"}}]},
            "內容": {"rich_text": [{"text": {"content": content[:2000]}}]},
            "摘要": {"rich_text": [{"text": {"content": summary[:2000]}}]},
            "類型": {"select": {"name": note_type}},
            "時間": {"date": {"start": now}},
        },
    )
    return page["url"]


@handler.add(MessageEvent, message=AudioMessageContent)
def handle_audio_message(event: MessageEvent):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        blob_api = MessagingApiBlob(api_client)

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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
