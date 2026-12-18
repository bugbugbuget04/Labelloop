import { useEffect, useState } from "react";
import { api, Project, User } from "./api";
import Dashboard from "./pages/Dashboard";
import Review from "./pages/Review";
import Upload from "./pages/Upload";

type Page = "review" | "dashboard" | "upload";

// The whole app is one page with three tabs. Who you are and which project you
// work on are picked at the top and remembered in the browser.
export default function App() {
  const [users, setUsers] = useState<User[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [userId, setUserId] = useState<number | null>(
    Number(localStorage.getItem("userId")) || null);
  const [projectId, setProjectId] = useState<number | null>(
    Number(localStorage.getItem("projectId")) || null);
  const [page, setPage] = useState<Page>("review");
  const [error, setError] = useState("");

  useEffect(() => {
    api.users().then(setUsers).catch((e) => setError(`Can't reach the API: ${e.message}`));
  }, []);

  const refreshProjects = () => {
    if (userId) api.projects(userId).then(setProjects).catch((e) => setError(e.message));
  };
  useEffect(refreshProjects, [userId]);

  useEffect(() => {
    if (userId) localStorage.setItem("userId", String(userId));
    if (projectId) localStorage.setItem("projectId", String(projectId));
  }, [userId, projectId]);

  const user = users.find((u) => u.id === userId) ?? null;
  const project = projects.find((p) => p.id === projectId) ?? null;

  return (
    <div className="app">
      <header>
        <h1>LabelLoop</h1>
        <p className="tagline">AI labels first. A human reviews. The system tracks quality.</p>
        <div className="pickers">
          <label>
            You are
            <select value={userId ?? ""} onChange={(e) => setUserId(Number(e.target.value) || null)}>
              <option value="">choose…</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
            </select>
          </label>
          <label>
            Project
            <select value={projectId ?? ""} onChange={(e) => setProjectId(Number(e.target.value) || null)}>
              <option value="">choose…</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
        </div>
        <nav>
          {(["review", "dashboard", "upload"] as Page[]).map((p) => (
            <button key={p} className={page === p ? "tab active" : "tab"} onClick={() => setPage(p)}>
              {p === "review" ? "Review" : p === "dashboard" ? "Dashboard" : "Upload"}
            </button>
          ))}
        </nav>
      </header>

      {error && <p className="error">{error}</p>}
      {!user && <p className="hint">Choose who you are to start. (Demo: there is no password.)</p>}

      {user && page === "upload" && (
        <Upload user={user} project={project} onCreated={(p) => { refreshProjects(); setProjectId(p.id); }} />
      )}
      {user && page !== "upload" && !project && <p className="hint">Choose a project.</p>}
      {user && project && page === "review" && <Review user={user} project={project} />}
      {user && project && page === "dashboard" && <Dashboard user={user} project={project} />}

      <footer>
        Demo identity only: anyone can pick any user. <a href="https://github.com/bugbugbuget04/LabelLoop">Code</a>
      </footer>
    </div>
  );
}
