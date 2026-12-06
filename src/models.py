"""共用的資料結構定義。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class NewsArticle:
    """從 RSS 抓取到的原始新聞資料。"""

    category: str  # "時事" | "動漫" | "娛樂"
    source_name: str
    title: str
    summary: str
    url: str


@dataclass
class VocabItem:
    """單句中的重點單字。"""

    word: str        # 漢字或片假名（例如：映画）
    hiragana: str    # 平假名讀音（例如：えいが）
    romaji: str      # 羅馬拼音（例如：eiga）
    meaning_zh: str  # 中文意思（例如：電影）


@dataclass
class LessonItem:
    """轉換成初學者友善格式的一則每日日文練習。"""

    index: int            # 1 ~ 10
    category: str         # "時事" | "動漫" | "娛樂"
    topic_zh: str         # 新聞主題簡述（繁體中文）
    kanji: str            # 含漢字的簡單日文句子
    hiragana: str         # 全平假名（附分詞空格，方便五十音初學者閱讀）
    romaji: str           # Hepburn 羅馬拼音
    translation_zh: str   # 繁體中文翻譯
    vocab: list[VocabItem] = field(default_factory=list)
    tip_zh: str = ""      # 給初學者的一句文法或發音小提示
    source_name: str = ""
    source_url: str = ""
    audio_rel_path: str = ""  # 例如：audio/2026-12-06/item_01.m4a

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LessonItem":
        vocab_list = [
            VocabItem(**v) if isinstance(v, dict) else v
            for v in data.get("vocab", [])
        ]
        return cls(
            index=int(data["index"]),
            category=str(data["category"]),
            topic_zh=str(data["topic_zh"]),
            kanji=str(data["kanji"]),
            hiragana=str(data["hiragana"]),
            romaji=str(data["romaji"]),
            translation_zh=str(data["translation_zh"]),
            vocab=vocab_list,
            tip_zh=str(data.get("tip_zh", "")),
            source_name=str(data.get("source_name", "")),
            source_url=str(data.get("source_url", "")),
            audio_rel_path=str(data.get("audio_rel_path", "")),
        )


@dataclass
class AudioTrack:
    """合併後的 LINE 語音朗讀檔資訊。"""

    label: str       # 例如："第 1～5 則語音朗讀"
    rel_path: str    # 例如："audio/2026-12-06/part1_1-5.m4a"
    duration_ms: int # 音檔長度（毫秒，LINE API 必填）

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AudioTrack":
        return cls(
            label=str(data["label"]),
            rel_path=str(data["rel_path"]),
            duration_ms=int(data["duration_ms"]),
        )


@dataclass
class DailyLessonPack:
    """每日完整教材包（供產生網頁與推播 LINE 使用）。"""

    date_str: str  # YYYY-MM-DD
    items: list[LessonItem]
    combined_tracks: list[AudioTrack] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date_str": self.date_str,
            "items": [item.to_dict() for item in self.items],
            "combined_tracks": [t.to_dict() for t in self.combined_tracks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DailyLessonPack":
        return cls(
            date_str=str(data["date_str"]),
            items=[LessonItem.from_dict(x) for x in data.get("items", [])],
            combined_tracks=[
                AudioTrack.from_dict(x) for x in data.get("combined_tracks", [])
            ],
        )
