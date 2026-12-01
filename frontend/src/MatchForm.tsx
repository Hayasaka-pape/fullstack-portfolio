import { useState, type FormEvent } from "react";
import { api, WATCH_TYPES, type Match, type Team } from "./api";

const toScore = (s: string) => (s === "" ? null : Number(s));
const fromScore = (n: number | null) => (n === null ? "" : String(n));

export function MatchForm({
  match,
  teams,
  onDone,
}: {
  match: Match | null;
  teams: Team[];
  onDone: () => void;
}) {
  const [teamId, setTeamId] = useState(match ? String(match.team_id) : "");
  const [opponent, setOpponent] = useState(match?.opponent ?? "");
  // サーバーは "YYYY-MM-DDTHH:MM:SS+09:00" で返す。秒まで保持しないと
  // 編集時にキックオフの秒が黙って切り捨てられるため、秒付きで扱う
  const [kickoff, setKickoff] = useState(match?.kickoff_at.slice(0, 19) ?? "");
  const [competition, setCompetition] = useState(match?.competition ?? "");
  const [venue, setVenue] = useState(match?.venue ?? "");
  const [watchType, setWatchType] = useState<string>(match?.watch_type ?? "");
  const [homeScore, setHomeScore] = useState(fromScore(match?.home_score ?? null));
  const [awayScore, setAwayScore] = useState(fromScore(match?.away_score ?? null));
  const [memo, setMemo] = useState(match?.memo ?? "");
  const [error, setError] = useState("");

  if (teams.length === 0) {
    return <p>先に「チーム」タブで応援チームを登録してください。</p>;
  }
  const selectedTeam = teamId || String(teams[0].id);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const body = {
      team_id: Number(selectedTeam),
      opponent,
      kickoff_at: `${kickoff}+09:00`,
      competition,
      venue,
      watch_type: watchType || null,
      home_score: toScore(homeScore),
      away_score: toScore(awayScore),
      memo,
    };
    try {
      if (match) await api("PATCH", `/matches/${match.id}`, body);
      else await api("POST", "/matches", body);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <form onSubmit={submit}>
      <h2>{match ? "試合を編集" : "試合を登録"}</h2>
      <label>
        チーム
        <select value={selectedTeam} onChange={(e) => setTeamId(e.target.value)}>
          {teams.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        対戦相手
        <input value={opponent} onChange={(e) => setOpponent(e.target.value)} required />
      </label>
      <label>
        キックオフ（日本時間）
        <input
          type="datetime-local"
          step={1}
          value={kickoff}
          onChange={(e) => setKickoff(e.target.value)}
          required
        />
      </label>
      <label>
        大会
        <input
          value={competition}
          onChange={(e) => setCompetition(e.target.value)}
          placeholder="J1リーグ、天皇杯 など"
        />
      </label>
      <label>
        場所／配信
        <input
          value={venue}
          onChange={(e) => setVenue(e.target.value)}
          placeholder="国立競技場、DAZN など"
        />
      </label>

      <h3>観戦記録</h3>
      <label>
        観戦形態
        <select value={watchType} onChange={(e) => setWatchType(e.target.value)}>
          <option value="">未記録</option>
          {WATCH_TYPES.map((w) => (
            <option key={w}>{w}</option>
          ))}
        </select>
      </label>
      <div className="row">
        <label>
          自チーム得点
          <input
            type="number"
            min={0}
            max={99}
            value={homeScore}
            onChange={(e) => setHomeScore(e.target.value)}
          />
        </label>
        <label>
          相手得点
          <input
            type="number"
            min={0}
            max={99}
            value={awayScore}
            onChange={(e) => setAwayScore(e.target.value)}
          />
        </label>
      </div>
      <label>
        一言メモ
        <textarea value={memo} onChange={(e) => setMemo(e.target.value)} maxLength={1000} />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button className="primary">保存</button>
        <button type="button" onClick={onDone}>
          キャンセル
        </button>
      </div>
    </form>
  );
}
