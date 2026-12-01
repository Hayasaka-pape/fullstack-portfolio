# CSV Analyzer（非同期 CSV 集計ジョブ）

CSV をアップロードすると、列ごとの基本統計（件数・ユニーク数、数値列なら合計・平均・
最小・最大）を **Celery + Redis** でバックグラウンド集計する Web アプリ。
ジョブは `pending → running → done / failed` と遷移し、結果は SQLite に保存する。
集計結果は画面表示と CSV ダウンロードで確認できる。

- バックエンド：FastAPI / Celery / SQLAlchemy 2.0 / SQLite / pytest
- フロントエンド：Vite + React + TypeScript（UI フレームワークなし）
- 設計の詳細：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)

## 画面
- `#/`：CSV アップロード＋ジョブ一覧（未完了のジョブがある間は一覧を自動更新）
- `#/jobs/{id}`：ジョブ詳細（状態、結果表、CSV ダウンロード、失敗理由。完了までポーリング）

## 起動手順

### A. docker-compose（app + worker + Redis）

```bash
docker compose up --build
```

API は http://localhost:8000 で起動する。app と worker は名前付きボリューム `data` で
SQLite ファイルとアップロード先を共有する。

> **注意：docker-compose での起動は未確認。** 構築環境に docker が無いため、
> `docker-compose.yml` と `backend/Dockerfile` は動作確認していない。
> フロントエンドはコンテナに含めていないので、下記 B の手順で起動する。

### B. ローカル開発（実 Redis＋実 Celery ワーカー）

前提：Python 3.12、Node.js、Redis が `localhost:6379` で起動していること。
ターミナルを 3 つ使う。

```bash
# 1. バックエンド API
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
CELERY_BROKER_URL=redis://localhost:6379/0 .venv/bin/uvicorn app.main:app --port 8000

# 2. Celery ワーカー（別ターミナル。--concurrency=1 は
#    複数ワーカープロセスによる SQLite 書き込み競合を避けるため）
cd backend
CELERY_BROKER_URL=redis://localhost:6379/0 .venv/bin/celery -A app.tasks worker --loglevel=info --concurrency=1

# 3. フロントエンド（別ターミナル）
cd frontend
npm install
npm run dev
```

http://localhost:5173 を開く。Vite の開発サーバーが `/api` を `localhost:8000` に転送する。
API と ワーカーは同じ `backend/csv_analyzer.db` と `backend/uploads/` を使う
（`DATABASE_URL` / `UPLOAD_DIR` で変更可）。

### 環境変数

| 変数 | 既定値 | 用途 |
|---|---|---|
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Celery ブローカー |
| `DATABASE_URL` | `sqlite:///backend/csv_analyzer.db`（backend/ からの相対パスを絶対パスに解決） | ジョブの保存先 |
| `UPLOAD_DIR` | `backend/uploads` | アップロード CSV の保存先 |
| `CELERY_TASK_ALWAYS_EAGER` | 未設定 | `1` でワーカーを使わず同期実行（テスト用） |

## curl での動作確認

```bash
curl -F "file=@sample.csv" http://localhost:8000/api/jobs        # → {"id":1,"status":"pending"}
curl http://localhost:8000/api/jobs/1                              # → status が running → done
curl http://localhost:8000/api/jobs                                # 一覧
curl -OJ http://localhost:8000/api/jobs/1/download                 # job-1-summary.csv
```

## テスト

```bash
cd backend
.venv/bin/pytest -q
```

テストは `CELERY_TASK_ALWAYS_EAGER=1`（conftest.py で設定）でタスクを同期実行し、
一時ディレクトリの SQLite を使う。Redis もワーカーも不要。
アップロード→done と統計値の正しさ、集計中が running であること、空ファイル・非 CSV の 422、
壊れた CSV と想定外の例外で failed＋error 保持、一覧、404、ダウンロード内容と 409 を検証する。

フロントエンドのビルド：

```bash
cd frontend
npm run build
```

## 検証環境の制約と検証状況

- **検証済み（2026-12-01 JST、実 Redis 127.0.0.1:6379＋実 Celery ワーカー）**：pytest 27件全PASS（eager モード）、フロント `npm run build` 成功（tsc + vite build、36 modules）、実ワーカーでのスモーク成功（アップロード→pending→done、結果の数値・ダウンロード・空ファイル 422・非CSV 422・壊れたCSVの failed＋error 保持を確認。logs/スモーク結果.log）。詳細は logs/検証結果.md。
- **仕様書との差異**：仕様書 §2 は「eager モードでスモークし、実 Redis・実ワーカーでは検証できていない旨を明記せよ」としていたが、実際は実 Redis＋実ワーカーで検証した（eager より強い検証）。eager モード自体の動作は pytest（`CELERY_TASK_ALWAYS_EAGER=1`）で確認しているため、eager スモークは別途実施していない。
- **docker-compose**：構築環境に docker が無いため起動未確認。
- pytest は eager モードのため、ブローカー経由の受け渡しと別プロセスワーカーの挙動は pytest の範囲外だが、実ワーカーでのスモークで確認済み（詳細は設計ドキュメント 4.6）。

## やらないこと
認証、ジョブのキャンセル・リトライ、巨大ファイルのストリーミング処理、グラフ可視化、pandas の導入。
