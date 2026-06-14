#!/usr/bin/env node

const assert = require("assert");
const path = require("path");
const { readJson } = require("./load-client-config");
const {
  buildHandoffResult,
  normalizeCallSummaryPayload
} = require("./run-call-summary-handoff");
const { buildLiveRequests } = require("../integrations/ghl/ghl-live-adapter");
const { processPostCallSummary } = require("../server/ghl-post-call-sync");

const mapping = readJson(
  path.join(
    process.cwd(),
    "clients/ranchi-digital-marketing-agency/ghl-live-mapping.json"
  )
);

function buildRawPayload(overrides = {}) {
  return {
    lead_id: "lead-123",
    agency_id: "agency-123",
    agency_name: "YLO",
    client_id: "ranchi-digital-marketing-agency",
    client_name: "Ranchi Digital Marketing Agency",
    name: "Harshal",
    phone: "+919999999999",
    current_state: "call_summary",
    disposition_candidate: "qualified_callback_scheduled",
    captured_fields: {
      enquiry_confirmed: true,
      business_category: "interior",
      city_or_area: "Pune",
      current_lead_process: "manual",
      pain_points: ["leads", "follow_up"],
      service_interest: ["ads", "automation"],
      urgency_timeline: "this_week",
      decision_maker_status: "decision_maker",
      callback_time: "Kal 12 baje",
      lead_language: "hinglish"
    },
    bot1_handoff: {
      source_bot: "bot1_lead_qualification",
      handoff_version: "v1",
      lead_profile: {
        business_category: "interior",
        city: "Pune",
        lead_source: "manual",
        pain: ["leads", "follow_up"],
        service_interest: ["ads", "automation"],
        timeline: "this_week",
        decision_maker: "decision_maker",
        callback_time: "Kal 12 baje"
      },
      qualification: {
        call_outcome: "qualified_callback_scheduled",
        lead_temperature: "warm",
        next_action: "human_callback"
      },
      bot2_ready: true
    },
    ...overrides
  };
}

async function testQualifiedCallbackMapping() {
  const normalized = normalizeCallSummaryPayload(buildRawPayload());
  assert.strictEqual(normalized.summary.business_type, "interior");
  assert.strictEqual(normalized.summary.city_or_region, "Pune");
  assert.strictEqual(normalized.summary.current_lead_source, "manual");
  assert.strictEqual(normalized.summary.lead_handling_process, "manual");
  assert.strictEqual(normalized.summary.service_interest, "ads, automation");
  assert.strictEqual(normalized.summary.urgency, "this_week");
  assert.strictEqual(normalized.summary.decision_maker_status, "decision_maker");
  assert.strictEqual(normalized.summary.callback_datetime, "Kal 12 baje");
  assert.strictEqual(normalized.summary.disposition, "follow_up_requested");
  assert.strictEqual(normalized.summary.next_action, "human_callback");
  assert.ok(
    normalized.summary.bot1_summary.includes("Lead temperature=warm"),
    normalized.summary.bot1_summary
  );
  assert.deepStrictEqual(
    normalized.metadata.bot1_handoff.qualification,
    buildRawPayload().bot1_handoff.qualification
  );

  const handoffResult = buildHandoffResult(normalized, {
    crm: {
      location_id: "loc-1",
      pipeline_id: "pipe-1",
      owner_user_id: "owner-1",
      stages: {
        qualified: "stage-qualified",
        follow_up_required: "stage-follow-up",
        not_interested: "stage-not-interested",
        dnc: "stage-dnc",
        hot_lead: "stage-hot",
        callback_booked: "stage-callback",
        no_answer_retry: "stage-retry"
      }
    },
    whatsapp: {
      sender: "whatsapp-sender"
    }
  });

  assert.strictEqual(handoffResult.disposition, "follow_up_requested");
  assert.strictEqual(handoffResult.next_action, "human_callback");

  const liveRequests = buildLiveRequests(normalized, mapping);
  assert.strictEqual(
    liveRequests.opportunity_upsert_template.body_preview.pipelineStageId,
    mapping.pipeline.bot1_stage_mapping["Follow-up requested"]
  );
}

async function testNotInterestedMapping() {
  const rawPayload = buildRawPayload({
    current_state: "completed",
    disposition_candidate: "qualification_in_progress",
    captured_fields: {
      enquiry_confirmed: true,
      business_category: "",
      city_or_area: "",
      current_lead_process: "",
      pain_points: [],
      service_interest: [],
      urgency_timeline: "",
      decision_maker_status: "",
      callback_time: "",
      lead_language: "hinglish",
      disposition: "not_interested"
    },
    bot1_handoff: {
      source_bot: "bot1_lead_qualification",
      handoff_version: "v1",
      lead_profile: {
        business_category: "",
        city: "",
        lead_source: "",
        pain: [],
        service_interest: [],
        timeline: "",
        decision_maker: "",
        callback_time: ""
      },
      qualification: {
        call_outcome: "not_interested",
        lead_temperature: "cold",
        next_action: "close"
      },
      bot2_ready: false
    }
  });

  const normalized = normalizeCallSummaryPayload(rawPayload);
  assert.strictEqual(normalized.summary.disposition, "not_interested");
  assert.strictEqual(normalized.summary.next_action, "close_nurture_optional");
  assert.ok(
    normalized.summary.bot1_summary.includes("Disposition=not_interested"),
    normalized.summary.bot1_summary
  );
}

async function testPostCallSyncAcceptsRawBot1Payload() {
  const previousConfigPath = process.env.CLIENT_CONFIG_PATH;
  delete process.env.GHL_LIVE_MODE;
  process.env.CLIENT_CONFIG_PATH =
    "clients/ranchi-digital-marketing-agency/client-config.json.example";
  try {
    const response = await processPostCallSummary(buildRawPayload());
    assert.strictEqual(response.mode, "dry_run");
    assert.strictEqual(response.disposition, "follow_up_requested");
    assert.strictEqual(
      response.stage_id,
      mapping.pipeline.bot1_stage_mapping["Follow-up requested"]
    );
    assert.strictEqual(response.wabb_action, "send");
    assert.ok(response.contact_custom_fields > 0);
  } finally {
    if (previousConfigPath === undefined) delete process.env.CLIENT_CONFIG_PATH;
    else process.env.CLIENT_CONFIG_PATH = previousConfigPath;
  }
}

async function main() {
  await testQualifiedCallbackMapping();
  await testNotInterestedMapping();
  await testPostCallSyncAcceptsRawBot1Payload();
  console.log("Bot1 GHL summary mapper tests passed.");
}

if (require.main === module) {
  main().catch((error) => {
    console.error(error);
    process.exit(1);
  });
}
