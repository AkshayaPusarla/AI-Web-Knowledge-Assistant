import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity, AlertTriangle, ArrowLeft, ArrowUpRight, Bell, BookOpen, Check, ChevronDown, ChevronRight,
  CircleHelp, ExternalLink, FileText, Filter, Globe2, Image as ImageIcon,
  Layers, MessageSquare, Package, Plus, RefreshCw, Search, Send, Sparkles,
  Star, X, Clock, Maximize2, Minimize2
} from "lucide-react";
import Sidebar from "./components/Sidebar";
import { api } from "./services/api";
import BookingPlatform from "./pages/Booking/BookingPlatform";
import NotificationsBell from "./components/NotificationsBell";

const MAX_COMPARISON_WEBSITES = 10;

const categoryOptions = [
  { label: "All websites", value: "all" },
  { label: "Golf", value: "golf" },
  { label: "Restaurants", value: "restaurants" },
  { label: "Badminton", value: "badminton" },
  { label: "Cricket", value: "cricket" },
  { label: "E-commerce", value: "e-commerce" },
  { label: "News", value: "news" },
  { label: "Education", value: "education" },
  { label: "Healthcare", value: "healthcare" },
  { label: "Finance", value: "finance" },
  { label: "Technology", value: "technology" },
  { label: "Travel", value: "travel" },
  { label: "Food", value: "food" },
  { label: "Entertainment", value: "entertainment" },
  { label: "Government", value: "government" },
  { label: "Community", value: "community" },
  { label: "Blog", value: "blog" },
  { label: "Business", value: "business" },
  { label: "Other", value: "other" },
];

