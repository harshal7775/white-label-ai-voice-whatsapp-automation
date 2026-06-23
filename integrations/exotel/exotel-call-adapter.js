#!/usr/bin/env node

const fs = require("fs");
const https = require("https");
const os = require("os");
const path = require("path");
const { normalizePhone } = require("../../server/lead-intake");

const ROOT = path.resolve(__dirname, "..", "..");
const DEFAULT_INPUT = "examples/bot1-call-trigger-payload.json";
const DEFAULT_ENV_FILE = path.join(os.homedir(), "Downloads", "exotel-live.env");

function readJson(relPath) {
  return JSON.parse(fs.readFileSync(path.join(ROOT, relPath), "utf8"));
}

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
}

function optional(value, fallback = "") {
  return value === undefined || value === null || value === "" ? fallback : value;
}

function maskPhone(phone) {
  const value = String(phone || "");
  if (value.startsWith("{{") && value.endsWith("}}")) return "{{phone_masked}}";

  const digits = value.replace(/\D/g, "");
  if (digits.length <= 4) return "****";

  return `${"*".repeat(Math.max(0, digits.length - 4))}${digits.slice(-4)}`;
}

function validateCallTriggerPayload(payload) {
  required("lead_id", payload.lead_id);
  required("caller_phone", payload.caller_phone);
  required("exotel_number", payload.exotel_number);
  required("bot_agent_id", payload.bot_agent_id);
  required("client_id", payload.client_id);
  required("lead_received_at", payload.lead_received_at);
  required("call_triggered_at", payload.call_triggered_at);
  required("sla_status", payload.sla_status);
  if (!String(payload.caller_phone).startsWith("{{")) {
    const phone = normalizePhone(payload.caller_phone);
    if (!phone.valid) throw new Error(`Invalid caller_phone: ${phone.reason}`);
  }
}

function parseArgs(argv) {
  const args = {
    mode: "mock",
    inputPath: DEFAULT_INPUT,
    envFile: process.env.EXOTEL_ENV_FILE || DEFAULT_ENV_FILE,
    from: "",
    leadId: "",
    clientId: "",
    statusCallback: process.env.EXOTEL_STATUS_CALLBACK_URL || "",
    timeout: process.env.EXOTEL_TIMEOUT_SECONDS || "30",
    timeLimit: process.env.EXOTEL_TIME_LIMIT_SECONDS || "900"
  };

  for (let index = 0; index < argv.length; index += 1) {
    const token = argv[index];
    const next = argv[index + 1];
    if (token === "--live-dry-run") args.mode = "live-dry-run";
    else if (token === "--live-call") args.mode = "live-call";
    else if (token === "--validate-auth") args.mode = "validate-auth";
    else if (token === "--input") {
      args.inputPath = required("--input", next);
      index += 1;
    } else if (token === "--env-file") {
      args.envFile = required("--env-file", next);
      index += 1;
    } else if (token === "--from") {
      args.from = required("--from", next);
      index += 1;
    } else if (token === "--lead-id") {
      args.leadId = required("--lead-id", next);
      index += 1;
    } else if (token === "--client-id") {
      args.clientId = required("--client-id", next);
      index += 1;
    } else if (token === "--status-callback") {
      args.statusCallback = required("--status-callback", next);
      index += 1;
    } else if (token === "--timeout") {
      args.timeout = required("--timeout", next);
      index += 1;
    } else if (token === "--time-limit") {
      args.timeLimit = required("--time-limit", next);
      index += 1;
    } else if (!token.startsWith("--")) {
      args.inputPath = token;
    }
  }

  return args;
}

