"""LINE Messaging API 推播模組。

核心省額度設計：
LINE 官方帳號免費方案每月有 200 則推播額度，且計費規則為「每次 Push API 請求 × 接收人數」。
單次請求最多可放 5 個訊息物件，因此本模組將：
  1. 1 個 Flex Message Carousel（內含 10 張橫向滑動學習卡片）
  2. 1 則簡短語音導覽文字
  3. 2 段原生 LINE Audio Message（第 1～5 則、第 6～10 則）
全部打包成「1 次 Push API 請求」，每天只消耗 1 則額度（每月約 30 則，完全免費！）。
"""

from __future__ import annotations

import logging
import time
from typing import Any

from src.models import DailyLessonPack, LessonItem

logger = logging.getLogger(__name__)

LINE_PUSH_ENDPOINT = "https://api.line.me/v2/bot/message/push"

CATEGORY_HEADER_COLOR: dict[str, str] = {
    "時事": "#1D4ED8",
    "動漫": "#7C3AED",
    "娛樂": "#DB2777",
}


def _safe_text(value: str, fallback: str = "-") -> str:
    cleaned = (value or "").strip()
    return cleaned if cleaned else fallback


def _is_valid_http_url(url: str) -> bool:
    return bool(url) and (url.startswith("https://") or url.startswith("http://")) and len(url) <= 1000


def _build_lesson_bubble(
    item: LessonItem,
    total: int,
    date_str: str,
    site_base_url: str,
) -> dict[str, Any]:
    header_color = CATEGORY_HEADER_COLOR.get(item.category, "#0F766E")

    body_contents: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": _safe_text(item.kanji),
            "size": "lg",
            "weight": "bold",
            "color": "#0F172A",
            "wrap": True,
        },
        {
            "type": "text",
            "text": _safe_text(item.hiragana),
            "size": "md",
            "color": "#0369A1",
            "margin": "sm",
            "wrap": True,
        },
        {
            "type": "text",
            "text": _safe_text(item.romaji),
            "size": "xs",
            "color": "#64748B",
            "margin": "xs",
            "wrap": True,
        },
        {"type": "separator", "margin": "md"},
        {
            "type": "text",
            "text": f"💬 {_safe_text(item.translation_zh)}",
            "size": "sm",
            "weight": "bold",
            "color": "#1E293B",
            "margin": "md",
            "wrap": True,
        },
    ]

    if item.vocab:
        body_contents.append({"type": "separator", "margin": "md"})
        body_contents.append(
            {
                "type": "text",
                "text": "📌 重點單字",
                "size": "xs",
                "weight": "bold",
                "color": "#475569",
                "margin": "md",
            }
        )
        for v in item.vocab[:3]:
            vocab_line = f"• {v.word}（{v.hiragana} / {v.romaji}）：{v.meaning_zh}"
            body_contents.append(
                {
                    "type": "text",
                    "text": _safe_text(vocab_line),
                    "size": "xs",
                    "color": "#334155",
                    "margin": "xs",
                    "wrap": True,
                }
            )

    if item.tip_zh:
        body_contents.append(
            {
                "type": "box",
                "layout": "vertical",
                "backgroundColor": "#FEFCE8",
                "cornerRadius": "md",
                "paddingAll": "sm",
                "margin": "md",
                "contents": [
                    {
                        "type": "text",
                        "text": f"💡 {_safe_text(item.tip_zh)}",
                        "size": "xs",
                        "color": "#854D0E",
                        "wrap": True,
                    }
                ],
            }
        )

    footer_buttons: list[dict[str, Any]] = []
    if site_base_url.startswith("https://"):
        player_url = f"{site_base_url}/daily/{date_str}.html#item-{item.index}"
        if _is_valid_http_url(player_url):
            footer_buttons.append(
                {
                    "type": "button",
                    "style": "primary",
                    "color": header_color,
                    "height": "sm",
                    "action": {
                        "type": "uri",
                        "label": "🔊 單句慢速發音",
                        "uri": player_url,
                    },
                }
            )

    if _is_valid_http_url(item.source_url):
        footer_buttons.append(
            {
                "type": "button",
                "style": "secondary",
                "height": "sm",
                "action": {
                    "type": "uri",
                    "label": "📰 看原新聞",
                    "uri": item.source_url,
                },
            }
        )

    bubble: dict[str, Any] = {
        "type": "bubble",
        "size": "kilo",
        "header": {
            "type": "box",
            "layout": "vertical",
            "backgroundColor": header_color,
            "paddingAll": "md",
            "contents": [
                {
                    "type": "box",
                    "layout": "horizontal",
                    "contents": [
                        {
                            "type": "text",
                            "text": f"🇯🇵 {_safe_text(item.category)}",
                            "color": "#FFFFFF",
                            "weight": "bold",
                            "size": "sm",
                            "flex": 1,
                        },
                        {
                            "type": "text",
                            "text": f"{item.index} / {total}",
                            "color": "#E2E8F0",
                            "size": "xs",
                            "align": "end",
                        },
                    ],
                },
                {
                    "type": "text",
                    "text": _safe_text(item.topic_zh, fallback=f"{date_str} 每日日文"),
                    "color": "#F8FAFC",
                    "size": "xs",
                    "margin": "xs",
                    "wrap": True,
                },
            ],
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "paddingAll": "md",
            "contents": body_contents,
        },
    }

    if footer_buttons:
        bubble["footer"] = {
            "type": "box",
            "layout": "vertical",
            "spacing": "xs",
            "paddingAll": "sm",
            "contents": footer_buttons,
        }

    return bubble


