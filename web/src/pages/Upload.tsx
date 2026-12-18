import { useState } from "react";
import { api, Project, User } from "../api";

// Admins only: create a project, upload a CSV with a "text" column, run AI pre-labelling.
export default function Upload({ user, project, onCreated }:
  { user: User; project: Project | null; onCreated: (p: Project) => void }) {
  const [name, setName] = useState("");
  const [labels, setLabels] = useState("billing, bug, feature_request, account, other");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  if (user.role !== "admin") return <p className="hint">Only admins can create projects and upload data.</p>;

  const run = async (work: () => Promise<string>) => {
    setBusy(true);
    try { setMessage(await work()); } catch (e) { setMessage((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="upload">
      <div className="card">
        <h3>1. New project</h3>
        <input placeholder="project name" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="labels, comma separated" value={labels} onChange={(e) => setLabels(e.target.value)} />
        <button disabled={busy || !name} onClick={() => run(async () => {
          const p = await api.createProject(user.id, name, labels.split(",").map((l) => l.trim()).filter(Boolean));
          onCreated(p);
          return `Created ${p.name}.`;
        })}>Create</button>
      </div>

      <div className="card">
        <h3>2. Upload a CSV {project && <>to {project.name}</>}</h3>
        <p className="muted">It needs a header row with a <code>text</code> column. Duplicates are skipped.</p>
        <input type="file" accept=".csv,text/csv" disabled={!project || busy} onChange={(e) => {
          const file = e.target.files?.[0];
          if (file && project) run(async () => {
            const r = await api.upload(user.id, project.id, await file.text());
            return `Added ${r.inserted}, skipped ${r.skipped_duplicates} duplicates, ${r.invalid} blank rows.`;
          });
        }} />
      </div>

      <div className="card">
        <h3>3. Let the AI pre-label</h3>
        <button disabled={!project || busy} onClick={() => project && run(async () => {
          const r = await api.prelabel(user.id, project.id, 100);
          return `${r.labeler} labelled ${r.labeled}; ${r.failed} go to human-only review; ${r.remaining_pending} still waiting (press again).`;
        })}>Pre-label the next 100</button>
      </div>
      {message && <p className="muted">{message}</p>}
    </div>
  );
}
