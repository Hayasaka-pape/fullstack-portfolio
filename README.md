# Habit — 習慣トラッカー

毎日の習慣を記録し、連続日数（streak）を表示する Web アプリです。
見せ場は次の 2 点です。

- **冪等なチェックイン**：同じ日に何度 POST しても記録は 1 件。`(habit_id, date)` の複合主キーと
  `INSERT ... ON CONFLICT DO NOTHING` により、DB レベルで保証しています
- **streak 計算**：「今日（今日が未チェックなら昨日）まで何日連続か」をサーバー側で計算します

| 層 | 技術 |
| --- | --- |
| バックエンド | FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / JWT（PyJWT）/ PBKDF2 |
| フロントエンド | Vite + React + TypeScript（UI フレームワーク・グラフライブラリなし） |
| テスト | pytest（FastAPI TestClient、一時ファイルの SQLite） |

画面はログイン／登録、習慣一覧（今日のチェック切替・streak 表示・追加／編集／削除）、
月別カレンダー（表形式で ○／空欄、月移動ボタン付き）の 3 つです。

設計の詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) を参照してください。

## ディレクトリ構成

```
habit/
├── backend/
│   ├── app/
│   │   ├── db.py        # エンジン・モデル（users / habits / checkins）
│   │   └── main.py      # スキーマ・認証・API
│   ├── tests/           # pytest
│   ├── requirements.txt
│   └── pytest.ini
├── frontend/
│   ├── src/
│   │   ├── api.ts       # fetch ラッパー・型
│   │   ├── App.tsx      # 画面（認証・習慣一覧・カレンダー）
│   │   └── main.tsx
│   └── vite.config.ts   # /api を http://localhost:8000 へプロキシ
├── docs/設計ドキュメント.md
└── README.md
```

## 起動手順

前提：Python 3.11 以上、Node.js 20 以上。

### バックエンド

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
SECRET_KEY=$(openssl rand -hex 32) .venv/bin/uvicorn app.main:app --reload --port 8000
```

- 初回起動時に `backend/habit.db`（SQLite）が作成されます
- `SECRET_KEY` を省略すると開発用の固定値で動きます（本番では必ず指定してください）
- `DATABASE_URL` で DB の場所を変更できます（既定 `sqlite:///./habit.db`）
- API ドキュメント：http://localhost:8000/docs

### フロントエンド

```bash
cd frontend
npm install
npm run dev
```

http://localhost:5173 を開きます。`/api` へのリクエストは Vite がバックエンド（:8000）へ転送します。

### curl での動作確認

```bash
curl -s -X POST localhost:8000/api/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","name":"デモ","password":"password123"}'
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST localhost:8000/api/habits -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"name":"読書"}'
curl -s -X POST localhost:8000/api/habits/1/checkins -H "Authorization: Bearer $TOKEN"
curl -s -X POST localhost:8000/api/habits/1/checkins -H "Authorization: Bearer $TOKEN"   # 2回目も成功・記録は1件のまま
curl -s localhost:8000/api/habits/1 -H "Authorization: Bearer $TOKEN"                     # current_streak: 1
```

## テスト手順

```bash
cd backend
.venv/bin/pytest -v
```

- テストは一時ディレクトリの SQLite を使い、`habit.db` には触れません（`tests/conftest.py` で
  `DATABASE_URL` をアプリ読み込み前に差し替え、テストごとにテーブルを作り直します）
- カバー範囲：認証（登録・ログイン・不正／期限切れトークン）、習慣 CRUD、チェックインの冪等性
  （同日 2 回で 1 件）、取消、streak（連続・途切れ・昨日まで・月／年またぎ）、
  月別カレンダーの境界（月初・月末・うるう年・不正な月パラメータ）、他人のデータが見えないこと

フロントエンドのビルド確認：

```bash
cd frontend
npm run build
```
