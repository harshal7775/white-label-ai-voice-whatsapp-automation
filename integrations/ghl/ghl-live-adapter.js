#!/usr/bin/env node

const fs = require("fs");
const https = require("https");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("../../scripts/load-client-config");
const {
  buildHandoffResult,
  normalizeCallSummaryPayload
} = require("../../scripts/run-call-summary-handoff");
const { maskPhone } = require("../exotel/exotel-call-adapter");

const SUMMARY_PATH = "examples/bot1-call-summary.json";
const MAPPING_PATH =
  process.env.GHL_MAPPING_PATH ||
  "clients/ranchi-digital-marketing-agency/ghl-live-mapping.json";
const API_BASE = "https://services.leadconnectorhq.com";
const API_VERSION = "2023-02-21";

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
}

function readToken() {
  if (process.env.GHL_PRIVATE_INTEGRATION_TOKEN) {
    return process.env.GHL_PRIVATE_INTEGRATION_TOKEN.trim();
  }
  if (process.env.GHL_TOKEN_FILE) {
    return fs.readFileSync(process.env.GHL_TOKEN_FILE, "utf8").trim();
  }
  throw new Error(
    "Missing GHL token. Set GHL_PRIVATE_INTEGRATION_TOKEN or GHL_TOKEN_FILE."
  );
}

