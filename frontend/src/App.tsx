import { FormEvent, useCallback, useEffect, useState } from "react";

import { api, TOKEN_KEY } from "./api";
import { AdminWorkspace, EvaluatorWorkspace } from "./Workspace";
import type { User } from "./types";

type AuthResponse = {
  access_token: string;
  token_type: "bearer";
};

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [mode, setMode] = useState<"login" | "activate">("login");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const restoreSession = useCallback(async () => {
    if (!sessionStorage.getItem(TOKEN_KEY)) return;
    try {
      setUser(await api<User>("/api/auth/me"));
    } catch {
      sessionStorage.removeItem(TOKEN_KEY);
    }
  }, []);

  useEffect(() => {
    void restoreSession();
  }, [restoreSession]);

  function signOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setError("");
    setNotice("");
  }

  if (user) {
    return user.role === "admin" ? (
      <AdminWorkspace user={user} onSignOut={signOut} />
    ) : (
      <EvaluatorWorkspace user={user} onSignOut={signOut} />
    );
  }

  return (
    <main className="auth-page">
      <section className="intro-panel">
        <div className="intro-content">
          <div className="wordmark">
            <span className="wordmark-icon" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <span>OSM</span>
          </div>
          <div className="intro-copy">
            <p className="eyebrow">ON-SCREEN MARKING</p>
            <h1>Review with focus.<br />Mark with confidence.</h1>
            <p className="intro-description">
              Your secure workspace for reviewing and evaluating answer scripts.
            </p>
          </div>
          <div className="workflow-card">
            <div className="workflow-top">
              <span className="workflow-label">EVALUATION WORKFLOW</span>
              <span className="live-dot" />
            </div>
            <div className="workflow-steps">
              <div className="workflow-step complete">
                <span className="step-marker">✓</span>
                <span>Review script</span>
              </div>
              <span className="step-connector" />
              <div className="workflow-step active">
                <span className="step-marker">02</span>
                <span>Apply marks</span>
              </div>
              <span className="step-connector" />
              <div className="workflow-step">
                <span className="step-marker">03</span>
                <span>Submit review</span>
              </div>
            </div>
            <div className="paper-preview" aria-hidden="true">
              <div className="paper-topline">
                <span>ANSWER SCRIPT</span>
                <span>Q. 04</span>
              </div>
              <div className="paper-line long" />
              <div className="paper-line" />
              <div className="paper-line medium" />
              <div className="paper-mark">✓</div>
              <div className="paper-score">4 / 5</div>
            </div>
          </div>
          <p className="intro-footer">A considered approach to digital evaluation.</p>
        </div>
      </section>

      <section className="form-panel">
        <div className="form-wrap">
          <div className="mobile-wordmark">
            <span className="wordmark-icon" aria-hidden="true"><span /><span /><span /></span>
            <span>OSM</span>
          </div>
          <div className="form-heading">
            <p className="eyebrow">SECURE ACCESS</p>
            <h2>{mode === "login" ? "Welcome back" : "Set up your account"}</h2>
            <p>
              {mode === "login"
                ? "Sign in to continue to your marking workspace."
                : "Use the invitation details shared by your administrator."}
            </p>
          </div>
          {mode === "login" ? (
            <LoginForm
              busy={busy}
              error={error}
              setBusy={setBusy}
              setError={setError}
              setNotice={setNotice}
              setUser={setUser}
            />
          ) : (
            <ActivateForm
              busy={busy}
              error={error}
              setBusy={setBusy}
              setError={setError}
              setNotice={setNotice}
              onActivated={() => {
                setMode("login");
                setError("");
                setNotice("Password set. You can now sign in.");
              }}
            />
          )}
          {notice && <p className="form-success" role="status">{notice}</p>}
          <div className="form-bottom">
            <span>{mode === "login" ? "Evaluator joining for the first time?" : "Already set up?"}</span>
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setMode(mode === "login" ? "activate" : "login");
                setError("");
                setNotice("");
              }}
            >
              {mode === "login" ? "Set your password" : "Sign in"}
            </button>
          </div>
          <p className="security-note">
            <span aria-hidden="true">⌑</span>
            Protected access for authorized staff only
          </p>
        </div>
      </section>
    </main>
  );
}

type FormProps = {
  busy: boolean;
  error: string;
  setBusy: (busy: boolean) => void;
  setError: (error: string) => void;
  setNotice: (notice: string) => void;
};

function LoginForm({
  busy,
  error,
  setBusy,
  setError,
  setNotice,
  setUser,
}: FormProps & { setUser: (user: User) => void }) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await api<AuthResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      sessionStorage.setItem(TOKEN_KEY, result.access_token);
      setUser(await api<User>("/api/auth/me"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to sign in.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <label htmlFor="login-email">Email address</label>
      <div className="input-wrap">
        <span className="input-icon" aria-hidden="true">@</span>
        <input id="login-email" name="email" type="email" autoComplete="username" placeholder="you@example.com" required />
      </div>
      <label htmlFor="login-password">Password</label>
      <div className="input-wrap">
        <span className="input-icon lock-icon" aria-hidden="true">▣</span>
        <input id="login-password" name="password" type="password" autoComplete="current-password" placeholder="Enter your password" required />
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={busy}>
        {busy ? "Signing in..." : "Sign in"}
        <span aria-hidden="true">→</span>
      </button>
    </form>
  );
}

function ActivateForm({
  busy,
  error,
  setBusy,
  setError,
  setNotice,
  onActivated,
}: FormProps & { onActivated: () => void }) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    try {
      await api<User>("/api/auth/activate", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          setup_code: form.get("setup_code"),
          password: form.get("password"),
        }),
      });
      onActivated();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to set password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <label htmlFor="activate-email">Invited email address</label>
      <input id="activate-email" name="email" type="email" autoComplete="email" placeholder="you@example.com" required />
      <label htmlFor="setup-code">One-time setup code</label>
      <input id="setup-code" name="setup_code" type="text" autoComplete="off" placeholder="Paste the code from your administrator" required />
      <label htmlFor="new-password">Create a password</label>
      <input id="new-password" name="password" type="password" autoComplete="new-password" minLength={8} placeholder="At least 8 characters" required />
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={busy}>
        {busy ? "Setting up..." : "Set password"}
        <span aria-hidden="true">→</span>
      </button>
    </form>
  );
}

export default App;
