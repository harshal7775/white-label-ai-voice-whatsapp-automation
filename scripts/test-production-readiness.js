#!/usr/bin/env node

const assert = require("assert");
const path = require("path");
const {
  LeadDedupeStore,
  normalizeLeadPayload,
  normalizePhone,
  validateLeadEvent
} = require("../server/lead-intake");
const {
  handleLeadCreated,
  requestHandler: leadRequestHandler
} = require("../server/ghl-lead-webhook");
const {
  normalizeExotelStatusPayload,
  requestHandler: statusRequestHandler
} = require("../server/exotel-call-status-webhook");
const {
  requestHandler: postCallRequestHandler
} = require("../server/ghl-post-call-sync");
const {
  buildGhlPayload,
  buildWabbPayload
} = require("./run-call-summary-handoff");
const { validateEnvironment } = require("./validate-production-env");

function clientConfig() {
  return {
    website: "https://example.com",
    whatsapp_link: "https://wa.me/910000000000",
    crm: {
      location_id: "loc",
      pipeline_id: "pipeline",
      owner_user_id: "owner",
      stages: {
        qualified: "qualified",
        hot_lead: "hot",
        callback_booked: "booked",
        follow_up_required: "follow-up",
        no_answer_retry: "retry",
        not_interested: "not-interested",
        dnc: "dnc"
      }
    },
    whatsapp: {
      sender: "sender",
      templates: {
        no_answer: "template-no-answer",
        qualified_lead: "template-qualified",
        callback_booked: "template-booked",
        hot_lead: "template-hot",
        retry_followup: "template-retry",
        not_interested: "template-not-interested",
        dnc_acknowledgement: "template-dnc"
      }
    }
  };
}

function baseSummary(overrides = {}) {
  return {
    name: "Test Lead",
    phone: "+919876543210",
    email: "lead@example.com",
    business_name: "Test Business",
    business_type: "interior designing",
    city_or_region: "Pune",
    service_interest: "ads",
    current_marketing_status: "manual",
    current_lead_source: "website",
    lead_handling_process: "manual",
    pain_points: ["leads"],
    monthly_lead_volume: "",
    urgency: "next week",
    decision_maker_status: "decision_maker",
    preferred_follow_up_channel: "call",
    booked_meeting_datetime: "",
    callback_datetime: "tomorrow 5 pm",
    language_preference: "hinglish",
    objections_raised: [],
    bot1_summary: "Qualified lead",
    disposition: "interested",
    next_action: "human_callback",
    human_handoff_required: true,
    hot_lead: false,
    do_not_contact: false,
    bot2_ready: true,
    ...overrides
  };
}

function callSummary(summary) {
  return {
    agency_id: "agency",
    agency_name: "Agency",
    client_id: "client",
    client_name: "Client",
    lead_id: "lead-1",
    call_status: "completed",
    summary
  };
}

function invokeHealth(handler, url = "/health") {
  return new Promise((resolve, reject) => {
    const req = { method: "GET", url, headers: {} };
    const res = {
      statusCode: 0,
      writeHead(statusCode) {
        this.statusCode = statusCode;
      },
      end(body) {
        try {
          resolve({ statusCode: this.statusCode, body: JSON.parse(body) });
        } catch (error) {
          reject(error);
        }
      }
    };
    Promise.resolve(handler(req, res)).catch(reject);
  });
}

async function testLeadIntake() {
  assert.deepStrictEqual(normalizePhone("98765 43210").normalized, "+919876543210");
  assert.strictEqual(normalizePhone("123").valid, false);

  const lead = normalizeLeadPayload(
    {
      name: "Lead",
      phone: "9876543210",
      city: "Pune",
      source: "website",
      service_interest: "automation",
      client_id: "client",
      agency_id: "agency"
    },
    "website"
  );
  assert.deepStrictEqual(validateLeadEvent(lead), []);
  assert.strictEqual(lead.lead.phone, "+919876543210");
  assert.strictEqual(lead.lead.city, "Pune");
  assert.strictEqual(lead.lead.service_interest, "automation");

  const store = new LeadDedupeStore(120);
  assert.strictEqual(store.reserve(lead, 1000).duplicate, false);
  assert.strictEqual(store.reserve(lead, 1001).duplicate, true);
  assert.strictEqual(store.reserve(lead, 121002).duplicate, false);

  await assert.rejects(
    () =>
      handleLeadCreated(
        { agency_id: "agency", client_id: "client", phone: "bad" },
        "website",
        { dedupeStore: new LeadDedupeStore() }
      ),
    (error) => error.statusCode === 422
  );

  const previousPath = process.env.CLIENT_CONFIG_PATH;
  const previousLiveMode = process.env.EXOTEL_LIVE_MODE;
  process.env.CLIENT_CONFIG_PATH = path.join(
    "clients",
    "ranchi-digital-marketing-agency",
    "client-config.json.example"
  );
  process.env.EXOTEL_LIVE_MODE = "false";
  try {
    const testStore = new LeadDedupeStore();
    const payload = {
      agency_id: "{{agency_id}}",
      client_id: "{{client_id}}",
      lead_id: "dedupe-test",
      phone: "9876543210",
      source: "website"
    };
    const accepted = await handleLeadCreated(payload, "website", {
      dedupeStore: testStore
    });
    assert.strictEqual(accepted.call_trigger_ready, true);
    await assert.rejects(
      () => handleLeadCreated(payload, "website", { dedupeStore: testStore }),
      (error) => error.statusCode === 409
    );
  } finally {
    if (previousPath === undefined) delete process.env.CLIENT_CONFIG_PATH;
    else process.env.CLIENT_CONFIG_PATH = previousPath;
    if (previousLiveMode === undefined) delete process.env.EXOTEL_LIVE_MODE;
    else process.env.EXOTEL_LIVE_MODE = previousLiveMode;
  }
}

