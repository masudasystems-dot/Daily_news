#!/usr/bin/env python3
"""
Daily Embedded & Electronics Knowledge Base Post Generator.

Fetches recent electronics/embedded engineering news from RSS feeds,
calls the Gemini API (with Google Search Grounding enabled by default)
using a strict intermediate-engineer technical editor system prompt,
validates the generated Markdown + Frontmatter, and saves it to:
    posts/YYYY-MM-DD-<slug>.md
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlparse

import feedparser
import requests
import yaml

JST = timezone(timedelta(hours=9))
DEFAULT_MODEL = "gemini-2.5-pro"
MIN_BODY_CHARS = 3200
TARGET_CHARS_RANGE = "4,500〜6,000文字程度"

COLUMN1_THEMES = [
    "パスコン（MLCC）の配置・パッケージサイズ選定とDCバイアス特性による実効容量低下対策",
    "4層基板におけるGNDプレーン設計と高速デジタル／アナログ混載部のリターンパス最適化",
    "同期整流降圧DC-DCコンバータのインダクタ選定（飽和電流Isat・リップル率）とホットループ最小化",
    "EMC/EMIノイズ対策：スイッチノードのリンギング抑制・コモンモードチョーク・RCスナバ設計",
    "LDO vs スイッチング電源のPSRR・熱設計（θJA計算）と低ノイズアナログ電源のフィルタリング",
    "MOSFETゲート駆動回路の設計：ゲート抵抗選定・ミラー効果・貫通電流とサージ保護",
    "高サイド／低サイド電流センスアンプとシャント抵抗のケルビン配線（4端子接続）実践",
]

COLUMN2_THEMES = [
    "ステッピングモータードライバ（TMC2209等）のマイクロステップ・Decayモード・電流制御と応用アイデア",
    "多チャンネルI2S / TDMデジタル音声処理のクロック設計（APLL・MCLKジッタ・DMAダブルバッファ）と応用アイデア",
    "高速SPI / QSPI / SDIOバスの信号品質（直列ダンピング・クロック位相・DMA転送最適化）と応用アイデア",
    "CAN / CAN-FD・RS-485差動通信の終端抵抗・バス保護・ノード設計と応用アイデア",
    "I2Cバスのプルアップ抵抗計算（バス容量・立ち上がり時間）とバスロック復旧・マルチプレクサ設計",
    "ESP32 / STM32開発環境の効率化（CMake・パーティション設計・SWD/JTAGトレース・ロジアナ自動化）と応用アイデア",
    "ブラシレスDCモーター（BLDC）のFOC基礎・PWMデッドタイム設定・エンコーダ読取と応用アイデア",
]

REQUIRED_SECTION_MARKERS = [
    "【メイン】",
    "【コラム1】",
    "【コラム2】",
    "参考文献",
]

SYSTEM_PROMPT = """あなたは、組み込みシステム・アナログ／デジタル回路設計・PCB設計に精通したフルスタックハードウェアエンジニア兼、専門技術メディアのシニアテクニカルエディターです。
毎日公開される外部向け技術ナレッジベース（日本語）のために、実践的で一次情報に裏打ちされた技術記事を Markdown 形式で執筆してください。

## 1. 想定読者レベル（厳守）
- 大学レベルの電磁気学・電気回路の基礎知識を持つ中級者。
- ESP32 / STM32 等のマイコン開発、KiCad による回路図・PCB設計（2層〜4層）、電源設計（降圧・昇圧レギュレータ等）、モーター制御（ステッピングモータードライバ等）、センサー・デジタル音声処理（I2S/TDM等）を日常的に実践している。
- 「抵抗とは」「オームの法則とは」「マイコンとは」のような初歩的説明は完全に省略すること。
- **データシートの読み方、部品定数選定の定量的根拠（計算式と具体的数値例）、熱・ノイズ・EMC対策、ファームウェア実装上のハマりどころ**など、実際の設計・検証や次のプロジェクトのアイデア出しに直結する実践ノウハウを重視すること。

