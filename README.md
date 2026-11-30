# Invoice（請求書・見積書メーカー）

副業の請求書・見積書を発行するための小さな Web アプリ。
小計・消費税・合計は **サーバー側で** `Decimal` で計算し、金額は DB の `NUMERIC` 型で持つ。税率は品目ごとに 10% / 8% を選べ、税額は行ごとに切り捨てて合算する。
請求書詳細は印刷用レイアウトになっており、ブラウザの印刷から PDF 保存できる。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / psycopg（PostgreSQL）/ PyJWT / pytest
- フロントエンド：Vite + React + TypeScript（UI フレームワーク・ルーター・状態管理ライブラリなし）
- 設計の詳細（ER 図・API 一覧・税計算と端数処理・合計を保存しない理由）：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)

## ⚠ 検証環境の制約

**PostgreSQL 実機では未検証。** 構築環境に PostgreSQL サーバーも docker も無かったため、テストと動作確認は `DATABASE_URL` を SQLite に差し替えた **SQLite フォールバックで検証した**。
`docker-compose.yml` と PostgreSQL 向けの既定設定は用意してあるが、`docker compose up` による起動は試していない。

## 起動手順

### A. docker-compose（app + PostgreSQL）

```bash
docker compose up --build        # API: http://localhost:8000 （/docs で Swagger UI）
```

フロントエンドは別途起動する（下記 B の 3）。

### B. ローカル開発

1. DB を用意する。PostgreSQL を使う場合は `docker compose up db`（localhost:5432 に公開される）。PostgreSQL が無ければ SQLite でも動く：
   ```bash
   export DATABASE_URL=sqlite:///./invoice.db
   ```
   `DATABASE_URL` 未指定時の既定値は `postgresql+psycopg://invoice:invoice@localhost:5432/invoice`（docker-compose の db）。
   `docker-compose.yml` は `JWT_SECRET` を必須として展開するため、`docker compose up db` でも `JWT_SECRET` が未設定だと失敗する場合がある（先に下記 2 の export を済ませておく）。
2. バックエンド
   ```bash
   cd backend
   python -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   export JWT_SECRET=$(openssl rand -hex 32)   # 任意の文字列でも可。未設定だと起動しない
   uvicorn app.main:app --reload --port 8000
   ```
   テーブルは起動時に自動作成される。`JWT_SECRET` に既定値はなく、未設定だと起動しない。
3. フロントエンド
   ```bash
   cd frontend
   npm install
   npm run dev                      # http://localhost:5173 （/api は localhost:8000 へプロキシ）
   ```

## テスト手順

```bash
cd backend
pytest -q
```

`tests/conftest.py` が import 前に `DATABASE_URL` を一時ディレクトリの SQLite に差し替えるので、PostgreSQL は不要。
認証、取引先 CRUD、請求書 CRUD、税計算（10%/8% 混在・端数切り捨て・行ごと切り捨て・float 誤差が出ないこと）、他人のデータが 404 で隠れることを検証する。

フロントエンドのビルド確認：

```bash
cd frontend && npm run build
```

### curl スモーク（登録→ログイン→取引先作成→請求書作成→合計確認）

```bash
API=http://localhost:8000/api
curl -s -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","name":"山田太郎","password":"password123"}'
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
CID=$(curl -s -X POST $API/clients -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"株式会社サンプル","address":"東京都千代田区1-1"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST $API/invoices -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"client_id\":$CID,\"kind\":\"invoice\",\"issue_date\":\"2026-11-30\",\"items\":[
       {\"name\":\"A\",\"quantity\":1,\"unit_price\":999,\"tax_rate\":10},
       {\"name\":\"B\",\"quantity\":3,\"unit_price\":333,\"tax_rate\":8}]}"
# 期待値: "subtotal":1998, "tax":178 (99+79), "total":2176
```

## 仕様に無く、実装で決めたこと

主なもの（全体は設計ドキュメント 4.2〜4.4）：

- 単価は整数円（`NUMERIC(12,0)`）、数量は小数 2 桁まで（`NUMERIC(10,2)`）。数量×単価の 1 円未満も切り捨て
- 合計類は保存せず毎回計算する
- パスワードハッシュは標準ライブラリ `hashlib.pbkdf2_hmac`。JWT は PyJWT（24 時間有効）
- JWT ペイロードに `name` を入れ、印刷時の発行者名に使う（API は増やしていない）
- 請求書がある取引先の削除は 409。他人の取引先を指定した請求書作成は 404
- PATCH で必須項目への明示的 `null` は 422。`items` を送ると品目は全置換
- フロントはトークンを localStorage に保存。合計のプレビュー計算はせず、保存後にサーバー計算結果を表示
- docker-compose の `app` はバックエンドのみ。フロントは `npm run dev` で起動する
- `requirements.txt` は 1 本で、pytest/httpx も含む（Docker イメージにも入る）
