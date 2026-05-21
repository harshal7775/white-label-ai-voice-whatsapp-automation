#!/usr/bin/env node

const http = require("http");

const PORT = Number(process.env.MOCK_CALL_STATUS_PORT || 3101);
const MAX_BODY_BYTES = 1024 * 1024;
const SUPPORTED_STATUSES = new Set([
  "initiated",
  "ringing",
  "answered",
  "completed",
  "no_answer",
  "busy",
  "failed",
  "disconnected"
]);

const STATUS_MAP = {
  initiated: {
    internal_disposition: "call_initiated",
    next_action: "wait_for_answer"
  },
  ringing: {
    internal_disposition: "call_ringing",
    next_action: "wait_for_answer"
  },
  answered: {
    internal_disposition: "call_answered",
    next_action: "wait_for_call_completion"
  },
  completed: {
    internal_disposition: "call_completed",
    next_action: "wait_for_call_summary"
  },
  no_answer: {
    internal_disposition: "no_answer_retry",
    next_action: "queue_retry"
  },
  busy: {
    internal_disposition: "retry_required",
    next_action: "queue_retry"
  },
  failed: {
    internal_disposition: "retry_required",
    next_action: "queue_retry"
  },
  disconnected: {
    internal_disposition: "call_disconnected",
    next_action: "review_call_disconnect"
  }
};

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

function validateCallStatusPayload(payload) {
  required("lead_id", payload.lead_id);
  required("client_id", payload.client_id);
  required("provider_call_id", payload.provider_call_id);
  required("call_status", payload.call_status);
  required("call_started_at", payload.call_started_at);
  required("call_ended_at", payload.call_ended_at);
  required("call_duration_seconds", payload.call_duration_seconds);

  if (!SUPPORTED_STATUSES.has(payload.call_status)) {
    throw new Error(`Unsupported call_status: ${payload.call_status}`);
  }
}

function processCallStatus(payload) {
  validateCallStatusPayload(payload);
  const mapped = STATUS_MAP[payload.call_status];

  const response = {
    processed: true,
    mode: "mock",
    provider: "exotel",
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    internal_disposition: mapped.internal_disposition,
    next_action: mapped.next_action
  };

  console.log(
    [
      "mock_call_status",
      `lead_id=${response.lead_id}`,
      `client_id=${response.client_id}`,
      `call_status=${payload.call_status}`,
      `internal_disposition=${response.internal_disposition}`,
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
  if (req.method !== "POST" || req.url !== "/webhooks/exotel/call-status") {
    jsonResponse(res, 404, {
      error: "not_found",
      message: "Use POST /webhooks/exotel/call-status"
    });
    return;
  }

  try {
    const body = await readRequestBody(req);
    const payload = JSON.parse(body || "{}");
    const response = processCallStatus(payload);
    jsonResponse(res, 200, response);
  } catch (error) {
    jsonResponse(res, 400, {
      error: "invalid_call_status_payload",
      message: error.message
    });
  }
}

function startServer() {
  const server = http.createServer(requestHandler);
  server.listen(PORT, () => {
    console.log(`Mock call status webhook listening on http://localhost:${PORT}`);
    console.log("POST /webhooks/exotel/call-status");
  });
  return server;
}

if (require.main === module) {
  startServer();
}

module.exports = {
  processCallStatus,
  requestHandler,
  startServer
};
