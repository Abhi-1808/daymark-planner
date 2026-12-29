import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def desktop_google_client(path):
    try:
        installed = json.loads(path.read_text(encoding="utf-8-sig"))["installed"]
        client_id, client_secret = installed["client_id"], installed["client_secret"]
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RuntimeError("Daymark could not load its Google Desktop app client configuration") from error
    if not all(isinstance(value, str) and value.strip() for value in (client_id, client_secret)):
        raise RuntimeError("Daymark's Google Desktop app client configuration is incomplete")
    return client_id, client_secret


class Settings:
    def __init__(self):
        self.origin = os.getenv("DAYMARK_ORIGIN", "http://localhost:8000").rstrip("/")
        url = urlsplit(self.origin)
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.path or url.query or url.fragment:
            raise RuntimeError("DAYMARK_ORIGIN must be an HTTP(S) origin without a path")
        self.secure = url.scheme == "https"
        self.password = os.getenv("DAYMARK_PASSWORD", "")
        if self.password and len(self.password) < 12:
            raise RuntimeError("DAYMARK_PASSWORD must be at least 12 characters")
        if not self.secure and url.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise RuntimeError("Remote Daymark access requires HTTPS")
        if self.secure and not self.password:
            raise RuntimeError("Remote Daymark access requires DAYMARK_PASSWORD")
        self.key = os.getenv("DAYMARK_TOKEN_KEY", "")
        self.google_id = os.getenv("DAYMARK_GOOGLE_CLIENT_ID", "")
        self.google_secret = os.getenv("DAYMARK_GOOGLE_CLIENT_SECRET", "")
        self.google_desktop = False
        if not self.secure and not (self.google_id and self.google_secret):
            configured_client = os.getenv("DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE")
            client_file = Path(configured_client).expanduser() if configured_client else ROOT / "google-desktop-client.json"
            if configured_client or (configured_client is None and client_file.is_file()):
                self.google_id, self.google_secret = desktop_google_client(client_file)
                self.google_desktop = True
        default_db = ROOT / "data" / "daymark.sqlite3"
        local_app_data = os.getenv("LOCALAPPDATA")
        if self.google_desktop and local_app_data and not default_db.is_file():
            default_db = Path(local_app_data) / "Daymark" / "daymark.sqlite3"
        self.db = Path(os.getenv("DAYMARK_DB", default_db)).expanduser()
        self.microsoft_id = os.getenv("DAYMARK_MICROSOFT_CLIENT_ID", "")
        self.microsoft_secret = os.getenv("DAYMARK_MICROSOFT_CLIENT_SECRET", "")
        self.microsoft_tenant = os.getenv("DAYMARK_MICROSOFT_TENANT", "common")
        self.microsoft_mail = os.getenv("DAYMARK_MICROSOFT_MAIL", "0") == "1"
        camu_file = os.getenv("DAYMARK_CAMU_FILE", "")
        self.camu_file = Path(camu_file).expanduser() if camu_file else None
        if self.camu_file and self.camu_file.suffix.lower() not in (".ics", ".csv"):
            raise RuntimeError("DAYMARK_CAMU_FILE must point to an ICS or CSV file")
        self.bennett_url = os.getenv("DAYMARK_BENNETT_ICS", "")
        self.sync_seconds = int(os.getenv("DAYMARK_SYNC_SECONDS", "300"))
        if self.sync_seconds < 0 or 0 < self.sync_seconds < 60:
            raise RuntimeError("DAYMARK_SYNC_SECONDS must be 0 or at least 60")
