# graphql-api — Strawberry GraphQL レシピAPI

レシピ共有を題材に、GraphQL のスキーマ設計と N+1 対策を見せるバックエンド作品です。

- バックエンド：FastAPI + Strawberry GraphQL + SQLAlchemy 2.0 + SQLite（`/graphql`、GraphiQL 有効）
- フロントエンド：Vite + React + TypeScript のレシピ一覧画面 1 枚（素の `fetch` で GraphQL に POST）
- 認証なし（割り切りは [設計ドキュメント](docs/設計ドキュメント.md) に記載）

機能：レシピの作成・取得・一覧・更新・削除、著者名・タグでの絞り込み、タグの名前指定による自動作成、材料の順序保持。

## 起動手順

### バックエンド（http://localhost:8000）
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
```
DB は既定で `backend/graphql_api.db`（SQLite）に作られます。`DATABASE_URL` 環境変数で切り替えられます。

### フロントエンド（http://localhost:5173）
```bash
cd frontend
npm install
npm run dev
```
`/api/*` はバックエンド（`http://localhost:8000`）へプロキシされ、画面は `/api/graphql` に POST します。

### docker-compose について
`docker-compose.yml`（バックエンドのみ）を同梱していますが、制作環境に Docker が無いため起動確認はしていません。

## GraphiQL での試し方
バックエンド起動後、ブラウザで http://localhost:8000/graphql を開きます。

作成：
```graphql
mutation {
  createRecipe(input: {
    title: "肉じゃが"
    description: "家庭の味"
    instructions: "材料を切って、だしで煮る"
    minutes: 30
    author: "alice"
    tags: ["和食", "煮物"]
    ingredients: [{name: "じゃがいも", amount: "3個"}, {name: "牛肉", amount: "200g"}]
  }) { id title tags { name } ingredients { name amount } }
}
```

一覧・絞り込み（必要なフィールドだけ選べます）：
```graphql
query {
  recipes(author: "alice", tag: "和食") { id title minutes tags { name } }
}
```

単体取得（存在しない id は `null`）：
```graphql
query {
  recipe(id: 1) { title instructions ingredients { name amount } }
}
```

更新（入力全体で置き換え）・削除（存在しない id は `errors` を返す）：
```graphql
mutation {
  updateRecipe(id: 1, input: {
    title: "肉じゃが（時短）", description: "圧力鍋で", instructions: "10分加圧",
    minutes: 15, author: "alice", tags: ["和食", "時短"],
    ingredients: [{name: "じゃがいも", amount: "3個"}]
  }) { id title tags { name } }
}
```
```graphql
mutation { deleteRecipe(id: 1) }
```

curl の例：
```bash
curl -s http://localhost:8000/graphql -H 'Content-Type: application/json' \
  -d '{"query":"{ recipes { id title tags { name } } }"}'
```

## テスト手順
```bash
cd backend
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```
テストは TestClient で `/graphql` に POST し、一時ディレクトリの SQLite を使います。一覧取得の SQL 発行数が件数に比例しないこと（N+1 が無いこと）もテストしています。

検証時のバージョン（2026-12-01 JST）：strawberry-graphql 0.341.3、FastAPI 0.165.0、SQLAlchemy 2.1.9、uvicorn 0.55.0、httpx 0.29.0、pytest 9.2.0、pydantic 2.14.4。requirements.txt は下限指定のため、将来のバージョンでは挙動が変わる可能性があります。詳細な検証結果は logs/検証結果.md。

## ドキュメント
- [設計ドキュメント](docs/設計ドキュメント.md)：SDL、ER 図、REST と GraphQL の使い分け、N+1 対策、本番化の課題
- [仕様書](仕様書.md)
