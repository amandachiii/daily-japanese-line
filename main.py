"""每日日文練習推播主程式。

常用執行方式：
1. 本機離線預覽（免 API Key，產生範例網頁與 LINE JSON）：
   python3 main.py --sample --skip-audio --dry-run

2. 本機完整試跑（抓真實新聞 + Gemini + 語音 + 網頁，但不真的推 LINE）：
   python3 main.py --dry-run

3. GitHub Actions 兩段式流程（避免音檔 404 競態）：
   python3 main.py --generate-only   # 產生教材、音檔與 docs 網頁，先 commit 部署 GitHub Pages
   python3 main.py --send-only --wait-pages  # 確認音檔上線後再推播 LINE

4. 一次跑完全程並推播：
   python3 main.py
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import AUDIO_DIR, DATA_DIR, PENDING_PUSH_FILE, Settings
from src.audio_generator import cleanup_old_audio, generate_daily_audio
from src.lesson_generator import generate_lessons_with_gemini, get_sample_lessons
from src.line_sender import build_push_messages, send_line_push, wait_for_urls_ready
from src.models import DailyLessonPack
from src.rss_fetcher import fetch_candidate_news, save_sent_history
from src.web_player import write_web_pages

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("daily_japanese")

TAIPEI_TZ = timezone(timedelta(hours=8))


def get_today_str() -> str:
    return datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d")


def run_generate(
    settings: Settings,
    use_sample: bool = False,
    skip_audio: bool = False,
) -> DailyLessonPack:
    date_str = get_today_str()
    logger.info("=== 開始製作 %s 每日日文練習（共 %d 則）===", date_str, settings.daily_count)

    if use_sample:
        logger.info("使用內建範例教材模式（--sample）")
        items = get_sample_lessons(count=settings.daily_count)
    else:
        candidates = fetch_candidate_news(per_category_limit=12)
        items = generate_lessons_with_gemini(
            candidates=candidates,
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
            daily_count=settings.daily_count,
        )

    combined_tracks = []
    if not skip_audio:
        combined_tracks = generate_daily_audio(
            items=items,
            date_str=date_str,
            audio_root=AUDIO_DIR,
            voice=settings.tts_voice,
            rate=settings.tts_rate,
        )
        cleanup_old_audio(audio_root=AUDIO_DIR, keep_days=settings.keep_days)
    else:
        logger.info("已略過語音生成（--skip-audio）")

    pack = DailyLessonPack(
        date_str=date_str,
        items=items,
        combined_tracks=combined_tracks,
    )

    write_web_pages(pack=pack, keep_days=settings.keep_days)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PENDING_PUSH_FILE.write_text(
        json.dumps(pack.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("已暫存今日教材包至：%s", PENDING_PUSH_FILE)

    if not use_sample:
        save_sent_history(
            sent_urls=[item.source_url for item in items],
            date_str=date_str,
        )

    return pack


def run_send(
    settings: Settings,
    pack: DailyLessonPack,
    dry_run: bool = False,
    wait_pages: bool = False,
) -> None:
    messages = build_push_messages(pack=pack, site_base_url=settings.site_base_url)

    preview_path = DATA_DIR / "last_line_payload.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    preview_path.write_text(
        json.dumps(messages, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("已將 LINE 推播內容預覽存至：%s", preview_path)

    if dry_run:
        logger.info("Dry-run 模式：不實際呼叫 LINE API。")
        return

    if wait_pages and settings.site_base_url.startswith("https://") and pack.combined_tracks:
        audio_urls = [
            f"{settings.site_base_url}/{t.rel_path.lstrip('/')}"
            for t in pack.combined_tracks
        ]
        wait_for_urls_ready(audio_urls, timeout_seconds=120, interval=6)

    send_line_push(
        channel_access_token=settings.line_channel_access_token,
        user_id=settings.line_user_id,
        messages=messages,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="每日日文練習 LINE 推播工具")
    parser.add_argument("--sample", action="store_true", help="使用內建 10 則初學者範例教材（免抓新聞與 Gemini）")
    parser.add_argument("--skip-audio", action="store_true", help="略過語音生成，僅產出文字與網頁")
    parser.add_argument("--dry-run", action="store_true", help="僅產生檔案與預覽 JSON，不發送 LINE 推播")
    parser.add_argument("--generate-only", action="store_true", help="僅產生教材、音檔與網頁（不推播）")
    parser.add_argument("--send-only", action="store_true", help="讀取上次產生的 pending_push.json 並推播到 LINE")
    parser.add_argument("--wait-pages", action="store_true", help="推播前先輪詢確認 GitHub Pages 音檔已上線")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = Settings.from_env()

    if args.send_only:
        if not PENDING_PUSH_FILE.exists():
            raise FileNotFoundError(f"找不到待推播教材檔：{PENDING_PUSH_FILE}")
        pack = DailyLessonPack.from_dict(
            json.loads(PENDING_PUSH_FILE.read_text(encoding="utf-8"))
        )
        run_send(
            settings=settings,
            pack=pack,
            dry_run=args.dry_run,
            wait_pages=args.wait_pages,
        )
        return

    pack = run_generate(
        settings=settings,
        use_sample=args.sample,
        skip_audio=args.skip_audio,
    )

    if args.generate_only:
        logger.info("已完成教材、音檔與網頁生成（--generate-only）。")
        return

    run_send(
        settings=settings,
        pack=pack,
        dry_run=args.dry_run,
        wait_pages=args.wait_pages,
    )


if __name__ == "__main__":
    main()
