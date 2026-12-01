#!/usr/bin/env bash
# curl スモーク：登録→ログイン→リーグ作成→チーム登録→結果登録→順位表
# 使い方：バックエンドを 127.0.0.1:8000 で起動した状態で ./smoke.sh | tee logs/スモーク結果.log
set -euo pipefail
API=${API:-http://127.0.0.1:8000/api}
EMAIL="smoke-$(date +%s)@example.com"
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

echo "== register"; curl -sf -X POST "$API/auth/register" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"name\":\"smoke\",\"password\":\"password123\"}"; echo
echo "== login"
TOKEN=$(curl -sf -X POST "$API/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"password123\"}" | json "['access_token']")
H=(-H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json')
echo "token acquired"

echo "== create league"
LEAGUE=$(curl -sf -X POST "$API/leagues" "${H[@]}" -d '{"name":"Smoke League"}' | json "['id']")
echo "league_id=$LEAGUE"

echo "== create teams"
declare -A T
for name in Alpha Bravo Charlie Delta; do
  T[$name]=$(curl -sf -X POST "$API/leagues/$LEAGUE/teams" "${H[@]}" -d "{\"name\":\"$name\"}" | json "['id']")
  echo "$name=${T[$name]}"
done

echo "== post results"
post() { curl -sf -X POST "$API/leagues/$LEAGUE/matches" "${H[@]}" \
  -d "{\"home_team_id\":${T[$1]},\"away_team_id\":${T[$2]},\"home_score\":$3,\"away_score\":$4,\"played_on\":\"$5\"}"; echo; }
post Alpha Bravo 2 0 2026-04-01
post Charlie Alpha 1 1 2026-04-08
post Bravo Charlie 3 1 2026-04-15
# Delta は試合なし → 全項目 0 で表に出ることを確認する

echo "== same-team match (expect 422)"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$API/leagues/$LEAGUE/matches" "${H[@]}" \
  -d "{\"home_team_id\":${T[Alpha]},\"away_team_id\":${T[Alpha]},\"home_score\":1,\"away_score\":0,\"played_on\":\"2026-04-01\"}")
echo "$CODE"
if [ "$CODE" != "422" ]; then echo "expected 422, got $CODE" >&2; exit 1; fi

echo "== table"
TABLE=$(curl -sf "$API/leagues/$LEAGUE/table" "${H[@]}")
echo "$TABLE" | python3 -m json.tool
# 期待値：Alpha 4pt(+2) / Bravo 3pt(0, 得点3) / Charlie 1pt(-2) / Delta 0pt(0試合)
echo "$TABLE" | python3 -c "
import json, sys
rows = json.load(sys.stdin)
got = [(r['position'], r['team_name'], r['played'], r['won'], r['drawn'], r['lost'],
        r['goals_for'], r['goals_against'], r['goal_diff'], r['points']) for r in rows]
expected = [(1, 'Alpha', 2, 1, 1, 0, 3, 1, 2, 4), (2, 'Bravo', 2, 1, 0, 1, 3, 3, 0, 3),
            (3, 'Charlie', 2, 0, 1, 1, 2, 4, -2, 1), (4, 'Delta', 0, 0, 0, 0, 0, 0, 0, 0)]
assert got == expected, got
print('TABLE OK')
"
