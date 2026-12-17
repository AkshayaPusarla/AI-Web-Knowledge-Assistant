import { useEffect, useState } from "react";
import { CalendarDays, Clock3, MapPin, Users, Ticket, Plus, Pencil, Trash2 } from "lucide-react";

const API = "/api/booking";
async function tourRequest(path, options = {}) {
  const token = localStorage.getItem("venue-demo-token");
  const response = await fetch(API + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}), ...(options.headers || {}) },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "The tour request could not be completed.");
  return data;
}
const today = new Date().toISOString().slice(0, 10);
const currency = value => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value || 0);

export function CustomerTours({ user, venues }) {
  const [tours, setTours] = useState([]);
  const [reservations, setReservations] = useState([]);
  const [selected, setSelected] = useState({});
  const [dates, setDates] = useState({});
  const [times, setTimes] = useState({});
  const [guests, setGuests] = useState({});
  const [availability, setAvailability] = useState({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState("");
  async function load() {
    const [tourRows, bookingRows] = await Promise.all([
      tourRequest("/tours"),
      user ? tourRequest("/tour-bookings?user_id=" + user.id) : Promise.resolve([]),
    ]);
    setTours(tourRows); setReservations(bookingRows);
  }
  useEffect(() => { load().catch(e => setMessage(e.message)); }, [user?.id]);
  async function check(tour) {
    const date = dates[tour.id] || today;
    try {
      const result = await tourRequest("/tours/" + tour.id + "/availability?visit_date=" + date);
      setAvailability(old => ({ ...old, [tour.id]: result.slots }));
      setTimes(old => ({ ...old, [tour.id]: result.slots.find(s => s.available)?.time || "" }));
    } catch (e) { setMessage(e.message); }
  }
  async function reserve(tour) {
    if (!user) { setMessage("Please sign in with a customer account to reserve a tour."); return; }
    if (!dates[tour.id] || !times[tour.id]) { setMessage("Choose a visit date and an available tour time first."); return; }
    setBusy(String(tour.id)); setMessage("");
    try {
      const result = await tourRequest("/tours/" + tour.id + "/bookings", {
        method: "POST", body: JSON.stringify({ user_id: user.id, visit_date: dates[tour.id], start_time: times[tour.id], guests: Number(guests[tour.id] || 1) })
      });
      setMessage("Tour reserved successfully. Confirmation: " + result.confirmation_code);
      await load();
      await check(tour);
    } catch (e) { setMessage(e.message); }
    finally { setBusy(""); }
  }
  async function cancel(item) {
    if (!window.confirm("Cancel tour reservation " + item.confirmation_code + "?")) return;
    try { await tourRequest("/tour-bookings/" + item.id + "/cancel?user_id=" + user.id, { method: "POST" }); setMessage("Tour reservation cancelled."); await load(); }
    catch (e) { setMessage(e.message); }
  }
  return <main className="content-section tours-workspace">
    <div className="section-head"><div><span className="eyebrow">DISCOVER EXPERIENCES</span><h2>Guided tours</h2><p>Explore venues with hosted experiences and reserve a time that works for you.</p></div></div>
    {message && <p className="tour-feedback" role="status">{message}</p>}
    <div className="tour-grid">{tours.map(tour => <article className="tour-card" key={tour.id}>
      <div className={"tour-card-art " + tour.category}><span>{tour.category === "golf" ? "⛳ COURSE EXPERIENCE" : "🍽 VENUE EXPERIENCE"}</span></div>
      <div className="tour-card-body"><span className="eyebrow">{tour.venue_name}</span><h3>{tour.title}</h3><p>{tour.description}</p>
        <div className="tour-facts"><span><Clock3 size={14}/>{tour.duration_minutes} min</span><span><Users size={14}/>Up to {tour.capacity} guests</span><span><MapPin size={14}/>{tour.venue_city}</span></div>
        <strong className="tour-price">{currency(tour.price)} <small>/ guest</small></strong>
        <label>Visit date<input type="date" min={today} value={dates[tour.id] || ""} onChange={e => { setDates(old => ({...old,[tour.id]:e.target.value})); setAvailability(old => ({...old,[tour.id]:[]})); }}/></label>
        <button className="tour-secondary-button" onClick={() => check(tour)}>Check tour times</button>
        {availability[tour.id]?.length > 0 && <label>Available time<select value={times[tour.id] || ""} onChange={e => setTimes(old => ({...old,[tour.id]:e.target.value}))}><option value="">Select a time</option>{availability[tour.id].map(slot => <option key={slot.time} value={slot.time} disabled={!slot.available}>{slot.time} · {slot.remaining_capacity} places left</option>)}</select></label>}
        <label>Guests<select value={guests[tour.id] || 1} onChange={e => setGuests(old => ({...old,[tour.id]:e.target.value}))}>{[1,2,3,4,5,6,8,10].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
        <button className="tour-primary-button" disabled={busy === String(tour.id)} onClick={() => reserve(tour)}>{busy === String(tour.id) ? "Reserving…" : "Reserve tour"}</button>
      </div>
    </article>)}</div>
    <section className="tour-reservations"><div className="section-head"><div><span className="eyebrow">YOUR EXPERIENCES</span><h2>My tour reservations</h2></div></div>
      {reservations.length ? reservations.map(item => <article className="tour-reservation-row" key={item.id}><div><strong>{item.tour_title}</strong><p>{item.venue_name} · {item.visit_date} · {item.start_time} · {item.guests} guest(s)</p><small>{item.confirmation_code} · {item.status}</small></div><b>{currency(item.amount)}</b>{item.status === "confirmed" && item.visit_date >= today && <button className="tour-secondary-button" onClick={() => cancel(item)}>Cancel</button>}</article>) : <p className="tour-empty">You haven't reserved a tour yet.</p>}
    </section>
  </main>;
}

export function ManagerTours({ user, venue }) {
  const blank = { title: "", description: "", duration_minutes: 45, price: 0, capacity: 10, start_times: "10:00 AM, 02:00 PM" };
  const [tours, setTours] = useState([]);
  const [reservations, setReservations] = useState([]);
  const [form, setForm] = useState(blank);
  const [editing, setEditing] = useState(null);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  async function load() {
    const [a,b] = await Promise.all([
      tourRequest("/manager/tours?user_id=" + user.id),
      tourRequest("/manager/tour-bookings?user_id=" + user.id),
    ]);
    setTours(a); setReservations(b);
  }
  useEffect(() => { load().catch(e => setMessage(e.message)); }, [user.id]);
  function edit(tour) {
    setEditing(tour.id);
    setForm({ title: tour.title, description: tour.description, duration_minutes: tour.duration_minutes, price: tour.price, capacity: tour.capacity, start_times: tour.start_times.join(", ") });
  }
  async function save(event) {
    event.preventDefault(); setSaving(true); setMessage("");
    const payload = { user_id: user.id, ...form, start_times: form.start_times.split(",").map(x => x.trim()).filter(Boolean) };
    try {
      await tourRequest(editing ? "/manager/tours/" + editing : "/manager/tours", { method: editing ? "PUT" : "POST", body: JSON.stringify(payload) });
      setForm(blank); setEditing(null); setMessage("Tour details saved."); await load();
    } catch (e) { setMessage(e.message); }
    finally { setSaving(false); }
  }
  async function remove(tour) {
    if (!window.confirm("Remove " + tour.title + " from customer discovery?")) return;
    try { await tourRequest("/manager/tours/" + tour.id + "?user_id=" + user.id, { method: "DELETE" }); setMessage("Tour removed from discovery."); await load(); }
    catch (e) { setMessage(e.message); }
  }
  return <section className="manager-venue-section tours-manager">
    <div className="section-head"><div><span className="eyebrow">EXPERIENCE MANAGEMENT</span><h2>Tours for {venue?.name || "your venue"}</h2><p>Create experiences customers can discover and reserve. Only your assigned venue's tours are managed here.</p></div></div>
    {message && <p className="tour-feedback" role="status">{message}</p>}
    <form className="tour-manager-form" onSubmit={save}><h3>{editing ? "Edit tour" : "Create a tour"}</h3>
      <label>Tour name<input required minLength="3" value={form.title} onChange={e => setForm(old => ({...old,title:e.target.value}))} placeholder="e.g. Guided course experience"/></label>
      <label>Description<textarea rows="3" value={form.description} onChange={e => setForm(old => ({...old,description:e.target.value}))} placeholder="What will guests experience?"/></label>
      <div className="tour-form-grid"><label>Duration (minutes)<input type="number" min="10" max="480" value={form.duration_minutes} onChange={e => setForm(old => ({...old,duration_minutes:Number(e.target.value)}))}/></label><label>Price per guest (₹)<input type="number" min="0" value={form.price} onChange={e => setForm(old => ({...old,price:Number(e.target.value)}))}/></label><label>Capacity per time<input type="number" min="1" max="500" value={form.capacity} onChange={e => setForm(old => ({...old,capacity:Number(e.target.value)}))}/></label></div>
      <label>Start times (comma separated)<input value={form.start_times} onChange={e => setForm(old => ({...old,start_times:e.target.value}))} placeholder="10:00 AM, 02:00 PM"/></label>
      <div className="tour-form-actions"><button className="tour-primary-button" disabled={saving}>{saving ? "Saving…" : editing ? "Save changes" : "Create tour"}</button>{editing && <button type="button" className="tour-secondary-button" onClick={() => {setEditing(null);setForm(blank);}}>Cancel edit</button>}</div>
    </form>
    <h3 className="tour-subheading">Your published tours</h3>
    {tours.length ? <div className="tour-manager-list">{tours.map(tour => <article className="tour-manager-row" key={tour.id}><div><strong>{tour.title}</strong><p>{tour.duration_minutes} min · {currency(tour.price)} per guest · Capacity {tour.capacity}</p><small>{tour.start_times.join(" · ")}</small></div><div><button className="tour-secondary-button" onClick={() => edit(tour)}><Pencil size={14}/> Edit</button><button className="tour-secondary-button danger" onClick={() => remove(tour)}><Trash2 size={14}/> Remove</button></div></article>)}</div> : <p className="tour-empty">No tours have been created yet.</p>}
    <h3 className="tour-subheading">Tour reservations</h3>
    {reservations.length ? reservations.map(item => <article className="tour-reservation-row" key={item.id}><div><strong>{item.tour_title}</strong><p>{item.customer} · {item.visit_date} · {item.start_time} · {item.guests} guest(s)</p><small>{item.customer_email} · {item.confirmation_code} · {item.status}</small></div><b>{currency(item.amount)}</b></article>) : <p className="tour-empty">No tour reservations yet.</p>}
  </section>;
}
