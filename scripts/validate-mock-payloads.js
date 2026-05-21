#!/usr/bin/env node

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");

const files = {
  lead: "examples/mock-lead-created.json",
  trigger: "examples/bot1-call-trigger-payload.json",
  summary: "examples/bot1-call-summary.json",
  ghl: "examples/ghl-contact-update-payload.json",
  wabb: "examples/wabb-whatsapp-trigger-payload.json",
};

const validSlaStatuses = new Set(["within_sla", "breached", "not_triggered"]);
const validDispositions = new Set([
  "interested",
  "demo_booked",
  "follow_up_requested",
  "no_answer_retry",
  "not_interested",
  "wrong_number",
  "do_not_contact",
  "human_handoff_required",
  "hot_lead_detected",
  "incomplete_qualification",
  "decision_maker_unavailable",
]);
const validNextActions = new Set([
  "human_callback",
  "book_demo",
  "send_whatsapp_followup",
  "retry_call",
  "mark_dnc",
  "close_not_interested",
  "human_confirm_time",
  "no_action",
]);
const secretPatterns = [
  /sk-[A-Za-z0-9_-]{12,}/,
  /AKIA[0-9A-Z]{16}/,
  /AIza[0-9A-Za-z_-]{20,}/,
  /ghp_[0-9A-Za-z_]{20,}/,
  /github_pat_[0-9A-Za-z_]{20,}/,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
];
const realAgentIdPattern = /^agent_[A-Za-z0-9]+$/;

const errors = [];

function readJson(label, relPath) {
  const fullPath = path.join(ROOT, relPath);
  try {
    return JSON.parse(fs.readFileSync(fullPath, "utf8"));
  } catch (error) {
    errors.push(`${label}: cannot read/parse ${relPath}: ${error.message}`);
    return null;
  }
}

function get(obj, dottedPath) {
  return dottedPath.split(".").reduce((value, key) => {
    if (value === undefined || value === null) return undefined;
    return value[key];
  }, obj);
}

function requireField(label, obj, dottedPath) {
  const value = get(obj, dottedPath);
  if (value === undefined || value === null || value === "") {
    errors.push(`${label}: missing or empty required field "${dottedPath}"`);
  }
  return value;
}

function requireAny(label, obj, dottedPaths, name) {
  const value = dottedPaths.map((p) => get(obj, p)).find((v) => v !== undefined && v !== null && v !== "");
  if (value === undefined) {
    errors.push(`${label}: missing or empty required field "${name}"`);
  }
  return value;
}

function requireObject(label, obj, dottedPath) {
  const value = requireField(label, obj, dottedPath);
  if (value && (typeof value !== "object" || Array.isArray(value))) {
    errors.push(`${label}: "${dottedPath}" must be an object`);
  }
  return value;
}

function requirePlaceholder(label, obj, dottedPath) {
  const value = requireField(label, obj, dottedPath);
  if (typeof value === "string" && !(value.startsWith("{{") && value.endsWith("}}"))) {
    errors.push(`${label}: "${dottedPath}" must stay as a placeholder`);
  }
  return value;
}

function scanForSecrets(label, obj) {
  const serialized = JSON.stringify(obj);
  for (const pattern of secretPatterns) {
    if (pattern.test(serialized)) {
      errors.push(`${label}: possible secret detected by pattern ${pattern}`);
    }
  }
}

function validateLeadPayload(lead) {
  if (!lead) return;

  requireField("mock-lead-created", lead, "event");
  requireField("mock-lead-created", lead, "agency_id");
  requireField("mock-lead-created", lead, "client_id");
  requireField("mock-lead-created", lead, "lead_id");
  requireField("mock-lead-created", lead, "lead_received_at");
  requireField("mock-lead-created", lead, "lead.phone");
  requireField("mock-lead-created", lead, "routing.exotel_number");
  requireField("mock-lead-created", lead, "routing.elevenlabs_agent_id");
  requireField("mock-lead-created", lead, "call_trigger.call_triggered_at");

  const delay = requireField("mock-lead-created", lead, "call_trigger.call_trigger_delay_seconds");
  const slaStatus = requireField("mock-lead-created", lead, "call_trigger.sla_status");

  if (typeof delay !== "number") {
    errors.push("mock-lead-created: call_trigger_delay_seconds must be a number");
  }
  if (!validSlaStatuses.has(slaStatus)) {
    errors.push(`mock-lead-created: invalid sla_status "${slaStatus}"`);
  }
  if (typeof delay === "number" && delay > 10 && slaStatus !== "breached") {
    errors.push("mock-lead-created: delay > 10 seconds must set sla_status=breached");
  }
  if (typeof delay === "number" && delay <= 10 && slaStatus === "breached") {
    errors.push("mock-lead-created: delay <= 10 seconds should not be marked breached");
  }
}

