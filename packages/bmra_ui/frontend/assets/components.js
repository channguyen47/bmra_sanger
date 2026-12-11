export async function apiGet(url, format = 'json') {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return format === 'text' ? response.text() : response.json();
}
export function showMessage(node, value, error = false) {
  node.textContent = value;
  node.classList.toggle('error', error);
  node.hidden = !value;
}

export async function apiRequest(base, path, options) {
  const response = await fetch(`${base.replace(/\/$/, '')}${path}`, options);
  let body;
  try { body = await response.json(); } catch { body = null; }
  if (!response.ok) {
    const detail = body?.error?.message || body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
  }
  return body;
}
