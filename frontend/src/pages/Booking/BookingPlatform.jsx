import "./booking-platform.css";
import { CustomerTours, ManagerTours } from "./ToursWorkspace";
import { useEffect, useMemo, useState } from "react";
import { CalendarDays, MapPin, Star, Search, Scale, Bot, UserRound, LayoutDashboard, Ticket, LogOut, ChevronRight, Clock3, Users, Sparkles, X, CheckCircle2, Building2 } from "lucide-react";

const API = "/api/booking";
const today = new Date().toISOString().slice(0, 10);
const money = (value, currency = "INR") => new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", { style: "currency", currency, maximumFractionDigits: 0 }).format(value || 0);
const CAT = { golf: { label: "GOLF CLUB", icon: "⛳", noun: "Golf course", who: "Players" }, spa: { label: "SPA", icon: "🧖", noun: "Spa", who: "Guests" }, restaurant: { label: "DINING", icon: "🍽️", noun: "Restaurant", who: "Guests" } };
const cat = (c) => CAT[c] || CAT.restaurant;
const MODE = { online: "Books online", phone: "Books by phone", request: "Request form", ballot: "Ballot for prime times", walk_up: "Walk-up only, no advance tee times", members: "Through the member desk" };

async function request(path, options = {}) {
  const token = localStorage.getItem("venue-demo-token");
  const response = await fetch(API + path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(options.headers || {}),
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.detail || "Something went wrong. Please try again.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function VenueProfile({ venueId }) {
  const [profile, setProfile] = useState(undefined);
  useEffect(() => {
    let alive = true;
    setProfile(undefined);
    fetch("/api/booking/venues/" + venueId + "/profile").then(r => r.ok ? r.json() : null).then(d => { if (alive) setProfile(d); }).catch(() => { if (alive) setProfile(null); });
    return () => { alive = false; };
  }, [venueId]);
  if (!profile) return null;
  const r = profile.restrictions || {};
  const rows = [
    ["How to book", MODE[profile.booking_mode] || profile.booking_mode],
    ["Hours", profile.open_time ? profile.open_time + " to " + profile.close_time + " (" + profile.timezone + ")" : "No advance tee sheet"],
    ["Players per booking", profile.min_players + " to " + profile.max_players],
    r.holes ? ["Course", r.holes + " holes, par " + r.par] : null,
    r.dress_code ? ["Dress code", r.dress_code] : null,
    r.cart_policy ? ["Carts", r.cart_policy] : null,
    r.age ? ["Age", r.age] : null,
    r.cancellation ? ["Cancellation", r.cancellation] : null,
    r.closed ? ["Closed", r.closed] : null,
    r.ballot ? ["Ballot", r.ballot] : null,
    r.walk_up ? ["Walk-up", r.walk_up] : null,
    r.access ? ["Access", r.access] : null,
    profile.distance_km != null && profile.greeter_resort_ref ? ["From the Greeter demo resort", profile.distance_km + " km · " + (profile.transport_note || "")] : null,
    profile.partner_name ? ["Greeter demo partner club", profile.partner_name + " (" + profile.greeter_resort_ref + ")"] : (profile.greeter_resort_ref ? ["Greeter demo role", "Alternative for " + profile.greeter_resort_ref] : null),
  ].filter(Boolean);
  return <div className="venue-help-panel" aria-label="Venue information"><b>Venue information</b><dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl><small className="muted">{profile.notice} Prices are in {profile.currency}.</small></div>;
}

export default function App({ onLogout, activeSection }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem("venue-demo-user") || "null"); } catch { return null; }
  });
  const [venues, setVenues] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");
  const initialBookingRoute = (() => {
    const parts = window.location.pathname.split("/").filter(Boolean);
    if (parts[0] !== "booking") return { page: "discover", venueId: null };
    if (parts[1] === "venues" && parts[2]) return { page: "venue", venueId: parts[2] };
    const routePages = { bookings: "tickets", tours: "tours", dashboard: "dashboard", profile: "profile", login: "login" };
    return { page: routePages[parts[1]] || "discover", venueId: null };
  })();
  const [page, setPageState] = useState(initialBookingRoute.page);
  const [compare, setCompare] = useState([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [selectedVenue, setSelectedVenue] = useState(null);

  function bookingPath(nextPage, venueId = null) {
    if (nextPage === "venue" && venueId != null) return "/booking/venues/" + venueId;
    return ({
      discover: "/booking",
      tickets: "/booking/bookings",
      dashboard: "/booking/dashboard",
      profile: "/booking/profile",
      tours: "/booking/tours",
      login: "/booking/login",
    })[nextPage] || "/booking";
  }

  function setPage(nextPage) {
    setPageState(nextPage);
    const venueId = nextPage === "venue" ? selectedVenue?.id : null;
    const nextPath = bookingPath(nextPage, venueId);
    if (window.location.pathname !== nextPath) {
      window.history.pushState({ booking: true }, "", nextPath);
    }
  }
  const [bookingDate, setBookingDate] = useState(today);
  const [slots, setSlots] = useState([]);
  const [selectedSlot, setSelectedSlot] = useState("");
  const [partySize, setPartySize] = useState(2);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantMessage, setAssistantMessage] = useState("");
  const [assistantDate, setAssistantDate] = useState(today);
  const [assistantVenue, setAssistantVenue] = useState("");
  const [assistantSlot, setAssistantSlot] = useState("");
  const [assistantReply, setAssistantReply] = useState("Hi! I can find venues, check availability and place a booking using the same booking system as this website. What would you like to do?");
  const [assistantOptions, setAssistantOptions] = useState([]);
  const [assistantAvailabilityLoading, setAssistantAvailabilityLoading] = useState(false);
  const [assistantVenues, setAssistantVenues] = useState([]);
  const [demoAccounts, setDemoAccounts] = useState([]);
  const [scrapedWebsites, setScrapedWebsites] = useState([]);
  const [assistantHistory, setAssistantHistory] = useState([]);
  const [assistantConversationId, setAssistantConversationId] = useState(null);
  const [assistantSources, setAssistantSources] = useState([]);

  async function refresh() {
    const [v, b] = await Promise.all([
      request("/venues"),
      user ? request("/bookings?user_id=" + user.id) : Promise.resolve([])
    ]);
    setVenues(v);
    setBookings(b);
  }

  useEffect(() => {
    refresh().catch(e => {
      setError(e.message);
      if (e.status === 401) {
        localStorage.removeItem("venue-demo-token");
        localStorage.removeItem("venue-demo-user");
        setUser(null);
      }
    });
    request("/demo-accounts").then(result => setDemoAccounts(result.accounts || [])).catch(() => {});
    fetch("/api/websites/").then(response => response.ok ? response.json() : []).then(rows => setScrapedWebsites(Array.isArray(rows) ? rows : rows?.websites || [])).catch(() => {});
  }, [user?.id]);
  useEffect(() => {
    if (!assistantOpen || !assistantVenue || !assistantDate) {
      setAssistantOptions([]);
      setAssistantSlot("");
      return;
    }
    let cancelled = false;
    setAssistantAvailabilityLoading(true);
    setAssistantOptions([]);
    setAssistantSlot("");
    request("/venues/" + assistantVenue + "/availability?booking_date=" + assistantDate)
      .then(result => {
        if (!cancelled) setAssistantOptions(result.slots || []);
      })
      .catch(error => {
        if (!cancelled) {
          setAssistantOptions([]);
          setAssistantReply("I couldn't load availability: " + error.message);
        }
      })
      .finally(() => {
        if (!cancelled) setAssistantAvailabilityLoading(false);
      });
    return () => { cancelled = true; };
  }, [assistantOpen, assistantVenue, assistantDate]);

  useEffect(() => { localStorage.setItem("venue-demo-user", JSON.stringify(user)); }, [user]);
  useEffect(() => {
    if (activeSection === "tours") setPageState("tours");
    else if (activeSection === "my-bookings") setPageState("tickets");
    else if (activeSection === "booking" && user?.role === "customer") setPageState("discover");
    else if (activeSection === "manager-tours") setPageState("dashboard");
  }, [activeSection, user?.role]);
  useEffect(() => {
    if ((user?.role === "venue_manager" || user?.role === "owner") && page === "discover") {
      setPageState("dashboard");
      if (window.location.pathname === "/booking") window.history.replaceState({ booking: true }, "", "/booking/dashboard");
    }
  }, [user?.role, page]);

  useEffect(() => {
    if (!venues.length) return;
    const parts = window.location.pathname.split("/").filter(Boolean);
    if (parts[0] !== "booking" || parts[1] !== "venues" || !parts[2]) return;
    const venue = venues.find((item) => String(item.id) === String(parts[2]));
    if (!venue) return;
    setSelectedVenue(venue);
    setPageState("venue");
    request("/venues/" + venue.id + "/availability?booking_date=" + bookingDate)
      .then((result) => setSlots(result.slots || []))
      .catch((error) => { setError(error.message); setSlots([]); });
  }, [venues]);


  useEffect(() => {
    function navigateBookingPage(event) {
      const nextPage = event.detail?.page;
      if (nextPage === "tickets" || nextPage === "discover" || nextPage === "tours") {
        setSelectedVenue(null);
        setSelectedSlot("");
        setPageState(nextPage);
      }
    }
    window.addEventListener("booking:navigate-page", navigateBookingPage);
    return () => window.removeEventListener("booking:navigate-page", navigateBookingPage);
  }, []);

  useEffect(() => {
    function returnToBookingHome() {
      setSelectedVenue(null);
      setSelectedSlot("");
      setPageState("discover");
      if (window.location.pathname !== "/booking") window.history.pushState({ booking: true }, "", "/booking");
    }
    window.addEventListener("booking:navigate-home", returnToBookingHome);
    return () => window.removeEventListener("booking:navigate-home", returnToBookingHome);
  }, []);

  useEffect(() => {
    function syncBookingRoute() {
      const parts = window.location.pathname.split("/").filter(Boolean);
      if (parts[0] !== "booking") return;
      if (parts[1] === "venues" && parts[2]) {
        const venue = venues.find((item) => String(item.id) === String(parts[2])) || null;
        setSelectedVenue(venue);
        setPageState("venue");
        setSelectedSlot("");
        if (venue) {
          request("/venues/" + venue.id + "/availability?booking_date=" + bookingDate)
            .then((result) => setSlots(result.slots || []))
            .catch((error) => { setError(error.message); setSlots([]); });
        }
        return;
      }
      const routePages = { bookings: "tickets", dashboard: "dashboard", profile: "profile", login: "login" };
      setSelectedVenue(null);
      setPageState(routePages[parts[1]] || "discover");
    }
    window.addEventListener("popstate", syncBookingRoute);
    return () => window.removeEventListener("popstate", syncBookingRoute);
  }, [venues, bookingDate]);

  const visibleVenues = useMemo(() => venues.filter(v =>
    (category === "all" || v.category === category) &&
    (v.name + " " + v.city + " " + v.description).toLowerCase().includes(search.toLowerCase())
  ), [venues, category, search]);

  async function signIn(username) {
    setError(""); setNotice("");
    try {
      const result = await request("/login", { method: "POST", body: JSON.stringify({ username, password: "demo123" }) });
      localStorage.setItem("venue-demo-token", result.token);
      setUser(result.user);
      setPage(result.user.role === "customer" ? "discover" : "dashboard");
    } catch (e) { setError(e.message); }
  }

  async function openVenue(venue) {
    setSelectedVenue(venue); setSelectedSlot(""); setPageState("venue");
    const nextPath = bookingPath("venue", venue.id);
    if (window.location.pathname !== nextPath) {
      window.history.pushState({ booking: true }, "", nextPath);
    }
    try {
      const result = await request("/venues/" + venue.id + "/availability?booking_date=" + bookingDate);
      setSlots(result.slots);
    } catch (e) { setError(e.message); }
  }

  async function loadSlots(dateValue = bookingDate) {
    if (!selectedVenue) return;
    setBookingDate(dateValue); setSelectedSlot("");
    try {
      const result = await request("/venues/" + selectedVenue.id + "/availability?booking_date=" + dateValue);
      setSlots(result.slots);
    } catch (e) { setError(e.message); setSlots([]); }
  }

  async function bookNow() {
    if (!user || user.role !== "customer") { setError("Sign in with the customer demo account to book."); return; }
    if (!selectedVenue || !selectedSlot) { setError("Choose an available time first."); return; }
    setError("");
    try {
      const result = await request("/bookings", { method: "POST", body: JSON.stringify({
        user_id: user.id, venue_id: selectedVenue.id, booking_date: bookingDate,
        slot: selectedSlot, party_size: Number(partySize)
      }) });
      setNotice("Booking confirmed! Your reference is " + result.confirmation_code);
      await refresh();
      setPage("tickets");
    } catch (e) { setError(e.message); await loadSlots(); }
  }

  async function cancelBooking(booking) {
    if (!window.confirm("Cancel booking " + booking.confirmation_code + "?")) return;
    setError(""); setNotice("");
    try {
      await request("/bookings/" + booking.id + "/cancel?user_id=" + user.id, { method: "POST" });
      setNotice("Booking " + booking.confirmation_code + " was cancelled.");
      await refresh();
    } catch (e) { setError(e.message); }
  }

  async function sendAssistant(event) {
    event.preventDefault();
    if (!user) { setError("Sign in to use Cookie."); return; }
    if (!assistantMessage.trim()) return;
    const message = assistantMessage.trim();
    setAssistantMessage("");
    setError("");
    const contextVenue = venues.find(item => String(item.id) === String(assistantVenue));
    const matchedWebsite = contextVenue
      ? scrapedWebsites.find(site => String(site.url || "").toLowerCase().includes(String(contextVenue.slug || "").toLowerCase()))
      : null;
    const bookingQuestion = /\b(book|reserve|availability|available|slot|tee time)\b/i.test(message);
    const managerOperationsQuestion = user.role === "venue_manager" &&
      /\b(booking|bookings|revenue|analytics|performance|schedule|calendar|availability)\b/i.test(message);
    try {
      if (matchedWebsite && !bookingQuestion && !managerOperationsQuestion) {
        const response = await fetch("/api/websites/" + matchedWebsite.id + "/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message, history: assistantHistory, conversation_id: assistantConversationId }),
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.detail || "Cookie couldn't retrieve the venue's collected website information.");
        setAssistantReply(result.answer || "I couldn't find a relevant answer in the collected venue information.");
        setAssistantSources(result.sources || []);
        setAssistantConversationId(result.conversation_id || assistantConversationId);
        setAssistantHistory(items => [...items, { role: "user", content: message }, { role: "assistant", content: result.answer || "" }].slice(-12));
        setAssistantOptions([]);
        setAssistantVenues([]);
        return;
      }
      const result = await request("/assistant", { method: "POST", body: JSON.stringify({
        user_id: user.id, message, venue_id: assistantVenue ? Number(assistantVenue) : null,
        booking_date: assistantDate || null, slot: assistantSlot || null, party_size: Number(partySize)
      }) });
      setAssistantReply(result.reply);
      setAssistantSources([]);
      setAssistantHistory(items => [...items, { role: "user", content: message }, { role: "assistant", content: result.reply || "" }].slice(-12));
      setAssistantOptions(result.slots || []);
      setAssistantVenues(result.venues || (result.venue ? [result.venue] : []));
      if (result.status === "booked") { setNotice("Assistant completed booking " + result.booking.confirmation_code); await refresh(); }
    } catch (e) { setAssistantReply(e.message); setAssistantSources([]); }
  }

  const selectedCompare = venues.filter(v => compare.includes(v.id));
  const managerBookings = user?.role === "venue_manager" ? bookings : bookings;
  const isCustomer = user?.role === "customer";

  return <div className="booking-platform-root">
    {user?.role === "customer" && <nav className="booking-subnav" aria-label="Customer booking navigation">
      <div className="booking-subnav-title"><Building2 size={17}/><span>Explore Experiences</span></div>
      <div className="booking-subnav-links">
        <button className={page === "discover" || page === "venue" ? "active" : ""} onClick={() => { setPage("discover"); setSelectedVenue(null); }}>Explore venues</button>
        <button className={page === "tours" ? "active" : ""} onClick={() => setPage("tours")}>Tours</button>
        <button className={page === "tickets" ? "active" : ""} onClick={() => setPage("tickets")}>My bookings</button>
      </div>
      <span className="booking-subnav-context">Customer experience</span>
    </nav>}

    {(notice || error) && <div className="booking-feedback-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) { setNotice(""); setError(""); } }}><section className={`booking-feedback-dialog ${error ? "is-error" : "is-success"}`} role="alertdialog" aria-modal="true"><div className="booking-feedback-symbol">{error ? "!" : "✓"}</div><h2>{error ? "Action couldn't be completed" : "All set!"}</h2><p>{error || notice}</p><button className="button button-dark" onClick={() => { setNotice(""); setError(""); }}>Got it</button></section></div>}



    {page === "discover" && <main>
      <section className="hero"><div className="hero-copy"><span className="eyebrow">GOLF • DINING • GOOD TIMES</span><h1>Make room for<br/><em>something memorable.</em></h1><p>Discover golf courses and restaurants, compare what matters, and reserve your next experience.</p></div>
        <div className="search-panel"><div className="search-field"><Search size={20}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search by venue, city or experience"/></div><div className="category-switch"><button className={category === "all" ? "chosen" : ""} onClick={() => setCategory("all")}>All places</button><button className={category === "golf" ? "chosen" : ""} onClick={() => setCategory("golf")}>Golf</button><button className={category === "restaurant" ? "chosen" : ""} onClick={() => setCategory("restaurant")}>Restaurants</button><button className={category === "spa" ? "chosen" : ""} onClick={() => setCategory("spa")}>Spa</button></div></div>
      </section>
      <section className="content-section"><div className="section-head"><div><span className="eyebrow">CURATED FOR YOU</span><h2>Find your next favourite place</h2><p>{visibleVenues.length} venues available in this demo</p></div>{compare.length > 0 && <button className="button button-outline" onClick={() => setCompareOpen(true)}><Scale size={16}/> Show comparison ({compare.length})</button>}</div>
        <div className="venue-grid">{visibleVenues.map(v => <article className="venue-card venue-card-clickable" key={v.id} role="button" tabIndex={0} aria-label={"Explore " + v.name} onClick={() => openVenue(v)} onKeyDown={(event) => { if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); openVenue(v); } }}><div className={"venue-photo " + v.category}><span>{cat(v.category).label}</span><div className="photo-mark">{cat(v.category).icon}</div></div><div className="venue-body"><div className="venue-title"><h3>{v.name}</h3><span className="rating"><Star size={14} fill="currentColor"/>{v.rating.toFixed(1)}</span></div><p className="location"><MapPin size={14}/>{v.city}, {v.region}</p><p className="description">{v.description}</p><div className="venue-foot"><span>From <b>{money(v.price_from, v.currency)}</b>{v.greeter_demo && <small title="Linked to a Greeter demo resort"> · Greeter demo</small>}</span><button className="compare-toggle" onClick={(event) => { event.stopPropagation(); setCompare(old => old.includes(v.id) ? old.filter(id => id !== v.id) : old.length < 4 ? [...old, v.id] : old); }}>{compare.includes(v.id) ? "✓ Added" : "+ Compare"}</button></div><button className="card-link" onClick={(event) => { event.stopPropagation(); openVenue(v); }}>Explore availability <ChevronRight size={16}/></button></div></article>)}</div>
      </section>
    </main>}

    {page === "venue" && selectedVenue && <main className="content-section venue-detail">
      <div className="venue-detail-nav"><button className="back-link" onClick={() => {
        if (window.history.state?.booking) window.history.back();
        else { setSelectedVenue(null); setPage("discover"); }
      }}>← Back to explore</button><button className="button button-outline" onClick={() => setPage(user?.role === "customer" ? "tickets" : "discover")}>{user?.role === "customer" ? "My bookings" : "Explore all venues"} <ChevronRight size={15}/></button></div>
      <div className={"detail-banner " + selectedVenue.category}><span>{cat(selectedVenue.category).icon} {cat(selectedVenue.category).label}</span><h1>{selectedVenue.name}</h1><p><MapPin size={15}/>{selectedVenue.city}, {selectedVenue.region} <span>•</span> <Star size={15} fill="currentColor"/>{selectedVenue.rating.toFixed(1)}</p></div>
      <div className="booking-layout"><section className="detail-copy"><span className="eyebrow">ABOUT THIS PLACE</span><h2>Everything you need to plan your visit.</h2><p>{selectedVenue.description}</p><div className="detail-facts"><span><Clock3/> Flexible time slots</span><span><Users/> Easy group booking</span><span><CalendarDays/> Instant confirmation</span></div><VenueProfile venueId={selectedVenue.id}/><div className="venue-help-panel"><b>What can I do here?</b><p>Explore the venue details, check available dates and times, and return to Explore venues whenever you want to compare other places.</p><button className="text-button" onClick={() => { if (!user) { setPage("login"); return; } setAssistantVenue(String(selectedVenue.id)); setAssistantReply("Hi! I’m Cookie. I can answer questions using this venue’s collected website pages and help with booking availability."); setAssistantHistory([]); setAssistantConversationId(null); setAssistantSources([]); setAssistantOpen(true); }}>Ask Cookie about this venue <ChevronRight size={14}/></button><button className="text-button" onClick={() => { setPage("discover"); setSelectedVenue(null); }}>Browse other venues <ChevronRight size={14}/></button></div></section>
      {user?.role === "customer" ? <section className="booking-card"><span className="eyebrow">RESERVE YOUR SLOT</span><label>Date<input type="date" min={today} value={bookingDate} onChange={e => loadSlots(e.target.value)}/></label><label>{cat(selectedVenue.category).who}<select value={partySize} onChange={e => setPartySize(e.target.value)}>{[1,2,3,4,5,6,8,10,12].map(n => <option key={n} value={n}>{n}</option>)}</select></label><div className="slot-list"><b>Available times</b>{slots.map(s => <button key={s.time} disabled={!s.available} className={selectedSlot === s.time ? "slot selected" : "slot"} onClick={() => setSelectedSlot(s.time)}><span>{s.time}</span><b>{money(s.price, selectedVenue.currency)}</b><small>{s.available ? (s.capacity ? "Up to " + s.capacity + " players" : "Available") : (s.reason || "Booked")}</small></button>)}</div><button className="button button-dark full" disabled={!selectedSlot} onClick={bookNow}>Confirm booking <ChevronRight size={17}/></button><small className="muted">Demo booking only. No payment is collected.</small></section> :
      <section className="booking-card booking-access-card"><span className="eyebrow">BOOKING ACCESS</span><h3>{user ? "Customer account required" : "Sign in to make a booking"}</h3><p>{user ? "You are signed in as a " + user.role.replace("_", " ") + ". Venue managers and platform owners can explore venues, but only customer accounts can place reservations." : "You can explore this venue and check its details. Sign in with a customer account when you're ready to reserve a slot."}</p>{!user && <button className="button button-dark full" onClick={() => setPage("login")}>Sign in to book <ChevronRight size={16}/></button>}{user && <button className="button button-outline full" onClick={() => setPage("dashboard")}>Go to my dashboard <ChevronRight size={16}/></button>}<button className="text-button" onClick={() => { setPage("discover"); setSelectedVenue(null); }}>Continue exploring venues</button></section>}</div></main>}

    {page === "tours" && <CustomerTours user={user} venues={venues}/>}

    {page === "tickets" && <main className="content-section"><div className="section-head"><div><span className="eyebrow">YOUR PLANS</span><h2>My bookings</h2><p>All your confirmed reservations in one place.</p></div></div>{bookings.length ? <div className="ticket-list">{bookings.map(b => <TicketCard key={b.id} booking={b} onCancel={cancelBooking}/>)}</div> : <div className="empty"><Ticket size={30}/><h3>No bookings yet</h3><p>Your confirmed golf and dining reservations will appear here.</p><button className="button button-dark" onClick={() => setPage("discover")}>Explore venues</button></div>}</main>}

    {page === "profile" && user && <main className="content-section"><span className="eyebrow">YOUR ACCOUNT</span><h2>Profile details</h2><div className="profile-card"><div className="profile-avatar">{user.full_name.slice(0,1)}</div><div><h3>{user.full_name}</h3><p>{user.email}</p><span className="role-chip">Customer account</span></div><div className="profile-stats"><b>{bookings.length}</b><small>Total bookings</small></div></div></main>}

    {page === "dashboard" && user && (user.role === "venue_manager" ? <ManagerVenueWorkspace user={user} bookings={managerBookings} venues={venues} onOpenAssistant={() => { setAssistantVenue(String(user.venue_id)); setAssistantReply("Hi! I’m Cookie, your venue assistant. Ask me about your venue’s bookings, performance or availability."); setAssistantHistory([]); setAssistantConversationId(null); setAssistantSources([]); setAssistantOpen(true); }}/> : <Dashboard user={user} bookings={managerBookings} venues={venues}/>)}

    {compare.length > 0 && <button className="booking-compare-floating" onClick={() => setCompareOpen(true)}><Scale size={17}/> Compare selected ({compare.length})</button>}

    {compareOpen && <div className="modal-backdrop" onClick={() => setCompareOpen(false)}><section className="compare-modal" onClick={e => e.stopPropagation()}><div className="modal-head"><div><span className="eyebrow">SIDE BY SIDE</span><h2>Compare venues</h2></div><button className="icon-btn" onClick={() => setCompareOpen(false)}><X/></button></div><div className="table-scroll"><table><thead><tr><th>Venue</th>{selectedCompare.map(v => <th key={v.id}>{v.name}</th>)}</tr></thead><tbody>{[["Type",v=>v.category],["Location",v=>v.city+", "+v.region],["Rating",v=>"★ "+v.rating.toFixed(1)],["Starting price",v=>money(v.price_from)],["Description",v=>v.description]].map(([label,fn])=><tr key={label}><th>{label}</th>{selectedCompare.map(v=><td key={v.id}>{fn(v)}</td>)}</tr>)}</tbody></table></div><button className="button button-dark" onClick={() => setCompareOpen(false)}>Done</button></section></div>}

    {assistantOpen && <aside className="assistant-panel"><div className="assistant-head"><div className="assistant-icon"><Sparkles size={18}/></div><div><b>Cookie</b><small>Connected to live demo availability</small></div><button className="icon-btn" onClick={() => setAssistantOpen(false)}><X size={17}/></button></div><div className="assistant-chat"><div className="assistant-bubble">{assistantReply}</div>{assistantSources.length > 0 && <div className="assistant-sources"><b>Sources from this venue</b>{assistantSources.slice(0,4).map((source,index) => <a key={source.url || source.source_url || index} href={source.url || source.source_url || "#"} target="_blank" rel="noreferrer">{source.title || source.page_title || source.url || source.source_url || "Collected venue page"}</a>)}</div>}{assistantVenues.length > 0 && <div className="assistant-venue-options">{assistantVenues.map(venue => <button key={venue.id} onClick={() => { setAssistantVenue(String(venue.id)); openVenue(venue); setAssistantOpen(false); }}><b>{venue.name}</b><small>{venue.category} · {venue.city} · From {money(venue.price_from)}</small><span>View availability →</span></button>)}</div>}{assistantOptions.length > 0 && <div className="assistant-slots">{assistantOptions.map(s=><button key={s.time} disabled={!s.available} onClick={() => setAssistantSlot(s.time)} className={assistantSlot === s.time ? "selected" : ""}>{s.time} · {money(s.price)} {s.available ? "" : "· Booked"}</button>)}</div>}</div><form className="assistant-form" onSubmit={sendAssistant}>
      <label className="assistant-field-label">Venue
        <select value={assistantVenue} onChange={e => { setAssistantVenue(e.target.value); setAssistantHistory([]); setAssistantConversationId(null); setAssistantSources([]); }}>
          <option value="">Choose a venue</option>{venues.filter(v => user?.role !== "venue_manager" || String(v.id) === String(user.venue_id)).map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
      </label>
      <label className="assistant-field-label">Booking date
        <input type="date" min={today} value={assistantDate} onChange={e => setAssistantDate(e.target.value)}/>
      </label>
      <label className="assistant-field-label">Available time
        <select value={assistantSlot} onChange={e => setAssistantSlot(e.target.value)} disabled={!assistantVenue || assistantAvailabilityLoading || !assistantOptions.some(s => s.available)}>
          <option value="">{!assistantVenue ? "Choose a venue first" : assistantAvailabilityLoading ? "Loading available times…" : assistantOptions.some(s => s.available) ? "Select an available time" : "No available times for this date"}</option>
          {assistantOptions.filter(s=>s.available).map(s=><option key={s.time} value={s.time}>{s.time} · {money(s.price)}</option>)}
        </select>
      </label>
      <div className="assistant-availability-note" aria-live="polite">{assistantAvailabilityLoading ? "Checking live availability…" : assistantVenue && assistantOptions.length ? assistantOptions.filter(s=>s.available).length + " available time(s) for this date" : assistantVenue ? "Select another date if no times are available." : "Select a venue and date to see available times."}</div>
      <div className="assistant-send"><input value={assistantMessage} onChange={e => setAssistantMessage(e.target.value)} placeholder="Ask me to find or book a venue…"/><button aria-label="Send"><ChevronRight/></button></div>
    </form></aside>}

    {user && <button className="assistant-fab" onClick={() => { if (user.role === "venue_manager" && user.venue_id) setAssistantVenue(String(user.venue_id)); else if (page === "venue" && selectedVenue) setAssistantVenue(String(selectedVenue.id)); setAssistantOpen(v => !v); }}><Bot size={19}/><span>Ask Cookie</span></button>}
  </div>;
}

