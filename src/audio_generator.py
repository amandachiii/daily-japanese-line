"""使用免費 Microsoft Edge Neural TTS 產生日文語音朗讀 (.m4a)。

輸出包含：
1. 每則句子的獨立音檔（item_01.m4a ~ item_10.m4a），供網頁版單句重聽與慢速跟讀。
2. 兩段合併音檔（part1_1-5.m4a、part2_6-10.m4a），附帶「1番、2番…」報號與停頓，
   確保每段在 60 秒內，可直接透過 LINE Audio Message 在聊天室內原生播放。
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import AUDIO_DIR
from src.models import AudioTrack, LessonItem

logger = logging.getLogger(__name__)

JAPANESE_NUMBER_CUES: dict[int, str] = {
    1: "いちばん。",
    2: "にばん。",
    3: "さんばん。",
    4: "よんばん。",
    5: "ごばん。",
    6: "ろくばん。",
    7: "ななばん。",
    8: "はちばん。",
    9: "きゅうばん。",
    10: "じゅうばん。",
    11: "じゅういちばん。",
    12: "じゅうにばん。",
}


async def _synthesize_mp3(text: str, output_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(output_mp3))


def _has_cmd(name: str) -> bool:
    return shutil.which(name) is not None


def _convert_mp3_to_m4a(src_mp3: Path, dst_m4a: Path) -> None:
    """將 MP3 轉檔為 LINE 相容的 M4A (AAC)。優先用 ffmpeg，macOS 可降級用 afconvert。"""
    dst_m4a.parent.mkdir(parents=True, exist_ok=True)
    if _has_cmd("ffmpeg"):
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src_mp3),
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-ar",
                "44100",
                "-ac",
                "1",
                "-movflags",
                "+faststart",
                str(dst_m4a),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return

    if _has_cmd("afconvert"):
        subprocess.run(
            [
                "afconvert",
                "-f",
                "m4af",
                "-d",
                "aac",
                "-b",
                "96000",
                str(src_mp3),
                str(dst_m4a),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return

    raise RuntimeError("找不到 ffmpeg 或 afconvert，無法將語音轉成 LINE 所需的 .m4a 格式。")


def get_audio_duration_ms(audio_path: Path) -> int:
    """取得音檔毫秒長度（LINE Audio Message 必填欄位）。"""
    if _has_cmd("ffprobe"):
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        seconds = float(result.stdout.strip())
        return max(1000, int(round(seconds * 1000)))

    if _has_cmd("afinfo"):
        result = subprocess.run(
            ["afinfo", str(audio_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        match = re.search(r"estimated duration:\s*([0-9.]+)\s*sec", result.stdout)
        if match:
            seconds = float(match.group(1))
            return max(1000, int(round(seconds * 1000)))

    # 最後保底估算（96kbps mono ≈ 12KB/sec）
    est_seconds = max(3.0, audio_path.stat().st_size / 12000.0)
    return int(round(est_seconds * 1000))


def _concat_m4a_with_silence(
    segment_files: list[Path],
    output_m4a: Path,
    gap_seconds: float = 0.85,
) -> None:
    """使用 ffmpeg 將多段音檔串接並插入自然停頓，輸出為 LINE M4A。"""
    output_m4a.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        silence_file = Path(tmp) / "silence.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=mono",
                "-t",
                str(gap_seconds),
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                str(silence_file),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 使用 filter_complex 重新編碼串接，確保所有播放器的時間軸精準一致
        inputs: list[str] = []
        filter_parts: list[str] = []
        input_idx = 0
        for i, seg in enumerate(segment_files):
            inputs.extend(["-i", str(seg)])
            filter_parts.append(f"[{input_idx}:a]")
            input_idx += 1
            if i < len(segment_files) - 1:
                inputs.extend(["-i", str(silence_file)])
                filter_parts.append(f"[{input_idx}:a]")
                input_idx += 1

        filter_expr = "".join(filter_parts) + f"concat=n={input_idx}:v=0:a=1[out]"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                *inputs,
                "-filter_complex",
                filter_expr,
                "-map",
                "[out]",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-ar",
                "44100",
                "-ac",
                "1",
                "-movflags",
                "+faststart",
                str(output_m4a),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


async def _generate_all_async(
    items: list[LessonItem],
    date_str: str,
    audio_root: Path,
    voice: str,
    rate: str,
) -> list[AudioTrack]:
    day_dir = audio_root / date_str
    day_dir.mkdir(parents=True, exist_ok=True)

    use_ffmpeg = _has_cmd("ffmpeg")
    per_item_m4a: list[Path] = []

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)

        # 1. 為每則句子產生獨立的 .m4a 音檔
        for item in items:
            filename = f"item_{item.index:02d}.m4a"
            dst_m4a = day_dir / filename
            tmp_mp3 = tmp_dir / f"item_{item.index:02d}.mp3"

            # 使用含漢字原句給 Edge Neural TTS 唸，自然度與重音最準確
            await _synthesize_mp3(item.kanji, tmp_mp3, voice=voice, rate=rate)
            _convert_mp3_to_m4a(tmp_mp3, dst_m4a)

            item.audio_rel_path = f"audio/{date_str}/{filename}"
            per_item_m4a.append(dst_m4a)

        # 2. 將 10 則分成兩段（第 1～5 則、第 6～10 則）合併音檔供 LINE 聊天室原生播放
        combined_tracks: list[AudioTrack] = []
        chunk_size = 5
        for part_idx, start in enumerate(range(0, len(items), chunk_size), start=1):
            chunk = items[start : start + chunk_size]
            if not chunk:
                continue
            first_no = chunk[0].index
            last_no = chunk[-1].index
            part_filename = f"part{part_idx}_{first_no}-{last_no}.m4a"
            part_m4a = day_dir / part_filename

            if use_ffmpeg:
                segments: list[Path] = []
                for item in chunk:
                    cue_text = JAPANESE_NUMBER_CUES.get(item.index, f"{item.index}ばん。")
                    cue_mp3 = tmp_dir / f"cue_{item.index:02d}.mp3"
                    cue_m4a = tmp_dir / f"cue_{item.index:02d}.m4a"
                    await _synthesize_mp3(cue_text, cue_mp3, voice=voice, rate="+0%")
                    _convert_mp3_to_m4a(cue_mp3, cue_m4a)
                    segments.append(cue_m4a)
                    segments.append(per_item_m4a[item.index - 1])
                _concat_m4a_with_silence(segments, part_m4a, gap_seconds=0.85)
            else:
                # 若本機沒有 ffmpeg（例如純 macOS），直接把該組 5 句合寫成一段文字交給 TTS
                combined_script = " …… ".join(
                    f"{JAPANESE_NUMBER_CUES.get(item.index, '')} {item.kanji}"
                    for item in chunk
                )
                tmp_part_mp3 = tmp_dir / f"part{part_idx}.mp3"
                await _synthesize_mp3(combined_script, tmp_part_mp3, voice=voice, rate=rate)
                _convert_mp3_to_m4a(tmp_part_mp3, part_m4a)

            duration_ms = get_audio_duration_ms(part_m4a)
            combined_tracks.append(
                AudioTrack(
                    label=f"第 {first_no}～{last_no} 則語音朗讀",
                    rel_path=f"audio/{date_str}/{part_filename}",
                    duration_ms=duration_ms,
                )
            )
            logger.info(
                "已產生合併音檔：%s（%.1f 秒）",
                part_m4a.name,
                duration_ms / 1000.0,
            )

    return combined_tracks


def generate_daily_audio(
    items: list[LessonItem],
    date_str: str,
    audio_root: Path = AUDIO_DIR,
    voice: str = "ja-JP-NanamiNeural",
    rate: str = "-15%",
) -> list[AudioTrack]:
    """同步包裝函式：產生當日所有單句與合併語音檔。"""
    logger.info("開始產生 %d 則日文語音朗讀（語音：%s，語速：%s）...", len(items), voice, rate)
    return asyncio.run(
        _generate_all_async(
            items=items,
            date_str=date_str,
            audio_root=audio_root,
            voice=voice,
            rate=rate,
        )
    )


def cleanup_old_audio(
    audio_root: Path = AUDIO_DIR,
    keep_days: int = 7,
) -> list[str]:
    """清除超過保留天數的舊日期音檔資料夾，保持 GitHub 倉庫輕量。"""
    if not audio_root.exists():
        return []
    cutoff = (
        datetime.now(timezone(timedelta(hours=8))) - timedelta(days=keep_days)
    ).strftime("%Y-%m-%d")

    removed: list[str] = []
    for child in sorted(audio_root.iterdir()):
        if not child.is_dir():
            continue
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", child.name) and child.name < cutoff:
            shutil.rmtree(child)
            removed.append(child.name)
            logger.info("已清除過期音檔資料夾：%s", child.name)
    return removed
