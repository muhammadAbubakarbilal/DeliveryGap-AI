"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, ShieldCheck, Waypoints } from "lucide-react";
import { api, message } from "@/lib/api";

export default function ResetPasswordForm() {
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const value = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (value) {
      window.history.replaceState(null, "", window.location.pathname);
      // The token is read from the browser-only URL fragment, not a server request.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setToken(value);
    }
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setError("");
    setNotice("");
    setBusy(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    const password = String(data.get("password"));
    if (password !== String(data.get("confirm_password"))) {
      setError("The passwords do not match.");
      setBusy(false);
      return;
    }
    try {
      await api("/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token, password }),
      });
      setNotice("Your password has been changed. Sign in with your new password.");
      setToken(null);
      form.reset();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  return <div className="login-layout">
    <section className="login-story">
      <div className="brand"><span className="brand-mark"><Waypoints /></span>DeliveryGap<span className="brand-ai">AI</span></div>
      <div><div className="eyebrow">ACCOUNT RECOVERY</div><h1>Secure access,<br />back in your hands.</h1><p>Reset links are one-time use and expire after 30 minutes.</p></div>
      <small>Human decisions. Traceable evidence.</small>
    </section>
    <main id="main-content" className="login-main"><div className="login-card">
      <span className="private-badge"><ShieldCheck size={14} /> Internal workspace</span>
      <h2>Choose a new password.</h2>
      {!token && !notice && <p role="alert">This reset link is invalid, expired, or already used. Request a new link to continue.</p>}
      {notice && <p role="status">{notice}</p>}
      {token && <form onSubmit={submit}>
        <label>New password<input name="password" type="password" autoComplete="new-password" required minLength={12} maxLength={256} /></label>
        <small>Use at least 12 characters.</small>
        <label>Confirm new password<input name="confirm_password" type="password" autoComplete="new-password" required minLength={12} maxLength={256} /></label>
        {error && <div role="alert" className="alert">{error}</div>}
        <button className="primary full" disabled={busy}>{busy ? "Saving..." : "Set new password"}<ArrowRight size={17} /></button>
      </form>}
      <p><Link className="text-button" href="/login">Back to sign in</Link></p>
    </div></main>
  </div>;
}