function testPayloadBuilders() {
  const config = clientConfig();
  const completed = baseSummary();
  const ghl = buildGhlPayload(callSummary(completed), completed, config);
  assert.strictEqual(ghl.contact.custom_fields.call_outcome, "interested");
  assert.strictEqual(ghl.contact.custom_fields.callback_time, "tomorrow 5 pm");
  assert.strictEqual(ghl.handoff.bot2_ready, true);
  assert.strictEqual(ghl.handoff.owner_or_team_alert, true);

  const cases = [
    [baseSummary(), "call_completed_followup", "template-qualified"],
    [
      baseSummary({ disposition: "no_answer_retry", next_action: "retry_call" }),
      "missed_call_followup",
      "template-no-answer"
    ],
    [
      baseSummary({ disposition: "demo_booked" }),
      "demo_confirmation",
      "template-booked"
    ],
    [
      baseSummary({ hot_lead: true }),
      "hot_lead_followup",
      "template-hot"
    ],
    [
      baseSummary({ disposition: "follow_up_requested" }),
      "retry_followup",
      "template-retry"
    ]
  ];
  for (const [summary, event, templateId] of cases) {
    const result = buildWabbPayload(callSummary(summary), summary, config);
    assert.strictEqual(result.whatsapp_action, "send");
    assert.strictEqual(result.wabb_payload.event, event);
    assert.strictEqual(result.wabb_payload.template_id, templateId);
    assert.strictEqual(result.wabb_payload.call_summary, summary.bot1_summary);
    assert.strictEqual(result.wabb_payload.next_action, summary.next_action);
  }

  const dnc = buildWabbPayload(
    callSummary(baseSummary({ disposition: "do_not_contact", do_not_contact: true })),
    baseSummary({ disposition: "do_not_contact", do_not_contact: true }),
    config
  );
  assert.strictEqual(dnc.whatsapp_action, "blocked_dnc");
  assert.strictEqual(dnc.wabb_payload, null);

  const notInterested = buildWabbPayload(
    callSummary(baseSummary({ disposition: "not_interested" })),
    baseSummary({ disposition: "not_interested" }),
    config
  );
  assert.strictEqual(notInterested.whatsapp_action, "suppressed_not_interested");

  const complianceConfig = clientConfig();
  complianceConfig.whatsapp.send_not_interested_message = true;
  complianceConfig.whatsapp.send_dnc_acknowledgement = true;
  const notInterestedEnabled = buildWabbPayload(
    callSummary(baseSummary({ disposition: "not_interested" })),
    baseSummary({ disposition: "not_interested" }),
    complianceConfig
  );
  assert.strictEqual(notInterestedEnabled.whatsapp_action, "send");
  assert.strictEqual(
    notInterestedEnabled.wabb_payload.event,
    "not_interested_followup"
  );
  const dncEnabled = buildWabbPayload(
    callSummary(baseSummary({ disposition: "do_not_contact", do_not_contact: true })),
    baseSummary({ disposition: "do_not_contact", do_not_contact: true }),
    complianceConfig
  );
  assert.strictEqual(dncEnabled.whatsapp_action, "send");
  assert.strictEqual(dncEnabled.wabb_payload.event, "dnc_acknowledgement");
  assert.strictEqual(dncEnabled.wabb_payload.compliance.do_not_contact, true);
}

function testStatusAndEnvironment() {
  const status = normalizeExotelStatusPayload({
    CallSid: "call-1",
    Status: "no-answer",
    CustomField: JSON.stringify({ lead_id: "lead-1", client_id: "client-1" }),
    From: "+919876543210"
  });
  assert.strictEqual(status.call_status, "no_answer");
  assert.strictEqual(status.lead_id, "lead-1");
  assert.strictEqual(status.client_id, "client-1");

  const invalid = validateEnvironment({
    EXOTEL_LIVE_MODE: "true",
    LEAD_DEDUPE_TTL_SECONDS: "10"
  });
  assert.strictEqual(invalid.ok, false);
  const validDryRun = validateEnvironment({
    EXOTEL_LIVE_MODE: "false",
    GHL_LIVE_MODE: "false",
    WABB_LIVE_MODE: "false",
    BOT1_DIRECT_VOICE_ENABLED: "false",
    LEAD_DEDUPE_TTL_SECONDS: "86400"
  });
  assert.strictEqual(validDryRun.ok, true);
}

async function testHealthHandlers() {
  const leadHealth = await invokeHealth(leadRequestHandler);
  assert.strictEqual(leadHealth.statusCode, 200);
  assert.strictEqual(leadHealth.body.status, "healthy");
  const statusHealth = await invokeHealth(statusRequestHandler);
  assert.strictEqual(statusHealth.statusCode, 200);
  assert.strictEqual(statusHealth.body.status, "healthy");
  const postCallHealth = await invokeHealth(postCallRequestHandler);
  assert.strictEqual(postCallHealth.statusCode, 200);
  assert.strictEqual(postCallHealth.body.status, "healthy");
}

async function main() {
  await testLeadIntake();
  testPayloadBuilders();
  testStatusAndEnvironment();
  await testHealthHandlers();
  console.log("Production readiness tests passed.");
}

if (require.main === module) {
  main().catch((error) => {
    console.error(error);
    process.exit(1);
  });
}