function TicketCard({ booking, onCancel }) {
  return <article className="ticket-card"><div className="ticket-symbol"><Ticket/></div><div className="ticket-main"><span className="eyebrow">CONFIRMED RESERVATION</span><h3>{booking.venue_name}</h3><p><CalendarDays size={14}/>{booking.booking_date} <Clock3 size={14}/>{booking.slot} <Users size={14}/>{booking.party_size}</p><small>Confirmation: {booking.confirmation_code}</small></div><div className="ticket-price"><b>{money(booking.amount)}</b><span>{booking.status}</span>{onCancel && booking.status === "confirmed" && booking.booking_date >= today && <button className="text-button" onClick={() => onCancel(booking)}>Cancel booking</button>}</div></article>;
}

function ManagerVenueWorkspace({ user, bookings, venues, onOpenAssistant }) {
  const sectionFromUrl = new URLSearchParams(window.location.search).get("section");
  const [activeTab, setActiveTab] = useState(["bookings", "analytics", "about", "calendar", "tours"].includes(sectionFromUrl) ? sectionFromUrl : "bookings");
  useEffect(() => {
    function selectSection(event) {
      const section = event.detail?.section;
      if (["bookings", "analytics", "about", "calendar", "tours"].includes(section)) setActiveTab(section);
    }
    window.addEventListener("booking:navigate-section", selectSection);
    return () => window.removeEventListener("booking:navigate-section", selectSection);
  }, []);
  const [scheduleDate, setScheduleDate] = useState(today);
  const [scheduleSlots, setScheduleSlots] = useState([]);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [summary, setSummary] = useState(null);
  const [venueBookings, setVenueBookings] = useState(bookings);
  useEffect(() => { setVenueBookings(bookings); }, [bookings]);
  const venue = venues.find(item => String(item.id) === String(user.venue_id)) || summary?.venue || null;
  const confirmed = venueBookings.filter(item => item.status === "confirmed");
  const cancelled = venueBookings.filter(item => item.status === "cancelled");
  const revenue = confirmed.reduce((total, item) => total + Number(item.amount || 0), 0);
  const guests = confirmed.reduce((total, item) => total + Number(item.party_size || 0), 0);
  const peakTimes = Object.entries(confirmed.reduce((counts, item) => {
    counts[item.slot] = (counts[item.slot] || 0) + 1;
    return counts;
  }, {})).sort((a, b) => b[1] - a[1]).slice(0, 5);

  useEffect(() => {
    request("/manager/summary?user_id=" + user.id).then(setSummary).catch(error => setMessage(error.message));
  }, [user.id]);

  useEffect(() => {
    request("/manager/schedule?user_id=" + user.id + "&schedule_date=" + scheduleDate)
      .then(result => setScheduleSlots(result.slots || []))
      .catch(error => setMessage(error.message));
  }, [user.id, scheduleDate]);

  async function saveSchedule() {
    setSaving(true); setMessage("");
    try {
      const result = await request("/manager/schedule", {
        method: "PUT",
        body: JSON.stringify({ user_id: user.id, schedule_date: scheduleDate, slots: scheduleSlots })
      });
      setScheduleSlots(result.slots || []);
      setMessage("Calendar availability saved for " + scheduleDate + ".");
    } catch (error) { setMessage(error.message); }
    finally { setSaving(false); }
  }

  async function changeBookingStatus(booking, status) {
    try {
      const updated = await request("/bookings/" + booking.id + "/status", {
        method: "PATCH", body: JSON.stringify({ user_id: user.id, status })
      });
      setVenueBookings(items => items.map(item => item.id === updated.id ? updated : item));
    } catch (error) { setMessage(error.message); }
  }

  const tabs = [
    ["bookings", "Bookings"], ["analytics", "Analytics"],
    ["about", "About the venue"], ["calendar", "Calendar & availability"], ["tours", "Tours"]
  ];

  return <main className="content-section manager-venue-workspace">
    <header className="manager-venue-header">
      <div><span className="eyebrow">VENUE MANAGER WORKSPACE</span>
        <h1>{venue?.name || user.venue_name || "Your assigned venue"}</h1>
        <p>{venue ? venue.city + ", " + venue.region + " · " + cat(venue.category).noun : "Manage your venue's bookings, performance and availability."}</p>
      </div>
      <div className="manager-header-actions"><span className="manager-role-label">Venue manager</span><button className="button button-outline" onClick={onOpenAssistant}><Bot size={15}/> Ask Cookie</button></div>
    </header>

    {activeTab === "bookings" && <section className="manager-venue-section">
      <div className="section-head"><div><span className="eyebrow">RESERVATIONS</span><h2>Bookings for your venue</h2><p>Only reservations made for your assigned venue are shown here.</p></div></div>
      <div className="manager-venue-metrics">
        <Stat label="Total bookings" value={venueBookings.length}/>
        <Stat label="Confirmed" value={confirmed.length}/>
        <Stat label="Cancelled" value={cancelled.length}/>
        <Stat label="Revenue" value={money(revenue)}/>
      </div>
      {venueBookings.length ? <div className="ticket-list">{venueBookings.map(booking => <article className="ticket-card" key={booking.id}>
        <div className="ticket-symbol"><Ticket/></div><div className="ticket-main"><span className="eyebrow">{booking.status.toUpperCase()}</span><h3>{booking.customer || "Customer"}</h3>
          <p><CalendarDays size={14}/>{booking.booking_date} <Clock3 size={14}/>{booking.slot} <Users size={14}/>{booking.party_size}</p>
          <small>{booking.customer_email || ""} · {booking.confirmation_code}</small></div>
        <div className="ticket-price"><b>{money(booking.amount)}</b>{booking.status === "confirmed" && booking.booking_date >= today && <button className="text-button" onClick={() => changeBookingStatus(booking, "cancelled")}>Cancel booking</button>}</div>
      </article>)}</div> : <div className="empty"><Ticket/><h3>No bookings yet</h3><p>New reservations for this venue will appear here.</p></div>}
    </section>}

    {activeTab === "analytics" && <section className="manager-venue-section">
      <div className="section-head"><div><span className="eyebrow">VENUE PERFORMANCE</span><h2>Booking analytics</h2><p>Performance calculated from this venue's booking records.</p></div></div>
      <div className="manager-venue-metrics">
        <Stat label="Total bookings" value={summary?.total_bookings ?? bookings.length}/>
        <Stat label="Confirmed bookings" value={summary?.confirmed_bookings ?? confirmed.length}/>
        <Stat label="Revenue" value={money(summary?.revenue ?? revenue)}/>
        <Stat label="Guests / players" value={guests}/>
      </div>
      <div className="manager-analytics-grid">
        <article className="category-analytics-panel"><h3>Popular booking times</h3><p>Based on confirmed reservations.</p>
          {peakTimes.length ? <div className="peak-slot-list">{peakTimes.map(([time, count]) => <div key={time}><span>{time}</span><div><i style={{width: Math.max(8, count / peakTimes[0][1] * 100) + "%"}}/></div><b>{count}</b></div>)}</div> : <p>No confirmed bookings yet.</p>}
        </article>
        <article className="category-analytics-panel"><h3>Booking status</h3><p>{confirmed.length} confirmed · {cancelled.length} cancelled</p>
          <strong className="manager-cancellation-rate">{bookings.length ? Math.round(cancelled.length / bookings.length * 100) : 0}%</strong><small>Cancellation rate</small>
          <p>Average booking value: {money(confirmed.length ? revenue / confirmed.length : 0)}</p>
        </article>
      </div>
    </section>}

    {activeTab === "about" && <section className="manager-venue-section">
      <div className="section-head"><div><span className="eyebrow">VENUE INFORMATION</span><h2>About the venue</h2><p>Public-facing information associated with your assigned venue.</p></div></div>
      {venue ? <div className="manager-about-card"><div><span className="eyebrow">{cat(venue.category).noun.toUpperCase()}</span><h2>{venue.name}</h2><p>{venue.description}</p></div>
        <dl><div><dt>Location</dt><dd>{venue.city}, {venue.region}</dd></div><div><dt>Category</dt><dd>{cat(venue.category).noun}</dd></div><div><dt>Customer rating</dt><dd>★ {Number(venue.rating || 0).toFixed(1)}</dd></div><div><dt>Starting price</dt><dd>{money(venue.price_from)}</dd></div></dl>
      </div> : <div className="empty"><Building2/><h3>Venue information unavailable</h3><p>We couldn't load the details for this manager account.</p></div>}
    </section>}

    {activeTab === "tours" && <ManagerTours user={user} venue={venue}/>}

    {activeTab === "calendar" && <section className="manager-venue-section">
      <div className="section-head"><div><span className="eyebrow">SCHEDULE MANAGEMENT</span><h2>Calendar & availability</h2><p>Update the slots and prices customers can book for your venue.</p></div></div>
      <label className="schedule-date">Choose date<input type="date" min={today} value={scheduleDate} onChange={event => setScheduleDate(event.target.value)}/></label>
      <div className="schedule-slot-grid">{scheduleSlots.map((slot, index) => <div className="schedule-slot" key={slot.time}>
        <label><input type="checkbox" checked={slot.enabled !== false} onChange={event => setScheduleSlots(items => items.map((item, i) => i === index ? {...item, enabled:event.target.checked} : item))}/><b>{slot.time}</b></label>
        <label>Price<input type="number" min="0" value={slot.price} onChange={event => setScheduleSlots(items => items.map((item, i) => i === index ? {...item, price:Number(event.target.value)} : item))}/></label>
        {!slot.enabled ? <small>Disabled</small> : !slot.available ? <small>Booked</small> : <small>Available</small>}
      </div>)}</div>
      <button className="button button-dark" onClick={saveSchedule} disabled={saving || !scheduleSlots.length}>{saving ? "Saving…" : "Save calendar updates"}</button>
      {!scheduleSlots.length && <p className="dashboard-intro">Loading schedule or no slots are configured for this date.</p>}
    </section>}
    {message && <p className="schedule-message">{message}</p>}
  </main>;
}

function Dashboard({ user, bookings, venues }) {
  const [summary, setSummary] = useState(null);
  const [managedBookings, setManagedBookings] = useState(bookings);
  const [scheduleDate, setScheduleDate] = useState(today);
  const [scheduleSlots, setScheduleSlots] = useState([]);
  const [scheduleMessage, setScheduleMessage] = useState("");
  const [savingSchedule, setSavingSchedule] = useState(false);
  const [ownerCategory, setOwnerCategory] = useState("all");
  const [selectedOwnerVenueId, setSelectedOwnerVenueId] = useState(null);
  const isOwner = user.role === "owner";

  useEffect(() => { setManagedBookings(bookings); }, [bookings]);
  useEffect(() => {
    request((isOwner ? "/owner/analytics" : "/manager/analytics") + "?user_id=" + user.id)
      .then(setSummary).catch(() => setSummary(null));
  }, [user.id, user.role, isOwner]);

  useEffect(() => {
    if (isOwner) return;
    request("/manager/schedule?user_id=" + user.id + "&schedule_date=" + scheduleDate)
      .then(result => setScheduleSlots(result.slots || []))
      .catch(e => setScheduleMessage(e.message));
  }, [user.id, isOwner, scheduleDate]);

  async function saveSchedule() {
    setSavingSchedule(true); setScheduleMessage("");
    try {
      const result = await request("/manager/schedule", {
        method: "PUT",
        body: JSON.stringify({ user_id: user.id, schedule_date: scheduleDate, slots: scheduleSlots })
      });
      setScheduleSlots(result.slots || []);
      setScheduleMessage("Availability saved for " + scheduleDate + ".");
    } catch (e) { setScheduleMessage(e.message); }
    finally { setSavingSchedule(false); }
  }

  async function changeStatus(booking, status) {
    try {
      const updated = await request("/bookings/" + booking.id + "/status", {
        method: "PATCH",
        body: JSON.stringify({ user_id: user.id, status })
      });
      setManagedBookings(items => items.map(item => item.id === updated.id ? updated : item));
    } catch (e) { setScheduleMessage(e.message); }
  }

  const venueById = new Map(venues.map(v => [String(v.id), v]));
  const categoryVenues = isOwner
    ? venues.filter(v => ownerCategory === "all" || v.category === ownerCategory)
    : [];
  const selectedOwnerVenue = categoryVenues.find(v => String(v.id) === String(selectedOwnerVenueId)) || null;
  const venueIds = new Set(categoryVenues.map(v => String(v.id)));
  const visibleBookings = isOwner
    ? managedBookings.filter(b => selectedOwnerVenue ? String(b.venue_id) === String(selectedOwnerVenue.id) : ownerCategory === "all" || venueIds.has(String(b.venue_id)))
    : managedBookings;
  const confirmed = visibleBookings.filter(b => b.status === "confirmed");
  const cancelled = visibleBookings.filter(b => b.status === "cancelled");
  const revenue = confirmed.reduce((sum, b) => sum + Number(b.amount || 0), 0);
  const totalGuests = confirmed.reduce((sum, b) => sum + Number(b.party_size || 0), 0);
  const peakSlots = Object.entries(confirmed.reduce((counts, b) => {
    const slot = b.slot || "Unspecified";
    counts[slot] = (counts[slot] || 0) + 1;
    return counts;
  }, {})).sort((a, b) => b[1] - a[1]).slice(0, 4);
  const venuePerformance = (selectedOwnerVenue ? [selectedOwnerVenue] : categoryVenues).map(v => {
    const rows = confirmed.filter(b => String(b.venue_id) === String(v.id));
    return { ...v, booking_count: rows.length, revenue: rows.reduce((sum, b) => sum + Number(b.amount || 0), 0) };
  }).sort((a, b) => b.booking_count - a.booking_count);

  return <main className="content-section">
    <span className="eyebrow">{isOwner ? "PLATFORM OVERVIEW" : "VENUE OPERATIONS"}</span>
    <h2>{isOwner ? "Business performance" : (user.venue_name || "Venue") + " dashboard"}</h2>
    <p className="dashboard-intro">{isOwner ? "Explore platform-wide results or focus on a business category. Each view uses its own bookings and performance data." : "Bookings, availability and performance for your assigned venue only."}</p>

    {isOwner && <div className="category-dashboard-switch" role="tablist" aria-label="Business category dashboards">
      <button className={ownerCategory === "all" ? "active" : ""} onClick={() => { setOwnerCategory("all"); setSelectedOwnerVenueId(null); }}>All business</button>
      <button className={ownerCategory === "golf" ? "active" : ""} onClick={() => { setOwnerCategory("golf"); setSelectedOwnerVenueId(null); }}>Golf</button>
      <button className={ownerCategory === "restaurant" ? "active" : ""} onClick={() => { setOwnerCategory("restaurant"); setSelectedOwnerVenueId(null); }}>Restaurants</button>
    </div>}

    {isOwner && <div className="category-dashboard-heading">
      <div>{selectedOwnerVenue && <button className="category-back-link" onClick={() => setSelectedOwnerVenueId(null)}>← Back to venues</button>}
      <span className="eyebrow">{selectedOwnerVenue ? "INDIVIDUAL VENUE" : ownerCategory === "all" ? "ALL CATEGORIES" : ownerCategory === "golf" ? "GOLF BUSINESS" : "RESTAURANT BUSINESS"}</span>
      <h3>{selectedOwnerVenue?.name || (ownerCategory === "all" ? "Platform overview" : ownerCategory === "golf" ? "Golf operations" : "Restaurant operations")}</h3>
      <p>{selectedOwnerVenue ? selectedOwnerVenue.city + " · " + (selectedOwnerVenue.category === "golf" ? "Golf course" : "Restaurant") + " · Venue-specific bookings and performance." : ownerCategory === "golf" ? "Tee-time demand, player bookings and golf venue performance." : ownerCategory === "restaurant" ? "Dining reservations, guest demand and restaurant performance." : "A consolidated view of every demo venue and reservation."}</p></div>
    </div>}

    <div className="stat-grid">
      <Stat label={isOwner ? (ownerCategory === "all" ? "Total venues" : "Venues in category") : "Total bookings"} value={isOwner ? (selectedOwnerVenue ? 1 : categoryVenues.length) : summary?.booking_count ?? "—"}/>
      <Stat label="Confirmed bookings" value={isOwner ? confirmed.length : summary?.confirmed_count ?? "—"}/>
      <Stat label="Demo revenue" value={money(isOwner ? revenue : summary?.revenue)}/>
      <Stat label="Cancelled bookings" value={isOwner ? cancelled.length : summary?.cancelled_count ?? "—"}/>
    </div>

    {isOwner && <div className="category-insights-grid">
      <section className="category-insight-card"><span className="eyebrow">{ownerCategory === "golf" ? "PLAYER ACTIVITY" : ownerCategory === "restaurant" ? "DINING ACTIVITY" : "CUSTOMER ACTIVITY"}</span><strong>{totalGuests}</strong><p>{ownerCategory === "golf" ? "Players in confirmed tee-time bookings" : ownerCategory === "restaurant" ? "Guests in confirmed table reservations" : "Players and guests in confirmed bookings"}</p></section>
      <section className="category-insight-card"><span className="eyebrow">AVERAGE BOOKING VALUE</span><strong>{money(confirmed.length ? revenue / confirmed.length : 0)}</strong><p>Confirmed booking revenue divided by confirmed bookings.</p></section>
      <section className="category-insight-card"><span className="eyebrow">CANCELLATION RATE</span><strong>{visibleBookings.length ? Math.round(cancelled.length / visibleBookings.length * 100) + "%" : "0%"}</strong><p>Cancelled bookings compared with all bookings in this view.</p></section>
    </div>}

    {!isOwner && <section className="manager-schedule">
      <div className="section-head"><div><span className="eyebrow">VENUE OPERATIONS</span><h2>Manage availability</h2><p>Choose a date, update time slots and set the demo price.</p></div></div>
      <label className="schedule-date">Schedule date<input type="date" min={today} value={scheduleDate} onChange={e => setScheduleDate(e.target.value)}/></label>
      <div className="schedule-slot-grid">{scheduleSlots.map((slot, index) => <div className="schedule-slot" key={slot.time}>
        <label><input type="checkbox" checked={slot.enabled !== false} onChange={e => setScheduleSlots(items => items.map((item, i) => i === index ? {...item, enabled:e.target.checked} : item))}/><b>{slot.time}</b></label>
        <label>Price<input type="number" min="0" value={slot.price} onChange={e => setScheduleSlots(items => items.map((item, i) => i === index ? {...item, price:Number(e.target.value)} : item))}/></label>
        {!slot.enabled ? <small>Disabled</small> : !slot.available ? <small>Booked</small> : <small>Available</small>}
      </div>)}</div>
      <button className="button button-dark" onClick={saveSchedule} disabled={savingSchedule || !scheduleSlots.length}>{savingSchedule ? "Saving…" : "Save availability"}</button>
      {scheduleMessage && <p className="schedule-message">{scheduleMessage}</p>}
    </section>}

    {isOwner && <><div className="category-analytics-layout">
      <section className="category-analytics-panel"><div className="section-head"><div><span className="eyebrow">VENUE PERFORMANCE</span><h2>{ownerCategory === "golf" ? "Golf courses" : ownerCategory === "restaurant" ? "Restaurants" : "All venues"}</h2><p>Confirmed bookings and revenue for each venue.</p></div></div>
        {venuePerformance.length ? <div className="category-venue-list">{venuePerformance.map(v => <button type="button" className="category-venue-row" key={v.id} onClick={() => setSelectedOwnerVenueId(v.id)}><div><strong>{v.name}</strong><small>{v.city} · {v.category === "golf" ? "Golf" : "Restaurant"}</small></div><div><b>{v.booking_count} bookings</b><small>{money(v.revenue)} revenue</small></div><span>View details →</span></button>)}</div> : <div className="empty compact">No venues found for this category.</div>}
      </section>
      <section className="category-analytics-panel"><div className="section-head"><div><span className="eyebrow">POPULAR TIMES</span><h2>{ownerCategory === "golf" ? "Peak tee times" : ownerCategory === "restaurant" ? "Peak dining times" : "Peak booking times"}</h2><p>Based on confirmed reservations.</p></div></div>
        {peakSlots.length ? <div className="peak-slot-list">{peakSlots.map(([slot, count]) => <div key={slot}><span>{slot}</span><div><i style={{width: Math.max(8, count / peakSlots[0][1] * 100) + "%"}}/></div><b>{count}</b></div>)}</div> : <p className="dashboard-intro">No confirmed bookings yet.</p>}
      </section>
    </div></>}

    <h3 className="subhead">{isOwner ? (ownerCategory === "golf" ? "Golf bookings" : ownerCategory === "restaurant" ? "Restaurant bookings" : "All bookings") : "Bookings"}</h3>
    {visibleBookings.length ? <div className="ticket-list">{visibleBookings.map(b=><article className="ticket-card" key={b.id}>
      <div className="ticket-symbol"><Ticket/></div><div className="ticket-main"><span className="eyebrow">{b.status.toUpperCase()}</span><h3>{b.venue_name}</h3>
      <p><CalendarDays size={14}/>{b.booking_date} <Clock3 size={14}/>{b.slot} <Users size={14}/>{b.party_size}</p>
      <small>{b.customer} · {b.confirmation_code} · {venueById.get(String(b.venue_id))?.category || b.category || "Venue"}</small></div><div className="ticket-price"><b>{money(b.amount)}</b>
      {b.status === "confirmed" && b.booking_date >= today && <button className="text-button" onClick={() => changeStatus(b, "cancelled")}>Cancel</button>}
      {b.status === "cancelled" && <span>Cancelled</span>}</div></article>)}</div> : <div className="empty compact"><Ticket size={26}/><p>No bookings have been made for this view yet.</p></div>}
    {scheduleMessage && isOwner && <p className="schedule-message">{scheduleMessage}</p>}
  </main>;
}
function Stat({ label, value }) { return <div className="stat-card"><small>{label}</small><b>{value}</b></div>; }