function hostOf(url = "") {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
}
function websiteDisplayName(site) {
  const url = site?.url || site?.domain || "";
  try {
    const parsed = new URL(url);
    const demoMatch = parsed.pathname.match(/^\/demo-golf\/([^/]+)/i);
    if (demoMatch) {
      const demoNames = {
        "fairway-escape": "Fairway Escape Golf Club",
        "green-valley": "Green Valley Golf Resort",
        "eagle-ridge": "Eagle Ridge Golf",
        "sunrise-links": "Sunrise Links Club",
        "royal-oaks": "Royal Oaks Golf Estate",
        "birdie-bay": "Birdie Bay Golf & Leisure",
        "pinecrest": "Pinecrest Golf Park",
        "desert-flag": "Desert Flag Golf Club",
        "riverbend": "Riverbend Golf Society",
        "blue-heron": "Blue Heron Golf Club",
        "meadowbrook": "Meadowbrook Golf & Country Club",
        "copper-canyon": "Copper Canyon Golf Resort",
      };
      const slug = demoMatch[1].toLowerCase();
      if (demoNames[slug]) return demoNames[slug];
      return slug.split("-").map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");
    }
  } catch {
    // Fall back to the hostname for URLs the browser cannot parse.
  }

  const host = hostOf(url);
  const firstLabel = host.split(".")[0] || host;
  return firstLabel.charAt(0).toUpperCase() + firstLabel.slice(1);
}
function imageCandidates(site) {
  const bad = /(logo|favicon|sprite|avatar|payment|social[-_ ]?icon|footer[-_ ]?icon|badge|icon|placeholder|banner|flag)/i;
  const seen = new Set();
  return (site.images || []).filter((item) => {
    const url = item?.image_url;
    if (!url || seen.has(url)) return false;
    seen.add(url);
    return !bad.test(`${item.alt_text || ""} ${item.caption || ""} ${item.image_title || ""} ${url}`);
  }).map((item) => {
    const text = `${item.alt_text || ""} ${item.caption || ""} ${item.image_title || ""} ${item.image_url}`.toLowerCase();
    let score = 0;
    if (item.alt_text && item.alt_text.trim().length > 8) score += 3;
    if (item.caption && item.caption.trim().length > 8) score += 2;
    if (/(product|venue|restaurant|food|hotel|course|facility|service|team|campus|building|interior|exterior)/i.test(text)) score += 2;
    if (/(thumb|thumbnail|small|150x|200x|icon)/i.test(text)) score -= 4;
    if (/(logo|banner|header|hero|sprite|placeholder)/i.test(text)) score -= 6;
    return { ...item, _imageScore: score };
  }).sort((a, b) => b._imageScore - a._imageScore);
}
function averageRating(reviews = []) {
  const values = (Array.isArray(reviews) ? reviews : []).map((item) => Number(item.rating)).filter((n) => Number.isFinite(n) && n > 0);
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
}
function getCategory(site) {
  return String(site.category || "other").toLowerCase();
}
function cleanImages(images = []) {
  if (!Array.isArray(images)) return [];
  const seen = new Set();
  return images
    .filter((item) => {
      const url = typeof item?.image_url === "string" ? item.image_url.trim() : "";
      if (!/^https?:\/\//i.test(url) || seen.has(url)) return false;
      seen.add(url);
      const description = `${item.alt_text || ""} ${item.caption || ""} ${item.image_title || ""} ${url}`;
      return !/(favicon|sprite|avatar|payment|social[-_ ]?icon|footer[-_ ]?icon|placeholder|tracking[-_ ]?pixel)/i.test(description);
    })
    .sort((a, b) => {
      const score = (item) => {
        const description = `${item.alt_text || ""} ${item.caption || ""} ${item.image_title || ""} ${item.image_url}`;
        let value = 0;
        if ((item.alt_text || "").trim().length > 8) value += 3;
        if ((item.caption || "").trim().length > 8) value += 2;
        if (/(product|venue|restaurant|food|hotel|course|facility|service|team|campus|building|interior|exterior)/i.test(description)) value += 2;
        if (/(logo|banner|header|icon|thumb|thumbnail|150x|200x)/i.test(description)) value -= 5;
        return value;
      };
      return score(b) - score(a);
    });
}

function statusLabel(status = "") {
  const value = String(status || "").toLowerCase();
  if (["completed", "success", "ingested", "done"].includes(value)) return "Ingested";
  if (["pending", "processing", "running"].includes(value)) return value === "pending" ? "Pending" : "In progress";
  if (["failed", "error"].includes(value)) return "Failed";
  return status || "Not ingested";
}
function safeDate(value) {
  if (!value) return "Not available";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Not available" : date.toLocaleString();
}

const DEMO_GOLF_PHOTOS = {
  "fairway-escape": "https://images.unsplash.com/photo-1671904942522-8e2a0dbb709f?auto=format&fit=crop&w=1600&q=85",
  "green-valley": "https://images.unsplash.com/photo-1724280984306-e94ad29d092a?auto=format&fit=crop&w=1600&q=85",
  "eagle-ridge": "https://images.unsplash.com/photo-1699394426296-9c549c27fcaf?auto=format&fit=crop&w=1600&q=85",
  "sunrise-links": "https://images.unsplash.com/photo-1742498626135-67a7d3501eff?auto=format&fit=crop&w=1600&q=85",
  "royal-oaks": "https://images.unsplash.com/photo-1722452848316-c6c26ebeeb09?auto=format&fit=crop&w=1600&q=85",
  "birdie-bay": "https://images.unsplash.com/photo-1677138055562-483b824b6348?auto=format&fit=crop&w=1600&q=85",
  "pinecrest": "https://images.unsplash.com/photo-1768659117444-31950a4b7894?auto=format&fit=crop&w=1600&q=85",
  "desert-flag": "https://images.unsplash.com/photo-1716464968470-c2162dd998e4?auto=format&fit=crop&w=1600&q=85",
  "riverbend": "https://images.unsplash.com/photo-1687730824562-bcee4645bd15?auto=format&fit=crop&w=1600&q=85",
  "blue-heron": "https://images.unsplash.com/photo-1739558454008-ee884bde6bc9?auto=format&fit=crop&w=1600&q=85",
  "meadowbrook": "https://images.unsplash.com/photo-1783095260961-b85d8cee49ef?auto=format&fit=crop&w=1600&q=85",
  "copper-canyon": "https://images.unsplash.com/photo-1742498626081-a64f9677f468?auto=format&fit=crop&w=1600&q=85"
};

function isDemoGolfSite(site) {
  try { return new URL(site.url).pathname.startsWith("/demo-golf/"); } catch { return false; }
}

function demoGalleryImages(site) {
  try {
    const parsed = new URL(site.url);
    const match = parsed.pathname.match(/^\/demo-golf\/([^/]+)/i);
    if (!match) return [];
    const slug = match[1].toLowerCase();
    const keys = Object.keys(DEMO_GOLF_PHOTOS);
    const startIndex = keys.indexOf(slug);
    if (startIndex < 0) return [];
    return [0, 1, 2].map((offset) => {
      const photoKey = keys[(startIndex + offset) % keys.length];
      return {
        image_url: DEMO_GOLF_PHOTOS[photoKey],
        alt_text: `Representative golf course photograph for ${photoKey.replaceAll("-", " ")}`,
        caption: "Representative golf photography · Unsplash",
      };
    });
  } catch { return []; }
}

function scrapedText(site) {
  return (site.pages || []).map((page) => page.content || "").filter(Boolean).join("\n").replace(/\s+/g, " ").trim();
}

function nearbyPlacesSnippet(site) {
  const text = scrapedText(site);
  const match = text.match(/nearby places(?: and distances)?[:\\s]+(.{0,190})/i);
  return match?.[1]?.trim() || "";
}

function WebsiteCard({ site, onOpen, onRefresh, refreshing = false, onCompare, compared = false, readOnly = false }) {
  const [imageIndex, setImageIndex] = useState(0);
  const storedImages = imageCandidates(site);
  const candidates = isDemoGolfSite(site) ? demoGalleryImages(site) : (storedImages.length ? storedImages : demoGalleryImages(site));
  const image = candidates[imageIndex]?.image_url;
  const rating = averageRating(site.reviews);
  const rawCategory = String(site.category || "").toLowerCase();
  const categoryLabel = rawCategory ? (categoryOptions.find((item) => item.value === rawCategory)?.label || rawCategory) : "Other";
  const status = statusLabel(site.status);
  const contentPreview = scrapedText(site);
  const nearbyPlaces = nearbyPlacesSnippet(site);
  const venueCount = site.products.length;
  return (
    <article className="website-card" onClick={() => onOpen(site)} tabIndex="0" onKeyDown={(event) => event.key === "Enter" && onOpen(site)}>
      <div className="card-cover">
        {image ? <img src={image} alt={candidates[imageIndex]?.alt_text || site.title || hostOf(site.url)} loading="lazy" onError={() => setImageIndex((index) => index + 1)} onLoad={(event) => { const { naturalWidth, naturalHeight } = event.currentTarget; if (naturalWidth < 320 || naturalHeight < 120 || naturalWidth / naturalHeight > 3.2 || naturalHeight / naturalWidth > 2.2) setImageIndex((index) => index + 1); }} /> : <div className="image-placeholder"><Globe2 size={34}/><span>Website preview</span></div>}
        <span className="category-pill" title={site.category_confidence != null ? `AI confidence: ${(site.category_confidence * 100).toFixed(0)}%` : "Category not classified"}><Globe2 size={13}/>{categoryLabel}{site.category_confidence != null ? ` · ${(site.category_confidence * 100).toFixed(0)}%` : ""}</span>
        <span className={`status-pill ${status.toLowerCase().replaceAll(" ", "-")}`}><Check size={13}/>{status}</span>
      </div>
      <div className="card-content">
        <div className="card-title-row">
          <h3>{websiteDisplayName(site)}</h3>
          <div className="card-actions">{!readOnly && <><button className={`website-compare-toggle ${compared ? "selected" : ""}`} onClick={(event) => { event.stopPropagation(); onCompare?.(site); }} aria-pressed={compared}>{compared ? "✓ Compared" : "+ Compare"}</button><button className="icon-button tiny" aria-label="Re-scrape this website" data-tooltip={refreshing ? "Scraping is running" : "Re-scrape this website"} disabled={refreshing} onClick={(event) => { event.stopPropagation(); onRefresh(site.id); }}><RefreshCw size={14} className={refreshing ? "spin" : ""}/></button></>}<button className="icon-button tiny" aria-label="Open website in a new tab" data-tooltip="Open original website" onClick={(event) => { event.stopPropagation(); window.open(site.url, "_blank", "noopener,noreferrer"); }}><ExternalLink size={15}/></button></div>
        </div>
        <a className="website-url" href={site.url} target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>{site.url}</a>
        <p className="card-description">{site.description || site.pages?.find((page) => page.meta_description)?.meta_description || contentPreview.slice(0, 190) || `Website content collected from ${websiteDisplayName(site)}.`}</p>
        <div className="venue-facts">
          <span><strong>{venueCount}</strong> venue{venueCount === 1 ? "" : "s"}</span>
          <span><strong>{site.pages.length}</strong> scraped pages</span>
          <span><strong>{candidates.length}</strong> images</span>
        </div>
        {nearbyPlaces && <p className="venue-location-preview"><strong>Nearby:</strong> {nearbyPlaces}</p>}
        <div className="rating-line">
          {rating ? <><Star size={17} fill="currentColor"/><strong>{rating.toFixed(1)}</strong><span>({site.reviews.length} reviews)</span></> : <><Star size={17}/><span>No review rating available</span></>}
        </div>
        <div className="card-stats">
          <div><FileText size={17}/><span><strong>{site.pages.length}</strong><small>Pages</small></span></div>
          <div><Package size={17}/><span><strong>{site.products.length}</strong><small>Products / venues</small></span></div>
          <div><MessageSquare size={17}/><span><strong>{site.reviewCount}</strong><small>Reviews</small></span></div>
        </div>
      </div>
    </article>
  );
}

function formatScrapedParagraphs(content = "") {
  return String(content)
    .split(/\n{2,}|(?<=[.!?])\s+(?=[A-Z₹])/)
    .map((part) => part.replace(/\s+/g, " ").trim())
    .filter((part) => part.length > 35);
}

function WebsiteDetails({ site, onBack, onRefresh, refreshing, readOnly = false }) {
  const [tab, setTab] = useState("Overview");
  const tabs = ["Overview", "Scraped Content", "Products / Venues", "Reviews", "Pages", "Images"];
  const rating = averageRating(site.reviews);
  const storedImages = cleanImages(site.images);
  const images = isDemoGolfSite(site) ? demoGalleryImages(site) : (storedImages.length ? storedImages : demoGalleryImages(site));
  const pageContent = (site.pages || []).filter((page) => page.content && page.content.trim());
  return (
    <section className="detail-page">
      <button className="back-link" onClick={onBack}><ArrowLeft size={16}/> Back to Websites</button>
      <div className="detail-hero">
        <div className="detail-hero-placeholder detail-brand-banner">
          {images[0]?.image_url ? <img src={images[0].image_url} alt={`Representative golf course for ${websiteDisplayName(site)}`} onError={(event) => { event.currentTarget.style.display = "none"; }}/> : <Globe2 size={42}/>}
          <span>{websiteDisplayName(site)}</span>
        </div>
        <div className="detail-heading">
          <div>
            <span className="eyebrow">WEBSITE PROFILE</span>
            <h1>{websiteDisplayName(site)}</h1>
            <a href={site.url} target="_blank" rel="noreferrer" className="website-url large">{site.url} <ExternalLink size={14}/></a>
            <p>{site.description || "Description has not been collected for this website yet."}</p>
          </div>
          <div className="detail-actions">
            <span className={`status-pill ${statusLabel(site.status).toLowerCase().replaceAll(" ", "-")}`}><Check size={13}/>{statusLabel(site.status)}</span>
            {!readOnly && <button className="button button-primary" onClick={onRefresh} disabled={refreshing}><RefreshCw size={15} className={refreshing ? "spin" : ""}/>{refreshing ? "Scraping…" : "Re-ingest Website"}</button>}
            <a className="button button-secondary" href={site.url} target="_blank" rel="noreferrer">Visit Website <ArrowUpRight size={16}/></a>
          </div>
        </div>
      </div>
      <div className="metric-grid">
        <Metric icon={FileText} label="Pages" value={site.pages.length}/>
        <Metric icon={Package} label="Venues" value={site.products.length}/>
        <Metric icon={MessageSquare} label="Reviews" value={site.reviewCount}/>
        <Metric icon={Star} label="Average rating" value={rating ? rating.toFixed(1) : "—"}/>
      </div>
      <div className="detail-tabs">{tabs.map((item) => <button key={item} className={tab === item ? "selected" : ""} onClick={() => setTab(item)}>{item}{item === "Products / Venues" ? ` (${site.products.length})` : item === "Reviews" ? ` (${site.reviewCount})` : item === "Pages" ? ` (${site.pages.length})` : item === "Images" ? ` (${images.length})` : ""}</button>)}</div>
      <div className="detail-panel">
        {tab === "Overview" && <div className="overview-grid">
          <div className="info-panel"><h3>Website information</h3><InfoRow label="Domain" value={hostOf(site.url)}/><InfoRow label="Website ID" value={site.id}/><InfoRow label="Status" value={statusLabel(site.status)}/><InfoRow label="Added" value={safeDate(site.created_at)}/><InfoRow label="Last scraped" value={safeDate(site.last_scraped_at)}/><InfoRow label="Category" value={site.category || "Not classified"}/></div>
          <div className="info-panel"><div className="panel-title"><h3>Collected images</h3><button className="text-button" onClick={() => setTab("Images")}>View all <ChevronRight size={14}/></button></div><div className="image-strip">{images.slice(0, 4).map((item) => <img key={item.id || item.image_url} src={item.image_url} alt={item.alt_text || "Scraped website image"}/>) }{!images.length && <EmptyState icon={ImageIcon} title="No images collected yet" text="Images will appear here after ingestion."/>}</div></div>
        </div>}
        {tab === "Scraped Content" && <div className="scraped-content-list">
          {pageContent.map((page) => <article className="scraped-content-card" key={page.id}>
            <div className="scraped-content-heading"><div><span className="eyebrow">EXTRACTED PAGE</span><h3>{page.title || "Untitled page"}</h3></div><a href={page.page_url} target="_blank" rel="noreferrer">Source page <ExternalLink size={13}/></a></div>
            <div className="scraped-paragraphs">{formatScrapedParagraphs(page.content).map((paragraph, index) => <p key={index}>{paragraph}</p>)}</div>
            {Array.isArray(page.headings) && page.headings.length > 0 && <div className="scraped-headings">{page.headings.map((heading, index) => <span key={index}>{typeof heading === "string" ? heading : heading.text || heading}</span>)}</div>}
          </article>)}
          {!pageContent.length && <EmptyState icon={FileText} title="No extracted text available" text="Run ingestion again to collect page content. The content will appear here after it is saved."/>}
        </div>}
        {tab === "Products / Venues" && <div className="venue-list-grid">
          {site.products.map((item) => <article className="venue-list-card" key={item.id}>
            {item.image_url && <img src={item.image_url} alt={item.title} loading="lazy"/>}
            <div className="venue-list-body">
              <span className="eyebrow">VENUE LISTING</span>
              <h3>{item.title}</h3>
              <p>{item.description || "Venue details collected from the website."}</p>
              <div className="venue-list-facts">
                <span><strong>Price</strong>{item.price || "—"}</span>
                <span><strong>Rating</strong>{item.rating || "—"}</span>
                <span><strong>Availability</strong>{item.availability || "—"}</span>
              </div>
              <a href={item.product_url} target="_blank" rel="noreferrer">View venue source <ExternalLink size={13}/></a>
            </div>
          </article>)}
          {!site.products.length && <EmptyState icon={Package} title="No venue listings found" text="Re-ingest this demo golf website to populate the sample venue listings."/>}
        </div>}
        {tab === "Reviews" && <div className="review-list">{site.reviews.map((item) => <div className="review-row" key={item.id}><div className="review-avatar">{(item.reviewer_name || "A").slice(0,1).toUpperCase()}</div><div className="review-main"><strong>{item.reviewer_name || "Reviewer"}</strong><span className="review-stars">{item.rating ? `★ ${item.rating}` : "Rating not provided"}</span><p>{item.review_text}</p><small>{item.source_url || site.url}</small></div></div>)}{!site.reviews.length && <EmptyState icon={MessageSquare} title="No reviews collected" text="Individual reviews will appear here when the website provides them."/>}</div>}
        {tab === "Pages" && <div className="table-wrap"><table><thead><tr><th>Page title</th><th>URL</th><th>Scraped</th></tr></thead><tbody>{site.pages.map((item) => <tr key={item.id}><td><strong>{item.title || "Untitled page"}</strong></td><td><a href={item.page_url} target="_blank" rel="noreferrer">Open page <ExternalLink size={12}/></a></td><td>{safeDate(item.scraped_at)}</td></tr>)}</tbody></table>{!site.pages.length && <EmptyState icon={FileText} title="No pages collected" text="Scraped pages will appear here."/>}</div>}
        {tab === "Images" && <div className="gallery-grid">{images.map((item) => <a href={item.image_url} target="_blank" rel="noreferrer" key={item.id || item.image_url}><img src={item.image_url} alt={item.alt_text || "Scraped website image"}/><span>{item.alt_text || item.caption || "Website image"}</span></a>)}{!images.length && <EmptyState icon={ImageIcon} title="No images collected" text="Images will appear here after ingestion."/>}</div>}
      </div>
    </section>
  );
}

function JobElapsed({ job }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const started = new Date(job.started_at || job.created_at || Date.now()).getTime();
  const elapsed = Math.max(0, Math.floor((now - started) / 1000));
  const minutes = Math.floor(elapsed / 60);
  const seconds = elapsed % 60;
  return <span className="job-elapsed">{minutes ? minutes + "m " : ""}{seconds}s elapsed</span>;
}


function IngestionJobs({ jobs, websites, onIngestAgain, refreshingWebsiteId }) {
  const [tab, setTab] = useState("not-started");
  const [expandedJobId, setExpandedJobId] = useState(null);
  const [jobEvents, setJobEvents] = useState({});
  useEffect(() => {
    if (expandedJobId == null) return undefined;
    let cancelled = false;
    let cursor = 0;
    let timer = null;
    const pollEvents = async () => {
      try {
        const result = await api.getIngestionEvents(expandedJobId, cursor);
        if (cancelled) return;
        const events = Array.isArray(result?.events) ? result.events : [];
        if (events.length) {
          cursor = result.next_after_id ?? events[events.length - 1].id;
          setJobEvents((current) => ({
            ...current,
            [expandedJobId]: [
              ...(current[expandedJobId] || []),
              ...events.filter((event) => !(current[expandedJobId] || []).some((saved) => String(saved.id) === String(event.id))),
            ],
          }));
        }
        if (["completed", "failed", "error"].includes(String(result?.status || "").toLowerCase()) && timer) {
          window.clearInterval(timer);
          timer = null;
        }
      } catch {
        // Keep the job card usable if event polling is temporarily unavailable.
      }
    };
    pollEvents();
    timer = window.setInterval(pollEvents, 2500);
    return () => {
      cancelled = true;
      if (timer) window.clearInterval(timer);
    };
  }, [expandedJobId]);
  const visibleJobs = jobs;
  const isPending = (status) => ["pending", "queued", "not_started", "created"].includes(String(status || "").toLowerCase());
  const isRunning = (status) => ["running", "processing", "in_progress"].includes(String(status || "").toLowerCase());
  const isTerminal = (status) => ["completed", "success", "succeeded", "done", "failed", "error"].includes(String(status || "").toLowerCase());
  const groups = {
    "not-started": visibleJobs.filter((job) => isPending(job.status)),
    "in-progress": visibleJobs.filter((job) => isRunning(job.status)),
    completed: visibleJobs.filter((job) => isTerminal(job.status)),
  };
  const labels = { "not-started": "Not Started", "in-progress": "In Progress", completed: "Completed" };
  const activeJobs = visibleJobs.filter((job) => isPending(job.status) || isRunning(job.status)).length;
  const selectedJobs = groups[tab] || [];
  return <section className="jobs-page">
    <div className="page-heading">
      <div><span className="eyebrow">BACKGROUND ACTIVITY</span><h1>Ingestion Jobs</h1><p>Track websites waiting to be scraped, currently being processed, and finished ingestion attempts.</p></div>

    </div>
    <div className="jobs-summary">
      <div><strong>{groups["not-started"].length}</strong><span>Not started</span></div>
      <div><strong>{groups["in-progress"].length}</strong><span>In progress</span></div>
      <div><strong>{groups.completed.length}</strong><span>Completed</span></div>
      <div title="Active jobs are waiting to start or currently running."><strong>{activeJobs}</strong><span>Active jobs</span></div>
    </div>
    <p className="jobs-active-help"><strong>Active jobs:</strong> ingestion tasks that are waiting to start or currently scraping a website. Completed and failed jobs are no longer active.</p>
    <div className="jobs-tabs" role="tablist" aria-label="Ingestion job status">
      {Object.keys(labels).map((key) => <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? "selected" : ""} onClick={() => setTab(key)}>{labels[key]} <span>{groups[key].length}</span></button>)}
    </div>
    <div className="jobs-list">
      {selectedJobs.length ? selectedJobs.map((job) => {
        const site = websites.find((item) => String(item.id) === String(job.website_id));
        const name = site ? websiteDisplayName(site) : `Website #${job.website_id}`;
        const status = String(job.status || "pending").toLowerCase();
        const running = isRunning(status);
        const pending = isPending(status);
        const completed = ["completed", "success", "succeeded", "done"].includes(status);
        const statusText = pending ? "Not started" : running ? "Scraping in progress" : completed ? "Completed" : "Failed";
        return <article className="ingestion-job-card" key={job.id}>
          <div className={`job-status-icon ${running ? "running" : pending ? "pending" : completed ? "completed" : "failed"}`}><Layers size={18}/></div>
          <div className="ingestion-job-main">
            <div className="ingestion-job-title"><strong>{name}</strong><span className={`job-state-pill ${running ? "running" : pending ? "pending" : completed ? "completed" : "failed"}`}>{statusText}</span></div>
            <div className="ingestion-job-meta"><span>Job #{job.id}</span>{job.created_at && <span>Started {safeDate(job.started_at || job.created_at)}</span>}{running && <JobElapsed job={job}/>}</div>
            {job.error_message && <p className="ingestion-job-error">{job.error_message}</p>}
            {running && <div className="jobs-progress-track"><span/></div>}
            <button type="button" className="text-button ingestion-events-toggle" onClick={() => setExpandedJobId((current) => String(current) === String(job.id) ? null : job.id)}>
              {String(expandedJobId) === String(job.id) ? "Hide activity" : "View live activity"} <ChevronDown size={14}/>
            </button>
            {String(expandedJobId) === String(job.id) && <div className="ingestion-events-panel" aria-live="polite">
              {(jobEvents[job.id] || []).length ? jobEvents[job.id].map((event) => {
                const detail = event.details || {};
                const context = [detail.title, detail.url, detail.pages_found != null ? `${detail.pages_found} pages` : null, detail.images_found != null ? `${detail.images_found} images` : null, detail.products_found != null ? `${detail.products_found} products` : null, detail.category].filter(Boolean).join(" · ");
                return <div className="ingestion-event-row" key={event.id}>
                  <span className="ingestion-event-dot"/>
                  <div><strong>{String(event.event_type || "update").replaceAll("_", " ")}</strong><p>{event.message}</p>{context && <small>{context}</small>}</div>
                  {event.created_at && <time>{safeDate(event.created_at)}</time>}
                </div>;
              }) : <p className="ingestion-events-empty">Waiting for scraping activity…</p>}
            </div>}
          </div>
          {!pending && !running && <button className="button button-secondary job-reingest-button" onClick={() => onIngestAgain(job.website_id)} disabled={refreshingWebsiteId === job.website_id || !site}>
            <RefreshCw size={14} className={refreshingWebsiteId === job.website_id ? "spin" : ""}/>
            {refreshingWebsiteId === job.website_id ? "Queuing…" : "Ingest again"}
          </button>}
        </article>;
      }) : <div className="jobs-empty"><Clock size={28}/><strong>No {labels[tab].toLowerCase()} jobs</strong><span>Jobs will appear here automatically when websites are queued for ingestion.</span></div>}
    </div>
    <p className="jobs-refresh-note"><Clock size={14}/> Job statuses update automatically while this page is open. Typical websites take about 1–5 minutes; larger sites or access restrictions can take longer.</p>
  </section>;
}

