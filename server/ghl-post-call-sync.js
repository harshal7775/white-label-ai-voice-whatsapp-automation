#!/usr/bin/env node

const http = require("http");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("../scripts/load-client-config");
const { normalizeCallSummaryPayload, buildWabbPayload } = require("../scripts/run-call-summary-handoff");
const { sendWabbWebhook } = require("../integrations/wabb/wabb-webhook-adapter");
const {
  buildLiveRequests,
  executeLive
} = require("../integrations/ghl/ghl-live-adapter");
const { maskPhone } = require("../integrations/exotel/exotel-call-adapter");

const PORT = Number(process.env.GHL_POST_CALL_SYNC_PORT || 3201);
const MAX_BODY_BYTES = 1024 * 1024;
const MAPPING_PATH =
  process.env.GHL_MAPPING_PATH ||
  "clients/ranchi-digital-marketing-agency/ghl-live-mapping.json";

function jsonResponse(res, statusCode, body) {
  res.writeHead(statusCode, { "content-type": "application/json" });
  res.end(`${JSON.stringify(body, null, 2)}\n`);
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

function validateCallSummary(payload) {
  if (!payload.summary) throw new Error("Missing summary");
  if (!payload.lead_id) throw new Error("Missing lead_id");
  if (!payload.summary.phone) throw new Error("Missing summary.phone");
  if (!payload.summary.disposition) throw new Error("Missing summary.disposition");
  if (!payload.summary.next_action) throw new Error("Missing summary.next_action");
}

async function processPostCallSummary(payload) {
  const normalizedPayload = normalizeCallSummaryPayload(payload);
  validateCallSummary(normalizedPayload);
  const mapping = readJson(path.join(ROOT, MAPPING_PATH));
  const requests = buildLiveRequests(normalizedPayload, mapping);

  const response = {
    event: "ghl_post_call_sync",
    mode: process.env.GHL_LIVE_MODE === "true" ? "live" : "dry_run",
    lead_id: normalizedPayload.lead_id,
    phone_masked: maskPhone(normalizedPayload.summary.phone),
    disposition: normalizedPayload.summary.disposition,
    stage_id: requests.opportunity_upsert_template.body_preview.pipelineStageId,
    contact_custom_fields: requests.contact_upsert.body.customFields.length,
    tags: requests.contact_upsert.body.tags,
    note_ready: Boolean(requests.note_template.body_preview.body),
    live_write_performed: false
  };

  if (process.env.GHL_LIVE_MODE === "true") {
    const result = await executeLive(normalizedPayload, mapping);
    response.live_write_performed = true;
    response.contact_id = result.contact_id;
    response.opportunity_id = result.opportunity_id || "";
    response.note_id = result.note_id || "";
    response.note_skipped_reason = result.note_skipped_reason || "";
  }

  // Load client config & build WABB WhatsApp payload
  let wabbResult = { whatsapp_action: "configuration_error", wabb_payload: null };
  try {
    const { config } = findClientConfig(normalizedPayload.agency_id, normalizedPayload.client_id);
    wabbResult = buildWabbPayload(normalizedPayload, normalizedPayload.summary, config);
  } catch (configError) {
    console.warn("Could not find client config for WhatsApp triggering:", configError.message);
  }

  const wabbLiveMode = process.env.WABB_LIVE_MODE === "true";
  response.wabb_action = wabbResult.whatsapp_action;
  response.wabb_live_triggered = false;
  response.wabb_error = "";

  if (wabbResult.whatsapp_action === "send") {
    if (wabbLiveMode) {
      try {
        const delivery = await sendWabbWebhook(wabbResult.wabb_payload);
        response.wabb_live_triggered = delivery.sent;
        response.wabb_status_code = delivery.status_code;
      } catch (err) {
        response.wabb_error = err.message;
        console.error(`wabb_sync integration_status=error error=${err.message}`);
      }
    } else {
      console.log(
        [
          "wabb_sync",
          "integration_status=dry_run",
          `lead_id=${normalizedPayload.lead_id}`,
          `phone=${maskPhone(normalizedPayload.summary.phone)}`,
          `event=${wabbResult.wabb_payload.event}`
        ].join(" ")
      );
    }
  }

  console.log(
    [
      "ghl_post_call_sync",
      `mode=${response.mode}`,
      `lead_id=${response.lead_id}`,
      `phone=${response.phone_masked}`,
      `disposition=${response.disposition}`,
      `stage_id=${response.stage_id}`,
      `live_write=${response.live_write_performed}`,
      `wabb_action=${response.wabb_action}`,
      `wabb_live_triggered=${response.wabb_live_triggered}`
    ].join(" ")
  );

  return response;
}

async function requestHandler(req, res) {
  if (req.method === "GET" && req.url === "/health") {
    jsonResponse(res, 200, { status: "healthy", service: "post-call-sync" });
    return;
  }
  if (req.method !== "POST" || req.url !== "/webhooks/bot1/call-summary") {
    jsonResponse(res, 404, {
      error: "not_found",
      message: "Use POST /webhooks/bot1/call-summary"
    });
    return;
  }

  try {
    const body = await readRequestBody(req);
    const payload = JSON.parse(body || "{}");
    const response = await processPostCallSummary(payload);
    jsonResponse(res, 200, response);
  } catch (error) {
    jsonResponse(res, 400, {
      error: "invalid_post_call_summary",
      message: error.message
    });
  }
}

function startServer() {
  const server = http.createServer(requestHandler);
  server.listen(PORT, () => {
    console.log(`GHL post-call sync listening on http://localhost:${PORT}`);
    console.log("POST /webhooks/bot1/call-summary");
    console.log(
      process.env.GHL_LIVE_MODE === "true"
        ? "GHL live mode enabled"
        : "Dry-run mode: no live GHL writes"
    );
  });
  return server;
}

if (require.main === module) {
  startServer();
}

module.exports = {
  processPostCallSummary,
  requestHandler,
  startServer
};
