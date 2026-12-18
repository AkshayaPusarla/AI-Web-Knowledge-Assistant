import { useEffect, useMemo, useState } from "react";
import { Bell, Check, CalendarDays, Ticket, Activity } from "lucide-react";

export default function NotificationsBell({ user }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [read, setRead] = useState([]);
  useEffect(() => {
    if (!user?.id) { setItems([]); return; }
    let cancelled = false;
    const load = () => {
      const token = localStorage.getItem("venue-demo-token");
      const headers = token ? { Authorization: "Bearer " + token } : {};
      Promise.all([
        fetch("/api/booking/bookings?user_id=" + user.id, { headers }).then(r => r.ok ? r.json() : []),
        fetch("/api/booking/tour-bookings?user_id=" + user.id, { headers }).then(r => r.ok ? r.json() : []),
        user.role === "owner" ? fetch("/api/websites/ingestion-jobs/?limit=8").then(r => r.ok ? r.json() : []) : Promise.resolve([]),
      ]).then(([bookings, tours, jobs]) => {
        if (cancelled) return;
        const rows = [];
        (Array.isArray(bookings) ? bookings : []).slice(0, 8).forEach(b => rows.push({
          id: "booking-" + b.id, icon: Ticket,
          title: user.role === "customer" ? "Booking confirmation" : "New venue booking",
          detail: b.venue_name + " · " + b.booking_date + " · " + b.slot,
          status: b.status,
        }));
        (Array.isArray(tours) ? tours : []).slice(0, 8).forEach(t => rows.push({
          id: "tour-" + t.id, icon: CalendarDays,
          title: user.role === "customer" ? "Tour reservation" : "Tour reservation received",
          detail: t.tour_title + " · " + t.visit_date + " · " + t.start_time,
          status: t.status,
        }));
        const jobRows = Array.isArray(jobs) ? jobs : jobs?.jobs || jobs?.items || [];
        jobRows.slice(0, 5).forEach(job => rows.push({
          id: "job-" + job.id, icon: Activity,
          title: "Website ingestion " + (job.status || "updated"),
          detail: job.website_url || job.url || ("Website #" + job.website_id),
          status: job.status,
        }));
        setItems(rows.slice(0, 16));
      }).catch(() => {});
    };
    load();
    const timer = window.setInterval(load, 30000);
    window.addEventListener("focus", load);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [user?.id, user?.role]);
  const unread = useMemo(() => items.filter(item => !read.includes(item.id)).length, [items, read]);
  if (!user) return null;
  return <div className="top-notifications">
    <button className="icon-button notification-bell" aria-label={unread + " unread notifications"} aria-expanded={open} onClick={() => setOpen(value => !value)}>
      <Bell size={19}/>{unread > 0 && <i/>}
    </button>
    {open && <section className="notification-popover">
      <header><div><strong>Notifications</strong><small>{unread} unread updates</small></div><button onClick={() => setRead(items.map(item => item.id))}><Check size={13}/> Mark all read</button></header>
      {items.length ? <div className="notification-list">{items.map(item => <article className={read.includes(item.id) ? "is-read" : ""} key={item.id}><span><item.icon size={16}/></span><div><strong>{item.title}</strong><p>{item.detail}</p><small>{item.status}</small></div><button aria-label="Mark notification read" onClick={() => setRead(old => old.includes(item.id) ? old : [...old,item.id])}><Check size={14}/></button></article>)}</div> : <p className="notification-empty">You're all caught up. New booking and workspace updates will appear here.</p>}
    </section>}
  </div>;
}
