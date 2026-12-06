# Embedded Circuit Daily — 組み込み・電子工作 自動生成ナレッジベース

毎日日本時間 **07:00** に、**Antigravity スケジュール・オートメーション**（API キー不要）で中級者向け技術記事（12分読了・約4,500〜6,000文字）を一次情報ベースで自動執筆＆`git push` し、**GitHub Actions + Astro + GitHub Pages** で自動ビルド・外部公開する静的ナレッジベースサイトです。
（※ API キーを使ったサーバー側生成スクリプト `scripts/generate_daily_post.py` も同梱しています）

---

## 主な特徴

- **中級ハードウェア／組み込みエンジニア向け構成**:
  1. **【メイン】最新技術ニュース・新製品ディープダイブ（約60%）**: アーキテクチャ比較・電源要件・KiCad 回路／基板設計ポイント
  2. **【コラム1】回路設計・実装の実践ノウハウ（約20%）**: パスコン選定・GNDプレーン・DC-DCコンバータ定数計算・EMC対策
  3. **【コラム2】特定領域の深掘り＆プロジェクトアイデア（約20%）**: モーター制御・I2S/TDM・通信プロトコル・開発効率化＋応用アイデア
  4. **参考文献・使用ソース**: 公式データシート・メーカーブログ・技術メディアのタイトルと実在 URL を必須記載
- **Astro 5 静的フロントエンド**:
  - `posts/YYYY-MM-DD-slug.md` を Content Collections で型安全に読み込み
  - トップページでの即時キーワード検索＆タグ絞り込み + 静的タグアーカイブ（`/tags/`, `/tags/[tag]/`）
  - **KaTeX**（`remark-math` + `rehype-katex`）による高速な LaTeX 数式表示
  - **Shiki** によるライト／ダーク両対応シンタックスハイライト＋ワンクリックコピーボタン
  - デスクトップ追従目次（TOC）・ダークモード切替・レスポンシブデザイン
- **完全自動運用（GitHub Actions + GitHub Pages）**:
  - 毎日 07:00 JST（UTC 22:00）に自動生成 → `posts/` へ自動コミット → 静的ビルド＆デプロイ

---

## ディレクトリ構成

```text
embedded-daily-kb/
├── .github/workflows/daily_update.yml   # 毎日 07:00 JST 自動生成・公開ワークフロー
├── posts/                               # 記事 Markdown（YYYY-MM-DD-slug.md）
├── scripts/
│   ├── generate_daily_post.py           # RSS収集 + Gemini API 記事生成 + バリデーション
│   ├── feeds.json                       # 巡回RSSフィード設定
│   ├── requirements.txt                 # Python 依存ライブラリ
│   └── test_generate_daily_post.py      # オフライン単体テスト（pytest）
├── src/
│   ├── content.config.ts                # posts/ スキーマ定義
│   ├── layouts/BaseLayout.astro         # 共通レイアウト・テーマ初期化
│   ├── components/                      # ArticleCard, TagBadge, TableOfContents, ThemeToggle
│   ├── pages/                           # index, posts/[...slug], tags/, tags/[tag]
│   ├── styles/global.css                # ライト／ダーク対応デザインシステム
│   └── utils/posts.ts                   # 記事ソート・タグ集計・BASE_URL対応ヘルパ
├── astro.config.mjs
└── package.json
```

---

## GitHub Pages への公開手順

このフォルダ（`embedded-daily-kb/`）の中身を、そのまま新しい GitHub リポジトリのルートとして push してください。

### 1. リポジトリを作成してプッシュ
```bash
cd embedded-daily-kb
git init -b main
git add .
git commit -m "feat: initial Embedded Circuit Daily knowledge base"
git remote add origin https://github.com/<あなたのユーザー名>/<リポジトリ名>.git
git push -u origin main
```

### 2. `GEMINI_API_KEY` を GitHub Secrets に登録
1. Google AI Studio（https://aistudio.google.com/apikey）で Gemini API キーを発行します。
2. GitHub リポジトリの **Settings** → **Secrets and variables** → **Actions** → **Secrets** タブを開きます。
3. **New repository secret** をクリックし、以下を登録します：
   - **Name**: `GEMINI_API_KEY`
   - **Secret**: 発行した API キー
4. （任意）使用する Gemini モデルを変更したい場合は、同じ画面の **Variables** タブに `GEMINI_MODEL`（例: `gemini-2.5-pro` または `gemini-2.5-flash`）を追加します。未設定時は `gemini-2.5-pro` が使われます。

### 3. GitHub Pages と Actions 権限を有効化
1. GitHub リポジトリの **Settings** → **Pages** を開きます。
2. **Build and deployment** → **Source** で **`GitHub Actions`** を選択します。
3. **Settings** → **Actions** → **General** → **Workflow permissions** で **`Read and write permissions`** が許可されていることを確認します（ワークフロー内でも `contents: write`, `pages: write`, `id-token: write` を明示しています）。

### 4. 初回手動実行で動作確認
1. GitHub リポジトリの **Actions** タブ → **Daily Article Generation & GitHub Pages Deploy** を選択します。
2. **Run workflow** をクリックして実行します（初回は `skip_generation: true` にすると、サンプル記事のままデプロイ確認だけ先に試せます）。
3. 完了後、Actions 画面に表示される `https://<ユーザー名>.github.io/<リポジトリ名>/` にアクセスして公開を確認します。

---

## ローカル開発・動作確認

### フロントエンド（Astro）
Node.js 20 以上が必要です。

```bash
npm install
npm run dev       # http://localhost:4321 で開発サーバー起動
npm run build     # dist/ に静的サイトをビルド
npm run preview   # ビルド済み dist/ をプレビュー
```

### 記事自動生成スクリプト（Python 3.12）
```bash
pip install -r scripts/requirements.txt

# 1. APIキー不要のドライラン（RSS取得とプロンプト組み立て確認）
python scripts/generate_daily_post.py --dry-run

# 2. 実際に記事を1本生成する（PowerShell 例）
$env:GEMINI_API_KEY="あなたのAPIキー"
python scripts/generate_daily_post.py

# 特定トピックを指定して生成する場合
python scripts/generate_daily_post.py --topic-hint "STM32N6 NPU architecture"
```

### 単体テストの実行
```bash
python -m pytest scripts/test_generate_daily_post.py -v
```

---

## カスタマイズ方法

- **巡回する RSS フィードの追加・変更**: `scripts/feeds.json` に `{ "name", "url", "category", "priority" }` を追加するだけで反映されます。
- **コラムテーマのローテーション変更**: `scripts/generate_daily_post.py` 内の `COLUMN1_THEMES` / `COLUMN2_THEMES` を編集してください。
- **記事スタイル・システムプロンプトの調整**: `scripts/generate_daily_post.py` の `SYSTEM_PROMPT` を編集してください。
- **自動実行時刻の変更**: `.github/workflows/daily_update.yml` の `cron: "0 22 * * *"`（UTC 22:00 = JST 07:00）を変更してください。
