"""台本（episodes/YYYY-MM-DD.json）から音声とポッドキャストのフィードを作る。

音声：英語1文 → 日本語1文の順にニュース → 今日の単語 → あなたの番（質問に英語で答える→お手本をまねる）
→ ニュースを英語だけでもう一度 → 前日の単語の復習。
出力：docs/episodes/YYYY-MM-DD.mp3、docs/feed.xml、docs/index.html
"""
from __future__ import annotations

import asyncio
import datetime as dt
import email.utils
import json
import os
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

BASE_URL = os.environ.get("BASE_URL", "https://gould1006.github.io/market-radio")
EP_DIR = Path("episodes")
OUT = Path("docs")
KEEP = 30  # フィードと音声を残す回数
VOICE_EN = "en-US-AndrewNeural"
VOICE_JA = "ja-JP-NanamiNeural"
RATE_EN = "-10%"
GAP_SHORT, GAP_PAIR, GAP_WORD = 0.5, 1.0, 1.6
GAP_THINK, GAP_SHADOW = 7.0, 4.0  # 自分で答える時間、まねして言う時間


async def _tts(text: str, voice: str, rate: str, path: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def tts(text: str, lang: str, path: Path) -> None:
    voice, rate = (VOICE_EN, RATE_EN) if lang == "en" else (VOICE_JA, "+0%")
    for attempt in range(4):
        try:
            asyncio.run(_tts(text, voice, rate, path))
            return
        except Exception:
            if attempt == 3:
                raise


def silence(sec: float, path: Path) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", str(sec), "-ar", "24000", "-ac", "1", str(path)], check=True)


def to_wav(src: Path, dst: Path) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ar", "24000", "-ac", "1", str(dst)], check=True)


def plan(ep: dict, prev: dict | None) -> list[tuple[str, str] | float]:
    """読み上げの順番：("en"|"ja", 文) か、無音の秒数。"""
    seq: list = [("en", f"Good morning. This is Market Radio for {ep['date_en']}."),
                 ("ja", f"おはようございます。{ep['date_ja']}のマーケットラジオです。"), GAP_PAIR]
    for s in ep["segments"]:
        seq += [("en", s["en"]), GAP_SHORT, ("ja", s["ja"]), GAP_PAIR]
    seq += [("en", "Now, today's words."), ("ja", "今日の単語です。"), GAP_PAIR]
    for v in ep["vocab"]:
        seq += [("en", v["en"]), GAP_WORD, ("ja", v["ja"]), GAP_SHORT, ("en", v["example_en"]), GAP_SHORT,
                ("ja", v["example_ja"]), GAP_PAIR]
    if ep.get("practice"):
        seq += [("en", "Your turn. Answer each question in English. Just say it quietly, or in your head."),
                ("ja", "あなたの番です。英語で答えてください。小声でも、頭の中でもかまいません。"), GAP_PAIR]
        for q in ep["practice"]:
            seq += [("en", q["q_en"]), GAP_SHORT, ("ja", "ヒント。" + q["hint_ja"]), GAP_THINK,
                    ("en", "Here is one way to say it."), ("en", q["answer_en"]), GAP_SHADOW,
                    ("en", q["answer_en"]), GAP_SHADOW, ("ja", q["answer_ja"]), GAP_PAIR]
    seq += [("en", "Now, let's listen to today's news again, in English only."),
            ("ja", "最後に、今日のニュースを英語だけでもう一度聴きます。"), GAP_PAIR]
    for s in ep["segments"]:
        seq += [("en", s["en"]), GAP_SHORT]
    seq.append(GAP_PAIR)
    if prev and prev.get("vocab"):
        seq += [("en", "And a quick review from yesterday."), ("ja", "昨日の単語の復習です。"), GAP_PAIR]
        for v in prev["vocab"]:
            seq += [("en", v["en"]), GAP_WORD, ("ja", v["ja"]), GAP_PAIR]
    seq += [("en", "That's all for today. Have a good day."), ("ja", "今日はここまで。いってらっしゃい。")]
    return seq


def build_audio(ep: dict, prev: dict | None, out_mp3: Path, tts_fn=None) -> float:
    tts_fn = tts_fn or tts
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        parts, cache = [], {}
        for k, item in enumerate(plan(ep, prev)):
            if isinstance(item, float):
                key = f"sil{item}"
                if key not in cache:
                    cache[key] = t / f"{key}.wav"
                    silence(item, cache[key])
                parts.append(cache[key])
            else:
                lang, text = item
                raw, wav = t / f"{k}.mp3", t / f"{k}.wav"
                tts_fn(text, lang, raw)
                to_wav(raw, wav)
                parts.append(wav)
        lst = t / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-ac", "1", "-ar", "24000", "-b:a", "48k", str(out_mp3)], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_mp3)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(dur)


def feed(eps: list[dict]) -> str:
    items = []
    for ep in eps:
        mp3 = OUT / "episodes" / f"{ep['date']}.mp3"
        pub = email.utils.format_datetime(dt.datetime.fromisoformat(ep["date"] + "T06:00:00+09:00"))
        desc = ep.get("summary_ja", "") + "\n\n単語：" + " / ".join(f"{v['en']}＝{v['ja']}" for v in ep["vocab"])
        if ep.get("sources"):
            desc += "\n\n参考：" + " ".join(ep["sources"])
        items.append(f"""  <item>
    <title>{escape(ep['date'] + ' ' + ep['title_ja'])}</title>
    <description>{escape(desc)}</description>
    <enclosure url="{BASE_URL}/episodes/{ep['date']}.mp3" length="{mp3.stat().st_size}" type="audio/mpeg"/>
    <guid isPermaLink="false">market-radio-{ep['date']}</guid>
    <pubDate>{pub}</pubDate>
    <itunes:duration>{int(ep.get('duration', 0))}</itunes:duration>
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel>
  <title>Market Radio（英語×日本語）</title>
  <link>{BASE_URL}/</link>
  <language>ja</language>
  <description>毎朝10分。前日の市況をやさしい英語と日本語で交互に。最後に今日の単語と前日の復習。</description>
  <itunes:author>Market Radio</itunes:author>
  <itunes:image href="{BASE_URL}/cover.png"/>
  <itunes:explicit>false</itunes:explicit>
  <itunes:category text="Business"/>
{chr(10).join(items)}
</channel>
</rss>
"""


def main() -> None:
    files = sorted(EP_DIR.glob("*.json"))
    eps = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    meta_p = OUT / "durations.json"
    durations = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    for k, ep in enumerate(eps):
        mp3 = OUT / "episodes" / f"{ep['date']}.mp3"
        if k < len(eps) - KEEP:
            if mp3.exists():
                mp3.unlink()
            continue
        if not mp3.exists():
            print(f"音声を作成：{ep['date']}", flush=True)
            durations[ep["date"]] = build_audio(ep, eps[k - 1] if k > 0 else None, mp3)
        ep["duration"] = durations.get(ep["date"], 0)
    meta_p.parent.mkdir(parents=True, exist_ok=True)
    meta_p.write_text(json.dumps(durations, indent=1))
    recent = [ep for ep in eps[-KEEP:]][::-1]
    (OUT / "feed.xml").write_text(feed(recent), encoding="utf-8")
    links = "".join(f"<li>{ep['date']} {escape(ep['title_ja'])} <audio controls preload='none' src='episodes/{ep['date']}.mp3'></audio></li>"
                    for ep in recent)
    (OUT / "index.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>Market Radio</title><body style='font-family:sans-serif;max-width:640px;margin:2em auto'>"
        f"<h1>Market Radio</h1><p>ポッドキャストの登録先：<code>{BASE_URL}/feed.xml</code></p><ul>{links}</ul></body>",
        encoding="utf-8")
    (OUT / ".nojekyll").write_text("")


if __name__ == "__main__":
    main()
