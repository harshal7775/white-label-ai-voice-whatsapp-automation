#!/usr/bin/env node

const http = require("http");
const { findClientConfig } = require("../scripts/load-client-config");
const { buildPayload } = require("../scripts/build-call-trigger-payload");
const {
  buildMockExotelResponse
} = require("../integrations/exotel/exotel-call-adapter");

const PORT = Number(process.env.MOCK_WEBHOOK_PORT || 3100);
const MAX_BODY_BYTES = 1024 * 1024;

function jsonResponse(res, statusCode, body) {
  res.writeHead(statusCode, { "content-type": "application/json" });
  res.end(`${JSON.stringify(body, null, 2)}\n`);
}

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
}

function normalizeLeadPayload(payload) {
  const lead = payload.lead || {};
  const phone = payload.phone || lead.phone;

  return {
    ...payload,
    lead: {
      ...lead,
      phone
    }
  };
}

function validateLeadPayload(payload) {
  const normalized = normalizeLeadPayload(payload);

  required("lead_id", normalized.lead_id);
  required("agency_id", normalized.agency_id);
  required("client_id", normalized.client_id);
  required("phone", normalized.lead.phone);
  required("lead_received_at", normalized.lead_received_at);

  return normalized;
}

function handleLeadCreated(payload) {
  const leadEvent = validateLeadPayload(payload);
  const { config } = findClientConfig(leadEvent.agency_id, leadEvent.client_id);
  const callTriggerPayload = buildPayload(leadEvent, config);
  const exotelMockResponse = buildMockExotelResponse(callTriggerPayload);

  const response = {
    event: "mock_webhook_response",
    mode: "mock",
    lead_id: callTriggerPayload.lead_id,
    client_id: callTriggerPayload.client_id,
    call_trigger_ready: true,
    no_live_call_triggered: true,
    call_trigger_delay_seconds: callTriggerPayload.call_trigger_delay_seconds,
    sla_status: callTriggerPayload.sla_status,
    exotel_mock_call_triggered: exotelMockResponse.call_triggered,
    provider: exotelMockResponse.provider,
    provider_call_id: exotelMockResponse.provider_call_id,
    next_action: exotelMockResponse.next_action,
    exotel_response: exotelMockResponse,
    call_trigger_payload: callTriggerPayload
  };

  console.log(
    [
      "lead_created",
      `lead_id=${response.lead_id}`,
      `client_id=${response.client_id}`,
      `delay_seconds=${response.call_trigger_delay_seconds}`,
      `sla_status=${response.sla_status}`,
      `provider=${response.provider}`,
      `next_action=${response.next_action}`
    ].join(" ")
  );

  return response;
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
  if (req.method !== "POST" || req.url !== "/webhooks/lead-created") {
    jsonResponse(res, 404, {
      error: "not_found",
      message: "Use POST /webhooks/lead-created"
    });
    return;
  }

  try {
    const body = await readRequestBody(req);
    const payload = JSON.parse(body || "{}");
    const response = handleLeadCreated(payload);
    jsonResponse(res, 200, response);
  } catch (error) {
    jsonResponse(res, 400, {
      error: "invalid_lead_created_payload",
      message: error.message
    });
  }
}

function startServer() {
  const server = http.createServer(requestHandler);
  server.listen(PORT, () => {
    console.log(`Mock webhook receiver listening on http://localhost:${PORT}`);
    console.log("POST /webhooks/lead-created");
  });
  return server;
}

if (require.main === module) {
  startServer();
}

module.exports = {
  handleLeadCreated,
  requestHandler,
  startServer
};
