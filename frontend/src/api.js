const apiUrl = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");

export async function apiRequest(path, { body, token, method = "GET", signal, asPdf = false, idempotencyKey } = {}) {
  const headers = {};
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  const binary = body instanceof Blob;
  if (body) headers["Content-Type"] = binary ? body.type : "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${apiUrl}/api/${path}`, {
    method,
    headers,
    body: binary ? body : body ? JSON.stringify(body) : undefined,
    signal,
    cache: "no-store"
  });
  if (response.status === 204) return;
  if (response.ok && asPdf) {
    if (!response.headers.get("Content-Type")?.startsWith("application/pdf")) {
      throw new Error("The server did not return a PDF.");
    }
    return response.blob();
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message = typeof data?.detail === "string" ? data.detail : "Something went wrong. Try again.";
    throw Object.assign(new Error(message), { status: response.status });
  }
  return data;
}
