import { Activity, Bot, Compass, FolderKanban, HelpCircle, Home, Layers3, Plus, Settings, SlidersHorizontal } from "lucide-react";

const items = [
  { id: "websites", label: "Websites", icon: Home },
  { id: "add", label: "Add Website", icon: Plus },
  { id: "categories", label: "Categories", icon: FolderKanban },
  { id: "assistant", label: "AI Chatbot", icon: Bot },
  { id: "booking", label: "Venue Booking", icon: Compass },
  { id: "jobs", label: "Ingestion Jobs", icon: Layers3 },
  { id: "analytics", label: "Analytics", icon: Activity },
];

export default function Sidebar({ active, onNavigate }) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">V</div>
        <div><strong>VenueInsight AI</strong><span>Web Knowledge Assistant</span></div>
      </div>
      <nav className="side-nav" aria-label="Main navigation">
        {items.map(({ id, label, icon: Icon }) => (
          <button key={id} className={`nav-item ${active === id ? "active" : ""}`} onClick={() => onNavigate(id)}>
            <Icon size={18} strokeWidth={1.9} /><span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <button className="nav-item" onClick={() => onNavigate("settings")}><Settings size={18}/><span>Settings</span></button>
        <button className="nav-item" onClick={() => onNavigate("help")}><HelpCircle size={18}/><span>Help & Support</span></button>
        <div className="profile"><div className="avatar">A</div><div><strong>Workspace</strong><span>Local environment</span></div><SlidersHorizontal size={16}/></div>
      </div>
    </aside>
  );
}