# Readlist（あとで読むリスト）

記事リンクを保存して「未読／読了」を管理する Web アプリ。
タグをドキュメント内の配列で持つ、MongoDB のドキュメント指向データモデルを使っている。

- バックエンド：FastAPI + pymongo（ODM なし）+ Pydantic v2 + JWT 認証（`backend/main.py`）
- フロントエンド：Vite + React + TypeScript（`frontend/`）
- DB：MongoDB（`users` / `items` の2コレクション）

設計の詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) を参照。

## ⚠ 検証環境の制約（必読）

**MongoDB 実機では未検証。テストは mongomock（MongoDB のインメモリ模倣ライブラリ）で検証した。**

構築環境には MongoDB サーバーも docker も無かったため、次のようにしている。

- `pytest` は mongomock で実行する（FastAPI の `dependency_overrides` で DB 取得関数 `get_db` を mongomock に差し替え）。
- 実サーバーを起動してのスモーク確認はできないため、TestClient で「登録 → ログイン → 追加 → 一覧 → 読了切替 → 絞り込み → 編集 → 削除」を通すフローテスト（`test_smoke_flow`）で代替した。
- `docker-compose.yml` は同梱しているが、この環境では起動確認していない。

## 起動手順

### A. docker-compose（MongoDB + API）

```bash
docker compose up --build        # API: http://localhost:8000 （/docs で OpenAPI）
```

### B. ローカル実行（MongoDB を別途用意する場合）

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export MONGO_URL=mongodb://localhost:27017   # 未指定ならこの値が既定
export JWT_SECRET=任意の長いランダム文字列     # 未指定なら開発用の固定値
uvicorn main:app --reload --port 8000
```

### フロントエンド

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 。/api は Vite の proxy で http://localhost:8000 へ転送
```

### 環境変数

| 変数 | 既定値 | 用途 |
|---|---|---|
| `MONGO_URL` | `mongodb://localhost:27017` | MongoDB 接続先 |
| `MONGO_DB` | `readlist` | DB 名 |
| `JWT_SECRET` | `dev-secret-change-me` | JWT 署名鍵（本番では必ず変更） |

## テスト手順

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

MongoDB サーバーは不要（mongomock を使う）。テストは `backend/tests/test_api.py` にあり、
認証、アイテム CRUD、タグ・文字列・未読の絞り込みと並び順、URL 不正 422、重複 URL 409、
他人のデータが見えない（404）こと、スモーク代替のフローテストを含む。

フロントエンドのビルド確認：

```bash
cd frontend
npm install
npm run build
```

## 仕様書に明記がなく実装側で決めたこと

詳細と理由は [設計ドキュメント 5章](docs/設計ドキュメント.md#5-仕様に明記がなく実装側で決めたこと) を参照。主なもの：

- ログインは JSON body。登録 API はトークンを返さない（画面は登録後に自動でログインする）
- メール重複は 409。メールは小文字化して保存し、形式チェックは簡易（`x@y`）
- パスワードハッシュは標準ライブラリの PBKDF2。JWT は PyJWT（HS256、24時間）
- URL は http/https のみ受け付け、正規化しない（`https://a.com` と `https://a.com/` は別物）
- タグは前後空白・空文字・重複をサーバー側で除去
- 不正な形式の ID も 404 を返す
- `docker-compose.yml` は app + MongoDB のみ（フロントは含めない。仕様書の指定どおり）
