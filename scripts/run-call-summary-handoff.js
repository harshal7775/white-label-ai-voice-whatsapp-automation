#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, findClientConfig, readJson } = require("./load-client-config");
const { maskPhone } = require("../integrations/exotel/exotel-call-adapter");

const INPUT_PATH = "examples/bot1-call-summary.json";
const OUTPUT_PATH = "examples/call-summary-handoff-result.json";

function required(name, value) {
  if (value === undefined || value === null || value === "") {
    throw new Error(`Missing required field: ${name}`);
  }
  return value;
}

function selectGhlStage(summary, clientConfig) {
  const stages = (clientConfig.crm && clientConfig.crm.stages) || {};
  const fallbackStage = stages.qualified || "{{ghl_stage_qualified}}";

  if (summary.do_not_contact || summary.disposition === "do_not_contact") {
    return stages.dnc || "{{ghl_stage_dnc}}";
  }
  if (summary.hot_lead) return stages.hot_lead || "{{ghl_stage_hot_lead}}";
  if (summary.disposition === "demo_booked") {
    return stages.callback_booked || "{{ghl_stage_callback_booked}}";
  }
  if (summary.disposition === "no_answer_retry") {
    return stages.no_answer_retry || "{{ghl_stage_no_answer_retry}}";
  }
  if (summary.disposition === "not_interested") {
    return stages.not_interested || "{{ghl_stage_not_interested}}";
  }
  if (summary.disposition === "follow_up_requested") {
    return stages.follow_up_required || "{{ghl_stage_follow_up_required}}";
  }

  return fallbackStage;
}

function selectWabbEvent(summary) {
  if (summary.do_not_contact || summary.disposition === "do_not_contact") {
    return {
      whatsapp_action: "blocked_dnc",
      wabb_payload: null
    };
  }
  if (summary.hot_lead) {
    return {
      whatsapp_action: "send",
      event: "hot_lead_followup",
      template_key: "hot_lead",
      template_id: "{{wabb_template_hot_lead}}"
    };
  }
  if (summary.disposition === "no_answer_retry") {
    return {
      whatsapp_action: "send",
      event: "missed_call_followup",
      template_key: "no_answer",
      template_id: "{{wabb_template_no_answer}}"
    };
  }
  if (summary.disposition === "demo_booked") {
    return {
      whatsapp_action: "send",
      event: "demo_confirmation",
      template_key: "callback_booked",
      template_id: "{{wabb_template_callback_booked}}"
    };
  }

  return {
    whatsapp_action: "send",
    event: "qualified_lead_followup",
    template_key: "qualified_lead",
    template_id: "{{wabb_template_qualified_lead}}"
  };
}

function validateCallSummary(callSummary) {
  const summary = required("summary", callSummary.summary);

  required("lead_id", callSummary.lead_id);
  required("agency_id", callSummary.agency_id);
  required("client_id", callSummary.client_id);
  required("summary.phone", summary.phone);
  required("summary.disposition", summary.disposition);
  required("summary.next_action", summary.next_action);

  return summary;
}

function buildGhlPayload(callSummary, summary, clientConfig) {
  const isDnc = summary.do_not_contact || summary.disposition === "do_not_contact";
  const nextAction = summary.hot_lead
    ? "human_handoff_required"
    : summary.next_action;

  return {
    event: "ghl_contact_opportunity_update",
    mode: "mock",
    provider: "ghl",
    location_id:
      (clientConfig.crm && clientConfig.crm.location_id) || "{{ghl_location_id}}",
    agency_id: callSummary.agency_id,
    client_id: callSummary.client_id,
    lead_id: callSummary.lead_id,
    contact: {
      name: summary.name,
      phone: summary.phone,
      email: summary.email,
      source: summary.current_lead_source || "{{lead_source}}",
      tags: [
        "bot1_called",
        summary.hot_lead ? "hot_lead" : "qualified_lead",
        isDnc ? "do_not_contact" : "whatsapp_followup_ready"
      ],
      custom_fields: {
        agency_name: callSummary.agency_name,
        client_name: callSummary.client_name,
        business_name: summary.business_name,
        business_type: summary.business_type,
        city_or_region: summary.city_or_region,
        service_interest: summary.service_interest,
        current_marketing_status: summary.current_marketing_status,
        current_lead_source: summary.current_lead_source,
        lead_handling_process: summary.lead_handling_process,
        pain_points: summary.pain_points,
        monthly_lead_volume: summary.monthly_lead_volume,
        urgency: summary.urgency,
        decision_maker_status: summary.decision_maker_status,
        preferred_follow_up_channel: summary.preferred_follow_up_channel,
        booked_meeting_datetime: summary.booked_meeting_datetime,
        callback_datetime: summary.callback_datetime,
        language_preference: summary.language_preference,
        objections_raised: summary.objections_raised,
        bot1_summary: summary.bot1_summary,
        do_not_contact: Boolean(isDnc)
      }
    },
    opportunity: {
      pipeline_id:
        (clientConfig.crm && clientConfig.crm.pipeline_id) || "{{ghl_pipeline_id}}",
      stage_id: selectGhlStage(summary, clientConfig),
      owner_user_id:
        (clientConfig.crm && clientConfig.crm.owner_user_id) ||
        "{{ghl_owner_user_id}}",
      status: isDnc || summary.disposition === "not_interested" ? "closed" : "open",
      disposition: summary.disposition,
      next_action: nextAction,
      hot_lead: Boolean(summary.hot_lead),
      human_handoff_required:
        Boolean(summary.hot_lead) || Boolean(summary.human_handoff_required),
      callback_datetime: summary.callback_datetime,
      booked_meeting_datetime: summary.booked_meeting_datetime
    }
  };
}

