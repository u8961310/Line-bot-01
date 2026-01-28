"""
Google Drive OAuth2 授權腳本
執行此腳本來完成 Google Drive 授權，產生 token.json
"""
import os
import sys
import wsgiref.simple_server
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv

def log(msg):
    print(msg, flush=True)

load_dotenv()

GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "token.json")
SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def main():
    creds = None

    # Check for existing token
    if os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, SCOPES)
        log(f"已找到現有的 token: {GOOGLE_TOKEN_FILE}")

    # If no valid credentials, get new ones
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            log("Token 已過期，正在更新...")
            creds.refresh(Request())
        else:
            if not os.path.exists(GOOGLE_CREDENTIALS_FILE):
                log(f"錯誤: 找不到 {GOOGLE_CREDENTIALS_FILE}")
                log("請從 Google Cloud Console 下載 OAuth2 憑證並命名為 credentials.json")
                return

            log("進行 Google 授權...\n")

            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDENTIALS_FILE, SCOPES)

            # Generate auth URL
            flow.redirect_uri = "http://localhost:8080/"
            auth_url, _ = flow.authorization_url(prompt="consent")

            log("請在瀏覽器開啟以下網址進行授權：")
            log("=" * 60)
            log(auth_url)
            log("=" * 60)
            log("\n等待授權回調...\n")

            # Start local server to receive callback
            class AuthHandler:
                def __init__(self):
                    self.auth_code = None

                def __call__(self, environ, start_response):
                    query = environ.get("QUERY_STRING", "")
                    params = dict(p.split("=") for p in query.split("&") if "=" in p)
                    self.auth_code = params.get("code")

                    start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
                    return [b"<html><body><h1>Authorization successful!</h1><p>You can close this window.</p></body></html>"]

            handler = AuthHandler()
            server = wsgiref.simple_server.make_server("localhost", 8080, handler, handler_class=wsgiref.simple_server.WSGIRequestHandler)
            server.handle_request()

            if handler.auth_code:
                flow.fetch_token(code=handler.auth_code)
                creds = flow.credentials
            else:
                log("授權失敗：未收到授權碼")
                return

        # Save the credentials
        with open(GOOGLE_TOKEN_FILE, "w") as token:
            token.write(creds.to_json())
        log(f"Token 已儲存至: {GOOGLE_TOKEN_FILE}")

    # Test the connection
    try:
        service = build("drive", "v3", credentials=creds)
        about = service.about().get(fields="user").execute()
        user_email = about.get("user", {}).get("emailAddress", "Unknown")
        log(f"\n✅ 授權成功！")
        log(f"已連接到 Google 帳戶: {user_email}")
    except Exception as e:
        log(f"\n❌ 連接測試失敗: {e}")


if __name__ == "__main__":
    main()
