#!/usr/bin/env node

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..", "..");
const DEFAULT_INPUT = "examples/bot1-call-trigger-payload.json";

function readJson(relPath) {
  return JSON.parse(fs.readFileSync(path.join(ROOT, relPath), "utf8"));
}

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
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

function main() {
  const inputPath = process.argv[2] || DEFAULT_INPUT;
  const payload = readJson(inputPath);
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
  try {
    main();
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}

module.exports = {
  buildMockExotelResponse,
  maskPhone,
  validateCallTriggerPayload
};
