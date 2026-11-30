# Shop（ミニEC）

小規模 EC の注文まわりを題材に、**在庫の整合性**を中心に見せるポートフォリオです。

- 注文確定では、在庫チェック・在庫減算・注文作成・カートを空にする処理を **1 トランザクション**で行います
- 1 商品でも在庫が足りなければ、**注文全体を失敗**させます（409）。在庫もカートも一切変わりません
- 注文明細には**注文時点の単価**を保存します。後で価格が変わっても、注文履歴の金額は変わりません
- 金額はすべてサーバー側で計算します

技術構成：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / pytest、Vite + React + TypeScript

詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) を参照してください。ER 図、API 一覧、設計判断、仕様にない点の判断、本番化の課題をまとめています。

## 起動手順

### バックエンド（http://localhost:8000）
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
SECRET_KEY=任意の長い文字列 uvicorn app.main:app --reload --port 8000
```
起動時に `backend/shop.db` が作られます（create_all）。API ドキュメントは http://localhost:8000/docs で見られます。

### フロントエンド（http://localhost:5173）
```bash
cd frontend
npm install
npm run dev
```
`/api` へのリクエストは、Vite の proxy で http://localhost:8000 に転送されます。

## テスト手順
```bash
cd backend
pytest
```
テストはインメモリ SQLite で動き、`shop.db` には触れません。主なテストケースは次のとおりです。

- 認証：登録とログイン、パスワードがハッシュ化されていること、メール重複 409、ログイン失敗 401、トークンなし・不正トークンで 401
- カート：同じ商品の追加で数量が加算されること、数量変更、0 で行削除、行削除、小計と合計
- 注文確定で在庫が減り、カートが空になる
- **在庫不足で注文全体がロールバックされる**：先に減算した商品の在庫も戻り、カートと注文履歴も変わらない
- 空カートでの注文は 422
- **価格を変えた後も注文履歴の金額が変わらない**
- ステータスの正しい遷移と、不正な遷移（飛び越し・逆戻り・同じ状態・終端からの遷移・定義外の値）で 422
- **他人の注文は一覧に出ず、詳細は 404**

フロントエンドのビルド確認：
```bash
cd frontend && npm run build
```

### curl スモーク確認（登録→ログイン→商品登録→カート追加→注文確定→在庫の確認）
```bash
B=http://localhost:8000/api
curl -s -X POST $B/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","name":"デモ","password":"password123"}'
TOKEN=$(curl -s -X POST $B/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
H="Authorization: Bearer $TOKEN"
PID=$(curl -s -X POST $B/products -H "$H" -H 'Content-Type: application/json' \
  -d '{"name":"りんご","description":"青森産","price":150,"stock":10}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST $B/cart/items -H "$H" -H 'Content-Type: application/json' -d "{\"product_id\":$PID,\"quantity\":3}"
curl -s -X POST $B/orders -H "$H"
curl -s $B/products/$PID   # stock が 7 になっていること
curl -s -X PATCH $B/orders/1/status -H "$H" -H 'Content-Type: application/json' -d '{"status":"shipped"}'
```

## 設計判断の要約
- **トランザクション境界**：`POST /api/orders` の 1 トランザクションの中で、商品ごとに条件付き UPDATE（`stock = stock - q WHERE stock >= q`）を実行します。チェックと減算を 1 文で行うので、二重に引かれることがありません。1 件でも失敗したら rollback して 409 を返します。DB の CHECK 制約（`stock >= 0`）でも在庫の負数を防いでいます
- **価格スナップショット**：注文時の金額は確定した事実なので、`order_items.unit_price` と `orders.total_amount` に保存し、商品の現在価格を参照しません
- **ステータスは単方向**（pending → shipped → completed）：物流の記録との食い違いを防ぐためです。キャンセルや返品は、在庫の戻しを伴う別フローとして扱うべきなので対象外です
- **ロールを作らない**：商品登録とステータス変更はログイン済みなら誰でもできます（デモ用の割り切り）。注文の閲覧は本人のみで、他人の注文は 404 を返します
- **依存は最小限**：パスワードハッシュは標準ライブラリの PBKDF2、JWT だけ PyJWT を使います。フロントエンドは React のみで、画面遷移は state で切り替えます

## 仕様にない点の判断（抜粋。全項目は設計ドキュメント §5）
- PATCH でカートの数量を 0 にすると、行を削除します
- カートを変更する API（POST / PATCH / DELETE）は、更新後のカート全体を 200 で返します
- カート追加時に在庫はチェックしません（注文確定時にだけ判定します）
- 金額は整数（円）で扱います。入力値に上限を設けています（price / stock は 10億、quantity は 1万）
- 商品登録フォームは商品一覧画面の下に置きました。注文ステータスを変える画面は作っていません（API で操作します）

## 検証状況について
実装セッションでは、権限の制約で pip / npm / pytest を実行できませんでした。依存のインストール、`pytest`、`npm run build`、curl スモーク確認はコーディネーターが行います。
