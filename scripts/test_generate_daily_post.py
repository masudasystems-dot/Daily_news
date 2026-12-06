"""Unit tests for scripts/generate_daily_post.py (offline, no API key required)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from generate_daily_post import (
    NewsItem,
    build_user_prompt,
    fetch_rss_items,
    filter_unseen_news,
    generate_daily_post,
    sanitize_slug,
    scan_existing_posts,
    validate_and_normalize_markdown,
)


SAMPLE_RSS_XML = b"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>Mock Embedded News</title>
    <item>
      <title>New STM32N6 Cortex-M55 MCU Announced</title>
      <link>https://example.com/stm32n6-launch</link>
      <description>&lt;p&gt;ST launches STM32N6 with integrated NPU.&lt;/p&gt;</description>
    </item>
    <item>
      <title>Already Covered ESP32-P4 Article</title>
      <link>https://example.com/already-covered</link>
      <description>Old article.</description>
    </item>
  </channel>
</rss>
"""


def _make_valid_markdown(body_repeat: int = 90) -> str:
    filler = (
        "同期整流降圧DC-DCコンバータでは入力ホットループの寄生インダクタンスを最小化し、"
        "インダクタ飽和電流IsatとMLCCのDCバイアス特性をデータシート上で定量確認する。"
    )
    long_main = filler * body_repeat
    long_col1 = filler * 25
    long_col2 = filler * 25
    return f"""<!-- slug: stm32n6-npu-power-design -->
---
title: "STM32N6 NPU搭載MCUのアーキテクチャ解剖と電源・SPI設計"
date: 2026-12-05
tags:
  - STM32N6
  - 電源設計
  - PCBレイアウト
  - SPI
readingTime: "12 min"
description: "STM32N6の電源設計と基板レイアウトの実践解説。"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

{long_main}

## 【コラム1】回路設計・実装の実践ノウハウ

{long_col1}

## 【コラム2】特定領域の深掘り＆プロジェクトアイデア

{long_col2}

## 参考文献・使用ソース

- [STM32N6 Datasheet — STMicroelectronics](https://www.st.com/en/microcontrollers-microprocessors/stm32n6-series.html)
- [New STM32N6 Cortex-M55 MCU Announced — Example](https://example.com/stm32n6-launch)
"""


def test_sanitize_slug() -> None:
    assert sanitize_slug("ESP32_P4 / Power & I2S!!") == "esp32-p4-power-i2s"
    assert sanitize_slug("   日本語のみ   ") == "embedded-daily-digest"


def test_fetch_rss_and_deduplicate(tmp_path: Path) -> None:
    posts_dir = tmp_path / "posts"
    posts_dir.mkdir()
    (posts_dir / "2026-12-04-old.md").write_text(
        "---\ntitle: Old\ndate: 2026-12-04\ntags: [ESP32, PCB, Power]\n---\n"
        "Ref: https://example.com/already-covered\n",
        encoding="utf-8",
    )

    mock_resp = MagicMock()
    mock_resp.content = SAMPLE_RSS_XML
    mock_resp.raise_for_status.return_value = None

    items = fetch_rss_items(
        feeds=[{"name": "MockFeed", "url": "https://example.com/rss", "priority": 1}],
        http_get=lambda *args, **kwargs: mock_resp,
    )
    assert len(items) == 2

    existing = scan_existing_posts(posts_dir)
    fresh = filter_unseen_news(items, existing)
    assert len(fresh) == 1
    assert fresh[0].url == "https://example.com/stm32n6-launch"


def test_validate_and_normalize_markdown_success() -> None:
    slug, normalized, errors = validate_and_normalize_markdown(
        _make_valid_markdown(), target_date="2026-12-05"
    )
    assert errors == []
    assert slug == "stm32n6-npu-power-design"
    assert "date: 2026-12-05" in normalized
    assert 'readingTime: "12 min"' in normalized or "readingTime: 12 min" in normalized
    assert "<!-- slug:" not in normalized


def test_validate_catches_missing_sections_and_bad_tags() -> None:
    bad_md = """---
title: "短すぎる記事"
date: 2026-12-05
tags:
  - 電源設計
readingTime: "12 min"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

短い本文のみ。
"""
    _, _, errors = validate_and_normalize_markdown(bad_md, target_date="2026-12-05")
    assert any("tags" in e for e in errors)
    assert any("【コラム1】" in e for e in errors)
    assert any("参考文献" in e for e in errors)
    assert any("ボリュームが不足" in e for e in errors)


def test_generate_daily_post_end_to_end_mocked(tmp_path: Path) -> None:
    posts_dir = tmp_path / "posts"
    feeds_file = tmp_path / "feeds.json"
    feeds_file.write_text(
        json.dumps([{"name": "MockFeed", "url": "https://example.com/rss", "priority": 1}]),
        encoding="utf-8",
    )

    mock_resp = MagicMock()
    mock_resp.content = SAMPLE_RSS_XML
    mock_resp.raise_for_status.return_value = None

    captured_prompts: list[str] = []

    def fake_gemini(prompt: str) -> str:
        captured_prompts.append(prompt)
        return _make_valid_markdown()

    out_path = generate_daily_post(
        posts_dir=posts_dir,
        feeds_file=feeds_file,
        target_date="2026-12-05",
        generator_fn=fake_gemini,
        http_get=lambda *args, **kwargs: mock_resp,
    )

    assert out_path is not None
    assert out_path.name == "2026-12-05-stm32n6-npu-power-design.md"
    assert out_path.exists()
    assert len(captured_prompts) == 1
    assert "New STM32N6 Cortex-M55 MCU Announced" in captured_prompts[0]


def test_build_user_prompt_includes_topic_hint() -> None:
    prompt = build_user_prompt(
        target_date="2026-12-05",
        news_items=[
            NewsItem(
                source="Hackaday",
                title="Test News",
                url="https://hackaday.com/test",
                published="2026-12-05",
                summary="Summary text",
            )
        ],
        existing_posts=[],
        topic_hint="TMC2209 StealthChop tuning",
    )
    assert "TMC2209 StealthChop tuning" in prompt
    assert "https://hackaday.com/test" in prompt
