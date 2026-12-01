# Mission Control（全体管理ダッシュボード）

個人の取り組み（イニシアチブ）単位で「今やってる事全部」を一元管理する司令塔アプリ。
キャリア本線・並行線、副業、学習、投資、生活系の案件を横断して、「いま何が動いていて、次の一手と見直し日がいつか」を一画面で把握する。

見せ場は **ダッシュボードの自動集計とアラート判定を SQL 側でやる** こと。状態別・領域別の件数は `GROUP BY`、期限切れ／見直し日超過のアラートと直近7日の更新は `WHERE` で DB に判定させる（全件取得して Python で数えない）。
「自動化」の範囲は集計とアラート判定までで、通知・外部連携・スケジューラは作らない（理由は設計ドキュメント 4.3）。

- バックエンド：FastAPI / SQLAlchemy 2.0 / Pydantic v2 / psycopg（PostgreSQL）/ PyJWT / pytest
- フロントエンド：Vite + React + TypeScript（UI フレームワーク・ルーター・状態管理・グラフライブラリなし）
- 画面：ログイン／登録、ダッシュボード（件数集計＋アラート＋直近更新）、取り組み一覧（領域・状態で絞り込み）、取り組み詳細（編集＋進捗ログ追記）
- 設計の詳細（ER 図・API 一覧・具体クエリ・taskboard との違い）：[docs/設計ドキュメント.md](docs/設計ドキュメント.md)

## 検証環境

- **実 PostgreSQL 16（16.15）で検証済み。** pytest 14 件を SQLite フォールバックと実 PostgreSQL 16 の両方で実行して全 PASS。実 PostgreSQL でのテストは専用 DB `mission_control_test` を使用。curl スモーク（登録→ログイン→seed 10 件投入→取り組み作成→ダッシュボードの件数とアラート→done でアラート解除）も実 PostgreSQL 16 に接続したバックエンドで実施した。証跡は `logs/`（`検証結果.md`・`pytest結果.log`・`スモーク結果.log`・`スモーク結果-再検証.log`・`build結果.log`）。
- **docker-compose は起動未確認。** 構築環境に docker が無いため `docker-compose.yml` は同梱のみで、`docker compose up` は試していない。
- 検証時に使ったポート：バックエンド **8016**、Vite dev サーバー **5176**（同じマシンで他作品が 8000/5173 を使うため）。5176 での確認は一時的な Vite 設定（`/api` → `localhost:8016`）で行い、確認後に削除した。納品物の `frontend/vite.config.ts` は既定どおり `/api` → `localhost:8000`。

## 起動手順

### A. docker-compose（app + PostgreSQL）※起動未確認

```bash
export JWT_SECRET=$(openssl rand -hex 32)   # 必須。未設定だと compose の展開で失敗する
docker compose up --build                   # API: http://localhost:8000 （/docs で Swagger UI）
```

フロントエンドは別途起動する（下記 B の 3）。seed は `docker compose exec app python seed.py <メール>`。

### B. ローカル開発

1. DB を用意する。既定の `DATABASE_URL` は `postgresql+psycopg://mission:mission@localhost:5432/mission_control`（docker-compose の db）。既存の PostgreSQL を使う場合は差し替える：
   ```bash
   export DATABASE_URL=postgresql+psycopg://<user>:<pass>@127.0.0.1:5432/mission_control
   # PostgreSQL が無ければ SQLite でも動く: export DATABASE_URL=sqlite:///./mission.db
   ```
2. バックエンド
   ```bash
   cd backend
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   export JWT_SECRET=$(openssl rand -hex 32)   # 既定値は無く、未設定だと起動しない
   uvicorn app.main:app --reload --port 8000
   ```
   テーブルは起動時に自動作成される（Alembic は使わない）。
3. フロントエンド
   ```bash
   cd frontend
   npm install
   npm run dev                      # http://localhost:5173 （/api は localhost:8000 へプロキシ）
   ```

### C. seed（企画書の現在の取り組み10件を投入）

画面または API でユーザー登録した後、そのメールアドレスを指定して実行する（`DATABASE_URL` はバックエンドと同じものを設定しておく）。

```bash
cd backend
python seed.py you@example.com
# または
SEED_USER_EMAIL=you@example.com python seed.py
```

- 対象ユーザーの取り組みが **0 件のときだけ** 10 件を投入する（2 回目以降は `skip:` と表示して何もしない）。
- 期限（`next_action_due`）・見直し日（`review_on`）は企画書に日付として書ける事実が無いため **全件 null**。
  Intention の面接は取り組み 4 の次の一手テキストに「Intention 面接 12/5 15:00」と書いている（日付列には入れない）。
  取り組み 10（半年レビュー）は見直し日 null のまま、進捗ログに「約半年後に本線と並行線の入れ替え判定」を残す。
