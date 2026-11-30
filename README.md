# TaskBoard

チームのタスク管理アプリ（バックエンドポートフォリオ）。プロジェクト単位でメンバーを招待し、タスク（ステータス・優先度・担当者・期限）とコメントで仕事を進める。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / JWT 認証 / pytest（38件）
- フロントエンド：Vite + React + TypeScript（fetch + hooks のみ、ルーティング・状態管理・UIライブラリなし）
- 詳細設計：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)（ER図、API一覧、設計判断、本番化の課題）

## 構成

```
taskboard/
├── backend/            FastAPI アプリ
│   ├── main.py         ルーティング＋権限判定
│   ├── models.py       テーブル定義・DB接続
│   ├── schemas.py      入出力スキーマ
│   ├── auth.py         bcrypt・JWT
│   ├── tests/          pytest
│   └── Dockerfile
├── frontend/           Vite + React
│   └── src/            App.tsx（4画面）, api.ts, main.tsx, style.css
├── docs/設計ドキュメント.md
└── docker-compose.yml

ブラウザ ─▶ Vite (:5173) ─ /api proxy ─▶ FastAPI (:8000) ─▶ SQLite
```

## 起動手順

### ローカル

前提：Python 3.12 前後、Node.js 20 以上。

```bash
# backend（ターミナル1）
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000     # API ドキュメント: http://localhost:8000/docs

# frontend（ターミナル2）
cd frontend
npm install
npm run dev                               # http://localhost:5173
```

フロントは Vite の proxy で `/api` を `http://localhost:8000` に転送する（CORS 設定不要）。
DB は `backend/taskboard.db` に起動時に自動作成される。

### docker compose

```bash
docker compose up --build
# frontend: http://localhost:5173 / backend: http://localhost:8000/docs
```

- backend は `backend/Dockerfile` でビルド。DB は名前付きボリューム `db` に保存
- frontend は `node:22-alpine` 上で `npm install && npm run dev`（開発用構成）。proxy 先は環境変数 `API_URL=http://backend:8000`
- `SECRET_KEY` は環境変数で上書きできる（未指定時は開発用の既定値）

### 環境変数（backend）

| 変数 | 既定値 | 説明 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./taskboard.db` | DB 接続先 |
| `SECRET_KEY` | 開発用固定値 | JWT 署名鍵。本番では必ず設定 |
| `TOKEN_MINUTES` | `60` | トークン有効期限（分） |

## テスト手順

```bash
cd backend
source .venv/bin/activate
pytest -q          # 38 passed
```

テストは一時ディレクトリの SQLite を使い、テストごとに作り直す（開発用DBには触れない）。
対象：認証（登録・ログイン・ハッシュ化・不正トークン）、プロジェクト権限（非メンバー404、オーナー限定操作403、メンバー追加）、タスクCRUD＋フィルタ＋ページング＋バリデーション、コメント。

フロントエンドは型検査を含むビルドで確認する：

```bash
cd frontend
npm run build      # tsc → vite build
```

### API スモーク（curl）

```bash
B=http://localhost:8000/api
curl -s -X POST $B/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","name":"Alice","password":"password123"}'
TOKEN=$(curl -s -X POST $B/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
PID=$(curl -s -X POST $B/projects -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Demo"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST $B/projects/$PID/tasks -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"最初のタスク","priority":"high"}'
curl -s "$B/projects/$PID/tasks?status=todo&limit=10" -H "Authorization: Bearer $TOKEN"
```

## 設計判断の要約

詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) の 4章。

- **権限は 404 で隠す**：非メンバーには 403 ではなく 404 を返し、プロジェクトの存在自体を推測させない。判定は `get_project()` / `get_task()` に集約。メンバーがオーナー限定操作（削除・メンバー追加）をした場合だけ 403
- **ページング**：`limit`（既定20・上限100）/ `offset`、レスポンスは `{items, total}`、`id` 順で固定。規模が大きくなれば keyset 方式へ
- **Alembic なし**：5テーブル・リリース前なので `create_all` で十分。本番初回リリース前に Alembic を導入し、初期リビジョン作成→`alembic upgrade head` をデプロイ手順に組み込む
- **JWT 認証**：SPA と相性が良く、セッションストア不要で最小構成。失効できない・リフレッシュなしは有効期限60分で受け入れ、本番では httpOnly Cookie＋リフレッシュトークンを検討
- **フロントは最小構成**：画面遷移は `useState` で切り替え（URL は変わらない）。API 呼び出しは `api.ts` に集約し、401 でログイン画面に戻す

既知の制約・本番化の課題（SQLite のタイムゾーン、SECRET_KEY の既定値、compose が開発用構成である点など）は設計ドキュメント 5章に記載。
