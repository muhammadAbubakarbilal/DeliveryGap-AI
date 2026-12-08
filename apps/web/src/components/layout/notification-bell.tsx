"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Bell, X } from "lucide-react";
import { useEffect, useRef, useState, type MouseEvent } from "react";

import { api, message, type NotificationItem, type NotificationPage } from "@/lib/api";

export function NotificationBell({ csrfToken }: { csrfToken: string }) {
  const pathname = usePathname();
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [unreadCount, setUnreadCount] = useState<number | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [panelLoading, setPanelLoading] = useState(false);
  const [panelError, setPanelError] = useState("");
  const [panelRefresh, setPanelRefresh] = useState(0);

  useEffect(() => {
    let controller: AbortController | null = null;
    const refresh = () => {
      controller?.abort();
      const request = new AbortController();
      controller = request;
      api<NotificationPage>(
        "/notifications?folder=inbox&page=1&page_size=1",
        { signal: request.signal },
      ).then(page => {
        setUnreadCount(page.unread_count);
        setUnavailable(false);
      }).catch(() => {
        if (!request.signal.aborted) {
          setUnreadCount(null);
          setUnavailable(true);
        }
      });
    };

    refresh();
    const timer = window.setInterval(refresh, 60_000);
    return () => {
      window.clearInterval(timer);
      controller?.abort();
    };
  }, [pathname]);

  useEffect(() => {
    if (!isOpen) return;
    const request = new AbortController();
    api<NotificationPage>(
      "/notifications?folder=inbox&page=1&page_size=5",
      { signal: request.signal },
    ).then(page => {
      setItems(page.items);
      setUnreadCount(page.unread_count);
      setPanelError("");
    }).catch(reason => {
      if (!request.signal.aborted) setPanelError(message(reason));
    }).finally(() => {
      if (!request.signal.aborted) setPanelLoading(false);
    });
    return () => request.abort();
  }, [isOpen, panelRefresh]);

  useEffect(() => {
    if (!isOpen) return;
    panelRef.current?.focus();
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !containerRef.current?.contains(event.target)) {
        setIsOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  const label = unavailable
    ? "Notifications, unread count unavailable"
    : `Notifications${unreadCount ? `, ${unreadCount} unread` : ""}`;

  function togglePanel() {
    if (isOpen) {
      setIsOpen(false);
      return;
    }
    setItems([]);
    setPanelLoading(true);
    setPanelError("");
    setIsOpen(true);
  }

  function retryPanel() {
    setPanelLoading(true);
    setPanelError("");
    setPanelRefresh(value => value + 1);
  }

  async function openNotification(event: MouseEvent<HTMLAnchorElement>, item: NotificationItem) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (!item.read_at) {
      try {
        await api<NotificationItem>(
          `/notifications/${item.id}/read`,
          { method: "POST" },
          csrfToken,
        );
      } catch (reason) {
        setPanelError(message(reason));
        return;
      }
      setUnreadCount(count => count === null ? null : Math.max(0, count - 1));
    }
    setIsOpen(false);
    router.push(item.href);
  }

  return (
    <div className="notification-control" ref={containerRef}>
      <button
        ref={triggerRef}
        className="notification-bell"
        type="button"
        aria-label={label}
        aria-haspopup="dialog"
        aria-expanded={isOpen}
        aria-controls="notification-popover"
        onClick={togglePanel}
      >
        <Bell size={17} aria-hidden="true" />
        {unreadCount !== null && unreadCount > 0 && (
          <span className="notification-bell-count" aria-hidden="true">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
        {unavailable && <span className="sr-only">Unread notifications could not be loaded.</span>}
      </button>
      <div
        ref={panelRef}
        id="notification-popover"
        className="notification-popover"
        role="dialog"
        aria-labelledby="notification-popover-title"
        tabIndex={-1}
        hidden={!isOpen}
      >
        <header className="notification-popover-header">
          <h2 id="notification-popover-title">Notifications</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Close notifications"
            onClick={() => {
              setIsOpen(false);
              triggerRef.current?.focus();
            }}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        {panelError && (
          <div className="alert notification-popover-error" role="alert">
            {panelError}
            <button type="button" onClick={retryPanel}>Retry</button>
          </div>
        )}
        <div aria-live="polite" aria-busy={panelLoading}>
          {panelLoading && items.length === 0 && <p className="notification-popover-status" role="status">Loading notifications…</p>}
          {!panelLoading && !panelError && items.length === 0 && (
            <p className="notification-popover-status" role="status">You’re all caught up.</p>
          )}
          {items.length > 0 && (
            <ul className="notification-popover-list" aria-label="Recent notifications">
              {items.map(item => (
                <li key={item.id}>
                  <Link
                    className={`notification-preview${item.read_at ? "" : " is-unread"}`}
                    href={item.href}
                    prefetch={false}
                    onClick={event => void openNotification(event, item)}
                  >
                    <span className="notification-preview-heading">
                      <strong>{item.title}</strong>
                      {!item.read_at && <span className="notification-preview-new">New</span>}
                    </span>
                    {item.project_name && <span className="notification-preview-project">{item.project_name}</span>}
                    <span className="notification-preview-message">{item.message}</span>
                    <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        <footer className="notification-popover-footer">
          <Link href="/notifications" onClick={() => setIsOpen(false)}>See all notifications</Link>
        </footer>
      </div>
    </div>
  );
}
