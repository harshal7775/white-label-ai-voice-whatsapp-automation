#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, readJson, findClientConfig } = require("./load-client-config");
const { buildHandoffResult } = require("./run-call-summary-handoff");
const { maskPhone } = require("../integrations/exotel/exotel-call-adapter");

const scenarios = [
  {
    name: "dnc",
    input: "examples/scenarios/dnc-call-summary.json",
    output: "examples/scenarios/dnc-handoff-result.json"
  },
  {
    name: "hot_lead",
    input: "examples/scenarios/hot-lead-call-summary.json",
    output: "examples/scenarios/hot-lead-handoff-result.json"
  }
];

function assertRule(condition, message) {
  if (!condition) throw new Error(message);
}

function validateScenarioResult(name, result) {
  if (name === "dnc") {
    assertRule(result.do_not_contact === true, "DNC scenario must set do_not_contact=true");
    assertRule(result.disposition === "do_not_contact", "DNC scenario must set disposition=do_not_contact");
    assertRule(result.whatsapp_action === "blocked_dnc", "DNC scenario must block WhatsApp follow-up");
    assertRule(result.wabb_payload === null, "DNC scenario must not generate WABB payload");
    assertRule(result.ghl_payload.opportunity.next_action === "mark_dnc", "DNC scenario must set GHL next_action=mark_dnc");
  }

  if (name === "hot_lead") {
    assertRule(result.hot_lead === true, "Hot lead scenario must set hot_lead=true");
    assertRule(result.ghl_payload.opportunity.human_handoff_required === true, "Hot lead scenario must require human handoff");
    assertRule(result.ghl_payload.opportunity.next_action === "human_handoff_required", "Hot lead scenario must set GHL next_action=human_handoff_required");
    assertRule(result.wabb_payload && result.wabb_payload.event === "hot_lead_followup", "Hot lead scenario must set WABB event=hot_lead_followup");
  }
}

function runScenario(scenario) {
  const callSummary = readJson(path.join(ROOT, scenario.input));
  const { config } = findClientConfig(callSummary.agency_id, callSummary.client_id);
  const result = buildHandoffResult(callSummary, config);

  validateScenarioResult(scenario.name, result);

  fs.writeFileSync(
    path.join(ROOT, scenario.output),
    `${JSON.stringify(result, null, 2)}\n`
  );

  console.log(
    [
      `scenario=${scenario.name}`,
      `lead_id=${result.lead_id}`,
      `client_id=${result.client_id}`,
      `phone=${maskPhone(result.ghl_payload.contact.phone)}`,
      `disposition=${result.disposition}`,
      `next_action=${result.next_action}`,
      `whatsapp_action=${result.whatsapp_action}`,
      `output=${scenario.output}`
    ].join(" ")
  );
}

function main() {
  for (const scenario of scenarios) runScenario(scenario);
  console.log(`Scenario fixtures passed: ${scenarios.length}`);
}

if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}
