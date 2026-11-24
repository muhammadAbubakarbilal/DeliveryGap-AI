"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, Check, ShieldCheck, Waypoints } from "lucide-react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

export default function Login() {
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [signup, setSignup] = useState(false);
  const [forgotPassword, setForgotPassword] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(""); setNotice(""); setBusy(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      if (forgotPassword) {
        const result = await api<{ message: string }>("/auth/password-reset/request", {
          method: "POST",
          body: JSON.stringify({ email: String(data.get("email")) }),
        });
        setNotice(result.message);
        setBusy(false);
      } else if (signup) {
        const credentials: components["schemas"]["LoginInput"] = {
          email: String(data.get("email")), password: String(data.get("password")),
        };
        const body: components["schemas"]["UserCreate"] = {
          ...credentials, display_name: String(data.get("display_name")),
        };
        const result = await api<{ message: string }>("/auth/signup", { method: "POST", body: JSON.stringify(body) });
        form.reset(); setSignup(false); setNotice(result.message); setBusy(false);
      } else {
        const credentials: components["schemas"]["LoginInput"] = {
          email: String(data.get("email")), password: String(data.get("password")),
        };
        await api("/auth/login", { method: "POST", body: JSON.stringify(credentials) });
        // Read the new session cookie without cached signed-out route data.
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign("/projects");
      }
    } catch (e) { setError(message(e)); setBusy(false); }
  }
  return <div className="login-layout">
    <section className="login-story">
      <div className="brand"><span className="brand-mark"><Waypoints /></span>DeliveryGap<span className="brand-ai">AI</span></div>
      <div><div className="eyebrow">CLARITY FROM SCOPE TO DELIVERY</div><h1>Keep the agreement<br />in the picture.</h1><p>Bring requirements, conversations, and delivery evidence together. Make every review decision traceable.</p><div className="story-steps">{["Start with approved scope", "Review changes with evidence", "Keep people in control"].map(x => <span key={x}><Check size={16} />{x}</span>)}</div></div>
      <small>Built for thoughtful engineering teams.</small>
    </section>
    <main id="main-content" className="login-main"><div className="login-card">
      <span className="private-badge"><ShieldCheck size={14} /> Internal workspace</span>
      <h2>{signup ? "Request an account." : forgotPassword ? "Reset your password." : "Welcome back."}</h2>
      <p>{signup ? "Sign up for access. A super admin will review and enable your account." : forgotPassword ? "Enter your workspace email and we’ll send a reset link if an active account matches." : "Sign in with your workspace email and password."}</p>
      {notice && <p role="status">{notice}</p>}
      <form onSubmit={submit}>
        {signup && <label>Full name<input name="display_name" required maxLength={100} autoComplete="name" /></label>}
        <label>Email address<input name="email" type="email" autoComplete="username" required maxLength={254} placeholder="you@company.com" /></label>
        {!forgotPassword && <label>Password<input name="password" type="password" autoComplete={signup ? "new-password" : "current-password"} required minLength={signup ? 12 : 1} maxLength={256} placeholder="Enter your password" aria-describedby={signup ? "password-help" : undefined} /></label>}{signup && <small id="password-help">Use at least 12 characters.</small>}
        {error && <div role="alert" className="alert">{error}</div>}
        <button className="primary full" disabled={busy}>{busy ? (signup ? "Submitting..." : forgotPassword ? "Sending..." : "Signing in...") : (signup ? "Request account" : forgotPassword ? "Send reset link" : "Sign in")}<ArrowRight size={17} /></button>
      </form>
      <div className="login-help">
        {forgotPassword ? <button type="button" className="text-button" disabled={busy} onClick={() => { setForgotPassword(false); setError(""); setNotice(""); }}>Back to sign in</button> : <button type="button" className="text-button" disabled={busy} onClick={() => { setSignup(!signup); setError(""); setNotice(""); }}>{signup ? "Back to sign in" : "Sign up"}</button>}
        {!signup && !forgotPassword && <button type="button" className="text-button" disabled={busy} onClick={() => { setForgotPassword(true); setError(""); setNotice(""); }}>Forgot password?</button>}
        {!forgotPassword && <p>Account approval and password resets are managed by your super admin.</p>}
      </div>
    </div></main>
  </div>;
}