function readEnvFile(filePath) {
  if (!fs.existsSync(filePath)) {
    throw new Error(`Exotel env file not found: ${filePath}`);
  }

  const env = {};
  const content = fs.readFileSync(filePath, "utf8");
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const equalsIndex = line.indexOf("=");
    if (equalsIndex === -1) continue;
    const key = line.slice(0, equalsIndex).trim();
    const value = line.slice(equalsIndex + 1).trim();
    env[key] = value.replace(/^["']|["']$/g, "");
  }

  return env;
}

function normalizeExotelHost(subdomain) {
  return required("EXOTEL_SUBDOMAIN", subdomain)
    .replace(/^https?:\/\//, "")
    .replace(/^@/, "")
    .replace(/\/+$/, "");
}

function getExotelConfig(env) {
  return {
    sid: required("EXOTEL_SID", env.EXOTEL_SID || process.env.EXOTEL_SID),
    apiKey: required(
      "EXOTEL_API_KEY",
      env.EXOTEL_API_KEY || process.env.EXOTEL_API_KEY
    ),
    apiToken: required(
      "EXOTEL_API_TOKEN",
      env.EXOTEL_API_TOKEN || process.env.EXOTEL_API_TOKEN
    ),
    host: normalizeExotelHost(
      env.EXOTEL_SUBDOMAIN || process.env.EXOTEL_SUBDOMAIN
    ),
    callerId: required(
      "EXOTEL_CALLER_ID",
      env.EXOTEL_CALLER_ID || process.env.EXOTEL_CALLER_ID
    ),
    appId: required(
      "EXOTEL_APP_ID_OR_FLOW_ID",
      env.EXOTEL_APP_ID_OR_FLOW_ID || process.env.EXOTEL_APP_ID_OR_FLOW_ID
    )
  };
}

function authHeader(config) {
  return `Basic ${Buffer.from(`${config.apiKey}:${config.apiToken}`).toString("base64")}`;
}

function buildVoiceFlowUrl(config) {
  return `http://my.exotel.com/${encodeURIComponent(
    config.sid
  )}/exoml/start_voice/${encodeURIComponent(config.appId)}`;
}

function buildCustomField(payload) {
  return JSON.stringify({
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    agency_id: payload.agency_id,
    name: payload.lead_name || "",
    sla_status: payload.sla_status,
    source: payload.source || {}
  });
}

function buildLiveExotelRequest(payload, config, options = {}) {
  validateCallTriggerPayload(payload);
  const from = required("From/caller_phone", options.from || payload.caller_phone);
  const form = new URLSearchParams();
  form.set("From", from);
  form.set("CallerId", config.callerId);
  form.set("Url", buildVoiceFlowUrl(config));
  form.set("CallType", "trans");
  form.set("TimeOut", String(optional(options.timeout, "30")));
  form.set("TimeLimit", String(optional(options.timeLimit, "900")));
  form.set("CustomField", buildCustomField(payload));
  if (options.statusCallback) {
    form.set("StatusCallback", options.statusCallback);
  }

  return {
    method: "POST",
    hostname: config.host,
    path: `/v1/Accounts/${encodeURIComponent(config.sid)}/Calls/connect.json`,
    headers: {
      authorization: authHeader(config),
      "content-type": "application/x-www-form-urlencoded",
      "content-length": Buffer.byteLength(form.toString())
    },
    body: form.toString(),
    form
  };
}

function sanitizeLiveRequest(request) {
  const sanitizedForm = {};
  for (const [key, value] of request.form.entries()) {
    sanitizedForm[key] =
      key === "From" || key === "CallerId" ? maskPhone(value) : value;
  }

  return {
    method: request.method,
    url: `https://${request.hostname}${request.path}`,
    auth: "basic_auth_configured_not_printed",
    headers: {
      "content-type": request.headers["content-type"]
    },
    form: sanitizedForm
  };
}

function httpRequest(requestOptions, body = "") {
  return new Promise((resolve, reject) => {
    const req = https.request(requestOptions, (res) => {
      let responseBody = "";
      res.on("data", (chunk) => {
        responseBody += chunk;
      });
      res.on("end", () => {
        resolve({
          statusCode: res.statusCode,
          headers: res.headers,
          body: responseBody
        });
      });
    });

    req.on("error", reject);
    req.setTimeout(15000, () => {
      req.destroy(new Error("Exotel API request timed out"));
    });
    if (body) req.write(body);
    req.end();
  });
}

async function validateExotelAuth(config) {
  const response = await httpRequest({
    method: "GET",
    hostname: config.host,
    path: `/v1/Accounts/${encodeURIComponent(config.sid)}/Calls.json`,
    headers: {
      authorization: authHeader(config)
    }
  });

  if (response.statusCode < 200 || response.statusCode >= 300) {
    throw new Error(`Exotel auth validation failed with HTTP ${response.statusCode}`);
  }

  return {
    ok: true,
    statusCode: response.statusCode,
    endpoint: `https://${config.host}/v1/Accounts/${config.sid}/Calls.json`
  };
}

function parseExotelCallResponse(body) {
  try {
    return JSON.parse(body);
  } catch (_error) {
    const sidMatch = body.match(/<Sid>([^<]+)<\/Sid>/i);
    const statusMatch = body.match(/<Status>([^<]+)<\/Status>/i);
    return {
      Call: {
        Sid: sidMatch ? sidMatch[1] : "",
        Status: statusMatch ? statusMatch[1] : ""
      }
    };
  }
}

async function triggerLiveExotelCall(payload, config, options = {}) {
  if (process.env.EXOTEL_LIVE_CALL_APPROVED !== "true") {
    throw new Error(
      "Live Exotel call blocked. Set EXOTEL_LIVE_CALL_APPROVED=true only after explicit approval."
    );
  }

  const request = buildLiveExotelRequest(payload, config, options);
  const response = await httpRequest(request, request.body);
  if (response.statusCode < 200 || response.statusCode >= 300) {
    throw new Error(`Exotel call trigger failed with HTTP ${response.statusCode}`);
  }

  const parsed = parseExotelCallResponse(response.body);
  const call = parsed.Call || parsed.call || parsed;
  return {
    provider: "exotel",
    mode: "live",
    call_triggered: true,
    provider_call_id: call.Sid || call.sid || call.CallSid || "",
    provider_status: call.Status || call.status || "triggered",
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    caller_phone_masked: maskPhone(payload.caller_phone),
    sla_status: payload.sla_status,
    next_action: "wait_for_call_status"
  };
}

function buildMockExotelResponse(payload) {
  validateCallTriggerPayload(payload);

  return {
    provider: "exotel",
    mode: "mock",
    call_triggered: true,
    no_live_call_triggered: true,
    provider_call_id: "{{exotel_call_sid}}",
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    caller_phone_masked: maskPhone(payload.caller_phone),
    sla_status: payload.sla_status,
    next_action: "wait_for_call_status"
  };
}

async function runLiveDryRun(args) {
  const payload = readJson(args.inputPath);
  if (args.from) payload.caller_phone = args.from;
  if (args.leadId) payload.lead_id = args.leadId;
  if (args.clientId) payload.client_id = args.clientId;

  const config = getExotelConfig(readEnvFile(args.envFile));
  const authResult = await validateExotelAuth(config);
  const request = buildLiveExotelRequest(payload, config, {
    from: args.from,
    statusCallback: args.statusCallback,
    timeout: args.timeout,
    timeLimit: args.timeLimit
  });

  const dryRunResult = {
    event: "exotel_live_dry_run",
    no_live_call_triggered: true,
    auth_validation: {
      ok: authResult.ok,
      status_code: authResult.statusCode,
      endpoint: authResult.endpoint
    },
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    caller_phone_masked: maskPhone(payload.caller_phone),
    exotel_request: sanitizeLiveRequest(request),
    next_action: "ask_user_approval_before_live_call"
  };

  console.log(JSON.stringify(dryRunResult, null, 2));
}

async function runLiveCall(args) {
  const payload = readJson(args.inputPath);
  if (args.from) payload.caller_phone = args.from;
  if (args.leadId) payload.lead_id = args.leadId;
  if (args.clientId) payload.client_id = args.clientId;

  const config = getExotelConfig(readEnvFile(args.envFile));
  const response = await triggerLiveExotelCall(payload, config, {
    from: args.from,
    statusCallback: args.statusCallback,
    timeout: args.timeout,
    timeLimit: args.timeLimit
  });
  console.log(JSON.stringify(response, null, 2));
}

async function main() {
  const args = parseArgs(process.argv.slice(2));

  if (args.mode === "validate-auth") {
    const config = getExotelConfig(readEnvFile(args.envFile));
    const result = await validateExotelAuth(config);
    console.log(
      JSON.stringify(
        {
          event: "exotel_auth_validation",
          ok: result.ok,
          status_code: result.statusCode,
          endpoint: result.endpoint
        },
        null,
        2
      )
    );
    return;
  }

  if (args.mode === "live-dry-run") {
    await runLiveDryRun(args);
    return;
  }

  if (args.mode === "live-call") {
    await runLiveCall(args);
    return;
  }

  const payload = readJson(args.inputPath);
  const response = buildMockExotelResponse(payload);

  console.log(
    [
      "mock_exotel_call_trigger",
      `lead_id=${response.lead_id}`,
      `client_id=${response.client_id}`,
      `caller_phone=${response.caller_phone_masked}`,
      `sla_status=${response.sla_status}`,
      `next_action=${response.next_action}`
    ].join(" ")
  );
  console.log(JSON.stringify(response, null, 2));
}

if (require.main === module) {
  main().catch((error) => {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  });
}

module.exports = {
  buildMockExotelResponse,
  buildLiveExotelRequest,
  DEFAULT_ENV_FILE,
  getExotelConfig,
  readEnvFile,
  maskPhone,
  sanitizeLiveRequest,
  triggerLiveExotelCall,
  validateExotelAuth,
  validateCallTriggerPayload
};
