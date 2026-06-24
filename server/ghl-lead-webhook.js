#!/usr/bin/env node

const http = require("http");
const { findClientConfig } = require("../scripts/load-client-config");
const { buildPayload } = require("../scripts/build-call-trigger-payload");
const {
  buildMockExotelResponse,
  buildLiveExotelRequest,
  DEFAULT_ENV_FILE,
  getExotelConfig,
  maskPhone,
  readEnvFile,
  sanitizeLiveRequest,
  triggerLiveExotelCall
} = require("../integrations/exotel/exotel-call-adapter");
const {
  LeadDedupeStore,
  normalizeLeadPayload,
  validateLeadEvent
} = require("./lead-intake");

const PORT = Number(process.env.GHL_LEAD_WEBHOOK_PORT || 3200);
const MAX_BODY_BYTES = 1024 * 1024;
const dedupeStore = new LeadDedupeStore();
const LEAD_PATHS = new Map([
  ["/webhooks/lead-created", "generic"],
  ["/webhooks/ghl/lead-created", "ghl"],
  ["/webhooks/website/lead-created", "website"],
  ["/webhooks/meta/lead-created", "meta"]
]);

function jsonResponse(res, statusCode, body) {
  res.writeHead(statusCode, { "content-type": "application/json" });
  res.end(`${JSON.stringify(body, null, 2)}\n`);
}

function normalizeGhlLeadPayload(payload) {
  return normalizeLeadPayload(payload, "ghl");
}

async function handleLeadCreated(payload, sourceHint = "ghl", options = {}) {
  const leadEvent = normalizeLeadPayload(payload, sourceHint);
  const validationErrors = validateLeadEvent(leadEvent);
  if (validationErrors.length) {
    const error = new Error(validationErrors.join(", "));
    error.statusCode = 422;
    error.code = "invalid_lead";
    throw error;
  }

  const store = options.dedupeStore || dedupeStore;
  const reservation = store.reserve(leadEvent);
  if (reservation.duplicate) {
    const error = new Error("Duplicate lead ignored");
    error.statusCode = 409;
    error.code = "duplicate_lead";
    throw error;
  }

  try {
  const { config } = findClientConfig(leadEvent.agency_id, leadEvent.client_id);
  const callTriggerPayload = buildPayload(leadEvent, config);
  const exotelMockResponse = buildMockExotelResponse(callTriggerPayload);

  const liveCallingRequested = process.env.EXOTEL_LIVE_MODE === "true";
  const liveCallingApproved = process.env.EXOTEL_LIVE_CALL_APPROVED === "true";
  let exotelLiveDryRun = null;
  let exotelLiveResponse = null;

  if (liveCallingRequested) {
    const exotelEnvFile = process.env.EXOTEL_ENV_FILE || DEFAULT_ENV_FILE;
    const exotelConfig = getExotelConfig(readEnvFile(exotelEnvFile));
    const liveRequest = buildLiveExotelRequest(callTriggerPayload, exotelConfig, {
      statusCallback: process.env.EXOTEL_STATUS_CALLBACK_URL || ""
    });
    exotelLiveDryRun = sanitizeLiveRequest(liveRequest);

    if (liveCallingApproved) {
      exotelLiveResponse = await triggerLiveExotelCall(
        callTriggerPayload,
        exotelConfig,
        {
          statusCallback: process.env.EXOTEL_STATUS_CALLBACK_URL || ""
        }
      );
    }
  }

  const response = {
    event: "ghl_lead_webhook_response",
    mode: liveCallingRequested
      ? liveCallingApproved
        ? "live_call_triggered"
        : "live_call_dry_run"
      : "dry_run",
    lead_id: callTriggerPayload.lead_id,
    client_id: callTriggerPayload.client_id,
    phone_masked: maskPhone(callTriggerPayload.caller_phone),
    call_trigger_ready: true,
    call_trigger_delay_seconds: callTriggerPayload.call_trigger_delay_seconds,
    sla_status: callTriggerPayload.sla_status,
    no_live_call_triggered: !exotelLiveResponse,
    next_action: liveCallingRequested
      ? liveCallingApproved
        ? "wait_for_call_status"
        : "set_EXOTEL_LIVE_CALL_APPROVED_true_after_user_approval"
      : "dry_run_call_trigger_ready",
    exotel_mock_response: exotelMockResponse,
    exotel_live_dry_run: exotelLiveDryRun,
    exotel_live_response: exotelLiveResponse
  };

  console.log(
    [
      "ghl_lead_created",
      `webhook_type=${sourceHint}_lead_created`,
      `lead_id=${response.lead_id}`,
      `client_id=${response.client_id}`,
      `phone=${response.phone_masked}`,
      `delay_seconds=${response.call_trigger_delay_seconds}`,
      `sla_status=${response.sla_status}`,
      "integration_status=accepted",
      `next_action=${response.next_action}`
    ].join(" ")
  );

  return response;
  } catch (error) {
    store.release(reservation.key);
    throw error;
  }
}

async function handleGhlLeadCreated(payload) {
  return handleLeadCreated(payload, "ghl");
}

function readRequestBody(req) {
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
    jsonResponse(res, 200, { status: "healthy", service: "lead-intake" });
    return;
  }

  const sourceHint = LEAD_PATHS.get(req.url);
  if (req.method !== "POST" || !sourceHint) {
    jsonResponse(res, 404, {
      error: "not_found",
      message:
        "Use POST /webhooks/lead-created, /webhooks/ghl/lead-created, /webhooks/website/lead-created, or /webhooks/meta/lead-created"
    });
    return;
  }

  try {
    const body = await readRequestBody(req);
    const payload = JSON.parse(body || "{}");
    const response = await handleLeadCreated(payload, sourceHint);
    jsonResponse(res, 200, response);
  } catch (error) {
    const statusCode = error.statusCode || 400;
    console.warn(
      `lead_webhook webhook_type=${sourceHint}_lead_created integration_status=rejected error=${error.code || "invalid_payload"}`
    );
    jsonResponse(res, statusCode, {
      error: error.code || "invalid_lead_payload",
      message: error.message
    });
  }
}

function startServer() {
  const server = http.createServer(requestHandler);
  server.listen(PORT, () => {
    console.log(`GHL lead webhook listening on http://localhost:${PORT}`);
    console.log("POST /webhooks/{ghl|website|meta}/lead-created");
    console.log("Dry-run mode: no Exotel calls are triggered");
  });
  return server;
}

if (require.main === module) {
  startServer();
}

module.exports = {
  handleLeadCreated,
  handleGhlLeadCreated,
  normalizeGhlLeadPayload,
  requestHandler,
  startServer
};
