# Live Board（実況ボード）

サッカー観戦中にリアルタイムで実況コメントを流すボード。FastAPI の WebSocket と Redis の
pub/sub（全接続への配信）・List（直近50件の保持）・Set（接続中人数）の使いどころを示すポートフォリオ作品です。

- ボード（試合）の作成・一覧
- ボードに WebSocket で接続すると直近50件の履歴が届き、投稿は全接続へリアルタイム配信
- 接続中人数の表示、空本文の拒否、再接続時の履歴復元（SQLite が正本）

設計の詳細（構成図・全メッセージ形式・設計判断・本番化の課題）は [docs/設計ドキュメント.md](docs/設計ドキュメント.md)。

## 技術スタック

- バックエンド：FastAPI（WebSocket）、redis.asyncio、SQLAlchemy 2.0、SQLite、Pydantic v2、pytest
- フロントエンド：Vite + React + TypeScript（UI フレームワーク・状態管理ライブラリなし）

## 起動手順

ポートの既定は **バックエンド 8000 / フロント 5173**（`frontend/vite.config.ts` の `/api` プロキシも
`localhost:8000` 向け）です。

### docker-compose（バックエンド＋Redis）

```bash
docker compose up --build        # app: http://localhost:8000 / redis: 6379
cd frontend && npm install && npm run dev   # http://localhost:5173
```

### ローカル開発

Redis を `localhost:6379` で起動しておきます（`REDIS_URL` で変更可）。

```bash
# バックエンド
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000

# フロントエンド（別ターミナル）
cd frontend
npm install
npm run dev
```

他の作品とポートが衝突する場合は、例えばバックエンド 8013・フロント 5183 で起動します。

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8013
cd frontend && VITE_API_URL=http://localhost:8013/api VITE_WS_URL=ws://localhost:8013 npm run dev -- --port 5183
```

| 環境変数 | 既定値 | 用途 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./live_board.db` | SQLite の場所 |
| `REDIS_URL` | `redis://localhost:6379` | Redis 接続先。起動時に ping し、失敗してもログに残して起動は続ける |
| `VITE_API_URL` | `/api` | フロントの REST ベース URL |
| `VITE_WS_URL` | （`VITE_API_URL` から導出） | フロントの WS ベース URL。未指定なら `http→ws` に変換し末尾 `/api` を除去。`VITE_API_URL` が相対パスなら `ws://<host>:8000` |

## テスト

pytest は **実 Redis** を使います（fakeredis は使いません）。`redis://localhost:6379/15`（DB 15）を使い、
各テスト開始時に DB 15 だけを `FLUSHDB` します（他の DB には触れません）。SQLite は一時ディレクトリに作ります。

```bash
cd backend
.venv/bin/pytest -q
```

カバー範囲：ボード作成・一覧・詳細／404／タイトル空 422、接続時の history、2接続間の配信、人数の増減、
空本文の拒否（保存・配信されない）、再接続での履歴復元、存在しないボードへの接続拒否（4404）、直近50件の上限。

実サーバーに対する WebSocket スモーク（サーバーを 8013 で起動した状態で）：

```bash
cd backend
.venv/bin/python scripts/smoke_ws.py http://localhost:8013
```

## 検証環境の制約

- **検証済み（2026-12-01 JST、実 Redis 127.0.0.1:6379）**：pytest 13件全PASS（実 Redis DB 15＋一時 SQLite。5回連続で全PASS）、フロント `npm run build` 成功（tsc + vite build、31 modules）、実サーバー（uvicorn 8013）＋実 Redis（DB 14）での WS スモーク成功（logs/スモーク結果.log）。詳細は logs/検証結果.md。
- 仕様書 §2・受入基準 1・3 は fakeredis での検証を求めているが、構築環境に実 Redis が用意されたため実 Redis で検証した（PM 指示による）。fakeredis は使っていない。
- docker が無い環境で作成したため、**docker-compose.yml での起動は未確認**です。docker-compose.yml は Redis の 6379 番を公開しますが、ホストで既に Redis が動いている環境ではポートが衝突するため注意してください。
