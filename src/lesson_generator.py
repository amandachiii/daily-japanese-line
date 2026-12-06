"""使用 Gemini API 將日本新聞改寫成適合初學者的日文練習教材。"""

from __future__ import annotations

import json
import logging
from typing import Any

from config import CATEGORY_QUOTA
from src.models import LessonItem, NewsArticle, VocabItem

logger = logging.getLogger(__name__)


LESSON_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "lessons": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "category": {"type": "STRING", "enum": ["時事", "動漫", "娛樂"]},
                    "topic_zh": {"type": "STRING"},
                    "kanji": {"type": "STRING"},
                    "hiragana": {"type": "STRING"},
                    "romaji": {"type": "STRING"},
                    "translation_zh": {"type": "STRING"},
                    "tip_zh": {"type": "STRING"},
                    "source_name": {"type": "STRING"},
                    "source_url": {"type": "STRING"},
                    "vocab": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "word": {"type": "STRING"},
                                "hiragana": {"type": "STRING"},
                                "romaji": {"type": "STRING"},
                                "meaning_zh": {"type": "STRING"},
                            },
                            "required": ["word", "hiragana", "romaji", "meaning_zh"],
                        },
                    },
                },
                "required": [
                    "category",
                    "topic_zh",
                    "kanji",
                    "hiragana",
                    "romaji",
                    "translation_zh",
                    "tip_zh",
                    "source_name",
                    "source_url",
                    "vocab",
                ],
            },
        }
    },
    "required": ["lessons"],
}


def _build_prompt(
    candidates: dict[str, list[NewsArticle]],
    daily_count: int,
) -> str:
    # 依據設定調整各分類配額，確保總數等於 daily_count
    quota = dict(CATEGORY_QUOTA)
    if daily_count != sum(quota.values()):
        base = daily_count // 3
        rem = daily_count % 3
        quota = {
            "時事": base + (1 if rem > 0 else 0),
            "動漫": base + (1 if rem > 1 else 0),
            "娛樂": base,
        }

    news_blocks: list[str] = []
    for category, articles in candidates.items():
        news_blocks.append(f"### 分類：{category}（請挑選 {quota.get(category, 0)} 則）")
        for idx, art in enumerate(articles, start=1):
            news_blocks.append(
                f"{idx}. 來源：{art.source_name}\n"
                f"   標題：{art.title}\n"
                f"   摘要：{art.summary}\n"
                f"   連結：{art.url}"
            )
    news_text = "\n".join(news_blocks)

    return f"""你是一位嚴謹、專業且擅長教台灣人的日文初學者家教。請從下方最新的日本新聞中，一共挑選出 {daily_count} 則有趣且正向（避免血腥或沉重社會案件）的新聞，改寫成「適合日文初學者（剛學完五十音、正在學簡單日常會話 / N5 程度）」的每日日文短句教材。

【嚴格規則】
1. 總共必須輸出剛好 {daily_count} 則（時事 {quota['時事']} 則、動漫 {quota['動漫']} 則、娛樂 {quota['娛樂']} 則；若某分類新聞不足，可由其他分類補足至 {daily_count} 則）。
2. 每則日文句子必須**自然道地、文法完全正確**，長度控制在 **12～24 個日文字**左右，優先使用禮貌體（〜です／〜ます）。絕對不可硬湊不自然的詞（例如名詞修飾名詞用「の」，不要亂加「な」）。
3. 三行日文欄位必須明確區分、絕不可重複：
   - `topic_zh`：用 10～20 個台灣繁體中文字概述這則真實新聞。
   - `kanji`：**必須是正常、標準的日文寫法（包含常用漢字與外來語片假名，句中不加空格）**。絕對不可把整句寫成全平假名，也不可跟 `hiragana` 欄位相同！
   - `hiragana`：把 `kanji` 整句**逐字精準轉換成全平假名**（片假名也轉成平假名方便對照讀音；促音「っ」、長音、拗音絕對不可漏寫，例如「発表」必須是「はっぴょう」），並在片語之間加上半形空格方便斷句。助詞維持寫「は」「へ」「を」。
   - `romaji`：**必須逐字精準對應 `hiragana` 的讀音**（Hepburn 羅馬拼音：助詞 は→wa、を→o、へ→e；促音雙寫子音如 happyou；不可擅自改變原句的動詞變化），開頭大寫。
   - `translation_zh`：自然通順的台灣繁體中文翻譯。
   - `vocab`：挑出這句中 **2～3 個**最實用的單字（`word` 必須用正常漢字或片假名，含正確 `hiragana`、`romaji`、`meaning_zh`）。
   - `tip_zh`：一句 25 字內的親切小提示（解釋助詞、句型或發音重點）。
   - `source_name` 與 `source_url`：必須原封不動使用下方候選新聞的來源與連結，不可編造網址。

【正確格式範例】
- `kanji`: "来月から新しいシリーズのグッズが販売されます。"
- `hiragana`: "らいげつから あたらしい しりーずの ぐっずが はんばいされます。"
- `romaji`: "Raigetsu kara atarashii shiriizu no guzzu ga hanbai saremasu."
- `kanji`: "有名なモデルが初めての出産を発表しました。"
- `hiragana`: "ゆうめいな もでるが はじめての しゅっさんを はっぴょうしました。"
- `romaji`: "Yuumei na moderu ga hajimete no shussan o happyou shimashita."

4. 所有中文說明一律使用**台灣繁體中文**。

以下是今日的候選日本新聞：
{news_text}
"""


