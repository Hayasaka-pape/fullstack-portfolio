# Blog（ブログ／CMS）

記事の執筆・公開を題材にしたポートフォリオ。見どころは2点：

- **状態遷移**：`draft → published → draft`。公開時に `published_at` を記録し、下書きに戻すと null、再公開で再記録。下書きは著者以外には 404 で存在ごと隠す。
- **N+1 回避**：一覧は著者を `joinedload`、タグを `selectinload` で eager load し、記事件数によらず 2 クエリ。pytest でクエリ数を数えて確認している。

技術構成：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / pytest、フロントは Vite + React + TypeScript（UI・ルーティング・状態管理ライブラリなし）。

詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md)（ER 図、API 一覧、設計判断、本番化の課題）。

## 起動手順

前提：Python 3.11+、Node.js 18+

```bash
# バックエンド（http://localhost:8000、DB は backend/blog.db が自動作成される）
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

```bash
# フロントエンド（http://localhost:5173、/api は Vite の proxy で :8000 に転送）
cd frontend
npm install
npm run dev
```

環境変数（任意）：`SECRET_KEY`（JWT 署名鍵。未設定時は開発用の固定値）、`DATABASE_URL`（既定 `sqlite:///./blog.db`）。

## テスト手順

```bash
cd backend
pytest -q
```

テストはインメモリ SQLite で実行され、`blog.db` には触れない。カバー範囲：認証（登録・ログイン・ハッシュ化・401）、記事 CRUD、他人の記事を編集・削除できない（公開は 403／下書きは 404）、下書きが他人に見えない、公開で `published_at` が入る／下書きで null／再公開で再記録、検索 `q`・`tag` 絞り込み・ページング、一覧と著者ページのクエリ数が記事件数に比例しないこと。

フロントのビルド確認：

```bash
cd frontend
npm run build
```

## curl スモーク（登録→ログイン→下書き作成→公開→未ログインで閲覧）

```bash
B=http://localhost:8000/api
curl -s -X POST $B/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","name":"Alice","password":"password123"}'
TOKEN=$(curl -s -X POST $B/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
ID=$(curl -s -X POST $B/posts -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"はじめての記事","body":"本文です","status":"draft","tags":["日記"]}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -o /dev/null -w '%{http_code}\n' $B/posts/$ID          # 未ログインでは 404（下書き）
curl -s -X PATCH $B/posts/$ID -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"status":"published"}'
curl -s $B/posts/$ID                                           # 未ログインで閲覧可（published_at あり）
```

## 設計判断の要約

- 状態遷移は `set_status()` 1か所に集約。公開中の編集では `published_at` を変えない。
- 他人の下書きへのアクセスは閲覧・編集・削除すべて 404、他人の公開記事の編集・削除は 403。
- 検索は `LIKE '%q%'`（ワイルドカードはエスケープ）。全文検索は入れない割り切り。
- 層はルート＋モデルのみ（リポジトリ層・サービス層なし）。パスワードハッシュは標準ライブラリの scrypt、JWT は PyJWT。
- 仕様書にない細部の判断（ログインは JSON、登録はトークンを返さない、一覧は配列のみ、タグ置き換え時に孤立タグは残す等）は設計ドキュメント 5 章に列挙。
