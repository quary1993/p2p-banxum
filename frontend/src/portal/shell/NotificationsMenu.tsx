// IP of Webby-Soft SRL.
// Notifications bell of the U33 header (design: #bxm-notification-dropdown .nd-dropdown): unread dot,
// latest items with their destination, "Mark all as read", "Clear" (QA 2026-12-07: removes the
// notifications from the list) and "View all notifications".
import { useState } from "react";
import type { InvestorNotifications } from "../../api/generated/banxumApi";
import { useT } from "../../i18n";
import { formatDate, formatDateTime } from "../../investorPortal/format";
import { notificationIcon, notificationRoute, notificationTone } from "../../investorPortal/notifications";
import type { AppRoute } from "../../investorPortal/types";
import { Dropdown, NiIcon, usePortalNav } from "../components";

const MAX_ITEMS = 5;

/** The design's destination line ("View investment →"), by the route the notification opens. */
function destinationLabel(route: AppRoute) {
  switch (route.name) {
    case "loan":
      return "View opportunity";
    case "investment":
    case "portfolio":
      return "View investment";
    case "balances":
      return "View account";
    case "transactions":
      return "View transactions";
    case "reports":
      return "View reports";
    case "documents":
      return "View documents";
    case "secondary":
      return "View resale market";
    default:
      return "View notification";
  }
}

export function NotificationsMenu({
  notifications,
  onMarkRead,
  onMarkAllRead,
  onClearAll
}: {
  notifications: InvestorNotifications | undefined;
  onMarkRead: (id: string) => void;
  onMarkAllRead: () => void;
  onClearAll?: () => Promise<void>;
}) {
  const t = useT();
  const nav = usePortalNav();
  const [clearing, setClearing] = useState(false);
  const [clearFailed, setClearFailed] = useState(false);
  const clearList = async () => {
    if (!onClearAll || clearing) return;
    setClearing(true);
    setClearFailed(false);
    try { await onClearAll(); } catch { setClearFailed(true); } finally { setClearing(false); }
  };
  const unread = notifications?.unread_count ?? 0;
  const items = (notifications?.notifications ?? []).slice(0, MAX_ITEMS);
  // QA 2026-12-04: the counter is for all notifications, the list for the most recent ones.
  // Unread notifications that are older than the list are named, so the two always agree.
  const olderUnread = Math.max(0, unread - items.filter((item) => item.unread).length);
  return (
    <Dropdown
      className="notification-dropdown me-n1"
      id="bxm-notification-dropdown"
      menuClassName="dropdown-menu-s1 nd-dropdown"
      menuSize="xl"
      toggle={<div className={`icon-status ${unread > 0 ? "icon-status-info is-unread" : "is-read"}`}><NiIcon name="bell" /></div>}
      toggleClassName="nk-quick-nav-icon"
      toggleLabel={t("Notifications")}
    >
      {(close) => (
        <>
          <div className="nd-dropdown-head">
            <div>
              <strong>{t("Notifications")}</strong>
              <span>{unread > 0 ? t("{count} unread", { count: unread }) : t("All read")}</span>
            </div>
            <a
              aria-label={t("Notification settings")}
              className="nd-dropdown-settings"
              href={nav.hrefFor("settings")}
              onClick={(event) => {
                event.preventDefault();
                close();
                nav.go("settings");
              }}
              title={t("Notification settings")}
            >
              <NiIcon name="setting" />
            </a>
            <button aria-label={t("Close notifications")} className="ra-dismiss ra-close-notifications" onClick={close} type="button">
              <NiIcon name="cross" />
            </button>
          </div>
          <div className="nd-dropdown-tools">
            <span>{t("Most recent")}</span>
            <span className="nd-dropdown-actions">
              {unread > 0 ? (
                <button className="nd-read-all" onClick={onMarkAllRead} type="button">{t("Mark all as read")}</button>
              ) : null}
              {onClearAll && items.length > 0 ? (
                <button aria-label={t("Clear all notifications")} className="nd-read-all nd-clear-all" disabled={clearing} onClick={() => void clearList()} title={t("Remove all notifications from this list")} type="button">{t("Clear")}</button>
              ) : null}
            </span>
          </div>
          <div className="nd-dropdown-list">
            {clearFailed ? <p className="nd-empty" role="alert">{t("Could not clear notifications. Try again.")}</p> : null}
            {items.length === 0 ? (
              <p className="nd-empty">{t("No notifications yet.")}</p>
            ) : (
              items.map((item) => {
                const route = notificationRoute(item);
                return (
                  <a
                    className={`nd-row nd-row-compact ${item.unread ? "is-unread" : ""} ${notificationTone(item) ? `is-${notificationTone(item)}` : ""}`.replace(/\s+/g, " ").trim()}
                    href={nav.hrefFor(route.name, route.params)}
                    key={item.id}
                    onClick={(event) => {
                      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                      event.preventDefault();
                      if (item.unread) onMarkRead(item.id);
                      close();
                      nav.go(route.name, route.params);
                    }}
                  >
                    <span aria-hidden="true" className="nd-icon"><NiIcon name={notificationIcon(item)} /></span>
                    <span className="nd-content">
                      <span className="nd-title">
                        {item.title}
                        {item.unread ? <span aria-label={t("Unread")} className="nd-unread-dot" role="img" /> : <span aria-label={t("Read")} className="nd-read-check" role="img"><NiIcon name="check" /></span>}
                      </span>
                      {item.body ? <span className="nd-description">{item.body}</span> : null}
                    </span>
                    <span className="nd-row-meta">
                      <time dateTime={item.created_at} title={formatDateTime(item.created_at)}>{formatDate(item.created_at)}</time>
                      <span className="nd-destination">{t(destinationLabel(route))} <NiIcon name="arrow-right" /></span>
                    </span>
                  </a>
                );
              })
            )}
          </div>
          <div className="nd-dropdown-foot">
            <a
              href={nav.hrefFor("notifications")}
              onClick={(event) => {
                event.preventDefault();
                close();
                nav.go("notifications");
              }}
            >
              {olderUnread > 0 ? t("View all notifications ({count} older unread)", { count: olderUnread }) : t("View all notifications")} <NiIcon name="arrow-right" />
            </a>
          </div>
        </>
      )}
    </Dropdown>
  );
}