def generate_lessons_with_gemini(
    candidates: dict[str, list[NewsArticle]],
    api_key: str,
    model_name: str = "gemini-3.5-flash-lite",
    daily_count: int = 10,
) -> list[LessonItem]:
    """呼叫 Gemini API 產生結構化的每日 10 則初學者日文教材。"""
    if not api_key:
        raise ValueError("尚未設定 GEMINI_API_KEY，無法呼叫 Gemini API。")

    total_candidates = sum(len(v) for v in candidates.values())
    if total_candidates == 0:
        raise RuntimeError("所有 RSS 來源皆未取得任何新文章，請檢查網路或歷史去重紀錄。")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = _build_prompt(candidates, daily_count=daily_count)

    logger.info("呼叫 Gemini (%s) 生成 %d 則初學者日文教材...", model_name, daily_count)
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=LESSON_RESPONSE_SCHEMA,
            temperature=0.2,
        ),
    )

    raw_text = response.text or ""
    payload = json.loads(raw_text)
    raw_lessons = payload.get("lessons", [])

    items: list[LessonItem] = []
    for idx, entry in enumerate(raw_lessons[:daily_count], start=1):
        vocab_items = [
            VocabItem(
                word=str(v["word"]).strip(),
                hiragana=str(v["hiragana"]).strip(),
                romaji=str(v["romaji"]).strip(),
                meaning_zh=str(v["meaning_zh"]).strip(),
            )
            for v in entry.get("vocab", [])[:3]
        ]
        items.append(
            LessonItem(
                index=idx,
                category=str(entry.get("category", "時事")).strip(),
                topic_zh=str(entry.get("topic_zh", "")).strip(),
                kanji=str(entry.get("kanji", "")).strip(),
                hiragana=str(entry.get("hiragana", "")).strip(),
                romaji=str(entry.get("romaji", "")).strip(),
                translation_zh=str(entry.get("translation_zh", "")).strip(),
                vocab=vocab_items,
                tip_zh=str(entry.get("tip_zh", "")).strip(),
                source_name=str(entry.get("source_name", "")).strip(),
                source_url=str(entry.get("source_url", "")).strip(),
            )
        )

    logger.info("成功生成 %d 則日文教材。", len(items))
    return items