function AnalyticsDashboard({ websites, jobs, categories, onOpenWebsites, onOpenJobs }) {
  const total = websites.length;
  const ingested = websites.filter((site) => ["completed", "success", "ingested", "done"].includes(String(site.status || "").toLowerCase())).length;
  const failed = websites.filter((site) => ["failed", "error"].includes(String(site.status || "").toLowerCase())).length;
  const pending = Math.max(0, total - ingested - failed);
  const pageCount = websites.reduce((sum, site) => sum + (site.pages?.length || 0), 0);
  const productCount = websites.reduce((sum, site) => sum + (site.products?.length || 0), 0);
  const reviewCount = websites.reduce((sum, site) => sum + (site.reviewCount ?? site.reviews?.length ?? 0), 0);
  const maxCategory = Math.max(1, ...categories.map((item) => item.websites.length));
  const statusTotal = Math.max(1, ingested + pending + failed);
  const ingestedPct = (ingested / statusTotal) * 100;
  const pendingPct = (pending / statusTotal) * 100;
  const failedPct = (failed / statusTotal) * 100;
  return <section className="analytics-page">
    <div className="page-heading"><div><span className="eyebrow">KNOWLEDGE BASE INSIGHTS</span><h1>Analytics</h1><p>A live overview of your websites and the information collected by the scraper.</p></div><button className="button button-secondary" onClick={onOpenWebsites}><Globe2 size={15}/> View websites</button></div>
    <div className="analytics-metrics">
      <div className="analytics-metric-card"><span className="analytics-metric-icon"><Globe2 size={18}/></span><div><strong>{total}</strong><span>Total websites</span></div><small>Registered in your knowledge base</small></div>
      <div className="analytics-metric-card"><span className="analytics-metric-icon success"><Check size={18}/></span><div><strong>{ingested}</strong><span>Successfully ingested</span></div><small>{total ? Math.round((ingested / total) * 100) : 0}% of all websites</small></div>
      <div className="analytics-metric-card"><span className="analytics-metric-icon warning"><Clock size={18}/></span><div><strong>{pending}</strong><span>Pending / in progress</span></div><small>Waiting for content collection</small></div>
      <div className="analytics-metric-card"><span className="analytics-metric-icon danger"><X size={18}/></span><div><strong>{failed}</strong><span>Failed websites</span></div><small>May need a retry or access review</small></div>
      <div className="analytics-metric-card"><span className="analytics-metric-icon"><FileText size={18}/></span><div><strong>{pageCount}</strong><span>Pages collected</span></div><small>Saved page records</small></div>
      <div className="analytics-metric-card"><span className="analytics-metric-icon"><Package size={18}/></span><div><strong>{productCount}</strong><span>Products / venues</span></div><small>{reviewCount} reviews collected</small></div>
    </div>
    <div className="analytics-charts">
      <article className="analytics-panel"><div className="analytics-panel-heading"><div><h2>Ingestion status</h2><p>Current website status based on saved records</p></div></div>
        <div className="status-chart-layout"><div className="status-donut" style={{background:`conic-gradient(#39866e 0 ${ingestedPct}%, #d6a64d ${ingestedPct}% ${ingestedPct + pendingPct}%, #c66b6b ${ingestedPct + pendingPct}% 100%)`}}><div><strong>{total}</strong><span>websites</span></div></div>
          <div className="chart-legend"><div><i className="legend-ingested"/><span>Ingested</span><strong>{ingested}</strong></div><div><i className="legend-pending"/><span>Pending / in progress</span><strong>{pending}</strong></div><div><i className="legend-failed"/><span>Failed</span><strong>{failed}</strong></div></div>
        </div><button className="text-button" onClick={onOpenJobs}>View ingestion jobs <ChevronRight size={14}/></button>
      </article>
      <article className="analytics-panel"><div className="analytics-panel-heading"><div><h2>Websites by category</h2><p>Distribution of your saved websites</p></div></div>
        {categories.length ? <div className="category-chart">{categories.map((item) => <div className="category-chart-row" key={item.key}><div className="category-chart-label"><span>{item.label}</span><strong>{item.websites.length}</strong></div><div className="category-bar-track"><span style={{width:`${(item.websites.length / maxCategory) * 100}%`}}/></div></div>)}</div> : <EmptyState icon={Layers} title="No categories yet" text="Add websites to see category distribution."/>}
      </article>
    </div>
    <div className="analytics-bottom-grid">
      <article className="analytics-panel"><h2>Collected knowledge</h2><p>Information currently available for Cookie to reference.</p><div className="knowledge-counts"><div><FileText size={18}/><strong>{pageCount}</strong><span>Pages</span></div><div><ImageIcon size={18}/><strong>{websites.reduce((sum, site) => sum + (site.images?.length || 0), 0)}</strong><span>Images</span></div><div><Package size={18}/><strong>{productCount}</strong><span>Products / venues</span></div><div><MessageSquare size={18}/><strong>{reviewCount}</strong><span>Reviews</span></div></div></article>
      <article className="analytics-panel"><h2>Recent ingestion jobs</h2><p>Latest background scraping attempts.</p>{jobs.slice(0,5).length ? <div className="analytics-recent-jobs">{jobs.slice(0,5).map((job) => <div key={job.id}><span>{websites.find((site) => String(site.id) === String(job.website_id)) ? websiteDisplayName(websites.find((site) => String(site.id) === String(job.website_id))) : `Website #${job.website_id}`}</span><strong className={["completed","success","done"].includes(String(job.status).toLowerCase()) ? "job-ok" : ["failed","error"].includes(String(job.status).toLowerCase()) ? "job-bad" : "job-wait"}>{statusLabel(job.status)}</strong></div>)}</div> : <EmptyState icon={Clock} title="No ingestion jobs" text="Jobs will appear here after you add a website."/>}<button className="text-button" onClick={onOpenJobs}>Open all jobs <ChevronRight size={14}/></button></article>
    </div>
  </section>;
}

const ownerTourSteps = [
  { title: "Websites", icon: Globe2, description: "Your central knowledge base. Browse every registered website, search by domain, filter by category and open a website profile.", action: "Add Website lets you register a URL and start background scraping." },
  { title: "Categories", icon: Layers, description: "Explore websites grouped by their detected category, such as shopping, news, technology, travel and food.", action: "Use View category to jump back to the matching website list." },
  { title: "AI Chatbot — Cookie", icon: MessageSquare, description: "Ask questions about one or more selected websites. Cookie uses the ingested website information and shows the sources behind its answers.", action: "Select websites before asking questions when you want source-grounded answers." },
  { title: "Ingestion Jobs", icon: RefreshCw, description: "Track background scraping jobs from queued to completed or failed. The list refreshes automatically.", action: "Use Ingest again on a finished job to collect the website content again." },
  { title: "Analytics", icon: Activity, description: "See how many websites are registered and ingested, how much content has been collected, and how websites are distributed across categories.", action: "Charts are calculated from the current data loaded from your backend." },
  { title: "Website profiles", icon: FileText, description: "Open any website card to inspect its overview, saved pages, images, products or venues, and reviews.", action: "Use Re-ingest Website when you want to refresh that website's collected information." },
];
const customerTourSteps = [
  { title: "Explore & Book", icon: Package, description: "Discover golf courses, restaurants and other venues available on Venuvia. Compare venue details and choose the place that suits your plans.", action: "Open a venue to view its details, choose a date and time, and continue with your reservation." },
  { title: "Venue details & Cookie", icon: MessageSquare, description: "Explore venue information and ask Cookie questions about the venue. Cookie can use the venue's collected website information and help you understand booking availability.", action: "Choose Ask Cookie on a venue page to start a conversation about that venue." },
  { title: "My Bookings", icon: FileText, description: "Find your reservations in one place. Review booking details and check their current status.", action: "Open My Bookings from the left navigation whenever you need to review a reservation." },
  { title: "Tours", icon: BookOpen, description: "Discover experiences and guided tours offered by venues. Review the description, duration, price and available capacity before reserving.", action: "Open Tours, select a date and time, and reserve the number of places you need." },
  { title: "Profile & notifications", icon: Bell, description: "Keep track of account activity and booking updates from your profile and the notification bell at the top of the page.", action: "Check the notification bell for booking confirmations and tour reservation updates." },
];

const managerTourSteps = [
  { title: "Your venue website", icon: Globe2, description: "View the website assigned to your venue and the information collected for it. This is the starting point for understanding your venue's online presence.", action: "Open My Website to review the website information available to your workspace." },
  { title: "Bookings", icon: FileText, description: "Review reservations made for your assigned venue, including customer details, booking dates, status and revenue.", action: "Use Bookings to monitor confirmed and cancelled reservations." },
  { title: "Analytics", icon: Activity, description: "Understand your venue's booking activity and performance using the metrics available in your manager workspace.", action: "Open Analytics to review the performance summary for your venue." },
  { title: "About the venue", icon: Layers, description: "Review the venue information displayed to customers, so they can understand what your venue offers.", action: "Open About the venue to check the details associated with your venue." },
  { title: "Calendar & availability", icon: Clock, description: "Manage the dates and time slots customers can book. Keep availability aligned with your venue's operating schedule.", action: "Use Calendar & availability to review and update available slots." },
  { title: "Tours", icon: BookOpen, description: "Create and manage experiences offered by your venue. Configure descriptions, duration, pricing, capacity and start times, then review reservations.", action: "Open Tours to publish a new tour or manage existing tour reservations." },
  { title: "Cookie & notifications", icon: MessageSquare, description: "Ask Cookie about your venue's bookings, performance and availability. The notification bell helps you keep track of new booking and tour activity.", action: "Use Ask Cookie in your workspace for venue-specific assistance and check notifications for updates." },
];

function ProductTour({ step, steps, role, onNext, onPrevious, onClose }) {
  const item = steps[step];
  const Icon = item.icon;
  return <div className="tour-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
    <section className="tour-dialog" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      <div className="tour-topline"><span>VENU VIA · {role === "customer" ? "CUSTOMER TOUR" : role === "venue_manager" ? "VENUE MANAGER TOUR" : "PLATFORM OWNER TOUR"}</span><button className="icon-button" onClick={onClose} aria-label="Close tour"><X size={17}/></button></div>
      <div className="tour-progress">{steps.map((_, index) => <span key={index} className={index <= step ? "active" : ""}/>)}</div>
      <div className="tour-icon"><Icon size={25}/></div>
      <span className="eyebrow">STEP {step + 1} OF {steps.length}</span>
      <h2 id="tour-title">{item.title}</h2>
      <p>{item.description}</p>
      <div className="tour-tip"><strong>What you can do</strong><span>{item.action}</span></div>
      <div className="tour-controls"><button className="button button-secondary" onClick={onPrevious} disabled={step === 0}>Previous</button><span>{step + 1} / {steps.length}</span>{step === steps.length - 1 ? <button className="button button-primary" onClick={onClose}>Finish tour <Check size={15}/></button> : <button className="button button-primary" onClick={onNext}>Next <ChevronRight size={15}/></button>}</div>
    </section>
  </div>;
}

function Metric({ icon: Icon, label, value }) {
  return <div className="metric-card"><div className="metric-icon"><Icon size={18}/></div><div><strong>{value}</strong><span>{label}</span></div></div>;
}
function InfoRow({ label, value }) { return <div className="info-row"><span>{label}</span><strong>{value || "—"}</strong></div>; }
function EmptyState({ icon: Icon, title, text }) { return <div className="empty-state"><Icon size={26}/><strong>{title}</strong><span>{text}</span></div>; }

