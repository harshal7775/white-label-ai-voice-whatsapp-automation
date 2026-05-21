#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("./load-client-config");
const { buildPayload } = require("./build-call-trigger-payload");

const inputPath = "examples/mock-lead-created.json";
const outputDir = "outputs/mock-test-runs";

function safeTimestamp(date = new Date()) {
  return date.toISOString().replace(/\.\d{3}Z$/, "Z").replace(/:/g, "-");
}

function withRealTiming(leadEvent) {
  const receivedAt = new Date();
  return {
    ...leadEvent,
    lead_received_at: receivedAt.toISOString(),
  };
}

function main() {
  const leadEvent = withRealTiming(readJson(path.join(ROOT, inputPath)));
  const { config } = findClientConfig(leadEvent.agency_id, leadEvent.client_id);
  const triggerPayload = buildPayload(leadEvent, config);

  const result = {
    event: "mock_lead_to_call_test_run",
    mode: "mock",
    no_live_call_triggered: true,
    lead: leadEvent,
    call_trigger_payload: triggerPayload,
    result: {
      lead_id: triggerPayload.lead_id,
      client_id: triggerPayload.client_id,
      delay_seconds: triggerPayload.call_trigger_delay_seconds,
      sla_status:
        triggerPayload.call_trigger_delay_seconds <= 10 ? "met" : "breached",
    },
  };

  const outputDirPath = path.join(ROOT, outputDir);
  fs.mkdirSync(outputDirPath, { recursive: true });
  const outputPath = path.join(
    outputDirPath,
    `lead-to-call-test-${safeTimestamp()}.json`
  );
  fs.writeFileSync(outputPath, `${JSON.stringify(result, null, 2)}\n`);

  console.log(`lead_id: ${result.result.lead_id}`);
  console.log(`client_id: ${result.result.client_id}`);
  console.log(`delay_seconds: ${result.result.delay_seconds}`);
  console.log(`sla_status: ${result.result.sla_status}`);
  console.log(`output_file: ${path.relative(ROOT, outputPath)}`);
}

if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}
