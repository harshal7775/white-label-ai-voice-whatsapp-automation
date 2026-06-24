const http = require("http");
const https = require("https");

function safeUrl(urlValue) {
  const parsed = new URL(urlValue);
  return `${parsed.protocol}//${parsed.host}${parsed.pathname}`;
}

function buildHeaders(body) {
  const headers = {
    "content-type": "application/json",
    "content-length": Buffer.byteLength(body)
  };
  const token = String(process.env.WABB_AUTH_TOKEN || "").trim();
  if (token) {
    const headerName = process.env.WABB_AUTH_HEADER || "authorization";
    const scheme = process.env.WABB_AUTH_SCHEME || "Bearer";
    headers[headerName] = scheme ? `${scheme} ${token}` : token;
  }
  return headers;
}

function postOnce(urlValue, payload, timeoutMs) {
  return new Promise((resolve, reject) => {
    const url = new URL(urlValue);
    const body = JSON.stringify(payload);
    const transport = url.protocol === "https:" ? https : http;
    const request = transport.request(
      {
        method: "POST",
        hostname: url.hostname,
        port: url.port || undefined,
        path: `${url.pathname}${url.search}`,
        headers: buildHeaders(body),
        timeout: timeoutMs
      },
      (response) => {
        let responseBody = "";
        response.on("data", (chunk) => {
          responseBody += chunk;
        });
        response.on("end", () => {
          if (response.statusCode >= 200 && response.statusCode < 300) {
            resolve({ status_code: response.statusCode, body: responseBody });
            return;
          }
          reject(new Error(`WABB webhook failed with HTTP ${response.statusCode}`));
        });
      }
    );
    request.on("timeout", () => request.destroy(new Error("WABB webhook timed out")));
    request.on("error", reject);
    request.end(body);
  });
}

async function sendWabbWebhook(payload, options = {}) {
  if (process.env.WABB_LIVE_MODE !== "true") {
    return { sent: false, mode: "dry_run", status_code: null };
  }
  const webhookUrl = String(options.webhookUrl || process.env.WABB_WEBHOOK_URL || "").trim();
  if (!webhookUrl) throw new Error("WABB_WEBHOOK_URL is required in live mode");
  if (!/^https:\/\//i.test(webhookUrl) && process.env.ALLOW_INSECURE_WEBHOOKS !== "true") {
    throw new Error("WABB_WEBHOOK_URL must use HTTPS");
  }

  const timeoutMs = Number(process.env.WABB_TIMEOUT_MS || 5000);
  const attempts = Math.max(1, Number(process.env.WABB_MAX_ATTEMPTS || 2));
  let lastError = null;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      const response = await postOnce(webhookUrl, payload, timeoutMs);
      return {
        sent: true,
        mode: "live",
        status_code: response.status_code,
        attempt,
        endpoint: safeUrl(webhookUrl)
      };
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError;
}

module.exports = { sendWabbWebhook };
