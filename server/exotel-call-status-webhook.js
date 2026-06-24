#!/usr/bin/env node

const http = require("http");
const querystring = require("querystring");
const { processCallStatus } = require("./mock-call-status-webhook");
const { buildRetryDecision } = require("../scripts/run-retry-scenarios");

const PORT = Number(process.env.EXOTEL_CALL_STATUS_PORT || 3202);
const MAX_BODY_BYTES = 1024 * 1024;

function jsonResponse(res, statusCode, body) {
  res.writeHead(statusCode, { "content-type": "application/json" });
  res.end(`${JSON.stringify(body)}\n`);
}

function normalizeStatus(value) {
  const status = String(value || "").trim().toLowerCase().replace(/[\s-]+/g, "_");
  const aliases = {
    "noanswer": "no_answer",
    "not_answered": "no_answer",
    "completed": "completed",
    "busy": "busy",
    "failed": "failed",
    "ringing": "ringing",
    "in_progress": "answered",
    "answered": "answered",
    "initiated": "initiated",
    "disconnected": "disconnected"
  };
  return aliases[status] || status;
}

function parseCustomField(value) {
  if (!value) return {};
  try {
    return typeof value === "object" ? value : JSON.parse(value);
  } catch {
    return {};
  }
}

function normalizeExotelStatusPayload(payload = {}) {
  const custom = parseCustomField(payload.CustomField || payload.custom_field);
  const duration = Number(
    payload.DialCallDuration ||
      payload.ConversationDuration ||
      payload.Duration ||
      payload.call_duration_seconds ||
      0
  );
  const now = new Date().toISOString();
  return {
    provider: "exotel",
    lead_id: payload.lead_id || custom.lead_id || "",
    client_id: payload.client_id || custom.client_id || "",
    provider_call_id:
      payload.CallSid || payload.Sid || payload.provider_call_id || "",
    call_status: normalizeStatus(payload.Status || payload.CallStatus || payload.call_status),
    call_started_at: payload.StartTime || payload.call_started_at || now,
    call_ended_at: payload.EndTime || payload.call_ended_at || now,
    call_duration_seconds: Number.isFinite(duration) ? duration : 0,
    caller_phone: payload.From || payload.caller_phone || "",
    retry_attempt: Number(payload.retry_attempt || custom.retry_attempt || 1),
    provider_error: payload.ErrorMessage || payload.provider_error || ""
  };
}

async function readBody(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.on("data", (chunk) => {
      body += chunk;
      if (Buffer.byteLength(body) > MAX_BODY_BYTES) {
        reject(new Error("Request body too large"));
        req.destroy();
      }
    });
    req.on("end", () => resolve(body));
    req.on("error", reject);
  });
}

async function requestHandler(req, res) {
  if (req.method === "GET" && req.url === "/health") {
    jsonResponse(res, 200, { status: "healthy", service: "exotel-call-status" });
    return;
  }
  if (req.method !== "POST" || req.url !== "/webhooks/exotel/call-status") {
    jsonResponse(res, 404, { error: "not_found" });
    return;
  }

  try {
    const raw = await readBody(req);
    const contentType = String(req.headers["content-type"] || "");
    const parsed = contentType.includes("application/json")
      ? JSON.parse(raw || "{}")
      : querystring.parse(raw);
    const payload = normalizeExotelStatusPayload(parsed);
    const processed = processCallStatus(payload);
    const retry =
      ["no_answer", "busy", "failed", "disconnected"].includes(payload.call_status)
        ? buildRetryDecision(payload, processed)
        : null;
    console.log(
      [
        "exotel_call_status",
        `webhook_type=call_status`,
        `call_id=${payload.provider_call_id}`,
        `client_id=${payload.client_id}`,
        `call_status=${payload.call_status}`,
        `integration_status=processed`
      ].join(" ")
    );
    jsonResponse(res, 200, { ...processed, mode: "production", retry });
  } catch (error) {
    console.error(`exotel_call_status integration_status=error error=${error.message}`);
    jsonResponse(res, 400, { error: "invalid_call_status_payload", message: error.message });
  }
}

function startServer() {
  return http.createServer(requestHandler).listen(PORT, () => {
    console.log(`Exotel call status webhook listening on port ${PORT}`);
  });
}

if (require.main === module) startServer();

module.exports = { normalizeExotelStatusPayload, requestHandler, startServer };