function AddWebsite({ onCreated, onCancel }) {
  const [urlsText, setUrlsText] = useState("");
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState("");
  const [results, setResults] = useState([]);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setResults([]);
    const entries = urlsText.split(/[\n,;]+/).map((item) => item.trim()).filter(Boolean);
    if (!entries.length) {
      setError("Enter at least one website URL.");
      return;
    }

    const parsedUrls = [];
    const invalidUrls = [];
    const seen = new Set();
    entries.forEach((entry) => {
      try {
        const parsed = new URL(entry);
        if (!["http:", "https:"].includes(parsed.protocol)) throw new Error();
        const normalized = parsed.toString();
        const key = parsed.origin + parsed.pathname.replace(/\/$/, "");
        if (!seen.has(key)) {
          seen.add(key);
          parsedUrls.push({ url: normalized, name: parsed.hostname });
        }
      } catch {
        invalidUrls.push(entry);
      }
    });

    const initialResults = [
      ...invalidUrls.map((url) => ({ url, status: "failed", message: "Invalid URL. Include https:// or http://." })),
      ...parsedUrls.map((item) => ({ ...item, status: "waiting", message: "Waiting to be added…" })),
    ];
    setResults(initialResults);
    if (!parsedUrls.length) {
      setError("No valid website URLs were found. Check the URLs and try again.");
      return;
    }

    setBusy(true);
    let lastCreated = null;
    let succeeded = 0;
    for (const item of parsedUrls) {
      setStage(`Adding ${succeeded + 1} of ${parsedUrls.length}: ${item.name}`);
      setResults((current) => current.map((result) => result.url === item.url ? { ...result, status: "running", message: "Checking whether the website is reachable…" } : result));
      try {
        const validation = await api.validateWebsite(item.url);
        setResults((current) => current.map((result) => result.url === item.url ? { ...result, message: validation.title ? `Verified: ${validation.title}. Registering website…` : "Website verified. Registering website…" } : result));
        const created = await api.addWebsite(validation.url || item.url);
        const job = await api.ingestWebsite(created.id);
        lastCreated = { id: created.id, job };
        succeeded += 1;
        setResults((current) => current.map((result) => result.url === item.url ? { ...result, status: "success", message: "Added successfully. Scraping is running in the background." } : result));
      } catch (err) {
        setResults((current) => current.map((result) => result.url === item.url ? { ...result, status: "failed", message: err.message || "Could not add this website." } : result));
      }
    }

    setBusy(false);
    setStage("");
    const failedCount = initialResults.filter((item) => item.status === "failed").length + (parsedUrls.length - succeeded);
    if (lastCreated) {
      await onCreated(lastCreated.id, lastCreated.job);
      if (failedCount) setError(`${succeeded} website(s) added; ${failedCount} could not be added. Check each result before retrying.`);
    } else {
      setError("None of the websites could be added. Check the messages below and try again.");
    }
  }

  const validCount = urlsText.split(/[\n,;]+/).map((item) => item.trim()).filter(Boolean).length;
  return <section className="add-page add-page-redesigned">
    <div className="page-heading"><div><span className="eyebrow">KNOWLEDGE BASE</span><h1>Add Websites</h1><p>Add one or more website URLs. We’ll check that each address is a reachable webpage before adding it to your knowledge base.</p></div><button className="button button-secondary" onClick={onCancel}><X size={16}/> Close</button></div>
    <div className="add-layout add-layout-redesigned">
      <form className="add-form add-form-redesigned" onSubmit={submit}>
        <label htmlFor="website-urls">Website URLs <span>*</span></label>
        <textarea id="website-urls" className="website-bulk-input" rows={9} required placeholder={"https://www.example.com\nhttps://www.another-site.com\nhttps://www.third-site.com"} value={urlsText} onChange={(event) => setUrlsText(event.target.value)} disabled={busy}/>
        <div className="form-note">Paste website homepages below, one per line. We verify each URL first, skip duplicates, and start a separate background ingestion job for every reachable website.</div>
        <div className="bulk-count">{validCount} URL{validCount === 1 ? "" : "s"} entered</div>
        {error && <div className="error-message">{error}</div>}
        {busy && <div className="progress-message"><RefreshCw size={16} className="spin"/><span>{stage}</span></div>}
        {results.length > 0 && <div className="bulk-results" aria-live="polite"><strong>Adding websites</strong>{results.map((item, index) => <div className={`bulk-result-row ${item.status}`} key={item.url + index}><span className="bulk-result-indicator">{item.status === "success" ? "✓" : item.status === "failed" ? "!" : item.status === "running" ? "…" : "○"}</span><div><b>{item.name || item.url}</b><small>{item.message}</small></div></div>)}</div>}
        <div className="form-actions"><button type="button" className="button button-secondary" onClick={onCancel} disabled={busy}>Cancel</button><button type="submit" className="button button-primary" disabled={busy || !urlsText.trim()}><Sparkles size={16}/>{busy ? "Adding websites…" : `Add & Ingest ${validCount || ""} Website${validCount === 1 ? "" : "s"}`}</button></div>
      </form>
      <aside className="process-card"><div className="process-icon"><Layers size={20}/></div><h3>What happens next?</h3><div className="process-step"><span>1</span><div><strong>Validate and register</strong><p>We check that each address opens a real HTML webpage before saving it.</p></div></div><div className="process-step"><span>2</span><div><strong>Scrape accessible content</strong><p>Each website gets its own background ingestion job.</p></div></div><div className="process-step"><span>3</span><div><strong>Build your knowledge base</strong><p>Store accessible pages, images, products and reviews for AI search.</p></div></div><p className="compliance-note">Websites are processed subject to their access rules and robots.txt permissions. Restricted pages are not bypassed.</p></aside>
    </div>
  </section>;
}