- 企画書の補足（「Loviasでリード実績づくり」など）は最初の進捗ログに入れる。
- 状態・優先度は企画書に書かれていないため実装者が判断して付けた（下記「仕様に無く、実装で決めたこと」）。

## テスト手順

```bash
cd backend
pytest -q                                       # DATABASE_URL 未設定 → 一時ディレクトリの SQLite で実行
DATABASE_URL=postgresql+psycopg://<user>:<pass>@127.0.0.1:5432/<test_db> pytest -q   # 実 PostgreSQL で実行
```

`tests/conftest.py` は `DATABASE_URL` が設定されていればそれを使い、未設定なら SQLite にフォールバックする。
**各テストの前に全テーブルを drop/create するので、消えて困るデータのある DB を指定しないこと。**
実 PostgreSQL でのテストはアプリ用の `mission_control` ではなく、テスト専用の `mission_control_test` を使うこと（スモークのデータを消さないため）。

テスト内容（14 件）：認証（登録・重複 409・誤パスワード 401・トークン必須・期限切れトークン 401）、取り組み CRUD とバリデーション、領域・状態の絞り込み、進捗ログ（時系列順・編集削除 API なし・取り組み削除でログも削除）、ダッシュボードの件数集計の数値検証（他人の分を数えない・0 件の区分も返す）、アラート判定（期限切れ／見直し日超過／当日は対象外／done は対象外／未来日は対象外／done にすると消える）、直近7日（8 日前は出ない・ログ追記で先頭に来る）、他人のデータが 404 で見えないこと、seed（10 件・2 回目は投入しない・日付列は null）。

フロントエンドのビルド確認：`cd frontend && npm run build`

### curl スモーク

```bash
API=http://localhost:8000/api
curl -s -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","name":"早坂","password":"password123"}'
TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
(cd backend && python seed.py me@example.com)
curl -s -X POST $API/initiatives -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"title\":\"期限切れの例\",\"area\":\"learning\",\"next_action_due\":\"$(date -d yesterday +%F)\"}"
curl -s $API/dashboard -H "Authorization: Bearer $TOKEN"   # status_counts / area_counts / overdue_actions に1件
```

実施結果は `logs/スモーク結果.log`。

## 仕様に無く、実装で決めたこと

- ダッシュボードのレスポンスはアラートを `overdue_actions`（次の一手の期限切れ）と `overdue_reviews`（見直し日超過）の 2 つの配列で返す。件数は 0 件の区分も 0 として返す
- 「当日を過ぎている」は `日付 < 当日`（当日が期限のものはまだアラートにしない）。「当日」は `APP_TZ` 環境変数（既定 `Asia/Tokyo`）の日付で判定する（サーバーが UTC でも日本時間の朝にアラートが遅れない）。「7 日以内」と `created_at` / `updated_at` はアプリサーバーの時計（UTC）で入れる（DB の `now()` は PostgreSQL と SQLite でタイムゾーンの扱いが違うため）。画面の日時は日本時間で表示する（`fmtDateTime` が UTC を JST に変換）
- 進捗ログの追記も取り組みの「更新」として `updated_at` を進める（直近7日に出る）
- 取り組み一覧は更新日時の新しい順。新規作成時の既定値は状態 `active`・優先度 `medium`
- PATCH は省略＝変更なし。明示的 `null` を許すのは `next_action` / `next_action_due` / `review_on` のみ（他は 422）
- 取り組みを削除すると進捗ログも削除する（ログ単体の削除は無い）
- seed の状態・優先度・領域は実装者の判断（例：「判定ゲート待ち」の自動取引は `waiting`、取り組み 5「Lovias新規事業」と 10「半年レビュー」は `career`）。テキストは企画書の文言を元にし、事実を足していない。ただし取り組み 4 の題名「副業：BeCreate／Intention」は企画書に題名が無いため実装者が付け、取り組み 6・7 の次の一手は企画書の状態記述を次の一手の文言に言い換えたもの。取り組み 10 の進捗ログは企画書の文言そのまま（「約半年後に本線と並行線の入れ替え判定」）
- 認証は invoice と同方式（PBKDF2 + JWT HS256、`JWT_SECRET` 必須、トークン 24 時間）。JWT ペイロードは `sub` と `exp` のみ
- 仕様書 §2 は「PostgreSQL 実機では未検証。SQLite フォールバックで検証した」と書く指示だが、仕様書作成後に実 PostgreSQL 16 が用意されたため、実態どおり「実 PostgreSQL 16 で検証済み」と記載した（`../ENV-制約メモ.md` の方針変更に従う）
