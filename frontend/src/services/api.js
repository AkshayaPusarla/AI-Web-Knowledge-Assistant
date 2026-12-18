const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail || body?.message;
    if (Array.isArray(detail)) {
      const websiteLimitError = detail.some((item) => Array.isArray(item?.loc) && item.loc.includes("website_ids"));
      if (websiteLimitError) {
        throw new Error("You can compare up to 10 websites at a time. Please reduce your selection and try again.");
      }
      const firstIssue = detail.find((item) => item && typeof item.msg === "string");
      if (firstIssue) {
        const field = Array.isArray(firstIssue.loc) ? firstIssue.loc.slice(1).join(".") : "";
        const reason = firstIssue.msg.replace(/^Value error,\s*/i, "");
        throw new Error(field ? `The chat request has an invalid ${field.replaceAll("_", " ")}: ${reason}` : reason);
      }
      throw new Error("The chat request was rejected. Please check your message and selected websites.");
    }
    const message = typeof detail === "string" ? detail : "Cookie couldn't complete that request. Please try again.";
    throw new Error(message);
  }
  return body;
}

export const api = {
  getWebsites: () => request("/websites/"),
  deduplicateWebsites: () => request("/websites/deduplicate", { method: "POST" }),
  seedDemoGolfVenues: () => request("/websites/demo-golf/seed-venues", { method: "POST" }),
  classifyExistingWebsites: () => request("/websites/classify-existing", { method: "POST" }),
  getPages: (id) => request(`/websites/${id}/pages`),
  getImages: (id) => request(`/websites/${id}/images`),
  getProducts: (id) => request(`/websites/${id}/products?limit=100&offset=0`),
  getReviews: (id) => request(`/websites/${id}/reviews?limit=100&offset=0`),
  validateWebsite: (url) => request(`/websites/validate-url?url=${encodeURIComponent(url)}`, { method: "POST" }),
  addWebsite: (url) => request("/websites/", {
    method: "POST",
    body: JSON.stringify({ url }),
  }),
  ingestWebsite: (id) => request(`/websites/${id}/ingest`, { method: "POST" }),
  refreshWebsite: (id) => request(`/websites/${id}/refresh`, { method: "POST" }),
  deleteWebsite: (id) => request(`/websites/${id}`, { method: "DELETE" }),
  getIngestionJobs: () => request("/websites/ingestion-jobs/?limit=30"),
  getLatestIngestionJob: (id) => request(`/websites/${id}/ingestion-jobs/latest`),
  getIngestionEvents: (jobId, afterId = 0) => request(`/websites/jobs/${jobId}/events?after_id=${afterId}`),
  getConversations: (limit = 50) => request(`/chat/conversations/?limit=${limit}`),
  getConversation: (id) => request(`/chat/conversations/${encodeURIComponent(id)}`),
  deleteConversation: (id) => request(`/chat/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  clearConversations: () => request("/chat/conversations/", { method: "DELETE" }),
  generalChat: (message, history = [], conversation_id = null) => {
    let bookingUser = null;
    try { bookingUser = JSON.parse(localStorage.getItem("venue-demo-user") || "null"); } catch { bookingUser = null; }
    const token = localStorage.getItem("venue-demo-token");
    return request("/chat/general", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ message, history, conversation_id, booking_user_id: bookingUser?.id || null }),
    });
  },
  chatWebsite: (id, message, history = [], conversation_id = null) => request(`/websites/${id}/chat`, {
    method: "POST",
    body: JSON.stringify({ message, history, conversation_id }),
  }),
  compareWebsites: (website_ids, message, histories = {}, conversation_history = [], conversation_id = null) => request("/websites/chat/compare", {
    method: "POST",
    body: JSON.stringify({ website_ids, message, histories, conversation_history, conversation_id }),
  }),
};