"""驗證每日日文 LINE 推播核心邏輯與 LINE API 規格限制。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.audio_generator import cleanup_old_audio
from src.lesson_generator import get_sample_lessons
from src.line_sender import build_push_messages
from src.models import AudioTrack, DailyLessonPack
from src.web_player import build_daily_html, write_web_pages


class TestDailyJapanesePipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.items = get_sample_lessons(count=10)
        for item in self.items:
            item.audio_rel_path = f"audio/2026-12-06/item_{item.index:02d}.m4a"
        self.pack = DailyLessonPack(
            date_str="2026-12-06",
            items=self.items,
            combined_tracks=[
                AudioTrack("第 1～5 則語音朗讀", "audio/2026-12-06/part1_1-5.m4a", 34200),
                AudioTrack("第 6～10 則語音朗讀", "audio/2026-12-06/part2_6-10.m4a", 36800),
            ],
        )

    def test_sample_lessons_have_required_fields(self) -> None:
        self.assertEqual(len(self.items), 10)
        categories = {item.category for item in self.items}
        self.assertEqual(categories, {"時事", "動漫", "娛樂"})
        for item in self.items:
            self.assertTrue(item.kanji)
            self.assertTrue(item.hiragana)
            self.assertTrue(item.romaji)
            self.assertTrue(item.translation_zh)
            self.assertGreaterEqual(len(item.vocab), 2)

    def test_line_push_messages_respect_api_limits(self) -> None:
        messages = build_push_messages(
            self.pack,
            site_base_url="https://example.github.io/daily-japanese-line",
        )
        # 1 Flex Carousel + 1 導覽文字 + 2 Audio = 4 個物件（<= 5 上限，單次推播僅扣 1 額度）
        self.assertEqual(len(messages), 4)
        self.assertLessEqual(len(messages), 5)

        flex = messages[0]
        self.assertEqual(flex["type"], "flex")
        self.assertLessEqual(len(flex["altText"]), 400)
        bubbles = flex["contents"]["contents"]
        self.assertEqual(len(bubbles), 10)
        self.assertLessEqual(len(bubbles), 12)

        # 驗證每個按鈕 URL 合法、label 不超過 40 字元
        for bubble in bubbles:
            for btn in bubble["footer"]["contents"]:
                action = btn["action"]
                self.assertEqual(action["type"], "uri")
                self.assertTrue(action["uri"].startswith("https://"))
                self.assertLessEqual(len(action["label"]), 40)

        # 驗證 2 個原生 LINE 語音物件格式
        audio_msgs = [m for m in messages if m["type"] == "audio"]
        self.assertEqual(len(audio_msgs), 2)
        for audio in audio_msgs:
            self.assertTrue(audio["originalContentUrl"].startswith("https://"))
            self.assertTrue(audio["originalContentUrl"].endswith(".m4a"))
            self.assertGreaterEqual(audio["duration"], 1000)

    def test_line_push_without_https_site_omits_audio(self) -> None:
        messages = build_push_messages(self.pack, site_base_url="")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["type"], "flex")

    def test_web_player_generation_and_cleanup(self) -> None:
        html_str = build_daily_html(self.pack)
        self.assertIn("2026-12-06", html_str)
        self.assertIn("隱藏羅馬拼音", html_str)
        self.assertIn("part1_1-5.m4a", html_str)
        self.assertIn("item_10.m4a", html_str)

        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            daily_dir = docs_dir / "daily"
            daily_dir.mkdir(parents=True)
            # 模擬一個非常舊的日期網頁應被自動清除
            old_page = daily_dir / "2020-01-01.html"
            old_page.write_text("old", encoding="utf-8")

            written = write_web_pages(
                self.pack,
                docs_dir=docs_dir,
                daily_dir=daily_dir,
                keep_days=7,
            )
            self.assertTrue(written.exists())
            self.assertTrue((docs_dir / "index.html").exists())
            self.assertTrue((docs_dir / ".nojekyll").exists())
            self.assertFalse(old_page.exists())

    def test_cleanup_old_audio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audio_root = Path(tmp)
            old_dir = audio_root / "2020-01-01"
            old_dir.mkdir()
            (old_dir / "item_01.m4a").write_bytes(b"fake")

            new_dir = audio_root / "2099-12-31"
            new_dir.mkdir()
            (new_dir / "item_01.m4a").write_bytes(b"fake")

            removed = cleanup_old_audio(audio_root=audio_root, keep_days=7)
            self.assertEqual(removed, ["2020-01-01"])
            self.assertFalse(old_dir.exists())
            self.assertTrue(new_dir.exists())

    def test_pack_json_roundtrip(self) -> None:
        raw = json.dumps(self.pack.to_dict(), ensure_ascii=False)
        restored = DailyLessonPack.from_dict(json.loads(raw))
        self.assertEqual(restored.date_str, self.pack.date_str)
        self.assertEqual(len(restored.items), 10)
        self.assertEqual(len(restored.combined_tracks), 2)


if __name__ == "__main__":
    unittest.main()