def build_push_messages(
    pack: DailyLessonPack,
    site_base_url: str = "",
) -> list[dict[str, Any]]:
    """組裝單次 LINE Push API 請求的訊息列表（最多 5 個物件，僅扣 1 則額度）。"""
    clean_base = site_base_url.strip().rstrip("/")
    # LINE Carousel 上限為 12 張卡片
    items_to_send = pack.items[:12]
    total = len(items_to_send)

    bubbles = [
        _build_lesson_bubble(
            item=item,
            total=total,
            date_str=pack.date_str,
            site_base_url=clean_base,
        )
        for item in items_to_send
    ]

    messages: list[dict[str, Any]] = [
        {
            "type": "flex",
            "altText": f"🇯🇵 每日日文練習（{pack.date_str}）共 {total} 則＋語音朗讀",
            "contents": {
                "type": "carousel",
                "contents": bubbles,
            },
        }
    ]

    # 若已設定 HTTPS 的 GitHub Pages 網址且有合併語音檔，一併附上原生 LINE 語音訊息
    if clean_base.startswith("https://") and pack.combined_tracks:
        tracks = pack.combined_tracks[:3]  # 保留總訊息物件數 <= 5（1 flex + 1 text + 最多 3 audio）
        track_lines = "\n".join(f"• {t.label}" for t in tracks)
        page_url = f"{clean_base}/daily/{pack.date_str}.html"
        messages.append(
            {
                "type": "text",
                "text": (
                    f"🎧 今日日文慢速語音朗讀（{pack.date_str}）：\n"
                    f"{track_lines}\n\n"
                    f"📖 完整網頁版（可單句循環＆隱藏羅馬拼音測驗）：\n{page_url}"
                ),
            }
        )
        for track in tracks:
            audio_url = f"{clean_base}/{track.rel_path.lstrip('/')}"
            messages.append(
                {
                    "type": "audio",
                    "originalContentUrl": audio_url,
                    "duration": max(1000, int(track.duration_ms)),
                }
            )
    elif pack.combined_tracks and not clean_base.startswith("https://"):
        logger.warning(
            "未設定 https:// 開頭的 SITE_BASE_URL，本次將僅推播 Flex 文字卡片（略過 LINE 語音物件）。"
        )

    return messages


def wait_for_urls_ready(urls: list[str], timeout_seconds: int = 120, interval: int = 6) -> bool:
    """等待 GitHub Pages 部署完成，確保所有 .m4a 音檔 URL 皆回傳 HTTP 200 後再推播。"""
    if not urls:
        return True
    import requests

    deadline = time.monotonic() + timeout_seconds
    pending = list(urls)
    logger.info("等待 GitHub Pages 上線（共 %d 個音檔 URL，最長等 %d 秒）...", len(pending), timeout_seconds)

    while pending and time.monotonic() < deadline:
        still_waiting: list[str] = []
        for url in pending:
            try:
                resp = requests.head(url, timeout=8, allow_redirects=True)
                if resp.status_code == 200:
                    logger.info("音檔已上線：%s", url)
                    continue
            except Exception:
                pass
            still_waiting.append(url)

        pending = still_waiting
        if pending:
            time.sleep(interval)

    if pending:
        logger.warning("逾時仍有 %d 個音檔尚未回傳 200：%s", len(pending), pending)
        return False
    return True


def send_line_push(
    channel_access_token: str,
    user_id: str,
    messages: list[dict[str, Any]],
    timeout: int = 20,
) -> dict[str, Any]:
    """透過 LINE Messaging API 發送 Push 推播。"""
    if not channel_access_token:
        raise ValueError("尚未設定 LINE_CHANNEL_ACCESS_TOKEN。")
    if not user_id:
        raise ValueError("尚未設定 LINE_USER_ID。")
    if not messages or len(messages) > 5:
        raise ValueError(f"LINE Push 單次訊息物件數量必須在 1～5 之間，目前為 {len(messages)}。")

    import requests

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {channel_access_token}",
    }
    payload = {
        "to": user_id,
        "messages": messages,
    }
    resp = requests.post(
        LINE_PUSH_ENDPOINT,
        headers=headers,
        json=payload,
        timeout=timeout,
    )
    if not resp.ok:
        logger.error("LINE Push API 回傳錯誤 (%d)：%s", resp.status_code, resp.text)
        resp.raise_for_status()

    logger.info("LINE Push 推播成功！本次發送 %d 個訊息物件（僅消耗 1 則推播額度）。", len(messages))
    return resp.json() if resp.content else {}