def get_sample_lessons(count: int = 10) -> list[LessonItem]:
    """內建 10 則初學者範例教材，供離線預覽與測試使用。"""
    samples = [
        LessonItem(
            index=1,
            category="時事",
            topic_zh="東京週末氣溫轉涼，賞楓人潮增加",
            kanji="きょうの 東京は すこし さむいです。",
            hiragana="きょうの とうきょうは すこし さむいです。",
            romaji="Kyou no Toukyou wa sukoshi samui desu.",
            translation_zh="今天的東京有點冷。",
            vocab=[
                VocabItem("今日", "きょう", "kyou", "今天"),
                VocabItem("少し", "すこし", "sukoshi", "一點點"),
                VocabItem("寒い", "さむい", "samui", "寒冷的"),
            ],
            tip_zh="助詞「は」唸作 wa，用來標示句子的主題。",
            source_name="NHK 主要ニュース",
            source_url="https://www3.nhk.or.jp/news/",
        ),
        LessonItem(
            index=2,
            category="時事",
            topic_zh="日本各地冬季點燈活動陸續登場",
            kanji="きれいな 光が 夜に かがやきます。",
            hiragana="きれいな ひかりが よるに かがやきます。",
            romaji="Kirei na hikari ga yoru ni kagayakimasu.",
            translation_zh="美麗的燈光在夜晚閃耀。",
            vocab=[
                VocabItem("綺麗", "きれい", "kirei", "美麗的"),
                VocabItem("光", "ひかり", "hikari", "光、燈光"),
                VocabItem("夜", "よる", "yoru", "夜晚"),
            ],
            tip_zh="「きれい」雖然結尾是い，但是 な 形容詞，接名詞要加 な！",
            source_name="NHK 社会",
            source_url="https://www3.nhk.or.jp/news/",
        ),
        LessonItem(
            index=3,
            category="時事",
            topic_zh="便利商店推出冬季限定熱飲新品",
            kanji="あたたかい お茶を 飲みます。",
            hiragana="あたたかい おちゃを のみます。",
            romaji="Atatakai ocha wo nomimasu.",
            translation_zh="喝溫熱的茶。",
            vocab=[
                VocabItem("温かい", "あたたかい", "atatakai", "溫暖的"),
                VocabItem("お茶", "おちゃ", "ocha", "茶"),
                VocabItem("飲みます", "のみます", "nomimasu", "喝（禮貌體）"),
            ],
            tip_zh="動作的受詞後面放助詞「を」（唸作 o）。",
            source_name="NHK 科学・文化",
            source_url="https://www3.nhk.or.jp/news/",
        ),
        LessonItem(
            index=4,
            category="動漫",
            topic_zh="人氣動漫宣布製作全新劇場版電影",
            kanji="人気アニメの 映画が 来月 始まります。",
            hiragana="にんき あにめの えいがが らいげつ はじまります。",
            romaji="Ninki anime no eiga ga raigetsu hajimarimasu.",
            translation_zh="人氣動漫的電影下個月要開始上映了。",
            vocab=[
                VocabItem("人気", "にんき", "ninki", "人氣"),
                VocabItem("映画", "えいが", "eiga", "電影"),
                VocabItem("来月", "らいげつ", "raigetsu", "下個月"),
            ],
            tip_zh="「〜の〜」相當於中文的「〜的〜」，超常用！",
            source_name="コミックナタリー",
            source_url="https://natalie.mu/comic",
        ),
        LessonItem(
            index=5,
            category="動漫",
            topic_zh="經典漫畫最新單行本本週發售",
            kanji="あたらしい マンガを 買いたいです。",
            hiragana="あたらしい まんがを かいたいです。",
            romaji="Atarashii manga wo kaitai desu.",
            translation_zh="我想買新的漫畫。",
            vocab=[
                VocabItem("新しい", "あたらしい", "atarashii", "新的"),
                VocabItem("漫画", "まんが", "manga", "漫畫"),
                VocabItem("買いたい", "かいたい", "kaitai", "想買"),
            ],
            tip_zh="動詞ます形去掉ます加上「たいです」表示「想要做〜」。",
            source_name="コミックナタリー",
            source_url="https://natalie.mu/comic",
        ),
        LessonItem(
            index=6,
            category="動漫",
            topic_zh="人氣聲優分享配音幕後花絮",
            kanji="この キャラクターの 声が 好きです。",
            hiragana="この きゃらくたーの こえが すきです。",
            romaji="Kono kyarakutaa no koe ga suki desu.",
            translation_zh="我喜歡這個角色的聲音。",
            vocab=[
                VocabItem("この", "この", "kono", "這個"),
                VocabItem("声", "こえ", "koe", "聲音"),
                VocabItem("好き", "すき", "suki", "喜歡"),
            ],
            tip_zh="表達喜歡的事物時，對象後面通常搭配助詞「が」+ 好きです。",
            source_name="アニメ！アニメ！",
            source_url="https://animeanime.jp/",
        ),
        LessonItem(
            index=7,
            category="動漫",
            topic_zh="動漫主題咖啡廳期間限定開幕",
            kanji="友だちと カフェへ 行きます。",
            hiragana="ともだちと かふぇへ いきます。",
            romaji="Tomodachi to kafe e ikimasu.",
            translation_zh="要和朋友一起去咖啡廳。",
            vocab=[
                VocabItem("友だち", "ともだち", "tomodachi", "朋友"),
                VocabItem("カフェ", "かふぇ", "kafe", "咖啡廳"),
                VocabItem("行きます", "いきます", "ikimasu", "去（禮貌體）"),
            ],
            tip_zh="表示方向「去哪裡」時，助詞「へ」要唸作 e！",
            source_name="アニメ！アニメ！",
            source_url="https://animeanime.jp/",
        ),
        LessonItem(
            index=8,
            category="娛樂",
            topic_zh="日本當紅樂團公布亞洲巡迴演唱會",
            kanji="らいねん 日本で コンサートが あります。",
            hiragana="らいねん にほんで こんさーとが あります。",
            romaji="Rainen Nihon de konsaato ga arimasu.",
            translation_zh="明年在日本有演唱會。",
            vocab=[
                VocabItem("来年", "らいねん", "rainen", "明年"),
                VocabItem("日本", "にほん", "Nihon", "日本"),
                VocabItem("コンサート", "こんさーと", "konsaato", "演唱會"),
            ],
            tip_zh="「〜があります」可以表示「有某個活動舉行」。",
            source_name="音楽ナタリー",
            source_url="https://natalie.mu/music",
        ),
        LessonItem(
            index=9,
            category="娛樂",
            topic_zh="人氣歌手發表全新單曲 MV",
            kanji="まいにち この 歌を 聞きます。",
            hiragana="まいにち この うたを ききます。",
            romaji="Mainichi kono uta wo kikimasu.",
            translation_zh="我每天都聽這首歌。",
            vocab=[
                VocabItem("毎日", "まいにち", "mainichi", "每天"),
                VocabItem("歌", "うた", "uta", "歌曲"),
                VocabItem("聞きます", "ききます", "kikimasu", "聽（禮貌體）"),
            ],
            tip_zh="「聞きます」既可以表示「聽音樂」，也可以表示「詢問」。",
            source_name="音楽ナタリー",
            source_url="https://natalie.mu/music",
        ),
        LessonItem(
            index=10,
            category="娛樂",
            topic_zh="週末院線新片票房奪冠引發話題",
            kanji="しゅうまつに 映画を 見ましょう。",
            hiragana="しゅうまつに えいがを みましょう。",
            romaji="Shuumatsu ni eiga wo mimashou.",
            translation_zh="週末一起去看電影吧！",
            vocab=[
                VocabItem("週末", "しゅうまつ", "shuumatsu", "週末"),
                VocabItem("見ます", "みます", "mimasu", "看"),
                VocabItem("〜ましょう", "ましょう", "mashou", "一起〜吧"),
            ],
            tip_zh="把「〜ます」改成「〜ましょう」，就是親切的「一起〜吧」！",
            source_name="映画ナタリー",
            source_url="https://natalie.mu/eiga",
        ),
    ]
    return samples[:count]