function renderInlineMarkdown(text) {
  const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|\`[^\`]+\`|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g;
  return String(text || "").split(pattern).filter(Boolean).map((part, index) => {
    const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
    if (link) return <a key={index} href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("*") && part.endsWith("*")) return <em key={index}>{part.slice(1, -1)}</em>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={index}>{part.slice(1, -1)}</code>;
    return part;
  });
}

function MarkdownAnswer({ content }) {
  const lines = String(content || "").replace(/\r/g, "").split("\n");
  const blocks = [];
  let paragraph = [];
  let list = [];
  let table = [];
  const flushParagraph = () => {
    if (paragraph.length) blocks.push(<p key={`p-${blocks.length}`}>{paragraph.join(" ") .split(/\s{2,}/).map((part, i) => <span key={i}>{i > 0 && <br/>}{renderInlineMarkdown(part)}</span>)}</p>);
    paragraph = [];
  };
  const flushList = () => {
    if (list.length) {
      const ordered = /^\d+[.)]\s/.test(list[0]);
      const Tag = ordered ? "ol" : "ul";
      blocks.push(<Tag key={`l-${blocks.length}`}>{list.map((line, i) => <li key={i}>{renderInlineMarkdown(line.replace(/^(?:[-*+]\s|\d+[.)]\s)/, ""))}</li>)}</Tag>);
    }
    list = [];
  };
  const flushTable = () => {
    if (table.length) {
      const rows = table.filter((line) => !/^\s*\|?\s*:?-{3,}/.test(line));
      const cells = rows.map((line) => line.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim()));
      if (cells.length) blocks.push(<div className="ai-markdown-table-wrap" key={`t-${blocks.length}`}><table><thead><tr>{cells[0].map((cell, i) => <th key={i}>{renderInlineMarkdown(cell)}</th>)}</tr></thead><tbody>{cells.slice(1).map((row, ri) => <tr key={ri}>{cells[0].map((_, ci) => <td key={ci}>{renderInlineMarkdown(row[ci] || "")}</td>)}</tr>)}</tbody></table></div>);
    }
    table = [];
  };
  lines.forEach((raw) => {
    const line = raw.trim();
    if (!line) { flushParagraph(); flushList(); flushTable(); return; }
    if (/^\|.*\|$/.test(line)) { flushParagraph(); flushList(); table.push(line); return; }
    flushTable();
    if (/^#{1,4}\s/.test(line)) {
      flushParagraph(); flushList();
      const level = Math.min(line.match(/^#+/)[0].length, 4);
      const Tag = `h${level}`;
      blocks.push(<Tag key={`h-${blocks.length}`}>{renderInlineMarkdown(line.replace(/^#{1,4}\s+/, ""))}</Tag>);
    } else if (/^[-*+]\s|^\d+[.)]\s/.test(line)) {
      flushParagraph(); list.push(line);
    } else if (/^---+$/.test(line)) {
      flushParagraph(); flushList(); blocks.push(<hr key={`hr-${blocks.length}`}/>);
    } else {
      flushList(); paragraph.push(line);
    }
  });
  flushParagraph(); flushList(); flushTable();
  return <div className="ai-markdown">{blocks}</div>;
}

function AIAssistant({ websites }) {
  const [selectedIds, setSelectedIds] = useState([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState([]);
  const [generalHistory, setGeneralHistory] = useState([]);
  const [siteHistories, setSiteHistories] = useState({});
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [savedConversations, setSavedConversations] = useState([]);
  const [loadingConversations, setLoadingConversations] = useState(false);
  const [leftPanelTab, setLeftPanelTab] = useState("context");
  const [conversationSearch, setConversationSearch] = useState("");
  const [deletingConversationId, setDeletingConversationId] = useState(null);
  const [sidebarWidth, setSidebarWidth] = useState(290);
  const [contextCollapsed, setContextCollapsed] = useState(false);
  const [chatFullScreen, setChatFullScreen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const conversationEndRef = useRef(null);
  const workspaceRef = useRef(null);
  const pickerRef = useRef(null);
  const composerRef = useRef(null);
  const scrapedWebsites = websites.filter((site) => String(site.status || "").toLowerCase() === "completed" && Array.isArray(site.pages) && site.pages.some((page) => [page.content, page.meta_description, page.headings].some((value) => typeof value === "string" && value.trim())));
  const selectedWebsites = scrapedWebsites.filter((site) => selectedIds.includes(String(site.id)));

  async function refreshConversations() {
    setLoadingConversations(true);
    try {
      const rows = await api.getConversations(50);
      setSavedConversations(Array.isArray(rows) ? rows : []);
    } catch (loadError) {
      console.error("Could not load saved conversations:", loadError);
    } finally {
      setLoadingConversations(false);
    }
  }

  useEffect(() => {
    refreshConversations();
  }, []);

  async function deleteConversation(conversationId) {
    const target = savedConversations.find((item) => item.id === conversationId);
    if (!window.confirm("Delete “" + (target?.title || "this conversation") + "”? This cannot be undone.")) return;
    setDeletingConversationId(conversationId);
    try { await api.deleteConversation(conversationId); setSavedConversations((items) => items.filter((item) => item.id !== conversationId)); if (activeConversationId === conversationId) startNewChat(); }
    catch (deleteError) { setError(deleteError?.message || "Could not delete this conversation."); } finally { setDeletingConversationId(null); }
  }
  async function openConversation(conversationId) {
    if (!conversationId) {
      startNewChat();
      return;
    }
    setLoading(true);
    setError("");
    try {
      const conversation = await api.getConversation(conversationId);
      const ids = (conversation.website_ids || []).map(String);
      setSelectedIds(ids);
      setActiveConversationId(conversation.id);
      const chatType = conversation.chat_type;
      const site = websites.find((item) => String(item.id) === ids[0]);
      const restored = (conversation.messages || []).map((item) => {
        if (item.role === "user") return { role: "user", content: item.content };
        const websiteId = chatType === "general" ? "general" : chatType === "comparison" ? "comparison" : Number(ids[0]);
        return {
          role: "assistant",
          responses: [{
            websiteId,
            websiteName: chatType === "general" ? "Cookie" : chatType === "comparison" ? `Comparison across ${ids.length} websites` : (site ? websiteDisplayName(site) : "Website answer"),
            websiteHost: chatType === "general" ? "General chat" : chatType === "comparison" ? ids.map((id) => websiteDisplayName(websites.find((item) => String(item.id) === id) || {})).join(" · ") : (site ? hostOf(site.url) : "Saved website conversation"),
            answer: item.content,
            sources: item.sources || [],
          }],
        };
      });
      setHistory(restored);
      const turns = restored.flatMap((item) => item.role === "user"
        ? [{ role: "user", content: item.content }]
        : [{ role: "assistant", content: (item.responses || []).map((response) => response.answer).join("\n") }]);
      setGeneralHistory(chatType === "general" ? turns.slice(-12) : []);
      if (chatType === "website" && ids[0]) {
        setSiteHistories({ [ids[0]]: turns.slice(-12) });
      } else {
        setSiteHistories({});
      }
      setMessage("");
      setPickerOpen(false);
    } catch (loadError) {
      setError(loadError?.message || "Could not open this saved conversation.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // Keep only explicit user selections. Never auto-select the first website.
    setSelectedIds((current) =>
      current.filter((id) => scrapedWebsites.some((site) => String(site.id) === id))
    );
  }, [websites]);

  useEffect(() => {
    conversationEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [history, loading, error]);

  useEffect(() => {
    function closePicker(event) {
      if (pickerRef.current && !pickerRef.current.contains(event.target)) {
        setPickerOpen(false);
      }
    }
    document.addEventListener("pointerdown", closePicker);
    return () => document.removeEventListener("pointerdown", closePicker);
  }, []);

  function resizeSidebar(event) {
    if (!workspaceRef.current) return;
    const bounds = workspaceRef.current.getBoundingClientRect();
    const nextWidth = Math.min(520, Math.max(280, event.clientX - bounds.left));
    setSidebarWidth(nextWidth);
  }

  function toggleWebsite(id) {
    const key = String(id);
    if (!selectedIds.includes(key) && selectedIds.length >= MAX_COMPARISON_WEBSITES) {
      setError("You can compare up to 10 websites at a time. Remove a selected website before adding another.");
      return;
    }
    setSelectedIds((current) => current.includes(key)
      ? current.filter((item) => item !== key)
      : [...current, key]);
    setActiveConversationId(null);
    setHistory([]);
    setGeneralHistory([]);
    setSiteHistories({});
    setError("");
  }

  function selectAllWebsites() {
    const limited = scrapedWebsites.slice(0, MAX_COMPARISON_WEBSITES).map((site) => String(site.id));
    setSelectedIds(limited);
    setActiveConversationId(null);
    setHistory([]);
    setGeneralHistory([]);
    setSiteHistories({});
    setError(scrapedWebsites.length > MAX_COMPARISON_WEBSITES
      ? "Selected the first 10 websites. Cookie can compare up to 10 websites at a time."
      : "");
  }

  async function sendMessage(event) {
    event.preventDefault();
    const question = message.trim();
    if (!question || loading) return;
    setPickerOpen(false);

    setHistory((current) => [...current, { role: "user", content: question }]);
    setMessage("");
    setLoading(true);
    setError("");

    try {
      if (selectedWebsites.length === 0) {
        // General chat has its own history. Never send website-specific
        // conversation turns to the general assistant as background context.
        const previous = generalHistory.slice(-10);
        const response = await api.generalChat(question, previous, activeConversationId);
        const answer = response.answer || "I couldn't generate a response. Please try again.";
        setActiveConversationId(response.conversation_id || activeConversationId);
        setGeneralHistory((current) => [
          ...current,
          { role: "user", content: question },
          { role: "assistant", content: answer },
        ].slice(-12));
        setHistory((current) => [...current, {
          role: "assistant",
          responses: [{
            websiteId: "general",
            websiteName: "Cookie",
            websiteHost: "General chat",
            answer,
            sources: response.sources || [],
          }],
        }]);
      } else if (selectedWebsites.length > 1) {
        // The comparison endpoint uses conversation_history, not per-site histories.
        // Sending siteHistories duplicated long retrieved evidence and could exceed
        // the API's 4,000-character ChatMessage limit.
        const histories = {};
        const conversationHistory = history.slice(-12).flatMap((item) => {
          if (item.role === "user") {
            return [{ role: "user", content: item.content.slice(0, 4000) }];
          }
          const answer = (item.responses || [])
            .map((response) => response.answer)
            .filter(Boolean)
            .join("\\n");
          return answer ? [{ role: "assistant", content: answer.slice(0, 3000) }] : [];
        }).slice(-12);
        const result = await api.compareWebsites(
          selectedWebsites.map((site) => site.id),
          question,
          histories,
          conversationHistory,
          activeConversationId
        );
        setActiveConversationId(result.conversation_id || activeConversationId);

        setHistory((current) => [...current, {
          role: "assistant",
          responses: [{
            websiteId: "comparison",
            websiteName: `Comparison across ${selectedWebsites.length} websites`,
            websiteHost: selectedWebsites.map((site) => websiteDisplayName(site)).join(" · "),
            answer: result.answer || "No comparison answer was returned.",
            sources: result.sources || [],
          }],
        }]);

        setSiteHistories((current) => {
          const next = { ...current };
          (result.website_results || []).forEach((item) => {
            if (!item.error && item.answer) {
              const key = String(item.website_id);
              next[key] = [
                ...(next[key] || []),
                { role: "user", content: question },
                { role: "assistant", content: item.answer },
              ].slice(-12);
            }
          });
          return next;
        });
        const unavailable = (result.website_results || []).filter((item) => item.error);
        if (unavailable.length) {
          setError(`${unavailable.length} selected website(s) could not provide information. The comparison uses the available sources only.`);
        }
      } else {
        const site = selectedWebsites[0];
        const previous = siteHistories[String(site.id)] || [];
        const response = await api.chatWebsite(site.id, question, previous, activeConversationId);
        setActiveConversationId(response.conversation_id || activeConversationId);
        setHistory((current) => [...current, {
          role: "assistant",
          responses: [{
            websiteId: site.id,
            websiteName: websiteDisplayName(site),
            websiteHost: hostOf(site.url),
            answer: response.answer || "No answer was returned for this website.",
            sources: response.sources || [],
          }],
        }]);
        setSiteHistories((current) => ({
          ...current,
          [String(site.id)]: [
            ...previous,
            { role: "user", content: question },
            { role: "assistant", content: response.answer || "No answer was returned." },
          ].slice(-12),
        }));
      }
    } catch (requestError) {
      setError(requestError?.message || "The assistant couldn't answer right now. Please try again.");
      setHistory((current) => current.slice(0, -1));
      setMessage(question);
    }
    setLoading(false);
    refreshConversations();
  }

  function startNewChat() {
    setActiveConversationId(null);
    setHistory([]);
    setGeneralHistory([]);
    setSiteHistories({});
    setError("");
    setMessage("");
  }

  return <section className={`dashboard ai-page ${chatFullScreen ? "ai-page-fullscreen" : ""}`}>
    <div className="page-heading"><div><span className="eyebrow">AI KNOWLEDGE ASSISTANT</span><h1>Ask your websites</h1><p>Compare information and get answers from one or more selected websites.</p></div><div className="ai-conversation-actions"><button className="button button-secondary" onClick={startNewChat} disabled={loading}><Plus size={15}/> New chat</button></div></div>
    <div className={`ai-workspace ${contextCollapsed ? "context-collapsed" : ""} ${chatFullScreen ? "chat-fullscreen" : ""}`} ref={workspaceRef} style={{ gridTemplateColumns: contextCollapsed ? "0 minmax(0, 1fr)" : `${chatFullScreen ? Math.max(sidebarWidth, 360) : sidebarWidth}px 10px minmax(0, 1fr)` }}>
      <aside className="ai-context-panel" aria-hidden={contextCollapsed}>
        <div className="ai-panel-switch" role="tablist" aria-label="Assistant sidebar">
          <button type="button" role="tab" aria-selected={leftPanelTab === "context"} className={leftPanelTab === "context" ? "selected" : ""} onClick={() => setLeftPanelTab("context")}><Globe2 size={15}/> Website context</button>
          <button type="button" role="tab" aria-selected={leftPanelTab === "history"} className={leftPanelTab === "history" ? "selected" : ""} onClick={() => setLeftPanelTab("history")}><MessageSquare size={15}/> Chat history <span>{savedConversations.length}</span></button>
        </div>
        {leftPanelTab === "context" ? <>
        <div className="ai-panel-icon"><Sparkles size={21}/></div>
        <h2>Knowledge sources</h2>
        <p className="ai-context-explainer">This panel connects Cookie to your scraped website data. Select one or more websites to ask questions using their saved pages, products and reviews. Leave them unselected to have a normal General AI conversation.</p>
        <label>KNOWLEDGE SOURCES</label>
        <div className="ai-multiselect" ref={pickerRef}>
          <button type="button" className={`ai-multiselect-trigger ${pickerOpen ? "open" : ""}`} aria-expanded={pickerOpen} aria-haspopup="listbox" onClick={() => setPickerOpen((open) => !open)} disabled={!scrapedWebsites.length}>
            <span>{selectedWebsites.length ? `${selectedWebsites.length} scraped website${selectedWebsites.length === 1 ? "" : "s"} selected` : "Choose scraped websites"}</span><ChevronDown size={16}/>
          </button>
          {pickerOpen && <div className="ai-multiselect-menu" role="listbox" aria-multiselectable="true">
            <div className="ai-multiselect-actions"><span>Scraped websites only</span><button type="button" onClick={selectAllWebsites}>Select up to 10</button></div>
            {scrapedWebsites.map((site) => {
              const id = String(site.id);
              const checked = selectedIds.includes(id);
              return <button type="button" role="option" aria-selected={checked} className={`ai-multiselect-option ${checked ? "selected" : ""}`} key={id} onClick={() => toggleWebsite(id)}>
                <span className={`ai-option-check ${checked ? "checked" : ""}`}>{checked && <Check size={12}/>}</span>
                <span className="ai-option-copy"><strong>{websiteDisplayName(site)}</strong><small>{site.pages.filter((page) => [page.content, page.meta_description, page.headings].some((value) => typeof value === "string" && value.trim())).length} scraped pages · {hostOf(site.url)}</small></span>
              </button>;
            })}
            <div className="ai-multiselect-footer"><span>{selectedWebsites.length} selected</span><button type="button" onClick={() => setPickerOpen(false)}>Done</button></div>
          </div>}
        </div>
        {!!selectedWebsites.length ? <div className="ai-selected-sources">
          <div className="ai-selected-heading">SELECTED WEBSITES <span>{selectedWebsites.length}/{MAX_COMPARISON_WEBSITES}</span></div>
          {selectedWebsites.map((site) => <div className="ai-selected-site" key={site.id}>
            <div><strong>{websiteDisplayName(site)}</strong><small>{site.pages.filter((page) => [page.content, page.meta_description, page.headings].some((value) => typeof value === "string" && value.trim())).length} scraped pages · {hostOf(site.url)}</small></div>
            <button type="button" aria-label={`Remove ${websiteDisplayName(site)}`} onClick={() => toggleWebsite(site.id)}><X size={14}/></button>
          </div>)}
        </div> : <div className="ai-no-source"><strong>Currently chatting with General AI</strong><span>No website data is being used. Select scraped websites above whenever you want Cookie to answer from your collected website content.</span></div>}
        <div className="ai-prompt-examples"><strong>Try asking</strong><button type="button" onClick={() => { setMessage("Summarize the most important information across these websites."); setPickerOpen(false); composerRef.current?.focus(); }}>Summarize these websites</button><button type="button" onClick={() => { setMessage("Compare the products, services or venues offered by these websites."); setPickerOpen(false); composerRef.current?.focus(); }}>Compare what they offer</button><button type="button" onClick={() => { setMessage("What do customer reviews say across these websites?"); setPickerOpen(false); composerRef.current?.focus(); }}>Compare customer reviews</button></div>
        </> : <div className="ai-history-panel">
          <div className="ai-history-heading"><div><h2>Chat history</h2><p>Pick up where you left off.</p></div><div className="ai-history-heading-actions"><button type="button" className="ai-history-new" onClick={startNewChat} disabled={loading} aria-label="Start a new chat"><Plus size={16}/></button></div></div>
          <label className="ai-history-search"><Search size={15}/><input value={conversationSearch} onChange={(event) => setConversationSearch(event.target.value)} placeholder="Search conversations…" aria-label="Search conversations"/></label>
          {loadingConversations ? <div className="ai-history-empty"><Clock size={20}/><span>Loading conversations…</span></div> : <div className="ai-history-groups">
            {(() => {
              const term = conversationSearch.trim().toLowerCase();
              const filtered = savedConversations.filter((item) => {
                const names = (item.website_ids || []).map((id) => websites.find((site) => String(site.id) === String(id))).filter(Boolean).map(websiteDisplayName).join(" ");
                return [item.title, item.chat_type, names].some((value) => String(value || "").toLowerCase().includes(term));
              });
              const now = new Date();
              const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
              const yesterday = new Date(today); yesterday.setDate(yesterday.getDate() - 1);
              const week = new Date(today); week.setDate(week.getDate() - 7);
              const groups = [{label:"Today",items:[]},{label:"Yesterday",items:[]},{label:"Previous 7 days",items:[]},{label:"Older",items:[]}];
              filtered.forEach((item) => { const date = new Date(item.updated_at || item.created_at); const index = Number.isNaN(date.getTime()) || date < week ? 3 : date >= today ? 0 : date >= yesterday ? 1 : 2; groups[index].items.push(item); });
              return filtered.length ? groups.filter((group) => group.items.length).map((group) => <section className="ai-history-group" key={group.label}>
                <h3>{group.label}</h3>
                {group.items.map((item) => {
                  const names = (item.website_ids || []).map((id) => websites.find((site) => String(site.id) === String(id))).filter(Boolean).map(websiteDisplayName);
                  const type = item.chat_type === "comparison" ? "Comparison" : item.chat_type === "website" ? "Website chat" : "General chat";
                  return <div className={`ai-history-entry ${activeConversationId === item.id ? "active" : ""}`} key={item.id}>
                    <button type="button" className={`ai-history-item ${activeConversationId === item.id ? "active" : ""}`} onClick={() => openConversation(item.id)} disabled={loading || deletingConversationId === item.id}><span className="ai-history-item-icon"><MessageSquare size={15}/></span><span className="ai-history-item-copy"><strong>{item.title || "New conversation"}</strong><small>{type}{names.length ? " · " + names.join(" · ") : ""}</small><small className="ai-history-date">{safeDate(item.updated_at || item.created_at)}</small></span>{activeConversationId === item.id && <span className="ai-history-current" aria-label="Currently open"/>}</button>
                    <button type="button" className="ai-history-delete" onClick={() => deleteConversation(item.id)} disabled={deletingConversationId === item.id} aria-label="Delete conversation" title="Delete conversation"><X size={14}/></button>
                  </div>;
                })}
              </section>) : <div className="ai-history-empty"><MessageSquare size={22}/><strong>{term ? "No matching conversations" : "No saved conversations yet"}</strong><span>{term ? "Try another search term." : "Your chats will appear here after your first message."}</span></div>;
            })()}
          </div>}
        </div>}
      </aside>
      <div className="ai-resize-handle" role="separator" aria-label="Resize website context and chat panels" aria-orientation="vertical" aria-valuemin={280} aria-valuemax={520} aria-valuenow={sidebarWidth} tabIndex={0} onPointerDown={(event) => { event.currentTarget.setPointerCapture(event.pointerId); event.currentTarget.dataset.resizing = "true"; }} onPointerMove={(event) => { if (event.currentTarget.dataset.resizing === "true") resizeSidebar(event); }} onPointerUp={(event) => { event.currentTarget.dataset.resizing = "false"; }} onPointerCancel={(event) => { event.currentTarget.dataset.resizing = "false"; }} onKeyDown={(event) => { if (event.key === "ArrowLeft" || event.key === "ArrowRight") { event.preventDefault(); setSidebarWidth((width) => Math.min(520, Math.max(280, width + (event.key === "ArrowRight" ? 16 : -16)))); } }}/>
      <div className="ai-chat-panel">
        <div className="ai-chat-header"><div><span className="ai-online-dot"/><strong>Cookie</strong><small>{selectedWebsites.length ? `Using ${selectedWebsites.length} selected website${selectedWebsites.length === 1 ? "" : "s"} · answers grounded in scraped content` : "General AI · not using scraped website data"}</small></div><div className="ai-chat-header-actions"><button type="button" className="ai-fullscreen-toggle" onClick={() => setChatFullScreen((value) => !value)} aria-label={chatFullScreen ? "Exit full screen chat" : "Open Cookie in full screen"} title={chatFullScreen ? "Exit full screen" : "Chat with Cookie in full screen"}>{chatFullScreen ? <Minimize2 size={17}/> : <Maximize2 size={17}/>}<span>{chatFullScreen ? "Exit full screen" : "Full screen"}</span></button></div></div>
        <div className="ai-conversation">
          {!history.length && <div className="ai-welcome"><div className="ai-welcome-icon"><Sparkles size={27}/></div><h2>Hi! I'm Cookie 👋</h2><p>How can I help you today?</p><small>{selectedWebsites.length ? `I'm ready to help using your ${selectedWebsites.length} selected knowledge sources.` : "Ask me anything, or select websites when you want answers grounded in their scraped content."}</small></div>}
          {history.map((item, index) => <div className={`ai-message ${item.role}`} key={index}>
            <span className="ai-message-avatar">{item.role === "user" ? "U" : <Sparkles size={15}/>}</span>
            <div className="ai-message-content">
              <strong>{item.role === "user" ? "You" : "Cookie"}</strong>
              {item.role === "user" ? <p>{item.content}</p> : (item.responses || []).map((response) => <section className="ai-answer-block" key={response.websiteId}>
                <div className="ai-answer-heading"><span className="ai-answer-source-label">{response.websiteId === "comparison" ? "COMPARISON" : response.websiteId === "general" ? "COOKIE" : "WEBSITE ANSWER"}</span><strong>{response.websiteName}</strong><span>{response.websiteHost}</span></div>
                <MarkdownAnswer content={response.answer}/>
                {!!response.sources.length && <details className="ai-sources"><summary><BookOpen size={14}/> Sources <span>{response.sources.length}</span></summary><div className="ai-source-list">{response.sources.map((source, sourceIndex) => <a key={source.url || sourceIndex} href={source.url || undefined} target={source.url ? "_blank" : undefined} rel="noreferrer" className={!source.url ? "source-unlinked" : ""}><span>{source.website_name ? `${source.website_name} · ` : ""}{source.title || source.type || `Source ${sourceIndex + 1}`}</span>{source.excerpt && <small>{source.excerpt}</small>}{source.url && <ExternalLink size={13}/>}</a>)}</div></details>}
              </section>)}
            </div>
          </div>)}
          {loading && <div className="ai-thinking"><span/><span/><span/> Searching {selectedWebsites.length} website{selectedWebsites.length === 1 ? "" : "s"}…</div>}
          {error && <div className="ai-error">{error}</div>}
          <div ref={conversationEndRef}/>
        </div>
        <form className="ai-composer" onSubmit={sendMessage}><textarea ref={composerRef} value={message} onFocus={() => setPickerOpen(false)} onChange={(event) => setMessage(event.target.value)} placeholder={selectedWebsites.length ? "Ask a question across your selected websites…" : "Message the general AI assistant…"} rows={2} disabled={loading} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage(event); } }}/><button className="button button-primary" type="submit" disabled={!message.trim() || loading}><Send size={16}/> Send</button><small>{selectedWebsites.length ? "Follow-up questions retain separate context for each selected website. Sources stay with their answers." : "General chat is not grounded in ingested websites. Select a website whenever you want source-based answers."}</small></form>
      </div>
    </div>
    {error && <div className="ai-alert-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setError(""); }}>
      <section className="ai-alert-dialog" role="alertdialog" aria-modal="true" aria-labelledby="ai-alert-title" aria-describedby="ai-alert-description">
        <div className="ai-alert-icon"><AlertTriangle size={27}/></div>
        <h2 id="ai-alert-title">A quick note</h2>
        <p id="ai-alert-description">{error}</p>
        <button type="button" className="button button-primary" onClick={() => setError("")}>OK</button>
      </section>
    </div>}
  </section>;
}

