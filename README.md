# Job Tracker（応募・選考管理）

副業・転職の応募と選考進捗を管理する個人用台帳。
ユーザー登録／ログイン（JWT）後、応募の登録・一覧・編集・削除と、ステータスでの絞り込みができる。
データは本人のものだけが見え、他人の応募は 404 で隠される。

- ステータス：`applied`（応募済）→ `screening`（書類選考）→ `interview`（面接）→ `result`（結果）。前後どちらへも変更可
- `result` の内訳は `outcome`：`offer`（内定）/ `rejected`（不採用）/ `withdrawn`（辞退）
- 一覧は更新日時の降順

技術構成：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / pytest、Vite + React + TypeScript。
設計の詳細（ER 図・API 一覧・設計判断・仕様書に無い判断・本番化の課題）は [docs/設計ドキュメント.md](docs/設計ドキュメント.md)。

## 起動手順

### バックエンド（http://localhost:8000）

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
SECRET_KEY=change-me uvicorn main:app --reload --port 8000
```

- DB は初回起動時に `backend/job_tracker.db` として作成される（`DATABASE_URL` で変更可）
- `SECRET_KEY` 未設定時は開発用の固定値で動く（本番では必ず設定すること）
- API ドキュメント：http://localhost:8000/docs

### フロントエンド（http://localhost:5173）

```bash
cd frontend
npm install
npm run dev
```

`/api` は Vite の proxy で `http://localhost:8000` に転送される。先にバックエンドを起動しておくこと。

## テスト手順

```bash
cd backend
pytest -q
```

テストはインメモリ SQLite を使い、`job_tracker.db` には触れない。
対象：認証（登録・重複・ログイン失敗・未認証 401）、応募 CRUD、ステータス遷移（双方向）と outcome の整合性、
ステータス絞り込み、不正ステータス 422（ボディ・クエリ）、更新日時降順、他人のデータが見えないこと。

フロントエンドのビルド確認：

```bash
cd frontend
npm run build
```

## curl スモーク（登録→ログイン→応募登録→ステータス変更→絞り込み）

バックエンド起動後に実行（`jq` を使用）。

```bash
B=http://localhost:8000/api
curl -s -X POST $B/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"smoke@example.com","name":"Smoke","password":"password123"}'
TOKEN=$(curl -s -X POST $B/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"smoke@example.com","password":"password123"}' | jq -r .access_token)
ID=$(curl -s -X POST $B/applications -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"company":"Acme","role":"Backend","source":"Indeed","applied_on":"2026-11-30"}' | jq .id)
curl -s -X PATCH $B/applications/$ID -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"status":"interview","interview_at":"2026-12-05T14:00:00"}'
curl -s "$B/applications?status=interview" -H "Authorization: Bearer $TOKEN"   # 1 件返る
curl -s "$B/applications?status=applied"   -H "Authorization: Bearer $TOKEN"   # [] が返る
curl -s -o /dev/null -w '%{http_code}\n' "$B/applications?status=hired" -H "Authorization: Bearer $TOKEN"  # 422
```

## 検証環境について

実装セッションでは pip / npm / pytest の実行が権限で制限されていたため、
依存インストール・`pytest`・`npm run build`・curl スモークの実行検証はコーディネーター側で行う。
実行結果はこの README ではなく検証ログに記録する。
