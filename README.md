# Subscriptions（サブスク管理）

月額サブスクの台帳アプリ。月額・年額が混在するサブスクを
**月額換算の合計**（年額は ÷12）と **年間の実支払額**（月額×12回＋年額×1回）の 2 通りで集計する。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / PyMySQL / MySQL 8.0
- フロントエンド：Vite + React + TypeScript
- 設計：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)

## 機能
- ユーザー登録・ログイン（JWT）。データは本人のものだけ見える（他人のサブスクは 404）
- サブスクの登録・一覧（次回更新日の昇順）・編集・削除
- 合計表示：月額換算合計・年間実額合計

## 起動手順（ローカル）

前提：MySQL 8.0 が `127.0.0.1:3306` で起動しており、ユーザー `portfolio` / パスワード `portfolio`
（開発用の既定値）で接続できること。開発用 DB を作成しておく。

```sql
CREATE DATABASE subscriptions_dev CHARACTER SET utf8mb4;
```

バックエンド：

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
DATABASE_URL='mysql+pymysql://portfolio:portfolio@127.0.0.1:3306/subscriptions_dev?charset=utf8mb4' \
  .venv/bin/uvicorn app.main:app --port 8000
```

- `DATABASE_URL` 未指定時の既定値は docker-compose 前提の `mysql+pymysql://portfolio:portfolio@db:3306/subscriptions?charset=utf8mb4`。
- `JWT_SECRET` は環境変数で上書きできる（本番では必須）。
- テーブルは起動時に自動作成される。

フロントエンド（`/api` は `localhost:8000` へプロキシ）：

```bash
cd frontend
npm install
npm run dev
```

### docker-compose
`docker-compose.yml`（MySQL + アプリ）を同梱しているが、構築環境に docker が無いため
**起動確認はしていない**。

```bash
JWT_SECRET=<任意の秘密鍵> docker compose up --build   # http://localhost:8000
```

- MySQL のホスト側ポートは 3307（ローカルの MySQL と 3306 で衝突しないため）。
  コンテナ間は `db:3306` で接続する。
- `JWT_SECRET` 未指定時は開発用の既定値になる（本番では必ず指定すること）。

## テスト手順

pytest は実 MySQL のテスト用 DB に対して実行する（テストごとにテーブルを作り直す）。

```sql
CREATE DATABASE subscriptions_test CHARACTER SET utf8mb4;
```

```bash
cd backend
.venv/bin/pytest -q
```

接続先は既定で `mysql+pymysql://portfolio:portfolio@127.0.0.1:3306/subscriptions_test?charset=utf8mb4`。
`DATABASE_URL` で変更できる。

テスト内容：認証（登録・ログイン・重複・未登録メール・不正トークン・
トークン無しでの全エンドポイント 401）、CRUD、一覧の並び順、
月額換算・年間実額の数値検証（端数の丸めを含む。ROUND_HALF_UP の確認、
PATCH での cycle 変更後の summary 再計算）、不正入力の 422
（金額 0 以下・上限超過・memo 501 文字・必須項目の欠落を含む）、
他人のデータが見えないこと。実行ログは `logs/pytest.log`。

フロントエンドのビルド：

```bash
cd frontend
npm run build
```

実行ログは `logs/build.log`。

## スモーク（curl）

```bash
curl -s -X POST localhost:8000/api/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","name":"Demo","password":"password123"}'
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST localhost:8000/api/subscriptions -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Netflix","amount":1490,"cycle":"monthly","next_renewal_on":"2026-12-15"}'
curl -s -X POST localhost:8000/api/subscriptions -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Amazon Prime","amount":5900,"cycle":"yearly","next_renewal_on":"2027-04-01"}'
curl -s localhost:8000/api/subscriptions -H "Authorization: Bearer $TOKEN"
# summary: {"monthly_equivalent_total":1981.7,"annual_total":23780}
```

## 検証環境
- pytest・curl スモークは構築環境の実 MySQL 8.0 サーバー（`127.0.0.1:3306`）に対して実行する
  （テスト用 DB `subscriptions_test`、開発用 DB `subscriptions_dev`）。スモーク結果は `logs/スモーク結果.log`。
- docker-compose は同梱のみで、起動確認はしていない（環境に docker が無いため）。
