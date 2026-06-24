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

function firstNonBlank(...values) {
  for (const value of values) {
    if (value === undefined || value === null) continue;
    if (Array.isArray(value)) {
      if (value.length > 0) return value;
      continue;
    }
    const text = String(value).trim();
    if (text) return text;
  }
  return "";
}

function asList(value) {
  if (Array.isArray(value)) {
    return value
      .map((item) => String(item || "").trim())
      .filter(Boolean);
  }
  const text = String(value || "").trim();
  return text ? [text] : [];
}

function asCsv(value) {
  return asList(value).join(", ");
}

function normalizeBot1Disposition(rawDisposition) {
  const value = String(rawDisposition || "").trim();
  const mapping = {
    not_interested: "not_interested",
    do_not_contact: "do_not_contact",
    wrong_number: "wrong_number",
    callback_requested: "follow_up_requested",
    qualified_callback_scheduled: "follow_up_requested",
    qualified_lead: "interested",
    qualified_follow_up: "interested",
    qualification_in_progress: "bot1_contacted"
  };
  return mapping[value] || value || "bot1_contacted";
}

function normalizeBot1NextAction(rawNextAction, normalizedDisposition) {
  const value = String(rawNextAction || "").trim();
  const mapping = {
    human_callback: "human_callback",
    close: "close_nurture_optional",
    continue_qualification: "human_callback",
    mark_dnc: "mark_dnc"
  };
  if (mapping[value]) return mapping[value];
  if (normalizedDisposition === "not_interested") return "close_nurture_optional";
  if (normalizedDisposition === "do_not_contact") return "mark_dnc";
  if (["follow_up_requested", "interested"].includes(normalizedDisposition)) {
    return "human_callback";
  }
  return "save_summary";
}

function buildDeterministicBot1Summary(summary, details = {}) {
  const parts = [];
  const orderedFields = [
    ["Business", summary.business_type],
    ["City", summary.city_or_region],
    ["Lead source", summary.current_lead_source],
    ["Handling", summary.lead_handling_process],
    ["Service", summary.service_interest],
    ["Urgency", summary.urgency],
    ["Decision maker", summary.decision_maker_status],
    ["Callback", summary.callback_datetime],
    ["Disposition", summary.disposition],
    ["Next action", summary.next_action],
    ["Lead temperature", details.lead_temperature]
  ];

  for (const [label, value] of orderedFields) {
    const text = String(value || "").trim();
    if (text) parts.push(`${label}=${text}`);
  }

  return parts.join(" | ");
}

