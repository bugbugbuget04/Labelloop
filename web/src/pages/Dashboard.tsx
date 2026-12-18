import { useEffect, useState } from "react";
import { api, Project, Stats, User } from "../api";

export default function Dashboard({ user, project }: { user: User; project: Project }) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  const load = () => { api.stats(user.id, project.id).then(setStats).catch((e) => setError(e.message)); };
  useEffect(load, [user.id, project.id]);

  if (error) return <p className="error">{error}</p>;
  if (!stats) return <p className="hint">Loading…</p>;

  const labels = project.labels;
  const cell = (ai: string, final: string) =>
    stats.confusion.find((c) => c.ai_label === ai && c.final_label === final)?.count ?? 0;

  return (
    <div className="dashboard">
      <div className="tiles">
        <div className="tile"><span>{stats.total}</span>items</div>
        <div className="tile"><span>{stats.reviewed}</span>reviewed</div>
        <div className="tile">
          <span>{stats.agreement_pct === null ? "–" : `${stats.agreement_pct}%`}</span>AI agreed with the reviewer
        </div>
        <div className="tile"><span>{stats.human_only}</span>labelled by a human only</div>
      </div>

      <h3>Status</h3>
      <table>
        <tbody>
          {Object.entries(stats.by_status).map(([s, n]) => <tr key={s}><td>{s}</td><td>{n}</td></tr>)}
        </tbody>
      </table>

      <h3>What the AI said vs. the final label</h3>
      <p className="muted">Rows: the AI's label. Columns: the reviewer's final label. The diagonal is agreement.</p>
      <table className="confusion">
        <thead>
          <tr><th>AI ↓ / final →</th>{labels.map((l) => <th key={l}>{l}</th>)}</tr>
        </thead>
        <tbody>
          {labels.map((ai) => (
            <tr key={ai}>
              <th>{ai}</th>
              {labels.map((f) => <td key={f} className={ai === f ? "diag" : cell(ai, f) ? "off" : ""}>{cell(ai, f)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Reviewed per person</h3>
      <table>
        <tbody>
          {stats.per_reviewer.length === 0 && <tr><td>No reviews yet</td></tr>}
          {stats.per_reviewer.map((r) => <tr key={r.reviewer_id}><td>{r.name}</td><td>{r.reviewed}</td></tr>)}
        </tbody>
      </table>
      <button onClick={load}>Refresh</button>
    </div>
  );
}