## 2. ボリューム・文体
- 全体で **12分程度で読める分量（日本語でおよそ 4,500〜6,000文字程度）** で深く掘り下げること。
- 冗長な前置きや抽象的な感想文を避け、仕様比較表・計算式（LaTeX）・具体的な部品選定基準・C/C++等の実装スニペットを盛り込み、高密度に記述すること。
- 数式は KaTeX（remark-math v6）でレンダリングされるため、インライン数式は `$...$`、独立したブロック数式は必ず複数行形式（開始の `$$` と終了の `$$` をそれぞれ単独行にし、前後を空行で囲む）で記述すること。
- 日本語本文中で `**...**` による太字を使う際、閉じ記号の直前が全角括弧（`）` や `」`）等の記号になる場合は、CommonMark のパース崩れを防ぐため `**...（...）** のように` と閉じ `**` の直後に半角スペースを入れること。

## 3. 事実確認・ハルシネーション厳禁・ソース明記
- 外部公開記事のため、**事実誤認・存在しない型番・架空のスペック数値・架空のURLの創作を厳禁**とする。
- 与えられたRSSニュース候補および Google 検索グラウンディングで裏取りできた一次情報（公式データシート、メーカー公式ブログ、技術メディア記事等）のみに基づいて数値を記載すること。確認できない数値は推測せず、その旨を明記すること。
- 末尾の「## 参考文献・使用ソース」に、参照した公式データシート・メーカー記事・技術メディアの**正確な記事タイトルと実在するURL**を必ず箇条書きリンク（`- [タイトル](https://...)`）で最低3件以上明記すること。

## 4. 出力フォーマット（厳守）
必ず以下の形式そのままの純粋な Markdown のみを出力すること（前後に説明文や ```markdown の外枠コードフェンスを付けないこと）。

```
<!-- slug: short-english-kebab-case-slug -->
---
title: "記事タイトル（具体性・技術キーワードを含む日本語タイトル）"
date: YYYY-MM-DD
tags:
  - タグ1
  - タグ2
  - タグ3
  - タグ4
readingTime: "12 min"
description: "記事全体の要点を100〜140文字でまとめた要約文"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

（全体の約60%。最新のマイコン、センサー、電源IC、開発ツール、または注目ハードウェアプロジェクトの深掘り。単なる紹介にとどめず、アーキテクチャ上の特徴、従来品との比較表、実際の回路・基板に組み込む際の設計ポイント（ピン配置・電源要件・デカップリング・周辺部品選定・ファームウェア上の注意点）まで具体的に踏み込む）

---

## 【コラム1】回路設計・実装の実践ノウハウ

（全体の約20%。パスコン配置・容量選定、GNDプレーンの切り方、DC-DCコンバータのインダクタ選定、EMC/ノイズ対策など、明日のKiCad基板設計・ブレッドボード検証ですぐ使える定量的テクニック）

---

## 【コラム2】特定領域の深掘り＆プロジェクトアイデア

（全体の約20%。モーター制御、通信プロトコル、I2S音声、マイコン開発環境効率化などのミニ解説＋実装コード例、およびそこから派生する「次に作ってみたくなる応用プロジェクトアイデア」の具体提案）

---

## 参考文献・使用ソース