function normalizeCallSummaryPayload(callSummary = {}) {
  if (callSummary.summary && typeof callSummary.summary === "object") {
    return callSummary;
  }

  const captured = callSummary.captured_fields || {};
  const handoff = callSummary.bot1_handoff || {};
  const leadProfile = handoff.lead_profile || {};
  const qualification = handoff.qualification || {};
  const metadata = callSummary.metadata && typeof callSummary.metadata === "object"
    ? { ...callSummary.metadata }
    : {};

  const rawDisposition = firstNonBlank(
    captured.disposition,
    qualification.call_outcome,
    callSummary.disposition_candidate
  );
  const normalizedDisposition = normalizeBot1Disposition(rawDisposition);
  const normalizedNextAction = normalizeBot1NextAction(
    qualification.next_action,
    normalizedDisposition
  );
  const leadTemperature = String(qualification.lead_temperature || "").trim();
  const businessType = firstNonBlank(
    captured.business_category,
    leadProfile.business_category
  );
  const cityOrRegion = firstNonBlank(captured.city_or_area, leadProfile.city);
  const currentLeadProcess = firstNonBlank(
    captured.current_lead_process,
    leadProfile.lead_source
  );
  const serviceInterest = asCsv(
    asList(captured.service_interest).length
      ? captured.service_interest
      : leadProfile.service_interest
  );
  const urgency = firstNonBlank(
    captured.urgency_timeline,
    leadProfile.timeline
  );
  const decisionMakerStatus = firstNonBlank(
    captured.decision_maker_status,
    leadProfile.decision_maker
  );
  const callbackDatetime = firstNonBlank(
    captured.callback_time,
    leadProfile.callback_time
  );
  const painPoints = asList(
    asList(captured.pain_points).length ? captured.pain_points : leadProfile.pain
  );
  const phone = firstNonBlank(
    callSummary.phone,
    callSummary.caller_number,
    callSummary.from_number,
    metadata.phone,
    metadata.caller_number
  );

  const summary = {
    name: firstNonBlank(callSummary.name, metadata.name),
    phone,
    email: firstNonBlank(callSummary.email, metadata.email),
    business_name: firstNonBlank(callSummary.business_name, metadata.business_name),
    business_type: businessType,
    city_or_region: cityOrRegion,
    target_market: firstNonBlank(callSummary.target_market, cityOrRegion),
    service_interest: serviceInterest,
    current_marketing_status: currentLeadProcess,
    current_lead_source: currentLeadProcess,
    lead_handling_process: currentLeadProcess,
    pain_points: painPoints,
    monthly_lead_volume: firstNonBlank(callSummary.monthly_lead_volume, metadata.monthly_lead_volume),
    urgency,
    decision_maker_status: decisionMakerStatus,
    preferred_follow_up_channel: callbackDatetime || normalizedNextAction === "human_callback" ? "call" : "whatsapp",
    booked_meeting_datetime: firstNonBlank(callSummary.booked_meeting_datetime, metadata.booked_meeting_datetime),
    callback_datetime: callbackDatetime,
    language_preference: firstNonBlank(
      captured.lead_language,
      callSummary.language_preference,
      metadata.language_preference
    ),
    objections_raised: [],
    bot1_summary: "",
    disposition: normalizedDisposition,
    next_action: normalizedNextAction,
    human_handoff_required: normalizedNextAction === "human_callback",
    hot_lead: leadTemperature === "hot",
    do_not_contact: normalizedDisposition === "do_not_contact",
    bot2_ready: Boolean(handoff.bot2_ready)
  };

  summary.bot1_summary = buildDeterministicBot1Summary(summary, {
    lead_temperature: leadTemperature
  });

  return {
    ...callSummary,
    summary,
    metadata: {
      ...metadata,
      mapper_version: "bot1_live_to_summary_v1",
      raw_bot1_disposition: rawDisposition || "",
      raw_bot1_next_action: String(qualification.next_action || "").trim(),
      lead_temperature: leadTemperature,
      bot1_handoff: handoff,
      captured_fields: captured,
      current_state: callSummary.current_state || "",
      disposition_candidate: callSummary.disposition_candidate || ""
    }
  };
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

function selectWabbEvent(summary, clientConfig = {}) {
  const whatsapp = clientConfig.whatsapp || {};
  const templates =
    whatsapp.templates || {};
  const selected = (event, templateKey, fallback) => ({
    whatsapp_action: "send",
    event,
    template_key: templateKey,
    template_id: templates[templateKey] || fallback
  });

  if (summary.do_not_contact || summary.disposition === "do_not_contact") {
    if (whatsapp.send_dnc_acknowledgement === true) {
      return selected(
        "dnc_acknowledgement",
        "dnc_acknowledgement",
        "{{wabb_template_dnc_acknowledgement}}"
      );
    }
    return {
      whatsapp_action: "blocked_dnc",
      wabb_payload: null
    };
  }
  if (summary.disposition === "not_interested") {
    if (whatsapp.send_not_interested_message === true) {
      return selected(
        "not_interested_followup",
        "not_interested",
        "{{wabb_template_not_interested}}"
      );
    }
    return {
      whatsapp_action: "suppressed_not_interested",
      wabb_payload: null
    };
  }
  if (summary.hot_lead) {
    return selected(
      "hot_lead_followup",
      "hot_lead",
      "{{wabb_template_hot_lead}}"
    );
  }
  if (summary.disposition === "no_answer_retry") {
    return selected(
      "missed_call_followup",
      "no_answer",
      "{{wabb_template_no_answer}}"
    );
  }
  if (summary.disposition === "demo_booked") {
    return selected(
      "demo_confirmation",
      "callback_booked",
      "{{wabb_template_callback_booked}}"
    );
  }
  if (summary.disposition === "follow_up_requested") {
    return selected(
      "retry_followup",
      "retry_followup",
      "{{wabb_template_retry_followup}}"
    );
  }

  return selected(
    "call_completed_followup",
    "qualified_lead",
    "{{wabb_template_qualified_lead}}"
  );
}

function validateCallSummary(callSummary) {
  const normalizedCallSummary = normalizeCallSummaryPayload(callSummary);
  const summary = required("summary", normalizedCallSummary.summary);

  required("lead_id", normalizedCallSummary.lead_id);
  required("agency_id", normalizedCallSummary.agency_id);
  required("client_id", normalizedCallSummary.client_id);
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
        call_outcome: summary.disposition,
        next_action: nextAction,
        callback_time: summary.callback_datetime,
        bot2_ready: Boolean(summary.bot2_ready),
        handoff_status: summary.bot2_ready ? "ready" : "not_ready",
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
    },
    handoff: {
      bot2_ready: Boolean(summary.bot2_ready),
      status: summary.bot2_ready ? "ready" : "not_ready",
      owner_or_team_alert:
        Boolean(summary.hot_lead) || Boolean(summary.human_handoff_required)
    },
    call_summary: summary.bot1_summary
  };
}

function buildWabbPayload(callSummary, summary, clientConfig) {
  const selected = selectWabbEvent(summary, clientConfig);
  if (selected.whatsapp_action !== "send") {
    return {
      whatsapp_action: selected.whatsapp_action,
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
      call_status:
        (callSummary.call && callSummary.call.status) ||
        callSummary.call_status ||
        "completed",
      call_outcome: summary.disposition,
      call_summary: summary.bot1_summary,
      next_action: summary.next_action,
      callback_time: summary.callback_datetime,
      owner_or_team_alert:
        Boolean(summary.hot_lead) || Boolean(summary.human_handoff_required),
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
        do_not_contact:
          summary.do_not_contact || summary.disposition === "do_not_contact",
        requires_opt_in: true
      }
    }
  };
}

function buildHandoffResult(callSummary, clientConfig) {
  const normalizedCallSummary = normalizeCallSummaryPayload(callSummary);
  const summary = validateCallSummary(normalizedCallSummary);
  const ghlPayload = buildGhlPayload(normalizedCallSummary, summary, clientConfig);
  const whatsapp = buildWabbPayload(normalizedCallSummary, summary, clientConfig);

  return {
    event: "call_summary_handoff_result",
    mode: "mock",
    no_live_ghl_call: true,
    no_live_wabb_call: true,
    lead_id: normalizedCallSummary.lead_id,
    agency_id: normalizedCallSummary.agency_id,
    client_id: normalizedCallSummary.client_id,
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
  const callSummary = normalizeCallSummaryPayload(readJson(path.join(ROOT, INPUT_PATH)));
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
  selectWabbEvent,
  normalizeCallSummaryPayload
};
