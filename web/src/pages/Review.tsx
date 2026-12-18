import { useCallback, useEffect, useState } from "react";
import { api, ApiError, Item, Project, User } from "../api";

// The review screen: one item at a time. A = approve, C = correct, R = reject.
export default function Review({ user, project }: { user: User; project: Project }) {
  const [item, setItem] = useState<Item | null>(null);
  const [empty, setEmpty] = useState(false);
  const [correcting, setCorrecting] = useState(false);
  const [choice, setChoice] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const canReview = user.role === "reviewer" || user.role === "admin";

  const loadNext = useCallback(async () => {
    setCorrecting(false);
    setChoice("");
    try {
      const next = await api.next(user.id, project.id);
      setItem(next);
      setEmpty(next === null);
    } catch (e) {
      setMessage((e as Error).message);
    }
  }, [user.id, project.id]);

  useEffect(() => {
    if (canReview) loadNext();
  }, [canReview, loadNext]);

  const decide = useCallback(async (decision: string, finalLabel?: string) => {
    if (!item || busy) return;
    setBusy(true);
    try {
      await api.review(user.id, item.id, decision, finalLabel);
      setMessage(`Saved: ${decision}${finalLabel ? ` → ${finalLabel}` : ""}`);
      await loadNext();
    } catch (e) {
      // 409 = this item is no longer yours (your 10-minute lock ran out): get a fresh one.
      if (e instanceof ApiError && e.status === 409) {
        setMessage(`${e.message}. Loading the next item.`);
        await loadNext();
      } else {
        setMessage((e as Error).message);
      }
    } finally {
      setBusy(false);
    }
  }, [item, busy, user.id, loadNext]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!item || e.target instanceof HTMLSelectElement) return;
      const key = e.key.toLowerCase();
      if (key === "a" && item.ai_label) decide("approve");
      if (key === "c") setCorrecting(true);
      if (key === "r") decide("reject");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [item, decide]);

  if (!canReview) return <p className="hint">Only reviewers and admins can review. Pick another user.</p>;
  if (empty) return (
    <div className="card">
      <p>Nothing left to review in {project.name}.</p>
      <button onClick={loadNext}>Check again</button>
      {message && <p className="muted">{message}</p>}
    </div>
  );
  if (!item) return <p className="hint">Loading…</p>;

  return (
    <div className="card">
      <p className="muted">Item #{item.id}</p>
      <pre className="item-text">{item.text}</pre>
      {item.ai_label ? (
        <p className="ai">
          AI says <strong>{item.ai_label}</strong>
          {item.ai_confidence !== null && <> ({Math.round(item.ai_confidence * 100)}% sure)</>}
        </p>
      ) : (
        <p className="ai warn">The AI couldn't label this one. Choose the label yourself.</p>
      )}
      <div className="actions">
        <button className="approve" disabled={!item.ai_label || busy} onClick={() => decide("approve")}>
          Approve (A)
        </button>
        <button disabled={busy} onClick={() => setCorrecting(true)}>Correct (C)</button>
        <button className="reject" disabled={busy} onClick={() => decide("reject")}>Reject (R)</button>
      </div>
      {correcting && (
        <div className="correct">
          <select autoFocus value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">correct label…</option>
            {item.labels.filter((l) => l !== item.ai_label).map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
          <button disabled={!choice || busy} onClick={() => decide("correct", choice)}>Save</button>
        </div>
      )}
      {message && <p className="muted">{message}</p>}
    </div>
  );
}