function asText(value) {
  if (value === undefined || value === null) return "";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function field(mapping, name, value) {
  const meta = mapping.custom_fields[name];
  if (!meta) throw new Error(`Missing GHL custom field mapping: ${name}`);
  return {
    id: meta.id,
    key: meta.fieldKey,
    field_value: asText(value)
  };
}

function selectStageId(disposition, summary, mapping) {
  const stages = mapping.pipeline.bot1_stage_mapping;
  if (summary.do_not_contact || disposition === "do_not_contact") {
    return stages["Do not contact"];
  }
  if (summary.hot_lead || disposition === "hot_lead_detected") {
    return stages.Interested;
  }

  const stageByDisposition = {
    bot1_contacted: "Bot 1 contacted",
    interested: "Interested",
    human_handoff_required: "Interested",
    demo_booked: "Demo/consultation booked",
    follow_up_requested: "Follow-up requested",
    no_answer_retry: "No answer / retry",
    not_interested: "Not interested",
    wrong_number: "Wrong number / invalid lead"
  };

  const stageName = stageByDisposition[disposition] || "Bot 1 contacted";
  return stages[stageName];
}

function selectTags(summary, mapping) {
  const tags = ["marketing_lead", "bot1_contacted"];
  if (summary.hot_lead) tags.push("hot_lead", "human_handoff_required");
  if (summary.disposition === "interested") tags.push("interested", "qualified_lead");
  if (summary.disposition === "demo_booked") tags.push("demo_booked");
  if (summary.disposition === "follow_up_requested") tags.push("follow_up_requested");
  if (summary.disposition === "no_answer_retry") tags.push("no_answer_retry");
  if (summary.disposition === "not_interested") tags.push("not_interested");
  if (summary.disposition === "wrong_number") tags.push("wrong_number");
  if (summary.do_not_contact || summary.disposition === "do_not_contact") {
    tags.push("dnc");
  }

  return [...new Set(tags)].filter((name) => mapping.tags[name]);
}

function buildContactUpsertBody(callSummary, summary, mapping) {
  const locationId = required("location.id", mapping.location.id);
  const phone = required("summary.phone", summary.phone);

  return {
    locationId,
    name: summary.name || callSummary.lead_name || "",
    email: summary.email || undefined,
    phone,
    source: summary.current_lead_source || "Bot 1 outbound",
    tags: selectTags(summary, mapping),
    customFields: [
      field(mapping, "lead_source", summary.current_lead_source),
      field(mapping, "campaign_name", callSummary.campaign_name),
      field(mapping, "ad_set_or_form_source", callSummary.lead_form_name),
      field(mapping, "service_interest", summary.service_interest),
      field(mapping, "business_type_industry", summary.business_type),
      field(mapping, "city_region", summary.city_or_region),
      field(mapping, "language_preference", summary.language_preference),
      field(mapping, "decision_maker_status", summary.decision_maker_status),
      field(mapping, "monthly_lead_volume", summary.monthly_lead_volume),
      field(
        mapping,
        "current_ad_status_or_marketing_setup",
        summary.current_marketing_status
      ),
      field(mapping, "pain_points", summary.pain_points),
      field(mapping, "urgency_start_timeline", summary.urgency),
      field(
        mapping,
        "preferred_follow_up_channel",
        summary.preferred_follow_up_channel
      ),
      field(mapping, "booked_meeting_datetime", summary.booked_meeting_datetime),
      field(mapping, "assigned_salesperson_owner", callSummary.assigned_owner),
      field(mapping, "bot1_call_disposition", summary.disposition),
      field(mapping, "bot1_summary", summary.bot1_summary),
      field(mapping, "objections_raised", summary.objections_raised),
      field(mapping, "next_action_date", summary.next_action_date),
      field(mapping, "do_not_contact", Boolean(summary.do_not_contact)),
      field(mapping, "call_triggered_at", callSummary.call_triggered_at),
      field(mapping, "lead_received_at", callSummary.lead_received_at),
      field(
        mapping,
        "call_trigger_delay_seconds",
        callSummary.call_trigger_delay_seconds
      ),
      field(mapping, "sla_status", callSummary.sla_status)
    ]
  };
}

function buildOpportunityUpsertBody(contactId, callSummary, summary, mapping) {
  const stageId = required(
    `stage for disposition ${summary.disposition}`,
    selectStageId(summary.disposition, summary, mapping)
  );
  const businessName = summary.business_name || summary.name || "Bot 1 Lead";
  const service = summary.service_interest || "marketing";

  return {
    locationId: required("location.id", mapping.location.id),
    contactId: required("contactId", contactId),
    pipelineId: required("pipeline.id", mapping.pipeline.id),
    pipelineStageId: stageId,
    name: `${businessName} - ${service}`,
    status:
      summary.do_not_contact ||
      ["not_interested", "wrong_number", "do_not_contact"].includes(summary.disposition)
        ? "lost"
        : "open",
    source: summary.current_lead_source || "Bot 1 outbound",
    monetaryValue: 0,
    customFields: [
      field(mapping, "bot1_call_disposition", summary.disposition),
      field(mapping, "bot1_summary", summary.bot1_summary),
      field(mapping, "service_interest", summary.service_interest),
      field(mapping, "business_type_industry", summary.business_type),
      field(mapping, "pain_points", summary.pain_points),
      field(mapping, "urgency_start_timeline", summary.urgency),
      field(mapping, "preferred_follow_up_channel", summary.preferred_follow_up_channel),
      field(mapping, "booked_meeting_datetime", summary.booked_meeting_datetime),
      field(mapping, "do_not_contact", Boolean(summary.do_not_contact))
    ]
  };
}

function buildNoteBody(callSummary, summary) {
  const lines = [
    "Bot 1 Call Summary",
    "",
    `Lead ID: ${callSummary.lead_id || ""}`,
    `Disposition: ${summary.disposition || ""}`,
    `Next action: ${summary.next_action || ""}`,
    `Business: ${summary.business_name || summary.business_type || ""}`,
    `City/Market: ${summary.city_or_region || ""}`,
    `Service interest: ${summary.service_interest || ""}`,
    `Current setup: ${summary.current_marketing_status || summary.current_lead_source || ""}`,
    `Pain points: ${asText(summary.pain_points)}`,
    `Urgency: ${summary.urgency || ""}`,
    `Decision maker: ${summary.decision_maker_status || ""}`,
    `Follow-up channel: ${summary.preferred_follow_up_channel || ""}`,
    `Booked meeting: ${summary.booked_meeting_datetime || ""}`,
    `Callback time: ${summary.callback_datetime || ""}`,
    `Language: ${summary.language_preference || ""}`,
    `SLA: ${callSummary.sla_status || ""} (${callSummary.call_trigger_delay_seconds || ""}s)`,
    "",
    summary.bot1_summary || ""
  ];

  return {
    userId: process.env.GHL_NOTE_USER_ID || process.env.GHL_OWNER_ID || "",
    title: "Bot 1 Call Summary",
    body: lines.join("\n"),
    color: "#2563EB",
    pinned: false
  };
}

function requestJson(method, endpoint, token, body) {
  const payload = body ? JSON.stringify(body) : "";
  const url = new URL(endpoint, API_BASE);

  return new Promise((resolve, reject) => {
    const req = https.request(
      {
        method,
        hostname: url.hostname,
        path: `${url.pathname}${url.search}`,
        headers: {
          Authorization: `Bearer ${token}`,
          Version: API_VERSION,
          Accept: "application/json",
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(payload)
        }
      },
      (res) => {
        let data = "";
        res.on("data", (chunk) => {
          data += chunk;
        });
        res.on("end", () => {
          let parsed = {};
          if (data) {
            try {
              parsed = JSON.parse(data);
            } catch {
              parsed = { raw: data };
            }
          }
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(parsed);
          } else {
            reject(
              new Error(
                `GHL ${method} ${endpoint} failed with HTTP ${res.statusCode}`
              )
            );
          }
        });
      }
    );
    req.setTimeout(Number(process.env.GHL_TIMEOUT_MS || 10000), () => {
      req.destroy(new Error("GHL request timed out"));
    });
    req.on("error", reject);
    if (payload) req.write(payload);
    req.end();
  });
}