function SettingsPage({ websites, onDeleted, onNavigate }) {
  const [query, setQuery] = useState(""); const [deletingId, setDeletingId] = useState(null); const [message, setMessage] = useState(""); const [websitesExpanded, setWebsitesExpanded] = useState(false);
  const filtered = websites.filter((site) => (websiteDisplayName(site) + " " + (site.url || "")).toLowerCase().includes(query.toLowerCase()));
  async function removeWebsite(site) {
    if (!window.confirm("Remove " + websiteDisplayName(site) + " and its stored scraped data? This cannot be undone.")) return;
    setDeletingId(site.id); setMessage("");
    try { await api.deleteWebsite(site.id); await onDeleted(site.id); setMessage(websiteDisplayName(site) + " was removed."); }
    catch (error) { setMessage(error?.message || "Could not remove this website."); } finally { setDeletingId(null); }
  }
  return <section className="dashboard settings-page"><div className="page-heading"><div><span className="eyebrow">WORKSPACE PREFERENCES</span><h1>Settings</h1><p>Manage websites and saved knowledge in this workspace.</p></div></div>
    <section className="settings-card"><div className="settings-card-heading"><div><h2>Website management</h2><p>Remove websites you no longer need. Stored pages, images, reviews and ingestion records are also deleted.</p></div><div className="settings-card-controls"><span className="settings-count">{websites.length} saved</span><button type="button" className="settings-expand-button" onClick={() => setWebsitesExpanded((value) => !value)} aria-expanded={websitesExpanded} aria-label={websitesExpanded ? "Hide saved websites" : "Show saved websites"}>{websitesExpanded ? <ChevronDown size={19}/> : <ChevronRight size={19}/>}</button></div></div>
      {websitesExpanded && <><label className="search-box settings-search"><Search size={16}/><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search websites by name or URL"/></label>
      {message && <div className="settings-message" role="status">{message}</div>}
      <div className="settings-website-list">{filtered.map((site) => <div className="settings-website-row" key={site.id}><div className="settings-website-icon"><Globe2 size={18}/></div><div className="settings-website-info"><strong>{websiteDisplayName(site)}</strong><a href={site.url} target="_blank" rel="noreferrer">{site.url}</a><small>{statusLabel(site.status)} · {(site.pages || []).length} scraped pages</small></div><button type="button" className="button button-danger" onClick={() => removeWebsite(site)} disabled={deletingId === site.id}>{deletingId === site.id ? "Removing…" : "Remove"}</button></div>)}
      {!filtered.length && <div className="settings-empty">{websites.length ? "No websites match your search." : "No websites have been added yet."}</div>}</div></>}</section>
    <section className="settings-card settings-help-card"><div><h2>Chat history</h2><p>Delete individual conversations or clear all saved conversations from the AI Chatbot history tab.</p></div><button className="button button-secondary" onClick={() => onNavigate("assistant")}>Open AI Chatbot <ArrowUpRight size={15}/></button></section>
  </section>;
}

function WorkspaceProfile({ user, onSignOut }) {
  let bookingUser = null;
  try { bookingUser = JSON.parse(localStorage.getItem("venue-demo-user") || "null"); } catch { bookingUser = null; }
  const account = user || bookingUser;
  const role = account?.role === "venue_manager" ? "Venue Manager" : account?.role === "owner" ? "Platform Owner" : account?.role === "customer" ? "Customer" : "Workspace User";
  return <section className="dashboard profile-page">
    <div className="page-heading"><div><span className="eyebrow">YOUR WORKSPACE</span><h1>Profile</h1><p>Your account information and personal workspace settings.</p></div></div>
    <div className="profile-page-hero"><div className="profile-page-avatar">{(account?.full_name || account?.name || "U").slice(0,1).toUpperCase()}</div><div><h2>{account?.full_name || account?.name || "Workspace user"}</h2><p>{account?.email || "Email not provided"}</p><span className="profile-role-chip">{role}</span></div></div>
    <div className="profile-page-grid">
      <section className="profile-page-card"><span className="eyebrow">ACCOUNT DETAILS</span><h2>Personal information</h2><dl><div><dt>Full name</dt><dd>{account?.full_name || account?.name || "Not provided"}</dd></div><div><dt>Email address</dt><dd>{account?.email || "Not provided"}</dd></div><div><dt>Account type</dt><dd>{role}</dd></div><div><dt>Assigned venue</dt><dd>{account?.venue_name || "Not applicable"}</dd></div></dl></section>
      <section className="profile-page-card"><span className="eyebrow">YOUR SPACE</span><h2>Profile sections</h2><div className="profile-feature-row"><div><strong>Preferences</strong><p>Personalize your workspace experience.</p></div><span>Coming next</span></div><div className="profile-feature-row"><div><strong>Notifications</strong><p>Manage booking and workspace updates.</p></div><span>Coming next</span></div><div className="profile-feature-row"><div><strong>Security</strong><p>Account access and sign-in options.</p></div><span>Coming next</span></div></section>
    </div>
    {onSignOut && <button className="button button-secondary profile-signout" onClick={onSignOut}>Sign out</button>}
  </section>;
}

