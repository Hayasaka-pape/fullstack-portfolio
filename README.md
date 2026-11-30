# Expense（家計簿／経費集計）

個人の支出を記録し、月次・カテゴリ別に集計する Web アプリ。
見せどころは**集計クエリ**：月次合計・カテゴリ別合計・前月合計はすべて SQL の
`GROUP BY` / 条件付き `SUM` で DB 側で計算し、Python で全件ループして足すことはしない。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / SQLite / pytest（Alembic なし、`create_all`）
- フロントエンド：Vite + React + TypeScript（UI・状態管理・ルーティング・グラフのライブラリなし）
- 機能：ユーザー登録・ログイン（JWT）、カテゴリ作成・一覧・削除、支出の記録・一覧・編集・削除、
  月次サマリ（合計・件数・カテゴリ別・前月比）、月別 CSV エクスポート

詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md)。

## ディレクトリ

```
backend/
  app/models.py   DB 接続とテーブル定義（users / categories / expenses）
  app/auth.py     パスワードハッシュ・JWT・ログインユーザー取得
  app/main.py     スキーマと全 API
  tests/          pytest
frontend/
  src/App.tsx         ログイン／登録と画面切替（state で切替）
  src/Expenses.tsx    支出一覧（月切替・追加／編集フォーム・CSV）
  src/Summary.tsx     月次サマリ（CSS バー＋前月比）
  src/Categories.tsx  カテゴリ管理
  src/api.ts          fetch ラッパーと型
docs/設計ドキュメント.md
logs/画面レポート.md
```

## 起動手順

前提：Python 3.10+、Node.js 18+

### バックエンド（http://localhost:8000）

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
SECRET_KEY=change-me uvicorn app.main:app --reload --port 8000
```

- DB は `backend/expense.db`（起動時に自動作成）。`DATABASE_URL` で変更可
- `SECRET_KEY` を省略すると開発用の固定値になる（本番では必ず設定）
- API ドキュメント：http://localhost:8000/docs

### フロントエンド（http://localhost:5173）

```bash
cd frontend
npm install
npm run dev
```

Vite の proxy で `/api` → `http://localhost:8000` に転送する。本番ビルドは `npm run build`。

## テスト手順

```bash
cd backend
pytest -q
```

テストはインメモリ SQLite で毎回まっさらな DB を使う。カバー範囲：
認証（登録・ログイン・重複 409・誤パスワード 401・未認証 401・ハッシュ保存）、
カテゴリ CRUD（重複 409・支出ありの削除 409）、支出 CRUD（金額 0 以下 422）、
月絞り込みの境界（前月末・月初・月末・翌月初、年またぎ、うるう年）、
月次サマリの数値（合計・件数・カテゴリ別の順序・前月比の増加／減少／null・年またぎ）、
CSV の中身とヘッダ、`/export` のルート競合なし、他人のデータが見えないこと。

### curl スモーク（バックエンド起動後）

```bash
B=http://localhost:8000/api
curl -s -X POST $B/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","name":"Demo","password":"password123"}'
T=$(curl -s -X POST $B/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
H="Authorization: Bearer $T"
C=$(curl -s -X POST $B/categories -H "$H" -H 'Content-Type: application/json' -d '{"name":"食費"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST $B/expenses -H "$H" -H 'Content-Type: application/json' \
  -d "{\"amount\":1200,\"date\":\"2026-11-05\",\"category_id\":$C,\"memo\":\"ランチ\"}"
curl -s -X POST $B/expenses -H "$H" -H 'Content-Type: application/json' \
  -d "{\"amount\":800,\"date\":\"2026-11-30\",\"category_id\":$C}"
curl -s "$B/summary?month=2026-11" -H "$H"          # total=2000, count=2 になること
curl -s -D - "$B/expenses/export?month=2026-11" -H "$H"   # text/csv と filename を確認
```

## 設計判断の要約

- **集計は DB 側**：当月・前月の合計と件数は条件付き `SUM(CASE ...)` / `COUNT(CASE ...)` の 1 クエリ、
  カテゴリ別は `GROUP BY` + `SUM` で金額降順。Python は差額・増減率の計算のみ
- **月の範囲**：`月初 <= date < 翌月初` の半開区間。月末日を計算しないので 28〜31 日・うるう年でも漏れない
- **前月比**：`previous = {month, total, diff, change_rate}`。`change_rate = diff / 前月合計 × 100`（小数 1 桁）。
  前月にデータがなければ `previous: null`
- **カテゴリ削除は 409**：支出が紐づくカテゴリを消すと過去の集計が変わるため、カスケードや NULL 化はせず拒否
- **他人のデータは 404**：全クエリを本人で絞り、他人の id は「存在しない」と同じ 404
- **依存は最小**：パスワードハッシュは標準ライブラリの PBKDF2、JWT のみ PyJWT を追加

仕様書に明記がなく実装で決めた項目（JWT 有効期限、CSV のヘッダ・文字コード・並び順、
PATCH の null の扱いなど）は [設計ドキュメント §3.6](docs/設計ドキュメント.md) に一覧化している。
