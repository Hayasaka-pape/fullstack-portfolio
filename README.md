# fullstack-portfolio

FastAPI + React（TypeScript）のポートフォリオ集。全16作を作品ごとのブランチに収録。
企画・仕様・受入はPM（AI）が担当し、実装とレビューは Claude Code の別セッション同士で
行うAI駆動開発で構築した。各作品に設計ドキュメントと画面レポート（スクリーンショット付き）がある。

## 作品一覧（ブランチ名 = 作品名）

### 第1弾：技術の見せ場（SQLite）
| ブランチ | 作品 | 見せる力 |
|---|---|---|
| taskboard | チームタスク管理 | 認証・権限、CRUD＋フィルタ＋ページング |
| booking | 予約システム | 二重予約の防止（DB制約＋トランザクション） |
| shop | ミニEC | 在庫の整合性、注文時点の価格スナップショット |
| blog | ブログ／CMS | 下書き／公開の状態遷移、N+1回避 |
| expense | 家計簿 | SQL集計（GROUP BY）、CSVエクスポート |

### 実用編：実際に使える道具（スタックを作品ごとに変更）
| ブランチ | 作品 | スタック |
|---|---|---|
| invoice | 請求書・見積書メーカー | PostgreSQL |
| job-tracker | 応募・選考管理 | SQLite |
| readlist | あとで読むリスト | MongoDB |
| habit | 習慣トラッカー | SQLite |
| subscriptions | サブスク管理 | MySQL |

### 第3弾：サッカー観戦＋評価枠
| ブランチ | 作品 | スタック |
|---|---|---|
| matchday | サッカー観戦プランナー | PostgreSQL |
| football-stats | 順位表ジェネレーター | PostgreSQL（集計SQL） |
| live-board | 実況ボード | WebSocket + Redis |
| graphql-api | GraphQLレシピAPI | Strawberry GraphQL |
| csv-analyzer | 非同期CSV集計ジョブ | Celery + Redis |

### 全体管理
| ブランチ | 作品 | スタック |
|---|---|---|
| mission-control | 取り組み全体の管理ダッシュボード | PostgreSQL |

## 企画書
- `企画書-5本セット.md` / `企画書-実用編5本.md` / `企画書-第3弾5本とスタック方針.md` /
  `企画書-第16作-mission-control.md`（本ブランチに収録）

## 進捗
- 完了：taskboard, booking, shop, blog, expense, invoice, job-tracker, readlist,
  habit, subscriptions, matchday, football-stats（12/16）
- 構築中：live-board, graphql-api, csv-analyzer, mission-control
