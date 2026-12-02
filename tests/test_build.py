import json
import subprocess
from pathlib import Path

import build


def fake_tts(text, lang, path):
    sec = max(0.3, len(text) * (0.06 if lang == "en" else 0.12))
    freq = 440 if lang == "en" else 660
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={sec}",
                    "-ar", "24000", "-ac", "1", str(path)], check=True)


EP = {"date": "2026-12-02", "date_en": "December 2nd", "date_ja": "12月2日", "title_ja": "テスト", "summary_ja": "要約",
      "segments": [{"en": "Stocks rose.", "ja": "株が上がりました。"}, {"en": "The yen fell.", "ja": "円が下がりました。"}],
      "vocab": [{"en": "rate cut", "ja": "利下げ", "example_en": "The Fed made a rate cut.", "example_ja": "FRBが利下げした。"}],
      "sources": ["https://example.com/a"]}


def test_build(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(build, "tts", fake_tts)
    (tmp_path / "episodes").mkdir()
    prev = dict(EP, date="2026-12-01", vocab=[{"en": "yield", "ja": "利回り", "example_en": "x", "example_ja": "y"}])
    (tmp_path / "episodes/2026-12-01.json").write_text(json.dumps(prev, ensure_ascii=False))
    (tmp_path / "episodes/2026-12-02.json").write_text(json.dumps(EP, ensure_ascii=False))
    build.main()
    assert (tmp_path / "docs/episodes/2026-12-02.mp3").stat().st_size > 1000
    feed_xml = (tmp_path / "docs/feed.xml").read_text()
    assert "market-radio-2026-12-02" in feed_xml and feed_xml.index("2026-12-02") < feed_xml.index("2026-12-01")
    from xml.dom import minidom
    minidom.parseString(feed_xml.encode())
    plan = build.plan(EP, prev)
    assert ("en", "yield") in plan
