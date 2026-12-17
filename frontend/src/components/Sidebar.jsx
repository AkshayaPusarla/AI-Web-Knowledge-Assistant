import { useEffect, useState } from "react";
import { Activity, Bot, ChevronDown, Compass, FolderKanban, HelpCircle, Home, Layers3, LogOut, Plus, Settings, SlidersHorizontal, UserRound } from "lucide-react";

const items = [
  { id: "websites", label: "Websites", icon: Home },
  { id: "add", label: "Add Website", icon: Plus },
  { id: "categories", label: "Categories", icon: FolderKanban },
  { id: "assistant", label: "AI Chatbot", icon: Bot },
  { id: "booking", label: "Venue Booking", icon: Compass },
  { id: "jobs", label: "Ingestion Jobs", icon: Layers3 },
  { id: "analytics", label: "Analytics", icon: Activity },
];

export default function Sidebar({ active, onNavigate, user, onSignOut }) {
  const [profileOpen, setProfileOpen] = useState(false);
  useEffect(() => { setProfileOpen(false); }, [active]);
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">V</div>
        <div><strong>Venuvia</strong><span>Experiences, bookings & insights</span></div>
      </div>
      <nav className="side-nav" aria-label="Main navigation">
        {items.map(({ id, label, icon: Icon }) => (
          <button key={id} className={`nav-item ${active === id ? "active" : ""}`} onClick={() => { setProfileOpen(false); onNavigate(id); }}>
            <Icon size={18} strokeWidth={1.9} /><span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <button className="nav-item" onClick={() => onNavigate("settings")}><Settings size={18}/><span>Settings</span></button>
        <button className="nav-item" onClick={() => onNavigate("help")}><HelpCircle size={18}/><span>Help & Support</span></button>
        <div className={`profile profile-account ${profileOpen ? "profile-open" : ""}`}>
          <button type="button" className="profile-trigger" aria-expanded={profileOpen} onClick={() => setProfileOpen((open) => !open)}>
            <span className="avatar">{user?.full_name?.slice(0,1)?.toUpperCase() || "U"}</span>
            <span className="profile-account-details"><strong>{user?.full_name || "Workspace user"}</strong><span>{user?.role === "venue_manager" ? "Venue Manager" : user?.role === "owner" ? "Platform Owner" : "Customer"}</span></span>
            <ChevronDown size={15} className="profile-chevron"/>
          </button>
          {profileOpen && <div className="profile-popover"><div className="profile-popover-heading"><UserRound size={17}/><strong>Account</strong></div><p><span>Name</span><strong>{user?.full_name || "—"}</strong></p><p><span>Email</span><strong>{user?.email || "—"}</strong></p><p><span>Role</span><strong>{user?.role === "venue_manager" ? "Venue Manager" : user?.role === "owner" ? "Platform Owner" : "Customer"}</strong></p>{user?.venue_name && <p><span>Assigned venue</span><strong>{user.venue_name}</strong></p>}<button type="button" onClick={() => { setProfileOpen(false); onNavigate("profile"); }}><UserRound size={15}/> View profile</button><button type="button" className="profile-popover-logout" onClick={() => { setProfileOpen(false); onSignOut(); }}><LogOut size={15}/> Sign out</button></div>}
        </div>
      </div>
    </aside>
  );
}