function validateCallSummary(summary) {
  if (!summary) return;

  requireField("bot1-call-summary", summary, "agency_id");
  requireField("bot1-call-summary", summary, "client_id");
  requireField("bot1-call-summary", summary, "lead_id");
  requireField("bot1-call-summary", summary, "summary.phone");

  const disposition = requireField("bot1-call-summary", summary, "summary.disposition");
  const nextAction = requireField("bot1-call-summary", summary, "summary.next_action");
  const doNotContact = requireField("bot1-call-summary", summary, "summary.do_not_contact");

  if (!validDispositions.has(disposition)) {
    errors.push(`bot1-call-summary: invalid disposition "${disposition}"`);
  }
  if (!validNextActions.has(nextAction)) {
    errors.push(`bot1-call-summary: invalid next_action "${nextAction}"`);
  }
  if (doNotContact === true && (disposition !== "do_not_contact" || nextAction !== "mark_dnc")) {
    errors.push("bot1-call-summary: do_not_contact=true requires disposition=do_not_contact and next_action=mark_dnc");
  }
}

function validateCallTriggerPayload(trigger) {
  if (!trigger) return;

  requireField("bot1-call-trigger-payload", trigger, "lead_id");
  requireField("bot1-call-trigger-payload", trigger, "agency_id");
  requireField("bot1-call-trigger-payload", trigger, "client_id");
  requireField("bot1-call-trigger-payload", trigger, "caller_phone");
  requireField("bot1-call-trigger-payload", trigger, "client_brand_name");
  requirePlaceholder("bot1-call-trigger-payload", trigger, "bot_agent_id");
  requirePlaceholder("bot1-call-trigger-payload", trigger, "exotel_number");
  requireField("bot1-call-trigger-payload", trigger, "language_preference");
  requireField("bot1-call-trigger-payload", trigger, "lead_received_at");
  requireField("bot1-call-trigger-payload", trigger, "call_triggered_at");

  const delay = requireField("bot1-call-trigger-payload", trigger, "call_trigger_delay_seconds");
  const slaStatus = requireField("bot1-call-trigger-payload", trigger, "sla_status");

  if (realAgentIdPattern.test(trigger.bot_agent_id || "")) {
    errors.push("bot1-call-trigger-payload: bot_agent_id must not be a real agent ID");
  }
  if (typeof delay !== "number") {
    errors.push("bot1-call-trigger-payload: call_trigger_delay_seconds must be a number");
  }
  if (!validSlaStatuses.has(slaStatus)) {
    errors.push(`bot1-call-trigger-payload: invalid sla_status "${slaStatus}"`);
  }
  if (typeof delay === "number" && delay > 10 && slaStatus !== "breached") {
    errors.push("bot1-call-trigger-payload: delay > 10 seconds must set sla_status=breached");
  }
  if (typeof delay === "number" && delay <= 10 && slaStatus === "breached") {
    errors.push("bot1-call-trigger-payload: delay <= 10 seconds should not be marked breached");
  }
  scanForSecrets("bot1-call-trigger-payload", trigger);
}

function validateGhlPayload(ghl) {
  if (!ghl) return;

  requireField("ghl-contact-update-payload", ghl, "event");
  requireField("ghl-contact-update-payload", ghl, "provider");
  requireField("ghl-contact-update-payload", ghl, "agency_id");
  requireField("ghl-contact-update-payload", ghl, "client_id");
  requireField("ghl-contact-update-payload", ghl, "lead_id");
  requireObject("ghl-contact-update-payload", ghl, "contact");
  requireObject("ghl-contact-update-payload", ghl, "opportunity");
  requireField("ghl-contact-update-payload", ghl, "contact.phone");
  requireField("ghl-contact-update-payload", ghl, "opportunity.disposition");
  requireField("ghl-contact-update-payload", ghl, "opportunity.next_action");
}

function validateWabbPayload(wabb) {
  if (!wabb) return;

  requireField("wabb-whatsapp-trigger-payload", wabb, "event");
  requireField("wabb-whatsapp-trigger-payload", wabb, "provider");
  requireField("wabb-whatsapp-trigger-payload", wabb, "agency_id");
  requireField("wabb-whatsapp-trigger-payload", wabb, "client_id");
  requireField("wabb-whatsapp-trigger-payload", wabb, "lead_id");
  requireField("wabb-whatsapp-trigger-payload", wabb, "recipient");
  requireAny("wabb-whatsapp-trigger-payload", wabb, ["template_key", "template_id"], "message template");
  requireObject("wabb-whatsapp-trigger-payload", wabb, "variables");

  const dnc = get(wabb, "compliance.do_not_contact");
  if (dnc === true) {
    const templateKey = get(wabb, "template_key");
    if (templateKey && templateKey !== "dnc_acknowledgement") {
      errors.push("wabb-whatsapp-trigger-payload: do_not_contact=true should only use dnc_acknowledgement or suppress send");
    }
  }
}

const payloads = Object.fromEntries(Object.entries(files).map(([key, relPath]) => [key, readJson(key, relPath)]));

validateLeadPayload(payloads.lead);
validateCallTriggerPayload(payloads.trigger);
validateCallSummary(payloads.summary);
validateGhlPayload(payloads.ghl);
validateWabbPayload(payloads.wabb);

if (errors.length) {
  console.error("Mock payload validation failed:");
  for (const error of errors) console.error(`- ${error}`);
  process.exit(1);
}

console.log("Mock payload validation passed.");
console.log(`Checked ${Object.keys(files).length} files.`);
