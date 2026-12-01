# Matchday（サッカー観戦プランナー）

応援チームの試合日程と観戦記録を管理する Web アプリ。
試合の登録・編集、今後の試合一覧と観戦履歴の切り分け、試合ごとの観戦記録（スコア・観戦形態・一言メモ）を扱う。
日時・タイムゾーンの扱い（JST 前提、オフセット付きで受け取り、タイムゾーン付きで保存、絶対時刻で比較）がこの作品の中心。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / psycopg / PostgreSQL 16
- フロントエンド：Vite + React + TypeScript（UIフレームワーク・ルーター・状態管理ライブラリなし）
- 設計の詳細：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)（ER図、API一覧、タイムゾーン方針、本番化の課題）

## 構成

```
backend/
  app/db.py         DB接続（DATABASE_URL）とモデル（users / teams / matches）
  app/schemas.py    入出力スキーマ、日時の JST/UTC 変換
  app/main.py       認証（JWT）と API
  tests/            pytest（SQLite に差し替えて実行）
frontend/src/       ログイン／登録、今後の試合、観戦履歴、試合登録・編集、チーム管理
docker-compose.yml  app + PostgreSQL 16
```

## 起動手順

### docker-compose

```bash
JWT_SECRET=$(openssl rand -hex 32) docker compose up --build
```

API が http://localhost:8000 で起動する（`/docs` に OpenAPI）。`JWT_SECRET` は既定値を置いていないので、未設定だと起動しない。
フロントエンドは下記「ローカル開発」の手順で起動する。

### ローカル開発

PostgreSQL 16 を用意し、DB を作成しておく（既定の接続先は `postgresql+psycopg://matchday:matchday@localhost:5432/matchday`）。

```bash
# バックエンド
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export JWT_SECRET=$(openssl rand -hex 32)   # 32バイト以上推奨。未設定だと起動しない
export DATABASE_URL=postgresql+psycopg://matchday:matchday@localhost:5432/matchday  # 既定値と同じなら省略可
.venv/bin/uvicorn app.main:app --reload    # 起動時にテーブルを自動作成

# フロントエンド（別ターミナル）
cd frontend
npm install
npm run dev    # http://localhost:5173 。/api は localhost:8000 にプロキシ
```

## テスト

```bash
cd backend
.venv/bin/pytest -q
```

`tests/conftest.py` が app の import 前に `DATABASE_URL` を一時ディレクトリの SQLite に差し替えるので、PostgreSQL なしで実行できる。
認証（登録・ログイン・重複409・誤パスワード401）、チーム／試合 CRUD、upcoming/past の境界判定（現在時刻の前後）、
オフセット違いの入力の絶対時刻での並び、観戦記録の PATCH 更新、他人のデータが 404 になることをカバーしている。

## curl スモーク例

下記の `team_id:1` や `/matches/2` は、空の DB で上から順に実行した場合の ID 決め打ちです。既にデータがある DB では実際の ID に置き換えてください。

```bash
API=http://localhost:8000/api
curl -s -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"fan@example.com","name":"サポーター","password":"password123"}'
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"fan@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
AUTH="Authorization: Bearer $TOKEN"

curl -s -X POST $API/teams -H "$AUTH" -H 'Content-Type: application/json' -d '{"name":"浦和レッズ"}'
# 今後の試合（オフセット付き）と過去の試合
curl -s -X POST $API/matches -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"team_id":1,"opponent":"鹿島アントラーズ","kickoff_at":"2030-03-01T14:00:00+09:00","venue":"埼玉スタジアム2002"}'
curl -s -X POST $API/matches -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"team_id":1,"opponent":"川崎フロンターレ","kickoff_at":"2024-05-03T19:00:00+09:00","venue":"DAZN"}'

curl -s "$API/matches?when=upcoming" -H "$AUTH"
curl -s "$API/matches?when=past" -H "$AUTH"
# 観戦記録をつける
curl -s -X PATCH $API/matches/2 -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"home_score":2,"away_score":1,"watch_type":"配信","memo":"逆転勝ち"}'
```

## 検証環境の制約

- 仕様書 §2 は「構築環境に PostgreSQL も docker も無い」前提で SQLite フォールバックでの検証を求めているが、
  実際の構築環境には PostgreSQL 16 サーバーがあったため、**スモークは実 PostgreSQL 16 で行った**（仕様書 §2 との乖離。乖離の方向は検証の強化であり、仕様の機能要件は変わっていない）。
- docker は構築環境に無いため、`docker-compose.yml` / `Dockerfile` は同梱のみで **起動は未検証**。

## 検証状況（2026-12-01 実施）

- pytest：**22件 全PASS**（`backend/.venv/bin/pytest -q`。`tests/conftest.py` が SQLite に差し替えて実行。ログ：`logs/pytest.log`）
- フロントエンド：`npm run build` **成功**（ログ：`logs/build.log`）
- curl スモーク：**実 PostgreSQL 16（127.0.0.1:5432、DB `matchday_smoke`）で成功**。登録→ログイン→チーム作成→試合登録（未来・過去）→今後一覧／過去一覧の切り分け→観戦記録の PATCH（2-1・現地）→他人のチーム／試合が 404 になること、まで確認。`kickoff_at` は実DBで `timestamp with time zone` として格納されることを `psql` で確認済み。オフセット違い（`Z` 表記）の試合の並び順も実DBで確認済み（ログ：`logs/スモーク結果.log`）
- docker-compose による起動は未検証（環境に docker が無いため）。
