#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("./load-client-config");
const { normalizePhone } = require("../server/lead-intake");

const inputPath = process.argv[2] || "examples/mock-lead-created.json";
const outputPath = process.argv[3] || "examples/bot1-call-trigger-payload.json";

function nowIso() {
  return new Date().toISOString();
}

function isPlaceholder(value) {
  return typeof value === "string" && value.startsWith("{{") && value.endsWith("}}");
}

function parseTime(value, fallback) {
  if (!value || isPlaceholder(value)) return fallback;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? fallback : parsed;
}

function slaStatus(delaySeconds) {
  return delaySeconds > 10 ? "breached" : "within_sla";
}

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
}

function buildPayload(leadEvent, clientConfig) {
  const leadReceivedAtRaw = required(
    "lead_received_at",
    leadEvent.lead_received_at
  );
  const placeholderTiming = isPlaceholder(leadReceivedAtRaw);
  const leadReceivedAt = parseTime(leadReceivedAtRaw, new Date());
  const callTriggeredAt = placeholderTiming ? "{{call_triggered_at}}" : nowIso();
  const callTriggeredAtDate = new Date(callTriggeredAt);
  const delaySeconds = placeholderTiming
    ? 0
    : Math.max(0, Number(((callTriggeredAtDate - leadReceivedAt) / 1000).toFixed(3)));

  const rawPhone = required("lead.phone", leadEvent.lead && leadEvent.lead.phone);
  const phoneResult = normalizePhone(
    rawPhone,
    process.env.DEFAULT_PHONE_COUNTRY_CODE || "91"
  );
  const callerPhone =
    isPlaceholder(rawPhone) ? rawPhone : required("valid lead.phone", phoneResult.normalized);

  return {
    event: "bot1_call_trigger",
    mode: "mock",
    lead_id: required("lead_id", leadEvent.lead_id),
    agency_id: required("agency_id", leadEvent.agency_id),
    client_id: required("client_id", leadEvent.client_id),
    lead_name: (leadEvent.lead && leadEvent.lead.name) || "",
    caller_phone: callerPhone,
    client_brand_name: required(
      "client_brand_name",
      clientConfig.client_brand_name || clientConfig.client_name
    ),
    bot_agent_id: required(
      "bot_agent_id",
      clientConfig.elevenlabs && clientConfig.elevenlabs.agent_id
    ),
    exotel_number: required(
      "exotel_number",
      clientConfig.exotel && clientConfig.exotel.number
    ),
    language_preference:
      (leadEvent.lead && leadEvent.lead.language_preference) ||
      clientConfig.elevenlabs.language_mode ||
      "hindi_english_hinglish_adaptive",
    lead_received_at: leadReceivedAtRaw,
    call_triggered_at: callTriggeredAt,
    call_trigger_delay_seconds: delaySeconds,
    sla_status: slaStatus(delaySeconds),
    source: {
      ad_platform: leadEvent.campaign && leadEvent.campaign.ad_platform,
      campaign_id: leadEvent.campaign && leadEvent.campaign.campaign_id,
      campaign_name: leadEvent.campaign && leadEvent.campaign.campaign_name,
      lead_form_name: leadEvent.campaign && leadEvent.campaign.lead_form_name,
      source_channel: leadEvent.lead && leadEvent.lead.source_channel,
      lead_source: leadEvent.lead && leadEvent.lead.lead_source
    }
  };
}

function main() {
  const leadEvent = readJson(path.join(ROOT, inputPath));
  const agencyId = required("agency_id", leadEvent.agency_id);
  const clientId = required("client_id", leadEvent.client_id);
  const { path: configPath, config } = findClientConfig(agencyId, clientId);
  const payload = buildPayload(leadEvent, config);

  fs.writeFileSync(
    path.join(ROOT, outputPath),
    `${JSON.stringify(payload, null, 2)}\n`
  );

  console.log(`Loaded client config: ${path.relative(ROOT, configPath)}`);
  console.log(`Wrote call trigger payload: ${outputPath}`);
  console.log(`SLA status: ${payload.sla_status}`);
}

if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}

module.exports = { buildPayload, slaStatus };
