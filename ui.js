const HTML_ESCAPE_MAP = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => HTML_ESCAPE_MAP[char]);
}

export function bilingual(cn, en) {
  return `${escapeHtml(cn)}<span class="en-sub">${escapeHtml(en)}</span>`;
}

export function safeUrl(value) {
  const raw = String(value ?? "").trim();
  if (!raw) {
    return "#";
  }

  try {
    const url = new URL(raw, window.location.origin);
    if (url.protocol === "http:" || url.protocol === "https:") {
      return url.href;
    }
  } catch {
    return "#";
  }

  return "#";
}
