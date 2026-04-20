async function requestJson(url, { method = "GET", payload = null } = {}) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 15000);
  let response;

  try {
    response = await fetch(url, {
      method,
      headers: payload ? { "Content-Type": "application/json" } : undefined,
      body: payload ? JSON.stringify(payload) : undefined,
      signal: controller.signal,
    });
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("请求超时，请确认后端服务仍在运行。");
    }
    throw new Error("无法连接后端服务，请确认网站服务已启动。");
  } finally {
    window.clearTimeout(timeoutId);
  }

  const raw = await response.text();
  let data = null;
  try {
    data = raw ? JSON.parse(raw) : {};
  } catch {
    if (!response.ok) {
      throw new Error(`服务返回异常响应：${response.status}`);
    }
    throw new Error("服务返回了无法解析的响应。");
  }

  if (!response.ok) {
    const message = data?.error?.message || data?.error || `Request failed: ${response.status}`;
    throw new Error(message);
  }
  return data;
}

export function postJson(url, payload) {
  return requestJson(url, { method: "POST", payload });
}

export function getJson(url) {
  return requestJson(url);
}
