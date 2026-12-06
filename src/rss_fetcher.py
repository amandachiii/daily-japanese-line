"""從日本時事、動漫、娛樂 RSS 抓取最新新聞，並進行歷史去重。"""

from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import HISTORY_FILE, RSS_FEEDS
from src.models import NewsArticle

logger = logging.getLogger(__name__)

REQUEST_HEADERS = {
    "User-Agent": "DailyJapanesePracticeBot/1.0 (+https://github.com/daily-japanese-line)"
}
HTML_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str, max_len: int = 240) -> str:
    text = html.unescape(raw or "")
    text = HTML_TAG_RE.sub("", text)
    text = " ".join(text.split())
    return text[:max_len]


def load_sent_history(history_path: Path = HISTORY_FILE) -> dict[str, str]:
    """讀取已推播過的 URL 紀錄（{url: YYYY-MM-DD}）。"""
    if not history_path.exists():
        return {}
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except Exception as exc:
        logger.warning("讀取歷史紀錄失敗，將重新建立：%s", exc)
    return {}


def save_sent_history(
    sent_urls: list[str],
    date_str: str,
    history_path: Path = HISTORY_FILE,
    retention_days: int = 30,
) -> None:
    """寫入本次已推播的 URL，並清除超過保留天數的舊紀錄。"""
    history = load_sent_history(history_path)
    for url in sent_urls:
        if url:
            history[url] = date_str

    cutoff = (
        datetime.now(timezone(timedelta(hours=8))) - timedelta(days=retention_days)
    ).strftime("%Y-%m-%d")
    pruned = {url: d for url, d in history.items() if d >= cutoff}

    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(
        json.dumps(pruned, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def fetch_candidate_news(
    per_category_limit: int = 12,
    history_path: Path = HISTORY_FILE,
    timeout: int = 15,
) -> dict[str, list[NewsArticle]]:
    """依分類抓取尚未推播過的新聞候選清單。"""
    import feedparser
    import requests

    sent_history = load_sent_history(history_path)
    results: dict[str, list[NewsArticle]] = {}

    for category, feeds in RSS_FEEDS.items():
        articles: list[NewsArticle] = []
        seen_urls: set[str] = set()

        for feed_info in feeds:
            feed_name = feed_info["name"]
            feed_url = feed_info["url"]
            try:
                resp = requests.get(feed_url, headers=REQUEST_HEADERS, timeout=timeout)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.content)
            except Exception as exc:
                logger.warning("抓取 RSS 失敗 [%s - %s]：%s", category, feed_name, exc)
                continue

            for entry in parsed.entries:
                link = str(entry.get("link", "")).strip()
                title = _clean_text(str(entry.get("title", "")), max_len=140)
                summary = _clean_text(
                    str(entry.get("summary", entry.get("description", ""))),
                    max_len=240,
                )
                if not link or not title:
                    continue
                if link in seen_urls or link in sent_history:
                    continue

                seen_urls.add(link)
                articles.append(
                    NewsArticle(
                        category=category,
                        source_name=feed_name,
                        title=title,
                        summary=summary,
                        url=link,
                    )
                )
                if len(articles) >= per_category_limit:
                    break

            if len(articles) >= per_category_limit:
                break

        logger.info("分類 [%s] 取得 %d 則候選新聞", category, len(articles))
        results[category] = articles

    return results
