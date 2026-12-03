export async function api(path, opts = {}) {
  const r = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const t = await r.text();
  let data = null;
  try { data = t ? JSON.parse(t) : null; } catch { data = { raw: t }; }
  if (!r.ok) {
    const d = data && (data.detail || data.错码 || data.message);
    throw new Error(typeof d === "string" ? d : r.statusText);
  }
  return data;
}
