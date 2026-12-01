# Football Stats（リーグ順位表ジェネレーター）

リーグの試合結果を登録すると、順位表を自動で計算して表示する Web アプリです。

**見どころは順位計算を DB 側の SQL だけで行っていること**です。集計（GROUP BY ＋ CASE）、
並び替え（ORDER BY）、順位付け（ROW_NUMBER ウィンドウ関数）まで、すべて 1 本の SQL で
済ませています。Python 側で全件取得してループで集計・並び替えはしていません。

- 並び順：**勝点 → 得失点差 → 総得点 → チーム名**（SQL の ORDER BY にこの順で書いています）
- 試合のないチームも全項目 0 で表に出します（LEFT JOIN で落とさない）
- リーグはユーザーごとに分かれていて、他人のリーグ・チーム・試合は 404 で隠します

設計の詳細は [docs/設計ドキュメント.md](docs/設計ドキュメント.md) にあります。

## 構成

| 層 | 技術 |
|---|---|
| バックエンド | FastAPI / SQLAlchemy 2.0 / Pydantic v2 / psycopg 3 / PyJWT |
| DB | PostgreSQL 16（`DATABASE_URL` で切り替え可能） |
| フロントエンド | Vite + React + TypeScript（UI フレームワーク・状態管理ライブラリなし） |
| テスト | pytest（実 PostgreSQL 上のテスト専用 DB で実行） |

```
backend/   app/db.py（モデル）, app/main.py（API・順位計算SQL）, app/schemas.py, tests/
frontend/  src/App.tsx（ログイン・リーグ選択）, src/LeagueView.tsx（順位表・試合・チーム）, src/api.ts
smoke.sh   curl スモークテスト
```

## 起動手順（ローカル）

PostgreSQL 16 が `127.0.0.1:5432` で動いている前提です。

```bash
# DB 作成（初回のみ）
createdb -h 127.0.0.1 -U portfolio football_stats

# バックエンド
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export JWT_SECRET=$(openssl rand -hex 32)   # 必須。未設定だと起動しない
export DATABASE_URL=postgresql+psycopg://portfolio:portfolio@127.0.0.1:5432/football_stats  # 省略時もこの値
.venv/bin/uvicorn app.main:app --port 8000

# フロントエンド（別ターミナル）
cd frontend
npm install
npm run dev    # http://localhost:5173 （/api は 8000 番へプロキシ）
```

テーブルは起動時に自動で作成します（Alembic は使っていません）。

### docker-compose

`docker-compose.yml`（app + PostgreSQL 16）を同梱しています。
`JWT_SECRET=... docker compose up --build` で起動する想定ですが、構築環境に docker が無いため
**docker-compose での起動は確認していません**。

## テスト手順

```bash
cd backend
.venv/bin/pytest -q
```

`tests/conftest.py` が実 PostgreSQL にテスト専用 DB `football_stats_test` を作り、終了時に削除します。
接続先は `TEST_PG_ADMIN_URL`（既定 `postgresql://portfolio:portfolio@127.0.0.1:5432/postgres`、CREATEDB 権限が必要）で変えられます。

テストの範囲：認証（登録・ログイン・不正ログイン）、リーグ・チーム・試合の CRUD、
順位計算（勝点・得失点差・総得点・チーム名のタイブレークをそれぞれ踏むケース）、
試合のないチームが 0 で表に出ること、同一チーム対戦の 422、他人のデータが 404 で隠れること。

スモークテスト（バックエンド起動中に実行）：

```bash
./smoke.sh | tee logs/スモーク結果.log
```

## 検証環境と制約

- 検証環境：PostgreSQL 16（127.0.0.1:5432）、Python 3.12、Node v24。
- 順位計算 SQL は標準 SQL（CTE・GROUP BY・CASE・COALESCE・ROW_NUMBER）で書いていますが、検証は PostgreSQL 16 だけで、SQLite では未検証です。SQLite では `PRAGMA foreign_keys=ON` がないと ON DELETE CASCADE が効かず、チーム・リーグ削除時の連鎖削除が成り立ちません。
- `requirements.txt` は開発用（pytest・httpx）と分けていません。依存が少ない小さな作品なので、ファイルを1つに保つほうを選びました（invoice と同じ方針）。
- docker が無いため docker-compose は起動確認していません。
- **検証結果（2026-11-30 実施）**：
  - pytest：36件すべて PASS（実 PostgreSQL 16 上のテスト専用 DB `football_stats_test`。レビュー指摘の修正後に2回実行し、どちらも36 passed）
  - フロントエンド：`npm run build` 成功
  - curl スモーク（`smoke.sh`）成功：順位表が期待値と一致（`TABLE OK`）、同一チーム対戦は 422

## 仕様書との差分

- 仕様書 §2・§8-1 は「SQLite フォールバックで検証」としていますが、構築環境に PostgreSQL 16 が用意されたので、pytest もスモークも実 PostgreSQL で行う方針に変えています（PM 指示による）。
- 仕様書に書かれていない挙動を、次のとおり決めました：
  - チームを削除すると、そのチームの試合も削除されます（FK の ON DELETE CASCADE）。試合が残ると順位表と食い違うためです。リーグを削除した場合も、チームと試合をまとめて削除します。
  - 同じリーグにチーム名が重複すると 409、メールアドレスが重複すると 409 を返します。
  - 試合のチームが別リーグ所属、または存在しない場合は 422 を返します。
  - 得点は 0〜99 の整数です。
