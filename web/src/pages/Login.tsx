import { FormEvent, useState } from "react";
import { api, User } from "../api";

// Email + password. On success the API sets the login cookie and we get the user back.
export default function Login({ onLoggedIn }: { onLoggedIn: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLoggedIn(await api.login(email, password));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="login" onSubmit={submit}>
      <h2>Log in</h2>
      <label>
        Email
        <input type="email" autoComplete="username" value={email}
               onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>
        Password
        <input type="password" autoComplete="current-password" value={password}
               onChange={(e) => setPassword(e.target.value)} required />
      </label>
      <button disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}
