"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Archive, Bell, Check, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useState, type MouseEvent } from "react";

import { useSession } from "@/components/layout/shell";
import { api, message, type NotificationItem, type NotificationPage } from "@/lib/api";

type Folder = "inbox" | "dismissed";
type Action = "read" | "unread" | "dismiss" | "restore";

export function NotificationCenter() {
  const session = useSession();
  const router = useRouter();
  const [folder, setFolder] = useState<Folder>("inbox");
  const [pageNumber, setPageNumber] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<NotificationPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api<NotificationPage>(
      `/notifications?folder=${folder}&page=${pageNumber}&page_size=20`,
      { signal: controller.signal },
    ).then(page => {
      setData(page);
      setError("");
    }).catch(reason => {
      if (!controller.signal.aborted) setError(message(reason));
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [folder, pageNumber, refresh]);

  useEffect(() => {
    if (folder !== "inbox") return;
    const timer = window.setInterval(() => setRefresh(value => value + 1), 60_000);
    return () => window.clearInterval(timer);
  }, [folder]);

  const runAction = useCallback(async (item: NotificationItem, action: Action) => {
    setBusyId(item.id);
    setError("");
    try {
      await api<NotificationItem>(
        `/notifications/${item.id}/${action}`,
        { method: "POST" },
        session.csrf_token,
      );
      setRefresh(value => value + 1);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusyId(null);
    }
  }, [session.csrf_token]);

  async function openNotification(event: MouseEvent<HTMLAnchorElement>, item: NotificationItem) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (busyId) return;
    setError("");
    if (!item.read_at) {
      try {
        await api<NotificationItem>(
          `/notifications/${item.id}/read`,
          { method: "POST" },
          session.csrf_token,
        );
      } catch (reason) {
        setError(message(reason));
        return;
      }
    }
    router.push(item.href);
  }

  function chooseFolder(value: Folder) {
    if (value === folder) {
      setLoading(true);
      setError("");
      setRefresh(current => current + 1);
      return;
    }
    setData(null);
    setLoading(true);
    setError("");
    setFolder(value);
    setPageNumber(1);
  }

  function choosePage(value: number) {
    setData(null);
    setLoading(true);
    setError("");
    setPageNumber(value);
  }

  function retry() {
    setLoading(true);
    setError("");
    setRefresh(value => value + 1);
  }

  return (
    <section className="notification-center">
      <header className="page-heading">
        <div>
          <div className="eyebrow">WORKSPACE</div>
          <h1>Notifications</h1>
          <p>Requests and project updates that need your attention.</p>
        </div>
      </header>
      {error && <div className="alert" role="alert">{error}<button type="button" onClick={retry}>Retry</button></div>}
      <div className="notification-toolbar">
        <div className="notification-folders" role="group" aria-label="Notification folder">
          <button type="button" aria-pressed={folder === "inbox"} onClick={() => chooseFolder("inbox")}>
            Inbox{data?.unread_count ? ` (${data.unread_count})` : ""}
          </button>
          <button type="button" aria-pressed={folder === "dismissed"} onClick={() => chooseFolder("dismissed")}>
            Dismissed
          </button>
        </div>
        {data && <span className="subtle">{data.total} {data.total === 1 ? "notification" : "notifications"}</span>}
      </div>
      {loading && !data && <p className="loading" role="status">Loading notifications…</p>}
      {!loading && !data && !error && <p className="empty-state">Notifications are unavailable right now.</p>}
      {data && data.items.length === 0 && (
        <div className="empty-state">
          <Bell size={25} aria-hidden="true" />
          <h2>{folder === "inbox" ? "You’re all caught up" : "No dismissed notifications"}</h2>
          <p>{folder === "inbox" ? "New requests and project updates will appear here." : "Dismissed items stay here so you can find them later."}</p>
        </div>
      )}
      {data && data.items.length > 0 && (
        <ol className="notification-list" aria-label={folder === "inbox" ? "Inbox notifications" : "Dismissed notifications"}>
          {data.items.map(item => (
            <li key={item.id}>
              <article className={`notification-item${item.read_at ? "" : " is-unread"}`}>
                <div className="notification-item-copy">
                  <div className="notification-item-heading">
                    <span className="badge">{item.category.replaceAll("_", " ")}</span>
                    {!item.read_at && <span className="notification-unread-label">New</span>}
                  </div>
                  <h2>{item.title}</h2>
                  {item.project_name && <p className="notification-project">{item.project_name}</p>}
                  <p>{item.message}</p>
                  <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                </div>
                <div className="notification-item-actions">
                  {folder === "inbox" ? (
                    <>
                      <Link href={item.href} onClick={event => void openNotification(event, item)}>Open</Link>
                      <button type="button" className="text-button" disabled={busyId !== null} onClick={() => void runAction(item, item.read_at ? "unread" : "read")}>
                        {item.read_at ? <RotateCcw size={15} aria-hidden="true" /> : <Check size={15} aria-hidden="true" />}
                        {item.read_at ? "Mark unread" : "Mark read"}
                      </button>
                      <button type="button" className="text-button" disabled={busyId !== null} onClick={() => void runAction(item, "dismiss")}>
                        <Archive size={15} aria-hidden="true" /> Dismiss
                      </button>
                    </>
                  ) : (
                    <button type="button" className="text-button" disabled={busyId !== null} onClick={() => void runAction(item, "restore")}>
                      <RotateCcw size={15} aria-hidden="true" /> Restore to inbox
                    </button>
                  )}
                </div>
              </article>
            </li>
          ))}
        </ol>
      )}
      {data && data.total > data.page_size && (
        <nav className="pagination" aria-label="Notification pages">
          <button type="button" disabled={pageNumber <= 1 || loading} onClick={() => choosePage(pageNumber - 1)}>Previous</button>
          <span>Page {pageNumber} of {Math.ceil(data.total / data.page_size)}</span>
          <button type="button" disabled={pageNumber >= Math.ceil(data.total / data.page_size) || loading} onClick={() => choosePage(pageNumber + 1)}>Next</button>
        </nav>
      )}
    </section>
  );
}
