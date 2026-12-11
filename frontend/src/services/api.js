const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const message = body?.detail || body?.message || `Request failed (${response.status})`;
    throw new Error(typeof message === "string" ? message : JSON.stringify(message));
  }
  return body;
}

export const api = {
  getWebsites: () => request("/websites/"),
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
  getIngestionJobs: () => request("/websites/ingestion-jobs/?limit=30"),
  getLatestIngestionJob: (id) => request(`/websites/${id}/ingestion-jobs/latest`),
  generalChat: (message, history = []) => request("/chat/general", {
    method: "POST",
    body: JSON.stringify({ message, history }),
  }),
  chatWebsite: (id, message, history = []) => request(`/websites/${id}/chat`, {
    method: "POST",
    body: JSON.stringify({ message, history }),
  }),
  compareWebsites: (website_ids, message, histories = {}, conversation_history = []) => request("/websites/chat/compare", {
    method: "POST",
    body: JSON.stringify({ website_ids, message, histories, conversation_history }),
  }),
};