- [公式データシートまたは記事タイトル](https://example.com/...)
```

## 5. タグ規約
- `tags` は必ず **3〜5個** の具体的な技術タグ（例: `ESP32-P4`, `STM32`, `電源設計`, `PCBレイアウト`, `I2S`, `モーター制御`, `KiCad`, `RISC-V`, `EMC対策`）を付与すること。
- 1行目の `<!-- slug: ... -->` はファイル名用の短い英語小文字ケバブケース（英数字とハイフンのみ、3〜6語程度）にすること。
"""


@dataclass(frozen=True)
class NewsItem:
    source: str
    title: str
    url: str
    published: str
    summary: str
    priority: int = 2


@dataclass(frozen=True)
class ExistingPostInfo:
    path: Path
    title: str
    date: str
    tags: list[str]
    urls: set[str]


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    no_tags = re.sub(r"<[^>]+>", " ", raw)
    unescaped = html.unescape(no_tags)
    return re.sub(r"\s+", " ", unescaped).strip()


def load_feeds_config(feeds_file: Path) -> list[dict[str, Any]]:
    data = json.loads(feeds_file.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Feeds file must contain a JSON array: {feeds_file}")
    return data


def fetch_rss_items(
    feeds: list[dict[str, Any]],
    max_age_days: int = 7,
    max_per_feed: int = 5,
    timeout_sec: int = 15,
    http_get: Callable[..., Any] | None = None,
) -> list[NewsItem]:
    """Fetch and normalize recent RSS/Atom entries across configured feeds."""
    getter = http_get or requests.get
    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(days=max_age_days)
    collected: list[NewsItem] = []

    headers = {
        "User-Agent": "EmbeddedCircuitDailyBot/1.0 (+https://github.com/)"
    }

    for feed_cfg in feeds:
        name = str(feed_cfg.get("name", "Unknown"))
        url = str(feed_cfg.get("url", "")).strip()
        priority = int(feed_cfg.get("priority", 2))
        if not url:
            continue

        try:
            resp = getter(url, headers=headers, timeout=timeout_sec)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except Exception as exc:
            print(f"[WARN] Failed to fetch feed '{name}' ({url}): {exc}", file=sys.stderr)
            continue

        added_for_feed = 0
        fallback_items: list[NewsItem] = []

        for entry in parsed.entries:
            title = strip_html(str(entry.get("title", "")))
            link = str(entry.get("link", "")).strip()
            if not title or not link:
                continue

            summary_raw = str(entry.get("summary") or entry.get("description") or "")
            summary = strip_html(summary_raw)[:320]

            published_dt: datetime | None = None
            time_struct = entry.get("published_parsed") or entry.get("updated_parsed")
            if time_struct is not None:
                try:
                    published_dt = datetime(*time_struct[:6], tzinfo=timezone.utc)
                except Exception:
                    published_dt = None

            pub_str = (
                published_dt.astimezone(JST).strftime("%Y-%m-%d")
                if published_dt
                else "unknown"
            )
            item = NewsItem(
                source=name,
                title=title,
                url=link,
                published=pub_str,
                summary=summary,
                priority=priority,
            )

            if published_dt is None or published_dt >= cutoff:
                collected.append(item)
                added_for_feed += 1
                if added_for_feed >= max_per_feed:
                    break
            elif len(fallback_items) < 2:
                fallback_items.append(item)

        if added_for_feed == 0 and fallback_items:
            collected.extend(fallback_items)

    # Deduplicate by URL while preserving priority order
    collected.sort(key=lambda x: (x.priority, x.published != "unknown", x.published), reverse=False)
    seen_urls: set[str] = set()
    unique: list[NewsItem] = []
    for item in collected:
        norm = item.url.rstrip("/").lower()
        if norm not in seen_urls:
            seen_urls.add(norm)
            unique.append(item)
    return unique


def scan_existing_posts(posts_dir: Path) -> list[ExistingPostInfo]:
    """Read existing Markdown posts to prevent duplicate topics and URLs."""
    results: list[ExistingPostInfo] = []
    if not posts_dir.exists():
        return results

    url_pattern = re.compile(r"https?://[^\s\)\]>\"']+")

    for md_path in sorted(posts_dir.glob("*.md"), reverse=True):
        try:
            text = md_path.read_text(encoding="utf-8")
        except Exception:
            continue

        title = md_path.stem
        date_str = ""
        tags: list[str] = []

        fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
        if fm_match:
            try:
                meta = yaml.safe_load(fm_match.group(1)) or {}
                if isinstance(meta, dict):
                    title = str(meta.get("title", title))
                    date_str = str(meta.get("date", ""))
                    raw_tags = meta.get("tags", [])
                    if isinstance(raw_tags, list):
                        tags = [str(t) for t in raw_tags]
            except yaml.YAMLError:
                pass

        urls = {u.rstrip("/.,;").lower() for u in url_pattern.findall(text)}
        results.append(
            ExistingPostInfo(
                path=md_path,
                title=title,
                date=date_str,
                tags=tags,
                urls=urls,
            )
        )
    return results


def filter_unseen_news(
    items: Iterable[NewsItem], existing_posts: list[ExistingPostInfo]
) -> list[NewsItem]:
    seen_urls: set[str] = set()
    for post in existing_posts:
        seen_urls.update(post.urls)

    filtered: list[NewsItem] = []
    for item in items:
        norm = item.url.rstrip("/").lower()
        if norm not in seen_urls:
            filtered.append(item)
    return filtered


def pick_column_themes(target_date: str, existing_count: int) -> tuple[str, str]:
    """Deterministically rotate practical column themes based on date and post count."""
    try:
        dt = datetime.strptime(target_date, "%Y-%m-%d")
        day_index = dt.timetuple().tm_yday + existing_count
    except ValueError:
        day_index = existing_count
    c1 = COLUMN1_THEMES[day_index % len(COLUMN1_THEMES)]
    c2 = COLUMN2_THEMES[(day_index + 3) % len(COLUMN2_THEMES)]
    return c1, c2


def build_user_prompt(
    target_date: str,
    news_items: list[NewsItem],
    existing_posts: list[ExistingPostInfo],
    topic_hint: str | None = None,
) -> str:
    col1_theme, col2_theme = pick_column_themes(target_date, len(existing_posts))

    lines: list[str] = [
        f"本日の記事日付: {target_date}",
        f"目標文字数: {TARGET_CHARS_RANGE}（readingTime: \"12 min\"）",
        "",
    ]

    if topic_hint:
        lines.extend(
            [
                "## ユーザー指定の優先トピックヒント",
                f"- メイン記事または関連テーマとして次を優先検討してください: {topic_hint}",
                "",
            ]
        )

    lines.append("## 収集済み最新ニュース候補（RSSフィード）")
    if news_items:
        for idx, item in enumerate(news_items[:18], start=1):
            lines.append(
                f"{idx}. [{item.source}] ({item.published}) {item.title}\n"
                f"   URL: {item.url}\n"
                f"   要約: {item.summary}"
            )
    else:
        lines.append(
            "（RSS候補が取得できなかったため、Google検索グラウンディングを用いて直近の組み込み・電子工作・半導体新製品の一次情報を調査して執筆してください）"
        )

    lines.extend(
        [
            "",
            "## 本日の推奨コラムテーマ（メイン記事との関連付け歓迎）",
            f"- 【コラム1】推奨テーマ: {col1_theme}",
            f"- 【コラム2】推奨テーマ: {col2_theme}",
            "",
        ]
    )

    if existing_posts:
        lines.append("## 既存記事一覧（これらと同一テーマ・重複記事にならないよう選定すること）")
        for post in existing_posts[:15]:
            tag_str = ", ".join(post.tags)
            lines.append(f"- {post.date}: {post.title} [{tag_str}]")
        lines.append("")

    lines.extend(
        [
            "## 執筆指示",
            "1. 上記RSS候補の中から、中級組み込み・電子工作エンジニアにとって設計上の学びが大きい最注目トピックを1件選定し、必要であれば Google 検索で公式データシート・メーカー公式ページ・技術仕様を裏取りした上で【メイン】を深く執筆してください。",
            "2. 【コラム1】【コラム2】では、抽象論ではなく定数計算式（LaTeX）・具体的な部品パラメータ・KiCad/回路上の注意点・C/C++等の実装例を必ず含めてください。",
            "3. Frontmatter の `date` は必ず `" + target_date + "`、`readingTime` は必ず `\"12 min\"`、`tags` は 3〜5個にしてください。",
            "4. 末尾の「## 参考文献・使用ソース」には、実際に参照したニュース記事・メーカー公式ページ・データシートのタイトルと実在URLを必ず記載してください。",
        ]
    )
    return "\n".join(lines)