function buildLiveRequests(callSummary, mapping) {
  callSummary = normalizeCallSummaryPayload(callSummary);
  const summary = required("summary", callSummary.summary);
  const contactUpsertBody = buildContactUpsertBody(callSummary, summary, mapping);

  return {
    contact_upsert: {
      method: "POST",
      endpoint: "/contacts/upsert",
      body: contactUpsertBody
    },
    opportunity_upsert_template: {
      method: "POST",
      endpoint: "/opportunities/upsert",
      body_requires_contact_id: true,
      body_preview: buildOpportunityUpsertBody(
        "{{contact_id_from_contact_upsert}}",
        callSummary,
        summary,
        mapping
      )
    },
    note_template: {
      method: "POST",
      endpoint: "/contacts/{{contact_id_from_contact_upsert}}/notes",
      body_requires_contact_id: true,
      body_preview: {
        ...buildNoteBody(callSummary, summary),
        userId: buildNoteBody(callSummary, summary).userId || "{{ghl_note_user_id}}"
      }
    }
  };
}

async function executeLive(callSummary, mapping) {
  callSummary = normalizeCallSummaryPayload(callSummary);
  if (process.env.GHL_LIVE_MODE !== "true") {
    throw new Error("Refusing live GHL writes unless GHL_LIVE_MODE=true.");
  }
  const token = readToken();
  const summary = required("summary", callSummary.summary);
  const contactBody = buildContactUpsertBody(callSummary, summary, mapping);
  const contactResult = await requestJson("POST", "/contacts/upsert", token, contactBody);
  const contactId = required(
    "contact.id",
    contactResult.contact && contactResult.contact.id
  );
  const opportunityBody = buildOpportunityUpsertBody(
    contactId,
    callSummary,
    summary,
    mapping
  );
  const opportunityResult = await requestJson(
    "POST",
    "/opportunities/upsert",
    token,
    opportunityBody
  );
  let noteResult = null;
  let noteSkippedReason = "";
  const noteBody = buildNoteBody(callSummary, summary);
  if (noteBody.userId) {
    noteResult = await requestJson(
      "POST",
      `/contacts/${contactId}/notes`,
      token,
      noteBody
    );
  } else {
    noteSkippedReason = "missing GHL_NOTE_USER_ID or GHL_OWNER_ID";
  }

  return {
    contact_id: contactId,
    opportunity_id:
      opportunityResult.opportunity && opportunityResult.opportunity.id,
    note_id: noteResult && noteResult.note && noteResult.note.id,
    note_skipped_reason: noteSkippedReason,
    contact_result: contactResult,
    opportunity_result: opportunityResult
  };
}

async function main() {
  const execute = process.argv.includes("--execute");
  const summaryArgIndex = process.argv.indexOf("--summary");
  const summaryPath =
    summaryArgIndex >= 0 && process.argv[summaryArgIndex + 1]
      ? process.argv[summaryArgIndex + 1]
      : SUMMARY_PATH;
  const callSummary = normalizeCallSummaryPayload(readJson(path.join(ROOT, summaryPath)));
  const mapping = readJson(path.join(ROOT, MAPPING_PATH));
  const { config } = findClientConfig(callSummary.agency_id, callSummary.client_id);
  const handoff = buildHandoffResult(callSummary, config);
  const requests = buildLiveRequests(callSummary, mapping);

  if (!execute) {
    console.log("GHL live adapter dry run only. No live GHL writes made.");
    console.log(`lead_id: ${callSummary.lead_id}`);
    console.log(`client_id: ${callSummary.client_id}`);
    console.log(`phone: ${maskPhone(callSummary.summary.phone)}`);
    console.log(`disposition: ${callSummary.summary.disposition}`);
    console.log(`stage_id: ${requests.opportunity_upsert_template.body_preview.pipelineStageId}`);
    console.log(`contact_custom_fields: ${requests.contact_upsert.body.customFields.length}`);
    console.log(`tags: ${requests.contact_upsert.body.tags.join(", ")}`);
    console.log(
      `note_ready: ${Boolean(requests.note_template.body_preview.body)}`
    );
    console.log(
      `note_user_id_present: ${Boolean(buildNoteBody(callSummary, callSummary.summary).userId)}`
    );
    return;
  }

  const result = await executeLive(callSummary, mapping);
  console.log(`contact_id: ${result.contact_id}`);
  console.log(`opportunity_id: ${result.opportunity_id || ""}`);
  console.log(`note_id: ${result.note_id || ""}`);
  if (result.note_skipped_reason) {
    console.log(`note_skipped_reason: ${result.note_skipped_reason}`);
  }
  console.log(`handoff_next_action: ${handoff.next_action}`);
}

if (require.main === module) {
  main().catch((error) => {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  });
}

module.exports = {
  buildLiveRequests,
  buildContactUpsertBody,
  buildOpportunityUpsertBody,
  buildNoteBody,
  selectStageId,
  selectTags,
  executeLive
};