function buildWabbPayload(callSummary, summary, clientConfig) {
  const selected = selectWabbEvent(summary);
  if (selected.whatsapp_action === "blocked_dnc") {
    return {
      whatsapp_action: "blocked_dnc",
      wabb_payload: null
    };
  }

  return {
    whatsapp_action: "send",
    wabb_payload: {
      event: selected.event,
      mode: "mock",
      provider: "wabb",
      agency_id: callSummary.agency_id,
      client_id: callSummary.client_id,
      lead_id: callSummary.lead_id,
      sender:
        (clientConfig.whatsapp && clientConfig.whatsapp.sender) || "{{wabb_sender}}",
      recipient: summary.phone,
      template_key: selected.template_key,
      template_id: selected.template_id,
      language: summary.language_preference,
      variables: {
        name: summary.name,
        agency_name: callSummary.agency_name,
        client_name: callSummary.client_name,
        service_name: summary.service_interest,
        city: summary.city_or_region,
        phone: summary.phone,
        website: clientConfig.website || "{{website}}",
        whatsapp_link: clientConfig.whatsapp_link || "{{whatsapp_link}}",
        callback_datetime: summary.callback_datetime,
        booked_meeting_datetime: summary.booked_meeting_datetime
      },
      compliance: {
        do_not_contact: false,
        requires_opt_in: true
      }
    }
  };
}

function buildHandoffResult(callSummary, clientConfig) {
  const summary = validateCallSummary(callSummary);
  const ghlPayload = buildGhlPayload(callSummary, summary, clientConfig);
  const whatsapp = buildWabbPayload(callSummary, summary, clientConfig);

  return {
    event: "call_summary_handoff_result",
    mode: "mock",
    no_live_ghl_call: true,
    no_live_wabb_call: true,
    lead_id: callSummary.lead_id,
    agency_id: callSummary.agency_id,
    client_id: callSummary.client_id,
    disposition: summary.disposition,
    next_action: ghlPayload.opportunity.next_action,
    hot_lead: Boolean(summary.hot_lead),
    do_not_contact: Boolean(summary.do_not_contact),
    whatsapp_action: whatsapp.whatsapp_action,
    ghl_payload: ghlPayload,
    wabb_payload: whatsapp.wabb_payload
  };
}

function main() {
  const callSummary = readJson(path.join(ROOT, INPUT_PATH));
  const { config } = findClientConfig(callSummary.agency_id, callSummary.client_id);
  const result = buildHandoffResult(callSummary, config);

  fs.writeFileSync(
    path.join(ROOT, OUTPUT_PATH),
    `${JSON.stringify(result, null, 2)}\n`
  );

  console.log(`lead_id: ${result.lead_id}`);
  console.log(`client_id: ${result.client_id}`);
  console.log(`phone: ${maskPhone(result.ghl_payload.contact.phone)}`);
  console.log(`disposition: ${result.disposition}`);
  console.log(`next_action: ${result.next_action}`);
  console.log(`whatsapp_action: ${result.whatsapp_action}`);
  console.log(`output_file: ${OUTPUT_PATH}`);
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
  buildHandoffResult,
  buildGhlPayload,
  buildWabbPayload,
  selectWabbEvent
};