function routeFromPath(pathname) {
  const parts = pathname.split("/").filter(Boolean);
  if (parts[0] === "booking") {
    if (parts[1] === "bookings") return { active: "my-bookings" };
    if (parts[1] === "tours") return { active: "tours" };
    const section = new URLSearchParams(window.location.search).get("section");
    const sectionRoutes = { bookings: "manager-bookings", analytics: "manager-analytics", about: "manager-about", calendar: "manager-calendar", tours: "manager-tours" };
    return { active: sectionRoutes[section] || "booking" };
  }
  if (parts[0] === "websites" && parts[1] === "add") return { active: "add" };
  if (parts[0] === "websites" && parts[1]) return { active: "websites", websiteId: parts[1] };
  const map = { "": "websites", websites: "websites", dashboard: "websites", categories: "categories", chat: "assistant", assistant: "assistant", jobs: "jobs", analytics: "analytics", settings: "settings", profile: "profile", help: "help" };
  return { active: map[parts[0] || ""] || "websites" };
}
function pathForRoute(active, site) {
  if (site && site.id != null) return "/websites/" + site.id;
  const managerSections = { "manager-bookings": "bookings", "manager-analytics": "analytics", "manager-about": "about", "manager-calendar": "calendar", "manager-tours": "tours" };
  if (managerSections[active]) return "/booking/dashboard?section=" + managerSections[active];
  if (active === "my-bookings") return "/booking/bookings";
  if (active === "tours") return "/booking/tours";
  return ({ websites: "/websites", add: "/websites/add", categories: "/categories", assistant: "/chat", jobs: "/jobs", analytics: "/analytics", settings: "/settings", profile: "/profile", help: "/help", booking: "/booking" })[active] || "/websites";
}
export default function App() {
  const [initialRoute] = useState(() => routeFromPath(window.location.pathname));
  const [active, setActive] = useState(initialRoute.active);
  const [websites, setWebsites] = useState([]);
  const [selected, setSelected] = useState(null);
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");
  const [websitePage, setWebsitePage] = useState(1);
  const pageSize = 9;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [noticeJobId, setNoticeJobId] = useState(null);
  const noticeJobIdRef = useRef(null);
  const completedJobIdsRef = useRef(new Set());
  const [jobs, setJobs] = useState([]);
  const [refreshingWebsiteId, setRefreshingWebsiteId] = useState(null);
  const [classifyingExisting, setClassifyingExisting] = useState(false);
  const [otherCategoriesOpen, setOtherCategoriesOpen] = useState(false);
  const [categorySearch, setCategorySearch] = useState("");
  const [tourOpen, setTourOpen] = useState(false);
  const [tourStep, setTourStep] = useState(0);
  const [workspaceUser, setWorkspaceUser] = useState(() => { if (!localStorage.getItem("venue-demo-token")) return null; try { return JSON.parse(localStorage.getItem("venue-demo-user") || "null"); } catch { return null; } });
  const [loginError, setLoginError] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);
  const [loginRole, setLoginRole] = useState("customer");
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [compareWebsiteIds, setCompareWebsiteIds] = useState([]);
  const [websiteCompareOpen, setWebsiteCompareOpen] = useState(false);

  useEffect(() => {
    if (!workspaceUser) return;
    const allowed = workspaceUser.role === "owner"
      ? ["websites", "add", "categories", "assistant", "jobs", "analytics", "booking", "settings", "profile", "help"]
      : workspaceUser.role === "venue_manager"
        ? ["websites", "booking", "manager-bookings", "manager-analytics", "manager-about", "manager-calendar", "manager-tours", "profile"]
        : ["booking", "my-bookings", "tours", "profile"];
    if (!allowed.includes(active)) {
      const destination = workspaceUser.role === "customer" ? "booking" : "websites";
      setActive(destination);
      setSelected(null);
      window.history.replaceState({}, "", pathForRoute(destination, null));
    }
  }, [workspaceUser?.role, active]);

  useEffect(() => {
    function onPopState() {
      const route = routeFromPath(window.location.pathname);
      setActive(route.active);
      setSelected(route.websiteId ? websites.find((site) => String(site.id) === route.websiteId) || null : null);
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [websites]);

  useEffect(() => {
    const route = routeFromPath(window.location.pathname);
    if (route.websiteId && websites.length) setSelected(websites.find((site) => String(site.id) === route.websiteId) || null);
  }, [websites]);

  async function loadWebsites(showLoading = true) {
    if (showLoading) setLoading(true);
    setError("");
    try {
      await api.seedDemoGolfVenues().catch(() => null);
      await api.deduplicateWebsites().catch((dedupeError) => { console.warn("Website duplicate cleanup was skipped:", dedupeError); return null; });
      const rows = await api.getWebsites();
      const enriched = await Promise.all(rows.map(async (site) => {
        const [pages, products, reviews, images] = await Promise.allSettled([
          api.getPages(site.id), api.getProducts(site.id), api.getReviews(site.id), api.getImages(site.id)
        ]);
        const values = (result, key) => result.status === "fulfilled" ? (Array.isArray(result.value) ? result.value : result.value?.[key] || []) : [];
        const reviewValue = reviews.status === "fulfilled" ? reviews.value : {};
        const reviewRows = Array.isArray(reviewValue) ? reviewValue : reviewValue?.reviews || [];
        return {
          ...site,
          pages: values(pages, "pages"),
          products: values(products, "products"),
          reviews: reviewRows,
          reviewCount: reviewValue?.total_records ?? reviewRows.length,
          images: values(images, "images"),
        };
      }));
      const managerSites = workspaceUser?.role === "venue_manager"
        ? enriched.filter((site) => {
            const venueName = String(workspaceUser.venue_name || "").trim().toLowerCase();
            const managerSlug = String(workspaceUser.username || "").replace(/^manager_/, "").replaceAll("_", "-").toLowerCase();
            const displayName = websiteDisplayName(site).trim().toLowerCase();
            let pathSlug = "";
            try { pathSlug = new URL(site.url).pathname.split("/").filter(Boolean)[1]?.toLowerCase() || ""; } catch {}
            return (venueName && (displayName === venueName || displayName.startsWith(venueName))) || (managerSlug && pathSlug.startsWith(managerSlug));
          })
        : enriched;
      setWebsites(managerSites);
      if (selected) setSelected(managerSites.find((item) => item.id === selected.id) || null);
    } catch (err) {
      setError(`${err.message}. Make sure the FastAPI backend is running at http://127.0.0.1:8100.`);
    } finally { if (showLoading) setLoading(false); }
  }

  useEffect(() => { loadWebsites(); }, [workspaceUser?.id, workspaceUser?.role]);

  useEffect(() => {
    const token = localStorage.getItem("venue-demo-token");
    if (token && workspaceUser?.id) {
      fetch("/api/booking/bookings?user_id=" + workspaceUser.id, { headers: { Authorization: "Bearer " + token } })
        .then((response) => { if (!response.ok) throw new Error("Session expired"); })
        .catch(() => { localStorage.removeItem("venue-demo-token"); localStorage.removeItem("venue-demo-user"); setWorkspaceUser(null); });
    }
  }, []);

  async function signInToWorkspace(event) {
    event.preventDefault();
    setLoginBusy(true); setLoginError("");
    try {
      const response = await fetch("/api/booking/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: loginUsername.trim(), password: loginPassword }) });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Sign in failed. Check your username and password.");
      const expectedRole = loginRole === "manager" ? "venue_manager" : loginRole;
      if (data.user?.role !== expectedRole) {
        try { await fetch("/api/booking/logout", { method: "POST", headers: { Authorization: "Bearer " + data.token } }); } catch {}
        throw new Error("This account does not belong to the selected login type. Choose the correct tab and try again.");
      }
      localStorage.setItem("venue-demo-token", data.token);
      localStorage.setItem("venue-demo-user", JSON.stringify(data.user));
      setWorkspaceUser(data.user);
      setSelected(null);
      setActive(data.user.role === "venue_manager" ? "websites" : data.user.role === "owner" ? "websites" : "booking");
      const landingPath = data.user.role === "customer" ? "/booking" : "/websites";
      window.history.replaceState({}, "", landingPath);
    } catch (error) { setLoginError(error.message); }
    finally { setLoginBusy(false); }
  }

  async function signOutWorkspace() {
    try { await fetch("/api/booking/logout", { method: "POST", headers: { Authorization: "Bearer " + localStorage.getItem("venue-demo-token") } }); } catch {}
    localStorage.removeItem("venue-demo-token"); localStorage.removeItem("venue-demo-user"); setWorkspaceUser(null); setActive("websites"); setSelected(null); window.history.replaceState({}, "", "/");
  }

  function toggleWebsiteCompare(site) {
    setCompareWebsiteIds((current) => current.includes(String(site.id)) ? current.filter((id) => id !== String(site.id)) : current.length < 4 ? [...current, String(site.id)] : current);
  }

  useEffect(() => {
    if (!notice || noticeJobId != null) return undefined;
    const timer = window.setTimeout(() => setNotice(""), 5000);
    return () => window.clearTimeout(timer);
  }, [notice, noticeJobId]);

  useEffect(() => {
    let mounted = true;
    let timer = null;
    let requestInProgress = false;
    const activeStatuses = new Set(["pending", "queued", "running", "processing", "in_progress"]);
    const successfulStatuses = new Set(["completed", "success", "succeeded", "done"]);
    const terminalStatuses = new Set([...successfulStatuses, "failed", "error", "cancelled"]);
    const completedSeen = completedJobIdsRef.current;

    async function pollJobs() {
      if (requestInProgress) return;
      requestInProgress = true;

      try {
        const latestJobs = await api.getIngestionJobs();
        if (!mounted || !Array.isArray(latestJobs)) return;

        setJobs(latestJobs);

        const trackedJobId = noticeJobIdRef.current;
        if (trackedJobId != null) {
          const trackedJob = latestJobs.find((job) => String(job.id) === String(trackedJobId));
          const trackedStatus = String(trackedJob?.status || "").toLowerCase();

          if (trackedJob && terminalStatuses.has(trackedStatus)) {
            noticeJobIdRef.current = null;
            setNoticeJobId(null);
            setNotice(successfulStatuses.has(trackedStatus)
              ? "Website scraping completed successfully. The latest website data is ready."
              : `Website scraping failed: ${trackedJob.error_message || "Please check the ingestion job details."}`);
          }
        }

        const newlyCompleted = latestJobs.some((job) => {
          const status = String(job.status || "").toLowerCase();
          if (terminalStatuses.has(status) && !completedSeen.has(String(job.id))) {
            completedSeen.add(String(job.id));
            return true;
          }
          return false;
        });

        if (newlyCompleted) {
          loadWebsites(false);
        }

        const hasActiveJobs = latestJobs.some((job) =>
          activeStatuses.has(String(job.status || "").toLowerCase())
        );

        if (hasActiveJobs && timer === null) {
          // Poll only while at least one ingestion job is still active.
          timer = window.setInterval(pollJobs, 5000);
        } else if (!hasActiveJobs && timer !== null) {
          window.clearInterval(timer);
          timer = null;
        }
      } catch {
        // Keep the workspace usable if job polling is temporarily unavailable.
      } finally {
        requestInProgress = false;
      }
    }

    // Always load saved job records once when this effect starts.
    // A timer is created only if the response contains an active job.
    pollJobs();

    return () => {
      mounted = false;
      if (timer !== null) window.clearInterval(timer);
    };
  }, [noticeJobId]);
  const groupedCategories = useMemo(() => {
    const groups = new Map();
    websites.forEach((site) => {
      const value = getCategory(site);
      const option = categoryOptions.find((item) => item.value === value);
      const label = option?.label || "Other";
      const key = option?.value || "other";
      if (!groups.has(key)) groups.set(key, { key, label, websites: [] });
      groups.get(key).websites.push(site);
    });
    return [...groups.values()].sort((a, b) => {
      const order = categoryOptions.findIndex((item) => item.value === a.key);
      const otherOrder = categoryOptions.findIndex((item) => item.value === b.key);
      return order - otherOrder;
    });
  }, [websites]);

  const filteredCategoryGroups = useMemo(() => {
    const term = categorySearch.trim().toLowerCase();
    if (!term) return groupedCategories;
    return groupedCategories.map((group) => ({
      ...group,
      websites: group.websites.filter((site) => {
        const pageTitles = (site.pages || []).map((page) => page.title || "").join(" ");
        const searchable = [group.label, site.title, site.url, site.domain, pageTitles].join(" ").toLowerCase();
        return searchable.includes(term);
      }),
    })).filter((group) => group.label.toLowerCase().includes(term) || group.websites.length > 0);
  }, [groupedCategories, categorySearch]);

  const filtered = useMemo(() => websites.filter((site) => {
    const matchesCategory = category === "all" || getCategory(site) === category;
    const text = `${site.title || ""} ${site.url || ""} ${site.domain || ""}`.toLowerCase();
    return matchesCategory && text.includes(search.toLowerCase());
  }), [websites, category, search]);
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const paginatedWebsites = filtered.slice((websitePage - 1) * pageSize, websitePage * pageSize);
  useEffect(() => { setWebsitePage(1); }, [category, search]);

  function navigate(next) {
    if (workspaceUser?.role === "venue_manager" && !["websites", "booking", "manager-bookings", "manager-analytics", "manager-about", "manager-calendar", "manager-tours", "profile"].includes(next)) return;
    if (workspaceUser?.role === "customer" && !["booking", "my-bookings", "tours", "profile"].includes(next)) return;
    if (next === "booking") window.dispatchEvent(new CustomEvent("booking:navigate-home"));
    setActive(next); setSelected(null);
    window.history.pushState({}, "", pathForRoute(next, null));
    const managerSection = { "manager-bookings": "bookings", "manager-analytics": "analytics", "manager-about": "about", "manager-calendar": "calendar", "manager-tours": "tours" }[next];
    if (managerSection) window.dispatchEvent(new CustomEvent("booking:navigate-section", { detail: { section: managerSection } }));
    if (next === "my-bookings") window.dispatchEvent(new CustomEvent("booking:navigate-page", { detail: { page: "tickets" } }));
    if (next === "tours") window.dispatchEvent(new CustomEvent("booking:navigate-page", { detail: { page: "tours" } }));
    if (next === "add") setNotice("");
  }
  function openSite(site) {
    setSelected(site); setActive("websites");
    window.history.pushState({}, "", pathForRoute("websites", site));
  }
  async function removeWebsiteFromWorkspace(id) {
    setWebsites((items) => items.filter((site) => String(site.id) !== String(id)));
    if (selected && String(selected.id) === String(id)) { setSelected(null); window.history.pushState({}, "", "/websites"); }
  }

  async function created(id, job) {
    await loadWebsites(false);
    setActive("websites");
    setSelected(null);
    window.history.pushState({}, "", "/websites");
    const jobId = job?.job_id ?? null;
    noticeJobIdRef.current = jobId;
    setNoticeJobId(jobId);
    setNotice(`Website #${id} was added. Scraping is running in the background.`);
  }

  async function refreshWebsite(id) {
    setRefreshingWebsiteId(id);
    try {
      const job = await api.refreshWebsite(id);
      noticeJobIdRef.current = job.job_id;
      setNoticeJobId(job.job_id);
      setNotice(`Scraping ${websiteDisplayName(websites.find((site) => String(site.id) === String(id)) || { url: "" })}… You can continue using the workspace.`);
    } catch (err) {
      noticeJobIdRef.current = null;
      setNoticeJobId(null);
      setNotice(err.message || "Could not queue website refresh.");
    } finally {
      setRefreshingWebsiteId(null);
    }
  }

  async function classifyExistingWebsites() {
    setClassifyingExisting(true);
    setNotice("");
    try {
      const result = await api.classifyExistingWebsites();
      await loadWebsites(false);
      setNotice(result.skipped ? `Category review complete: ${result.classified} website(s) categorized; ${result.skipped} need more website content before they can be classified confidently.` : `Categories updated for all ${result.classified} website(s).`);
    } catch (err) {
      setNotice("We could not complete website classification. Please try again in a moment.");
    } finally {
      setClassifyingExisting(false);
    }
  }

  if (!workspaceUser) return <div className="workspace-entry-login"><section className="workspace-entry-card">
    <div className="workspace-entry-brand"><span>V</span><div><strong>Venuvia</strong><small>Experiences, bookings & insights</small></div></div>
    <span className="eyebrow">SECURE WORKSPACE ACCESS</span>
    <h1>Welcome to your workspace</h1>
    <p>Choose your account type, then sign in with your own credentials.</p>
    <div className="workspace-role-tabs" role="tablist" aria-label="Account type">
      <button type="button" role="tab" aria-selected={loginRole === "customer"} className={loginRole === "customer" ? "active" : ""} onClick={() => { setLoginRole("customer"); setLoginError(""); }}>Customer</button>
      <button type="button" role="tab" aria-selected={loginRole === "manager"} className={loginRole === "manager" ? "active" : ""} onClick={() => { setLoginRole("manager"); setLoginError(""); }}>Venue Manager</button>
      <button type="button" role="tab" aria-selected={loginRole === "owner"} className={loginRole === "owner" ? "active" : ""} onClick={() => { setLoginRole("owner"); setLoginError(""); }}>Owner</button>
    </div>
    <form className="workspace-login-form" onSubmit={signInToWorkspace}>
      <label htmlFor="workspace-login-username">Username</label>
      <input id="workspace-login-username" autoComplete="username" value={loginUsername} onChange={(event) => setLoginUsername(event.target.value)} placeholder={loginRole === "customer" ? "Enter your customer username" : loginRole === "manager" ? "Enter your manager username" : "Enter owner username"} required/>
      <label htmlFor="workspace-login-password">Password</label>
      <input id="workspace-login-password" type="password" autoComplete="current-password" value={loginPassword} onChange={(event) => setLoginPassword(event.target.value)} placeholder="Enter your password" required/>
      <p className="workspace-login-hint">Demo password for testing: <strong>demo123</strong></p>
      <button className="workspace-login-submit" type="submit" disabled={loginBusy}>{loginBusy ? "Signing in…" : "Sign in to Venuvia"} <span>→</span></button>
    </form>
    {loginError && <p className="workspace-login-error" role="alert">{loginError}</p>}
    <div className="workspace-login-demo-users"><strong>Demo usernames for testing</strong><p><span>Customer:</span> customer</p><p><span>Venue managers:</span> manager_fairway · manager_green · manager_blue · manager_royal · manager_eagle · manager_sunrise · manager_birdie · manager_pinecrest · manager_olive · manager_coastal · manager_terrace · manager_spice</p><p><span>Owner:</span> owner</p></div><div className="workspace-login-security">Your selected account type controls which workspace features you can access.</div>
  </section></div>

  return <div className="app-shell">
    <Sidebar active={active} onNavigate={navigate} user={workspaceUser} onSignOut={signOutWorkspace} assignedWebsiteName={websites[0] ? websiteDisplayName(websites[0]) : workspaceUser?.venue_name}/>
    <main className="main-area">
      <header className="topbar"><div className="breadcrumbs"><span>{workspaceUser?.role === "venue_manager" ? "Venue Workspace" : workspaceUser?.role === "customer" ? "Customer" : "Owner Workspace"}</span><ChevronRight size={14}/><strong>{selected ? websiteDisplayName(selected) : active === "add" ? "Add Website" : active === "assistant" ? "AI Chatbot" : active === "analytics" ? "Analytics" : active === "jobs" ? "Ingestion Jobs" : active === "categories" ? "Categories" : active === "manager-bookings" ? "Bookings" : active === "manager-analytics" ? "Analytics" : active === "manager-about" ? "About the venue" : active === "manager-calendar" ? "Calendar & availability" : active === "my-bookings" ? "My Bookings" : active === "tours" ? "Tours" : active === "manager-tours" ? "Tours" : active === "booking" ? (workspaceUser?.role === "venue_manager" ? "Venue Operations" : workspaceUser?.role === "owner" ? "Venue Operations" : "Explore & Book") : active === "settings" ? "Settings" : active === "profile" ? "Profile" : active === "help" ? "Help & Support" : "Websites"}</strong></div><div className="top-actions">{workspaceUser && <><button className="button button-secondary start-tour-button" onClick={() => { setTourStep(0); setTourOpen(true); }}><Sparkles size={15}/> Start tour</button>{workspaceUser.role === "owner" && <button className="icon-button" aria-label="Help — open AI Chatbot" data-tooltip="Open AI Chatbot" onClick={() => navigate("assistant")}><CircleHelp size={19}/></button>}</>}{workspaceUser && <NotificationsBell user={workspaceUser}/>}</div></header>
      {(["booking", "my-bookings", "tours", "manager-bookings", "manager-analytics", "manager-about", "manager-calendar", "manager-tours"].includes(active)) ? <BookingPlatform onLogout={signOutWorkspace} activeSection={active}/> : active === "profile" ? <WorkspaceProfile user={workspaceUser} onSignOut={signOutWorkspace}/> : selected ? <WebsiteDetails site={selected} onBack={() => navigate("websites")} onRefresh={() => refreshWebsite(selected.id)} readOnly={workspaceUser?.role === "venue_manager"} refreshing={refreshingWebsiteId === selected.id || jobs.some((job) => String(job.website_id) === String(selected.id) && ["pending","queued","running","processing","in_progress"].includes(String(job.status || "").toLowerCase()))}/> : active === "add" ? <AddWebsite onCreated={created} onCancel={() => navigate("websites")}/> : active === "websites" ? <section className="dashboard">
        <div className="page-heading dashboard-heading"><div><span className="eyebrow">YOUR KNOWLEDGE BASE</span><h1>Websites</h1><p>Discover and explore scraped websites with AI-powered insights.</p></div>{workspaceUser?.role === "owner" && <div className="heading-actions"><button className="button button-secondary" onClick={classifyExistingWebsites} disabled={classifyingExisting || !websites.length}><Sparkles size={16} className={classifyingExisting ? "spin" : ""}/>{classifyingExisting ? "Classifying…" : "Classify existing"}</button><button className="button button-primary" onClick={() => navigate("add")}><Plus size={17}/> Add Website</button></div>}</div>
        {workspaceUser?.role === "owner" && <div className="toolbar"><div className="category-tabs">{categoryOptions.filter((item) => ["all", "golf", "restaurants", "badminton", "cricket"].includes(item.value)).map((item) => <button key={item.value} className={category === item.value ? "selected" : ""} onClick={() => setCategory(item.value)}>{item.label}{item.value === "all" && <span className="count">{websites.length}</span>}</button>)}<div className="other-category-select">
            <button type="button" className={`other-category-trigger ${otherCategoriesOpen ? "open" : ""}`} aria-haspopup="menu" aria-expanded={otherCategoriesOpen} onClick={() => setOtherCategoriesOpen((open) => !open)}>
              <span>Other categories</span><ChevronDown size={15} className={otherCategoriesOpen ? "rotated" : ""}/>
            </button>
            {otherCategoriesOpen && <div className="other-category-menu" role="menu" aria-label="Other website categories" onWheel={(event) => event.stopPropagation()} onTouchMove={(event) => event.stopPropagation()} onPointerDown={(event) => event.stopPropagation()}>
              {categoryOptions.filter((item) => !["all", "golf", "restaurants", "badminton", "cricket"].includes(item.value)).map((item) => <button type="button" role="menuitem" key={item.value} className={category === item.value ? "selected" : ""} onClick={() => { setCategory(item.value); setOtherCategoriesOpen(false); }}>{item.label}{category === item.value && <Check size={14}/>}</button>)}
            </div>}
          </div></div><div className="search-box"><Search size={17}/><input placeholder="Search websites, domains..." value={search} onChange={(event) => setSearch(event.target.value)}/>{search && <button onClick={() => setSearch("")} aria-label="Clear search"><X size={14}/></button>}</div></div>}
        {notice && <div className={notice.toLowerCase().includes("failed") || notice.toLowerCase().includes("could not") ? "activity-toast error" : "activity-toast"}>{noticeJobId != null ? <RefreshCw size={17} className="spin"/> : notice.toLowerCase().includes("failed") ? <X size={17}/> : <Check size={17}/>}<span>{notice}</span><button aria-label="Dismiss notification" onClick={() => { noticeJobIdRef.current = null; setNoticeJobId(null); setNotice(""); }}><X size={15}/></button></div>}
        {error && <div className="error-banner">{error}<button className="button button-secondary" onClick={loadWebsites}><RefreshCw size={14}/> Retry</button></div>}
        <div className="section-meta"><div><strong>{filtered.length} websites</strong><span> · Live data from your backend</span></div><button className="refresh-button" onClick={loadWebsites}><RefreshCw size={15}/> Refresh</button></div>
        {loading ? <div className="loading-grid">{[1,2,3].map((item) => <div className="skeleton-card" key={item}><div/><span/><span/><span/></div>)}</div> : filtered.length ? <><div className="website-grid">{paginatedWebsites.map((site) => <WebsiteCard key={site.id} site={site} onOpen={openSite} onRefresh={refreshWebsite} onCompare={toggleWebsiteCompare} readOnly={workspaceUser?.role === "venue_manager"} compared={compareWebsiteIds.includes(String(site.id))} refreshing={refreshingWebsiteId === site.id || jobs.some((job) => String(job.website_id) === String(site.id) && ["pending","queued","running","processing","in_progress"].includes(String(job.status || "").toLowerCase()))}/>)}</div><div className="website-pagination"><span>Showing {(websitePage - 1) * pageSize + 1}–{Math.min(websitePage * pageSize, filtered.length)} of {filtered.length} websites</span><div><button disabled={websitePage === 1} onClick={() => setWebsitePage((page) => Math.max(1, page - 1))}>Previous</button><strong>Page {websitePage} of {totalPages}</strong><button disabled={websitePage === totalPages} onClick={() => setWebsitePage((page) => Math.min(totalPages, page + 1))}>Next</button></div></div></> : <div className="empty-dashboard"><div className="empty-illustration"><Globe2 size={34}/></div><h2>{websites.length ? "No matching websites" : "Your knowledge base is ready"}</h2><p>{websites.length ? "Try another search or category." : "Add your first website to start collecting pages, images, products and reviews."}</p>{workspaceUser?.role === "owner" && <button className="button button-primary" onClick={() => navigate("add")}><Plus size={16}/> Add Website</button>}</div>}
      </section> : active === "categories" ? <section className="dashboard categories-page">
        <div className="page-heading"><div><span className="eyebrow">YOUR KNOWLEDGE BASE</span><h1>Categories</h1><p>Browse your saved websites grouped by their category.</p></div><button className="button button-secondary" onClick={() => loadWebsites()}><RefreshCw size={15}/> Refresh</button></div>
        <div className="search-box category-search-box"><Search size={17}/><input placeholder="Search categories, websites or scraped pages…" value={categorySearch} onChange={(event) => setCategorySearch(event.target.value)}/>{categorySearch && <button onClick={() => setCategorySearch("")} aria-label="Clear category search"><X size={14}/></button>}</div>
        {error && <div className="error-banner">{error}<button className="button button-secondary" onClick={() => loadWebsites()}><RefreshCw size={14}/> Retry</button></div>}
        {loading ? <div className="loading-grid">{[1,2,3].map((item) => <div className="skeleton-card" key={item}><div/><span/><span/><span/></div>)}</div> : filteredCategoryGroups.length ? <div className="category-directory">
          {filteredCategoryGroups.map((group, index) => <section className="category-group" key={group.key}>
            {index > 0 && <div className="category-divider" aria-hidden="true" />}
            <div className="category-group-heading"><div><h2>{group.label}</h2><span>{group.websites.length} {group.websites.length === 1 ? "website" : "websites"}</span></div><button className="text-button" onClick={() => { setCategory(group.key); setActive("websites"); }}>View category <ChevronRight size={15}/></button></div>
            <div className="website-grid">{group.websites.map((site) => <WebsiteCard key={site.id} site={site} onOpen={openSite} onRefresh={refreshWebsite} onCompare={toggleWebsiteCompare} compared={compareWebsiteIds.includes(String(site.id))}/>)}</div>
          </section>)}
        </div> : <div className="empty-dashboard"><div className="empty-illustration"><Layers size={34}/></div><h2>{categorySearch ? "No matching categories or websites" : "No categories yet"}</h2><p>{categorySearch ? "Try a different category, website name or scraped page title." : "Add and classify websites to see them organized here."}</p><button className="button button-primary" onClick={() => navigate("websites")}><ArrowLeft size={15}/> Back to Websites</button></div>}
      </section> : active === "assistant" ? <AIAssistant websites={websites}/> : active === "jobs" ? <IngestionJobs jobs={jobs} websites={websites} onIngestAgain={refreshWebsite} refreshingWebsiteId={refreshingWebsiteId}/> : active === "analytics" ? <AnalyticsDashboard websites={websites} jobs={jobs} categories={groupedCategories} onOpenWebsites={() => navigate("websites")} onOpenJobs={() => navigate("jobs")}/> : active === "settings" ? <SettingsPage websites={websites} onDeleted={removeWebsiteFromWorkspace} onNavigate={navigate}/> : active === "profile" ? <WorkspaceProfile user={workspaceUser} onSignOut={signOutWorkspace}/> : <section className="placeholder-page"><div className="empty-illustration"><Sparkles size={32}/></div><h1>{active === "settings" ? "Settings" : "Help & Support"}</h1><p>This workspace section is planned for a future milestone.</p><button className="button button-secondary" onClick={() => navigate("assistant")}><MessageSquare size={15}/> Open AI Chatbot</button></section>}
      {compareWebsiteIds.length > 0 && <button className="website-compare-floating" onClick={() => setWebsiteCompareOpen(true)}>Compare selected ({compareWebsiteIds.length})</button>}
      {websiteCompareOpen && <div className="website-compare-backdrop" onClick={() => setWebsiteCompareOpen(false)}><section className="website-compare-dialog" onClick={(event) => event.stopPropagation()}><div className="page-heading"><div><span className="eyebrow">WEBSITE COMPARISON</span><h2>Compare selected websites</h2><p>Compare collected information side by side.</p></div><button className="button button-secondary" onClick={() => setWebsiteCompareOpen(false)}>Close</button></div><div className="table-wrap"><table><thead><tr><th>Details</th>{websites.filter((site) => compareWebsiteIds.includes(String(site.id))).map((site) => <th key={site.id}>{websiteDisplayName(site)}</th>)}</tr></thead><tbody>{[["Category",site=>site.category || "Other"],["URL",site=>site.url],["Ingestion status",site=>statusLabel(site.status)],["Scraped pages",site=>(site.pages || []).length],["Images",site=>(site.images || []).length],["Products / venues",site=>(site.products || []).length],["Reviews",site=>site.reviewCount ?? (site.reviews || []).length],["Description",site=>site.description || "Not available"]].map(([label,value])=><tr key={label}><th>{label}</th>{websites.filter((site) => compareWebsiteIds.includes(String(site.id))).map((site)=><td key={site.id}>{String(value(site))}</td>)}</tr>)}</tbody></table></div><div className="form-actions"><button className="button button-secondary" onClick={() => setCompareWebsiteIds([])}>Clear selection</button><button className="button button-primary" onClick={() => setWebsiteCompareOpen(false)}>Done</button></div></section></div>}
      {tourOpen && <ProductTour role={workspaceUser?.role} steps={workspaceUser?.role === "customer" ? customerTourSteps : workspaceUser?.role === "venue_manager" ? managerTourSteps : ownerTourSteps} step={tourStep} onNext={() => setTourStep((current) => Math.min((workspaceUser?.role === "customer" ? customerTourSteps : workspaceUser?.role === "venue_manager" ? managerTourSteps : ownerTourSteps).length - 1, current + 1))} onPrevious={() => setTourStep((current) => Math.max(0, current - 1))} onClose={() => setTourOpen(false)}/>}
    </main>
  </div>;
}