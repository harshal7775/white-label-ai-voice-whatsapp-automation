#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("./load-client-config");
const { buildPayload } = require("./build-call-trigger-payload");
const { buildMockExotelResponse, maskPhone } = require("../integrations/exotel/exotel-call-adapter");
const { processCallStatus } = require("../server/mock-call-status-webhook");
const { buildHandoffResult } = require("./run-call-summary-handoff");

const LEAD_INPUT = "examples/mock-lead-created.json";
const SUMMARY_INPUT = "examples/bot1-call-summary.json";
const OUTPUT_PATH = "examples/e2e-mock-workflow-result.json";

function nowIso() {
  return new Date().toISOString();
}

function secondsBetween(startIso, endIso) {
  return Math.max(
    0,
    Number(((new Date(endIso) - new Date(startIso)) / 1000).toFixed(3))
  );
}

function normalizeSlaStatus(delaySeconds) {
  return delaySeconds <= 10 ? "within_sla" : "sla_breached";
}

function withLeadTiming(leadEvent, leadReceivedAt) {
  return {
    ...leadEvent,
    lead_received_at: leadReceivedAt
  };
}

function withSummaryIdentity(callSummary, leadEvent, callStatusPayload) {
  return {
    ...callSummary,
    agency_id: leadEvent.agency_id,
    agency_name: leadEvent.agency_name || callSummary.agency_name,
    client_id: leadEvent.client_id,
    client_name: leadEvent.client_name || callSummary.client_name,
    lead_id: leadEvent.lead_id,
    call: {
      ...callSummary.call,
      call_sid: callStatusPayload.provider_call_id,
      started_at: callStatusPayload.call_started_at,
      ended_at: callStatusPayload.call_ended_at,
      duration_seconds: callStatusPayload.call_duration_seconds
    },
    summary: {
      ...callSummary.summary,
      phone:
        (leadEvent.lead && leadEvent.lead.phone) ||
        callSummary.summary.phone
    }
  };
}

function runE2eMockWorkflow() {
  const workflowStartedAt = nowIso();
  const leadReceivedAt = workflowStartedAt;
  const leadEvent = withLeadTiming(
    readJson(path.join(ROOT, LEAD_INPUT)),
    leadReceivedAt
  );
  const { config } = findClientConfig(leadEvent.agency_id, leadEvent.client_id);

  const callTriggerPayload = buildPayload(leadEvent, config);
  const exotelResponse = buildMockExotelResponse(callTriggerPayload);

  const callStatusReceivedAt = nowIso();
  const callStatusPayload = {
    provider: "exotel",
    mode: "mock",
    lead_id: callTriggerPayload.lead_id,
    client_id: callTriggerPayload.client_id,
    provider_call_id: exotelResponse.provider_call_id,
    call_status: "completed",
    call_started_at: callTriggerPayload.call_triggered_at,
    call_ended_at: callStatusReceivedAt,
    call_duration_seconds: secondsBetween(
      callTriggerPayload.call_triggered_at,
      callStatusReceivedAt
    )
  };
  const processedCallStatus = processCallStatus(callStatusPayload);

  const summaryProcessedAt = nowIso();
  const callSummary = withSummaryIdentity(
    readJson(path.join(ROOT, SUMMARY_INPUT)),
    leadEvent,
    callStatusPayload
  );
  const handoffResult = buildHandoffResult(callSummary, config);

  const handoffGeneratedAt = nowIso();
  const totalMockWorkflowSeconds = secondsBetween(
    workflowStartedAt,
    handoffGeneratedAt
  );
  const slaStatus = normalizeSlaStatus(
    callTriggerPayload.call_trigger_delay_seconds
  );

  return {
    event: "e2e_mock_workflow_result",
    mode: "mock",
    no_live_exotel_call: true,
    no_live_ghl_call: true,
    no_live_wabb_call: true,
    no_live_elevenlabs_call: true,
    timestamps: {
      lead_received_at: leadReceivedAt,
      call_triggered_at: callTriggerPayload.call_triggered_at,
      call_status_received_at: callStatusReceivedAt,
      summary_processed_at: summaryProcessedAt,
      handoff_generated_at: handoffGeneratedAt
    },
    metrics: {
      call_trigger_delay_seconds:
        callTriggerPayload.call_trigger_delay_seconds,
      total_mock_workflow_seconds: totalMockWorkflowSeconds
    },
    lead_id: callTriggerPayload.lead_id,
    agency_id: callTriggerPayload.agency_id,
    client_id: callTriggerPayload.client_id,
    sla_status: slaStatus,
    exotel_mock_call_triggered: exotelResponse.call_triggered,
    call_status: callStatusPayload.call_status,
    internal_disposition: processedCallStatus.internal_disposition,
    ghl_payload_ready: Boolean(handoffResult.ghl_payload),
    wabb_payload_ready: Boolean(handoffResult.wabb_payload),
    next_action: handoffResult.next_action,
    call_trigger_payload: {
      ...callTriggerPayload,
      sla_status: slaStatus
    },
    exotel_response: {
      ...exotelResponse,
      sla_status: slaStatus
    },
    call_status_payload: callStatusPayload,
    call_status_processed_response: processedCallStatus,
    handoff_result: handoffResult
  };
}

function main() {
  const result = runE2eMockWorkflow();
  fs.writeFileSync(
    path.join(ROOT, OUTPUT_PATH),
    `${JSON.stringify(result, null, 2)}\n`
  );

  const callerPhone =
    result.call_trigger_payload && result.call_trigger_payload.caller_phone;

  console.log(`lead_id: ${result.lead_id}`);
  console.log(`client_id: ${result.client_id}`);
  console.log(`caller_phone: ${maskPhone(callerPhone)}`);
  console.log(`sla_status: ${result.sla_status}`);
  console.log(`call_trigger_delay_seconds: ${result.metrics.call_trigger_delay_seconds}`);
  console.log(`total_mock_workflow_seconds: ${result.metrics.total_mock_workflow_seconds}`);
  console.log(`exotel_mock_call_triggered: ${result.exotel_mock_call_triggered}`);
  console.log(`internal_disposition: ${result.internal_disposition}`);
  console.log(`ghl_payload_ready: ${result.ghl_payload_ready}`);
  console.log(`wabb_payload_ready: ${result.wabb_payload_ready}`);
  console.log(`next_action: ${result.next_action}`);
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
  runE2eMockWorkflow,
  normalizeSlaStatus
};
