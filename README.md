# Booking（予約システム）

会議室やサロンの「枠」を予約する小さな Web アプリです。
中心のテーマは**二重予約の防止**です。時間帯の重なり判定と、DB トランザクションによる整合性を、
同時リクエストのテストで確かめています。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / pytest
- フロントエンド：Vite + React + TypeScript（UIフレームワーク・ルーター・状態管理ライブラリなし）

詳しい設計は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) を参照してください。

## 機能

- ユーザー登録・ログイン（JWT、パスワードは PBKDF2 でハッシュ化）
- リソース（会議室・担当者など）の登録・一覧・詳細
- リソースと日付を指定して、その日の予約済み時間帯を表示
- 予約の作成・キャンセル・自分の予約一覧
  - 終了 ≦ 開始、過去日時 → 422
  - 同じリソースで時間が重なる有効な予約がある → **409**
  - キャンセルした予約は重なり判定の対象外。同じ枠をすぐ再予約できる
  - 他人の予約は見えず、キャンセルもできない（404）

## 起動手順

Python 3.10 以上、Node.js 18 以上を想定しています。

### バックエンド（http://localhost:8000）

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- DB ファイル `backend/booking.db` は起動時に自動作成されます（`create_all`）。
- 環境変数：`DATABASE_URL`（既定 `sqlite:///./booking.db`）、`JWT_SECRET`（本番では必ず設定）
- API ドキュメント：http://localhost:8000/docs

### フロントエンド（http://localhost:5173）

```bash
cd frontend
npm install
npm run dev
```

Vite の proxy で `/api` を `http://localhost:8000` に転送します。先にバックエンドを起動してください。

## テスト手順

```bash
cd backend
pytest -v
```

主なテスト：

| ファイル | 内容 |
|---|---|
| `tests/test_auth.py` | 登録・ハッシュ保存・メール重複 409・ログイン成功／失敗・トークンなし 401 |
| `tests/test_resources.py` | リソースの登録・一覧・詳細・404 |
| `tests/test_reservations.py` | 終了≦開始と過去日時の 422、重なり6パターンの 409、境界が接するだけなら成功、キャンセル後の再予約、他人の予約が見えない・消せない、日付別の予約一覧、**同時10リクエストで成功が1件だけ** |

フロントエンドのビルド確認：

```bash
cd frontend
npm run build
```

### curl でのスモーク確認

バックエンド起動中に実行します（`jq` を使用。日付は未来の日に置き換えてください）。

```bash
API=http://localhost:8000/api
curl -s -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","name":"Alice","password":"password123"}'
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"password123"}' | jq -r .access_token)
AUTH="Authorization: Bearer $TOKEN"
RID=$(curl -s -X POST $API/resources -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"会議室A"}' | jq .id)
# 予約 → 201
RES=$(curl -s -X POST $API/reservations -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"resource_id\":$RID,\"start_at\":\"2030-01-10T10:00\",\"end_at\":\"2030-01-10T11:00\"}" | jq .id)
# 重なる予約 → 409
curl -s -o /dev/null -w '%{http_code}\n' -X POST $API/reservations -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"resource_id\":$RID,\"start_at\":\"2030-01-10T10:30\",\"end_at\":\"2030-01-10T11:30\"}"
# その日の予約済み時間帯
curl -s "$API/resources/$RID/reservations?date=2030-01-10" -H "$AUTH"
# キャンセル → 204
curl -s -o /dev/null -w '%{http_code}\n' -X DELETE $API/reservations/$RES -H "$AUTH"
```

## 設計判断の要約

- **重なり判定**：`既存.start_at < 新規.end_at AND 新規.start_at < 既存.end_at`。
  区間は `[start, end)` なので、10:00–11:00 と 11:00–12:00 は重ならない。
- **二重予約防止**：重なりチェックと INSERT を1トランザクションで行い、そのトランザクションを
  `BEGIN IMMEDIATE`（開始時点で書き込みロックを取る）で始める。同時リクエストは直列化され、
  後続は先行の予約を必ず見て 409 になる。
- **SQLite の限界**：読み取りも含めて全トランザクションが直列になる。また DB 単体では重なりを禁止できない。
  本番の PostgreSQL なら排他制約（`EXCLUDE USING gist ... WITH &&`）か `SELECT ... FOR UPDATE` を使う。
- **キャンセルは論理削除**（status=cancelled）：履歴が残り、重なり判定は active だけを見ればよい。
- **他人の予約は 404**：存在そのものを隠す。日付別の予約一覧も時間帯だけを返し、予約者は返さない。
- **日時はタイムゾーンなし（施設のローカル時刻）** として扱う。仕様書になかった判断の一覧は
  設計ドキュメントの「5. 仕様書に明記がなく実装で決めたこと」にあります。
