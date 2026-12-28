import { useEffect, useState } from "react";
import { api, ApiError, Project, User } from "./api";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Review from "./pages/Review";
import Upload from "./pages/Upload";

type Page = "review" | "dashboard" | "upload";

// The whole app is one page with three tabs. You log in first; the project you work on
// is picked at the top and remembered in the browser.
export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checked, setChecked] = useState(false); // have we asked the API "who am I?" yet
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(
    Number(localStorage.getItem("projectId")) || null);
  const [page, setPage] = useState<Page>("review");
  const [error, setError] = useState("");

  // Already logged in (the cookie is still valid)? Then skip the login form.
  useEffect(() => {
    api.me().then(setUser)
      .catch((e) => { if (!(e instanceof ApiError && e.status === 401)) setError(`Can't reach the API: ${e.message}`); })
      .finally(() => setChecked(true));
  }, []);

  const refreshProjects = () => {
    if (user) api.projects().then(setProjects).catch((e) => setError(e.message));
  };
  useEffect(refreshProjects, [user]);

  useEffect(() => {
    if (projectId) localStorage.setItem("projectId", String(projectId));
  }, [projectId]);

  const logout = async () => {
    await api.logout().catch(() => undefined);
    setUser(null);
    setProjects([]);
  };

  const project = projects.find((p) => p.id === projectId) ?? null;

  return (
    <div className="app">
      <header>
        <h1>LabelLoop</h1>
        <p className="tagline">AI labels first. A human reviews. The system tracks quality.</p>
        {user && (
          <>
            <div className="pickers">
              <span>{user.name} ({user.role}) <button className="link" onClick={logout}>Log out</button></span>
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
          </>
        )}
      </header>

      {error && <p className="error">{error}</p>}
      {checked && !user && <Login onLoggedIn={(u) => { setError(""); setUser(u); }} />}

      {user && page === "upload" && (
        <Upload user={user} project={project} onCreated={(p) => { refreshProjects(); setProjectId(p.id); }} />
      )}
      {user && page !== "upload" && !project && <p className="hint">Choose a project.</p>}
      {user && project && page === "review" && <Review user={user} project={project} />}
      {user && project && page === "dashboard" && <Dashboard user={user} project={project} />}

      <footer>
        <a href="https://github.com/bugbugbuget04/Labelloop">Code</a>
      </footer>
    </div>
  );
}
