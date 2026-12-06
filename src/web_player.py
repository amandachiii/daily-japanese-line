"""產生免費託管於 GitHub Pages 的手機友善日文練習網頁。

功能亮點：
- 支援單句點擊朗讀、單句循環跟讀、語速切換（0.75x / 0.85x / 1.0x）
- 支援「隱藏羅馬拼音 / 隱藏平假名」自我測驗模式，適合五十音初學者練習
- 自動產生 docs/index.html 歷史紀錄首頁，方便隨時回顧前幾天學過的句子
"""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import DAILY_PAGES_DIR, DOCS_DIR
from src.models import DailyLessonPack

logger = logging.getLogger(__name__)

CATEGORY_BADGE_STYLE: dict[str, tuple[str, str]] = {
    "時事": ("#1D4ED8", "#DBEAFE"),
    "動漫": ("#7C3AED", "#EDE9FE"),
    "娛樂": ("#DB2777", "#FCE7F3"),
}


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def build_daily_html(pack: DailyLessonPack) -> str:
    cards_html: list[str] = []
    for item in pack.items:
        fg, bg = CATEGORY_BADGE_STYLE.get(item.category, ("#334155", "#F1F5F9"))
        vocab_rows = []
        for v in item.vocab:
            vocab_rows.append(
                f"""<li>
                  <span class="v-word">{_esc(v.word)}</span>
                  <span class="v-hira hira-text">{_esc(v.hiragana)}</span>
                  <span class="v-roma roma-text">({_esc(v.romaji)})</span>
                  <span class="v-mean">{_esc(v.meaning_zh)}</span>
                </li>"""
            )
        vocab_html = "\n".join(vocab_rows)

        audio_block = ""
        if item.audio_rel_path:
            # daily/YYYY-MM-DD.html 相對路徑回上一層指向 audio/YYYY-MM-DD/...
            rel_src = f"../{item.audio_rel_path}"
            audio_block = f"""
            <div class="audio-row">
              <audio id="audio-{item.index}" preload="none" controls src="{_esc(rel_src)}"></audio>
              <button class="loop-btn" type="button" onclick="toggleLoop({item.index}, this)">🔁 單句循環：關</button>
            </div>"""

        source_link = ""
        if item.source_url:
            source_label = _esc(item.source_name or "原文新聞")
            source_link = (
                f'<a class="source-link" href="{_esc(item.source_url)}" '
                f'target="_blank" rel="noopener noreferrer">📰 原新聞（{source_label}）</a>'
            )

        tip_block = (
            f'<div class="tip">💡 <strong>初學小提示：</strong>{_esc(item.tip_zh)}</div>'
            if item.tip_zh
            else ""
        )

        cards_html.append(
            f"""<article class="card" id="item-{item.index}">
              <div class="card-head">
                <span class="badge" style="color:{fg};background:{bg};">{_esc(item.category)}</span>
                <span class="num">第 {item.index} / {len(pack.items)} 則</span>
              </div>
              <div class="topic">📌 {_esc(item.topic_zh)}</div>
              <div class="jp-kanji">{_esc(item.kanji)}</div>
              <div class="jp-hira hira-text">{_esc(item.hiragana)}</div>
              <div class="jp-roma roma-text">{_esc(item.romaji)}</div>
              <div class="zh-trans">💬 {_esc(item.translation_zh)}</div>
              {audio_block}
              <div class="vocab-box">
                <div class="vocab-title">重點單字</div>
                <ul class="vocab-list">{vocab_html}</ul>
              </div>
              {tip_block}
              <div class="card-foot">{source_link}</div>
            </article>"""
        )

    combined_html = ""
    if pack.combined_tracks:
        track_blocks = []
        for idx, track in enumerate(pack.combined_tracks, start=1):
            rel_src = f"../{track.rel_path}"
            track_blocks.append(
                f"""<div class="track-item">
                  <div class="track-label">🎧 {_esc(track.label)}</div>
                  <audio id="combined-{idx}" preload="none" controls src="{_esc(rel_src)}"></audio>
                </div>"""
            )
        combined_html = f"""
        <section class="combined-box">
          <h2>🎧 連續朗讀版（通勤跟聽）</h2>
          {"".join(track_blocks)}
        </section>"""

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>每日日文練習｜{_esc(pack.date_str)}</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #64748b;
      --border: #e2e8f0;
      --accent: #0f766e;
      --hira: #0369a1;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Noto Sans TC", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    .wrap {{
      max-width: 720px;
      margin: 0 auto;
      padding: 20px 14px 48px;
    }}
    header {{
      background: linear-gradient(135deg, #0f766e, #2563eb);
      color: #fff;
      padding: 22px 20px;
      border-radius: 18px;
      margin-bottom: 16px;
    }}
    header h1 {{ margin: 0 0 6px; font-size: 1.45rem; }}
    header p {{ margin: 0; opacity: 0.92; font-size: 0.94rem; }}
    .toolbar {{
      position: sticky;
      top: 0;
      z-index: 10;
      background: rgba(248, 250, 252, 0.94);
      backdrop-filter: blur(8px);
      padding: 10px 4px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      margin-bottom: 12px;
      border-bottom: 1px solid var(--border);
    }}
    .btn {{
      border: 1px solid #cbd5e1;
      background: #fff;
      color: var(--text);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 0.85rem;
      cursor: pointer;
    }}
    .btn.active {{
      background: #0f172a;
      color: #fff;
      border-color: #0f172a;
    }}
    .speed-group {{ display: flex; gap: 4px; align-items: center; margin-left: auto; font-size: 0.85rem; color: var(--muted); }}
    .combined-box {{
      background: #fff;
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px;
      margin-bottom: 16px;
    }}
    .combined-box h2 {{ margin: 0 0 10px; font-size: 1.05rem; }}
    .track-item {{ margin-bottom: 10px; }}
    .track-label {{ font-size: 0.9rem; font-weight: 600; margin-bottom: 4px; }}
    audio {{ width: 100%; height: 40px; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px;
      margin-bottom: 14px;
      box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
      scroll-margin-top: 72px;
    }}
    .card-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
    .badge {{ padding: 3px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 700; }}
    .num {{ font-size: 0.85rem; color: var(--muted); font-weight: 600; }}
    .topic {{ font-size: 0.88rem; color: var(--muted); margin-bottom: 10px; }}
    .jp-kanji {{ font-size: 1.32rem; font-weight: 700; margin-bottom: 6px; }}
    .jp-hira {{ font-size: 1.08rem; color: var(--hira); margin-bottom: 4px; }}
    .jp-roma {{ font-size: 0.92rem; color: var(--muted); margin-bottom: 10px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .zh-trans {{ font-size: 1rem; font-weight: 600; background: #f1f5f9; padding: 8px 12px; border-radius: 10px; margin-bottom: 12px; }}
    .audio-row {{ display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }}
    .loop-btn {{
      align-self: flex-start;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      border-radius: 8px;
      padding: 4px 10px;
      font-size: 0.82rem;
      cursor: pointer;
    }}
    .loop-btn.on {{ background: #dcfce7; border-color: #16a34a; color: #166534; font-weight: 600; }}
    .vocab-box {{ border-top: 1px dashed var(--border); padding-top: 10px; margin-top: 8px; }}
    .vocab-title {{ font-size: 0.84rem; color: var(--muted); font-weight: 700; margin-bottom: 6px; }}
    .vocab-list {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 6px; }}
    .vocab-list li {{ font-size: 0.93rem; display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }}
    .v-word {{ font-weight: 700; }}
    .v-hira {{ color: var(--hira); }}
    .v-roma {{ color: var(--muted); font-size: 0.85rem; }}
    .v-mean {{ color: #334155; }}
    .tip {{ margin-top: 10px; font-size: 0.88rem; background: #fefce8; border-left: 3px solid #eab308; padding: 8px 10px; border-radius: 6px; }}
    .card-foot {{ margin-top: 10px; text-align: right; }}
    .source-link {{ font-size: 0.84rem; color: #2563eb; text-decoration: none; }}
    .hide-roma .roma-text {{ display: none; }}
    .hide-hira .hira-text {{ display: none; }}
    footer {{ text-align: center; margin-top: 24px; font-size: 0.85rem; color: var(--muted); }}
    footer a {{ color: #2563eb; text-decoration: none; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>🇯🇵 每日日文練習｜{_esc(pack.date_str)}</h1>
      <p>初學者專屬・漢字＋平假名＋羅馬拼音＋慢速語音跟讀（共 {len(pack.items)} 則）</p>
    </header>

    <div class="toolbar">
      <button class="btn" type="button" onclick="toggleClass('hide-roma', this)">🙈 隱藏羅馬拼音</button>
      <button class="btn" type="button" onclick="toggleClass('hide-hira', this)">🙈 隱藏平假名</button>
      <div class="speed-group">
        <span>語速：</span>
        <button class="btn" type="button" onclick="setSpeed(0.75, this)">0.75x</button>
        <button class="btn active" type="button" onclick="setSpeed(1.0, this)">原速</button>
        <button class="btn" type="button" onclick="setSpeed(1.15, this)">1.15x</button>
      </div>
    </div>

    {combined_html}

    <main>
      {"".join(cards_html)}
    </main>

    <footer>
      <a href="../index.html">← 查看最近幾天的練習紀錄</a>
    </footer>
  </div>

  <script>
    function toggleClass(cls, btn) {{
      document.body.classList.toggle(cls);
      btn.classList.toggle('active');
    }}
    function setSpeed(rate, btn) {{
      document.querySelectorAll('audio').forEach(a => {{ a.playbackRate = rate; }});
      document.querySelectorAll('.speed-group .btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }}
    function toggleLoop(idx, btn) {{
      const audio = document.getElementById('audio-' + idx);
      if (!audio) return;
      audio.loop = !audio.loop;
      btn.classList.toggle('on', audio.loop);
      btn.textContent = audio.loop ? '🔁 單句循環：開' : '🔁 單句循環：關';
    }}
    // 播放新音檔時自動暫停其他音檔
    document.querySelectorAll('audio').forEach(player => {{
      player.addEventListener('play', () => {{
        document.querySelectorAll('audio').forEach(other => {{
          if (other !== player) other.pause();
        }});
      }});
    }});
  </script>
</body>
</html>
"""


def _build_index_html(available_dates: list[str]) -> str:
    links = "\n".join(
        f'<li><a href="daily/{d}.html">📅 {d} 每日 10 則日文練習</a></li>'
        for d in available_dates
    )
    latest_cta = (
        f'<a class="cta" href="daily/{available_dates[0]}.html">▶ 打開最新一期（{available_dates[0]}）</a>'
        if available_dates
        else "<p>尚無每日教材紀錄。</p>"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>每日日文練習紀錄</title>
  <style>
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Noto Sans TC", sans-serif;
      background: #f8fafc;
      color: #0f172a;
    }}
    .wrap {{ max-width: 640px; margin: 0 auto; padding: 28px 16px; }}
    h1 {{ margin-top: 0; }}
    .cta {{
      display: inline-block;
      background: #0f766e;
      color: #fff;
      text-decoration: none;
      padding: 12px 18px;
      border-radius: 12px;
      font-weight: 700;
      margin: 12px 0 24px;
    }}
    ul {{ list-style: none; padding: 0; display: grid; gap: 10px; }}
    li a {{
      display: block;
      background: #fff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 14px 16px;
      color: #0f172a;
      text-decoration: none;
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>🇯🇵 每日日文練習（LINE 推播存檔）</h1>
    <p>彙整每天的時事、動漫與娛樂初學者短句與語音朗讀。</p>
    {latest_cta}
    <h2>最近練習紀錄</h2>
    <ul>{links}</ul>
  </div>
</body>
</html>
"""


def write_web_pages(
    pack: DailyLessonPack,
    docs_dir: Path = DOCS_DIR,
    daily_dir: Path = DAILY_PAGES_DIR,
    keep_days: int = 7,
) -> Path:
    """輸出當日練習網頁與首頁索引，並清除過期頁面。"""
    daily_dir.mkdir(parents=True, exist_ok=True)
    # 避免 GitHub Pages 套用 Jekyll 處理靜態檔
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    daily_path = daily_dir / f"{pack.date_str}.html"
    daily_path.write_text(build_daily_html(pack), encoding="utf-8")

    # 清除過期網頁
    cutoff = (
        datetime.now(timezone(timedelta(hours=8))) - timedelta(days=keep_days)
    ).strftime("%Y-%m-%d")
    for html_file in sorted(daily_dir.glob("*.html")):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", html_file.stem) and html_file.stem < cutoff:
            html_file.unlink()
            logger.info("已清除過期練習網頁：%s", html_file.name)

    available_dates = sorted(
        (p.stem for p in daily_dir.glob("*.html") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)),
        reverse=True,
    )
    (docs_dir / "index.html").write_text(_build_index_html(available_dates), encoding="utf-8")
    logger.info("已產生練習網頁：%s", daily_path)
    return daily_path
