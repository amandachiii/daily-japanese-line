"""專案設定管理模組。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(dotenv_path: Path) -> bool:
        if not dotenv_path.exists():
            return False
        for line in dotenv_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        return True

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = BASE_DIR / "docs"
AUDIO_DIR = DOCS_DIR / "audio"
DAILY_PAGES_DIR = DOCS_DIR / "daily"
HISTORY_FILE = DATA_DIR / "history.json"
PENDING_PUSH_FILE = DATA_DIR / "pending_push.json"

load_dotenv(BASE_DIR / ".env")


# 各分類的日本新聞 RSS 來源（時事、動漫、娛樂）
RSS_FEEDS: dict[str, list[dict[str, str]]] = {
    "時事": [
        {"name": "NHK 主要ニュース", "url": "https://www3.nhk.or.jp/rss/news/cat0.xml"},
        {"name": "NHK 社会", "url": "https://www3.nhk.or.jp/rss/news/cat1.xml"},
        {"name": "Yahoo!ニュース 主要", "url": "https://news.yahoo.co.jp/rss/topics/top-picks.xml"},
    ],
    "動漫": [
        {"name": "アニメ！アニメ！", "url": "https://animeanime.jp/rss20/index.rdf"},
        {
            "name": "Google ニュース（アニメ）",
            "url": "https://news.google.com/rss/search?q=%E3%82%A2%E3%83%8B%E3%83%A1+OR+%E6%BC%AB%E7%94%BB&hl=ja&gl=JP&ceid=JP:ja",
        },
    ],
    "娛樂": [
        {"name": "Yahoo!ニュース エンタメ", "url": "https://news.yahoo.co.jp/rss/topics/entertainment.xml"},
        {"name": "Yahoo!ニュース 芸能", "url": "https://news.yahoo.co.jp/rss/categories/entertainment.xml"},
        {"name": "NHK 文化・エンタメ", "url": "https://www3.nhk.or.jp/rss/news/cat2.xml"},
    ],
}

# 預設每天 10 則的分類配額（合計 10 則）
CATEGORY_QUOTA: dict[str, int] = {
    "時事": 3,
    "動漫": 4,
    "娛樂": 3,
}


@dataclass(frozen=True)
class Settings:
    line_channel_access_token: str
    line_user_id: str
    gemini_api_key: str
    site_base_url: str
    daily_count: int
    gemini_model: str
    tts_voice: str
    tts_rate: str
    keep_days: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            line_channel_access_token=os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip(),
            line_user_id=os.getenv("LINE_USER_ID", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            site_base_url=os.getenv("SITE_BASE_URL", "").strip().rstrip("/"),
            daily_count=int(os.getenv("DAILY_COUNT", "10")),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            tts_voice=os.getenv("TTS_VOICE", "ja-JP-NanamiNeural").strip(),
            tts_rate=os.getenv("TTS_RATE", "-15%").strip(),
            keep_days=int(os.getenv("KEEP_DAYS", "7")),
        )