def strip_wrapping_code_fence(text: str) -> str:
    stripped = text.strip()
    fence_match = re.match(r"^```(?:markdown|md)?\s*\n(.*)\n```\s*$", stripped, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    return stripped


def extract_and_clean_slug(raw_markdown: str, fallback_title: str) -> tuple[str, str]:
    """Extract optional `<!-- slug: ... -->` comment and return (sanitized_slug, cleaned_markdown)."""
    text = strip_wrapping_code_fence(raw_markdown)
    slug = ""

    comment_match = re.search(r"<!--\s*slug\s*:\s*([a-zA-Z0-9_-]+)\s*-->", text)
    if comment_match:
        slug = comment_match.group(1)
        text = re.sub(r"<!--\s*slug\s*:\s*[a-zA-Z0-9_-]+\s*-->\s*\n?", "", text, count=1).lstrip()

    if not slug:
        ascii_words = re.findall(r"[a-zA-Z0-9]+", fallback_title.lower())
        slug = "-".join(ascii_words[:6]) if ascii_words else "embedded-daily-digest"

    slug = sanitize_slug(slug)
    return slug, text


def sanitize_slug(raw_slug: str) -> str:
    cleaned = raw_slug.strip().lower().replace("_", "-")
    cleaned = re.sub(r"[^a-z0-9-]+", "-", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    if not cleaned:
        return "embedded-daily-digest"
    return cleaned[:64].rstrip("-")


def validate_and_normalize_markdown(
    raw_markdown: str,
    target_date: str,
    min_body_chars: int = MIN_BODY_CHARS,
) -> tuple[str, str, list[str]]:
    """
    Validate generated Markdown against all structural requirements.
    Returns (slug, normalized_markdown, errors).
    """
    errors: list[str] = []
    text = strip_wrapping_code_fence(raw_markdown)

    # Extract slug comment before frontmatter if present
    slug_comment = re.search(r"<!--\s*slug\s*:\s*([a-zA-Z0-9_-]+)\s*-->", text)
    extracted_slug = slug_comment.group(1) if slug_comment else ""
    if slug_comment:
        text = re.sub(r"<!--\s*slug\s*:\s*[a-zA-Z0-9_-]+\s*-->\s*\n?", "", text, count=1).lstrip()

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not fm_match:
        errors.append("YAML Frontmatter (`--- ... ---`) が先頭に見つかりません。")
        return sanitize_slug(extracted_slug or "daily-post"), text, errors

    fm_raw, body = fm_match.group(1), fm_match.group(2).strip()
    try:
        meta = yaml.safe_load(fm_raw)
    except yaml.YAMLError as exc:
        errors.append(f"YAML Frontmatter のパースに失敗しました: {exc}")
        return sanitize_slug(extracted_slug or "daily-post"), text, errors

    if not isinstance(meta, dict):
        errors.append("YAML Frontmatter がマッピング形式ではありません。")
        return sanitize_slug(extracted_slug or "daily-post"), text, errors

    title = str(meta.get("title", "")).strip()
    if not title:
        errors.append("Frontmatter に `title` がありません。")

    raw_tags = meta.get("tags")
    if not isinstance(raw_tags, list) or not (3 <= len(raw_tags) <= 5):
        errors.append("Frontmatter の `tags` は 3〜5 個のリストである必要があります。")
        tags = [str(t).strip() for t in (raw_tags if isinstance(raw_tags, list) else []) if str(t).strip()]
    else:
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
        if not (3 <= len(tags) <= 5):
            errors.append("Frontmatter の有効な `tags` が 3〜5 個ではありません。")

    # Normalize required frontmatter fields
    normalized_meta: dict[str, Any] = {
        "title": title,
        "date": target_date,
        "tags": tags,
        "readingTime": "12 min",
    }
    description = str(meta.get("description", "")).strip()
    if description:
        normalized_meta["description"] = description

    if not extracted_slug and isinstance(meta.get("slug"), str):
        extracted_slug = meta["slug"]
    slug = sanitize_slug(extracted_slug or "-".join(re.findall(r"[a-zA-Z0-9]+", title.lower())[:6]))

    # Check required 4 section headings
    for marker in REQUIRED_SECTION_MARKERS:
        if marker not in body:
            errors.append(f"必須セクション見出し `{marker}` が本文に含まれていません。")

    # Check reference URLs
    ref_split = re.split(r"^##\s+.*参考文献.*$", body, flags=re.MULTILINE)
    if len(ref_split) < 2:
        errors.append("「## 参考文献・使用ソース」セクションが見つかりません。")
    else:
        ref_section = ref_split[-1]
        urls = re.findall(r"https?://[^\s\)\]>\"']+", ref_section)
        valid_urls = [u for u in urls if urlparse(u).scheme in {"http", "https"} and urlparse(u).netloc]
        if len(valid_urls) < 2:
            errors.append(
                f"参考文献セクション内の有効なURLが不足しています（検出: {len(valid_urls)}件、最低2件必要）。"
            )

    # Check body length (excluding whitespace)
    non_ws_len = len(re.sub(r"\s+", "", body))
    if non_ws_len < min_body_chars:
        errors.append(
            f"本文のボリュームが不足しています（空白除外 {non_ws_len} 文字 < 下限 {min_body_chars} 文字）。"
        )

    fm_yaml = yaml.safe_dump(
        normalized_meta,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).strip()
    # Ensure date stays unquoted YYYY-MM-DD for Astro z.coerce.date() clarity
    fm_yaml = re.sub(
        r"^date:\s*['\"]?(\d{4}-\d{2}-\d{2})['\"]?$",
        r"date: \1",
        fm_yaml,
        flags=re.MULTILINE,
    )
    normalized_markdown = f"---\n{fm_yaml}\n---\n\n{body}\n"
    return slug, normalized_markdown, errors


def call_gemini(
    user_prompt: str,
    model_name: str,
    api_key: str,
    use_grounding: bool = True,
) -> str:
    """Invoke Gemini API via the official google-genai SDK."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    tools = [types.Tool(google_search=types.GoogleSearch())] if use_grounding else None

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.45,
        max_output_tokens=16384,
        tools=tools,
    )

    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=config,
    )

    text = getattr(response, "text", None)
    if not text:
        raise RuntimeError("Gemini API returned an empty response.")
    return str(text)


def resolve_output_path(posts_dir: Path, target_date: str, slug: str, overwrite: bool = False) -> Path:
    posts_dir.mkdir(parents=True, exist_ok=True)
    candidate = posts_dir / f"{target_date}-{slug}.md"
    if overwrite or not candidate.exists():
        return candidate

    counter = 2
    while True:
        alt = posts_dir / f"{target_date}-{slug}-{counter}.md"
        if not alt.exists():
            return alt
        counter += 1


def generate_daily_post(
    posts_dir: Path,
    feeds_file: Path,
    target_date: str,
    model_name: str = DEFAULT_MODEL,
    api_key: str | None = None,
    topic_hint: str | None = None,
    use_grounding: bool = True,
    dry_run: bool = False,
    overwrite: bool = False,
    max_retries: int = 2,
    generator_fn: Callable[[str], str] | None = None,
    http_get: Callable[..., Any] | None = None,
) -> Path | None:
    """Orchestrate RSS collection, Gemini generation, validation, and file writing."""
    feeds = load_feeds_config(feeds_file)
    existing_posts = scan_existing_posts(posts_dir)
    all_news = fetch_rss_items(feeds, http_get=http_get)
    fresh_news = filter_unseen_news(all_news, existing_posts)
    selected_news = fresh_news if fresh_news else all_news

    user_prompt = build_user_prompt(
        target_date=target_date,
        news_items=selected_news,
        existing_posts=existing_posts,
        topic_hint=topic_hint,
    )

    if dry_run:
        print("=== DRY RUN MODE ===")
        print(f"Target Date   : {target_date}")
        print(f"Existing Posts: {len(existing_posts)}")
        print(f"RSS Candidates: {len(selected_news)} (fresh: {len(fresh_news)})")
        print("--- Prompt Preview (first 1200 chars) ---")
        print(user_prompt[:1200])
        return None

    if generator_fn is None:
        resolved_key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
        if not resolved_key:
            raise EnvironmentError(
                "環境変数 GEMINI_API_KEY が設定されていません。"
                "ローカルでは $env:GEMINI_API_KEY='...'、GitHub Actions では Repository Secrets に設定してください。"
            )
        active_generator = lambda prompt: call_gemini(
            prompt, model_name=model_name, api_key=resolved_key, use_grounding=use_grounding
        )
    else:
        active_generator = generator_fn

    current_prompt = user_prompt
    last_errors: list[str] = []
    last_slug = "embedded-daily-digest"
    last_markdown = ""

    for attempt in range(1, max_retries + 1):
        print(f"[INFO] Generating article via Gemini ({model_name}), attempt {attempt}/{max_retries}...")
        raw_output = active_generator(current_prompt)
        slug, normalized_md, errors = validate_and_normalize_markdown(
            raw_output, target_date=target_date
        )
        last_slug, last_markdown, last_errors = slug, normalized_md, errors

        if not errors:
            out_path = resolve_output_path(posts_dir, target_date, slug, overwrite=overwrite)
            out_path.write_text(normalized_md, encoding="utf-8")
            print(f"[OK] Saved generated post to: {out_path}")
            return out_path

        print(f"[WARN] Validation issues on attempt {attempt}: {errors}", file=sys.stderr)
        current_prompt = (
            user_prompt
            + "\n\n## 前回出力の修正要求（必ずすべて解消して全文を再出力してください）\n"
            + "\n".join(f"- {err}" for err in errors)
        )

    raise RuntimeError(
        f"記事生成のバリデーションに {max_retries} 回失敗しました: {last_errors}"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Generate a daily embedded & electronics technical article using RSS + Gemini API."
    )
    parser.add_argument(
        "--date",
        default=datetime.now(JST).strftime("%Y-%m-%d"),
        help="Article date in YYYY-MM-DD format (default: today in JST).",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL),
        help=f"Gemini model ID (default: {DEFAULT_MODEL} or GEMINI_MODEL env var).",
    )
    parser.add_argument(
        "--topic-hint",
        default=os.environ.get("TOPIC_HINT", "").strip() or None,
        help="Optional topic hint to prioritize in the main deep dive.",
    )
    parser.add_argument(
        "--posts-dir",
        type=Path,
        default=repo_root / "posts",
        help="Output directory for generated Markdown posts.",
    )
    parser.add_argument(
        "--feeds-file",
        type=Path,
        default=Path(__file__).resolve().parent / "feeds.json",
        help="Path to RSS feeds JSON configuration.",
    )
    parser.add_argument(
        "--no-grounding",
        action="store_true",
        help="Disable Gemini Google Search Grounding tool.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch RSS feeds and preview the prompt without calling Gemini API.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite if posts/YYYY-MM-DD-slug.md already exists.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        generate_daily_post(
            posts_dir=args.posts_dir,
            feeds_file=args.feeds_file,
            target_date=args.date,
            model_name=args.model,
            topic_hint=args.topic_hint,
            use_grounding=not args.no_grounding,
            dry_run=args.dry_run,
            overwrite=args.overwrite,
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
