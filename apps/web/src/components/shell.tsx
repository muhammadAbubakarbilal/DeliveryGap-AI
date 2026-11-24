"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useRef, useState } from "react";
import { ArrowUpRight, Boxes, ChevronRight, LayoutGrid, LogOut, Menu, MessageSquareText, ShieldCheck, Waypoints, X } from "lucide-react";
import { api, message, type Session } from "@/lib/api";

const SessionContext = createContext<Session | null>(null);
export function useSession() {
  const context = useContext(SessionContext);
  if (!context) throw new Error("Session provider is missing");
  return context;
}

export function Shell({ session, children }: { session: Session; children: React.ReactNode }) {
  const pathname = usePathname();
  const projectSections: Record<string, string> = {
    documents: "Documents & sources",
    requirements: "Requirements & scope",
    analysis: "Client changes",
    evidence: "Delivery & evidence",
    github: "GitHub evidence",
    "delivery-intelligence": "Delivery review",
    risks: "Risks & attention",
    recovery: "Recovery",
    scenarios: "Scenarios",
    tasks: "Planning",
    approvals: "Project approvals",
    activity: "Project activity",
    assistant: "Project assistant",
    "evaluation-lab": "Evaluation Lab",
    "ai-inspector": "AI Inspector",
  };
  const routeParts = pathname.split("/").filter(Boolean);
  const sectionLabel = pathname.startsWith("/admin") ? "People & access"
    : routeParts[0] === "projects" ? routeParts.length === 1 ? "Projects" : projectSections[routeParts[2]] ?? "Project overview"
    : ({dashboard:"Home", clients:"Clients", approvals:"Reviews", assistant:"Project AI", "management-assistant":"Portfolio AI", reports:"Reports", settings:"Settings"}[routeParts[0]] ?? "Projects");
  const router = useRouter();
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const [mobileNavPath, setMobileNavPath] = useState<string | null>(null);
  const mobileNavOpen = mobileNavPath === pathname;
  const mobileNavButton = useRef<HTMLButtonElement>(null);
  function closeMobileNav() {
    setMobileNavPath(null);
  }
  async function logout() {
    setLeaving(true);
    try {
      await api("/auth/logout", { method: "POST" }, session.csrf_token);
      router.replace("/login"); router.refresh();
    }
    catch (e) { setError(message(e)); setLeaving(false); }
  }
  return <SessionContext value={session}><div className="app-layout">
    <aside className="sidebar">
      <Link className="brand" href="/projects"><span className="brand-mark"><Waypoints size={23} /></span><span>DeliveryGap<span className="brand-ai">AI</span></span></Link>
      <div className="workspace-label"><span className="workspace-icon">D</span><div>Engineering workspace<small>Internal workspace</small></div></div>
      <button
        ref={mobileNavButton}
        className="mobile-nav-toggle"
        type="button"
        aria-controls="workspace-navigation"
        aria-expanded={mobileNavOpen}
        onClick={() => setMobileNavPath(mobileNavOpen ? null : pathname)}
      >
        {mobileNavOpen ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
        {mobileNavOpen ? "Close menu" : "Menu"}
      </button>
      <nav id="workspace-navigation" aria-label="Main navigation" className={mobileNavOpen ? "sidebar-navigation is-open" : "sidebar-navigation"} onKeyDown={event => {
        if (event.key === "Escape" && mobileNavOpen) {
          closeMobileNav();
          mobileNavButton.current?.focus();
        }
      }}>
        <div className="sidebar-nav-group">
          <div className="nav-label">WORKSPACE</div>
          <Link className={`nav-item ${pathname === "/dashboard" ? "active" : ""}`} href="/dashboard" onClick={closeMobileNav}><LayoutGrid size={18} /> Home</Link>
          <Link className={`nav-item ${pathname.startsWith("/projects") ? "active" : ""}`} href="/projects" onClick={closeMobileNav}><LayoutGrid size={18} /> Projects <ChevronRight size={14} className="nav-arrow" /></Link>
          <Link className={`nav-item ${pathname === "/clients" ? "active" : ""}`} href="/clients" onClick={closeMobileNav}><Boxes size={18} /> Clients</Link>
        </div>
        <div className="sidebar-nav-group">
          <div className="nav-label">REVIEWS</div>
          <Link className={`nav-item ${pathname === "/approvals" ? "active" : ""}`} href="/approvals" onClick={closeMobileNav}><ShieldCheck size={18} /> Reviews</Link>
          <Link className={`nav-item ${pathname === "/reports" ? "active" : ""}`} href="/reports" onClick={closeMobileNav}><Boxes size={18} /> Reports</Link>
        </div>
        <div className="sidebar-nav-group">
          <div className="nav-label">TOOLS & ACCESS</div>
          <Link className={`nav-item ${pathname === "/assistant" ? "active" : ""}`} href="/assistant" onClick={closeMobileNav}><Waypoints size={18} /> Project AI</Link>
          {session.portfolio_assistant_access && <Link className={`nav-item ${pathname.startsWith("/management-assistant") ? "active" : ""}`} href="/management-assistant" onClick={closeMobileNav}><MessageSquareText size={18} /> Portfolio AI</Link>}
          <Link className={`nav-item ${pathname === "/settings" ? "active" : ""}`} href="/settings" onClick={closeMobileNav}><ShieldCheck size={18} /> Settings</Link>
          {session.user.is_admin && <Link className={`nav-item ${pathname.startsWith("/admin") ? "active" : ""}`} href="/admin/users" onClick={closeMobileNav}><ShieldCheck size={18} /> People & access</Link>}
        </div>
      </nav>
      <div className="sidebar-note"><Boxes size={21} /><strong>Evidence before assumptions.</strong><p>A shared place for approved scope, review decisions, and delivery evidence.</p><span>Scope to delivery <ArrowUpRight size={13} /></span></div>
      <div className="user-block"><span className="avatar">{session.user.display_name.slice(0, 2).toUpperCase()}</span><div><strong>{session.user.display_name}</strong><small>{session.portfolio_assistant_access ? "Portfolio administrator" : session.user.is_admin ? "Workspace administrator" : "Workspace member"}</small></div><button className="icon-button" onClick={logout} disabled={leaving} aria-label="Sign out"><LogOut size={17} /></button></div>
    </aside>
    <div className="main-column"><header className="topbar"><nav aria-label="Breadcrumb"><Link href="/dashboard">Workspace</Link><ChevronRight size={14} aria-hidden="true" /><span aria-current="page">{sectionLabel}</span></nav><span className="private-badge"><ShieldCheck size={13} /> Private workspace</span></header>
      <main id="main-content" tabIndex={-1}>{error && <div role="alert" className="alert">{error}</div>}{children}</main>
      <footer>DeliveryGap AI <span>Human decisions. Traceable evidence.</span></footer>
    </div>
  </div></SessionContext>;
}
