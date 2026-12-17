import { useEffect, useState } from "react";
import { Activity, Bot, ChevronDown, Compass, FolderKanban, HelpCircle, Home, Layers3, LogOut, Plus, Settings, UserRound, CalendarDays, BarChart3, Ticket } from "lucide-react";

const ownerItems = [
  { id: "websites", label: "All Websites", icon: Home },
  { id: "add", label: "Add Website", icon: Plus },
  { id: "categories", label: "Categories", icon: FolderKanban },
  { id: "assistant", label: "AI Chatbot", icon: Bot },
  { id: "jobs", label: "Ingestion Jobs", icon: Layers3 },
  { id: "analytics", label: "Platform Analytics", icon: Activity },
  { id: "booking", label: "Venue Operations", icon: Compass },
  { id: "settings", label: "Settings", icon: Settings },
];
const managerItems = [
  { id: "websites", label: "My Website", icon: Home },
  { id: "manager-bookings", label: "Bookings", icon: CalendarDays },
  { id: "manager-analytics", label: "Analytics", icon: Activity },
  { id: "manager-about", label: "About the venue", icon: Home },
  { id: "manager-calendar", label: "Calendar & availability", icon: CalendarDays },
  { id: "manager-tours", label: "Tours", icon: Ticket },
];
const customerItems = [
  { id: "booking", label: "Explore & Book", icon: Compass },
  { id: "my-bookings", label: "My Bookings", icon: Ticket },
  { id: "tours", label: "Tours", icon: CalendarDays },
  { id: "profile", label: "My Profile", icon: UserRound },
];

export default function Sidebar({ active, onNavigate, user, onSignOut, assignedWebsiteName }) {
  const [profileOpen, setProfileOpen] = useState(false);
  useEffect(() => { setProfileOpen(false); }, [active]);
  const items = user?.role === "owner" ? ownerItems : user?.role === "venue_manager" ? managerItems : customerItems;
  const roleLabel = user?.role === "venue_manager" ? "Venue Manager" : user?.role === "owner" ? "Platform Owner" : "Customer";
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">V</div>
        <div><strong>Venuvia</strong><span>{user?.role === "venue_manager" ? (assignedWebsiteName || user?.venue_name || "Venue workspace") : user?.role === "owner" ? "Platform administration" : "Discover experiences"}</span></div>
      </div>
      <nav className="side-nav" aria-label="Main navigation">
        {items.map(({ id, label, icon: Icon }) => (
          <button key={id} className={`nav-item ${active === id ? "active" : ""}`} onClick={() => { setProfileOpen(false); onNavigate(id); }}>
            <Icon size={18} strokeWidth={1.9} /><span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        
        <div className={`profile profile-account ${profileOpen ? "profile-open" : ""}`}>
          <button type="button" className="profile-trigger" aria-expanded={profileOpen} onClick={() => setProfileOpen((open) => !open)}>
            <span className="avatar">{user?.full_name?.slice(0,1)?.toUpperCase() || "U"}</span>
            <span className="profile-account-details"><strong>{user?.full_name || "Workspace user"}</strong><span>{roleLabel}</span></span>
            <ChevronDown size={15} className="profile-chevron"/>
          </button>
          {profileOpen && <div className="profile-popover"><div className="profile-popover-heading"><UserRound size={17}/><strong>Account</strong></div><p><span>Name</span><strong>{user?.full_name || "—"}</strong></p><p><span>Email</span><strong>{user?.email || "—"}</strong></p><p><span>Role</span><strong>{roleLabel}</strong></p>{user?.venue_name && <p><span>Assigned venue</span><strong>{user.venue_name}</strong></p>}<button type="button" className="profile-popover-logout" onClick={() => { setProfileOpen(false); onSignOut(); }}><LogOut size={15}/> Sign out</button></div>}
        </div>
      </div>
    </aside>
  );
}
