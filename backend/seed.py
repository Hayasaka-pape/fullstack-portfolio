"""企画書（../企画書-第16作-mission-control.md）の「現在の取り組み」10件を投入する。

使い方: python seed.py you@example.com   （または SEED_USER_EMAIL=you@example.com python seed.py）
対象ユーザーの取り組みが 0 件のときだけ投入する。期限・見直し日は企画書に日付列として
書ける事実が無いため全件 null。企画書の補足は最初の進捗ログに残す。
"""
import os
import sys

from sqlalchemy import func, select

from app.db import Base, Initiative, ProgressLog, SessionLocal, User, engine

# (title, area, status, priority, next_action, 進捗ログ)。status / priority は企画書に無いため実装者が判断
SEED = [
    ("バックエンドPL/PM（本線）", "career", "active", "high",
     "PL/PM案件の打診", "Loviasでリード実績づくり"),
    ("データ路線（並行線・保険）", "career", "active", "medium",
     "データ案件は機会的に", "ポートフォリオ2本完成"),
    ("ポートフォリオ群の構築（バックエンド15本＋データ2本）", "learning", "active", "high",
     None, None),
    ("副業：BeCreate／Intention", "sidejob", "active", "high",
     "BeCreate の結果確認（Indeed未読メッセージ）／Intention 面接 12/5 15:00", None),
    ("Lovias新規事業：フェーズ0準備", "career", "active", "medium",
     "フェーズ0準備（12月）", None),
    ("投資：買いホールド計画", "investment", "waiting", "medium",
     "SPY -15% のディップ監視（1回目は未執行）", None),
    ("自動取引：フォワードペーパー検証", "investment", "waiting", "medium",
     "判定ゲート待ち", "2トラック＋Polymarket較正"),
    ("ポイ活：公開ページ巡回", "life", "active", "low",
     None, "毎朝9:38、通知は新着高額案件のみ"),
    ("物件探し：府中・分倍河原周辺", "life", "active", "medium",
     None, "条件は別途管理"),
    ("半年レビュー：本線と並行線の入れ替え判定", "career", "waiting", "medium",
     None, "約半年後に本線と並行線の入れ替え判定"),
]


def main() -> None:
    email = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SEED_USER_EMAIL", "")).strip().lower()
    if not email:
        sys.exit("usage: python seed.py <登録済みメールアドレス>（または SEED_USER_EMAIL）")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            sys.exit(f"user not found: {email}（先に /api/auth/register で登録する）")
        count = db.scalar(select(func.count()).select_from(Initiative).where(Initiative.user_id == user.id))
        if count:
            print(f"skip: {email} には既に {count} 件の取り組みがある")
            return
        for title, area, status, priority, next_action, memo in SEED:
            ini = Initiative(user_id=user.id, title=title, area=area, status=status,
                             priority=priority, next_action=next_action)
            if memo:
                ini.logs.append(ProgressLog(body=memo))
            db.add(ini)
        db.commit()
        print(f"seeded {len(SEED)} initiatives for {email}")


if __name__ == "__main__":
    main()
