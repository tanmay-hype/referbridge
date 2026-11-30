"use client";

import { useCallback, useEffect, useState } from "react";

import { apiRequest } from "@/lib/api";

type Notification = {
  id: number;
  kind: string;
  title: string;
  message: string;
  created_at: string;
  read_at: string | null;
};

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function NotificationsPage() {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [error, setError] = useState("");

  const loadNotifications = useCallback(async () => {
    try {
      const rows = await apiRequest<Notification[]>("/api/v1/notifications");
      setNotifications(rows ?? []);
      setError("");
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Could not load notifications.",
      );
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(loadNotifications);
    const stream = new EventSource(`${API_BASE}/api/v1/notifications/stream`, {
      withCredentials: true,
    });
    stream.addEventListener("notification", () => {
      void loadNotifications();
    });
    return () => stream.close();
  }, [loadNotifications]);

  async function markRead(id: number) {
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { method: "POST" });
      setNotifications((current) =>
        current.map((item) =>
          item.id === id ? { ...item, read_at: new Date().toISOString() } : item,
        ),
      );
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Could not update notification.",
      );
    }
  }

  return (
    <main className="page notification-page">
      <p className="eyebrow">Updates</p>
      <h1>Notifications</h1>
      <p className="notification-intro">
        Referral activity and account updates appear here in real time.
      </p>
      {error ? <p className="notification-error" role="alert">{error}</p> : null}
      {notifications.length === 0 && !error ? (
        <p className="notification-empty">You&apos;re all caught up.</p>
      ) : (
        <ul className="notification-list">
          {notifications.map((notification) => (
            <li
              className={`notification-item${notification.read_at ? "" : " unread"}`}
              key={notification.id}
            >
              <div>
                <h2>{notification.title}</h2>
                <p>{notification.message}</p>
                <time dateTime={notification.created_at}>
                  {new Date(notification.created_at).toLocaleString()}
                </time>
              </div>
              {!notification.read_at ? (
                <button
                  className="notification-read"
                  onClick={() => void markRead(notification.id)}
                  type="button"
                >
                  Mark read
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
