#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { ROOT, readJson } = require("./load-client-config");
const { processCallStatus } = require("../server/mock-call-status-webhook");
const { maskPhone } = require("../integrations/exotel/exotel-call-adapter");

const retryConfig = {
  MAX_RETRY_ATTEMPTS: Number(process.env.MAX_RETRY_ATTEMPTS || 2),
  RETRY_DELAY_ATTEMPT_1_MINUTES: Number(process.env.RETRY_DELAY_ATTEMPT_1_MINUTES || 15),
  RETRY_DELAY_ATTEMPT_2_MINUTES: Number(process.env.RETRY_DELAY_ATTEMPT_2_MINUTES || 1440)
};

const scenarios = [
  {
    name: "no_answer",
    input: "examples/scenarios/no-answer-call-status.json"
  },
  {
    name: "busy",
    input: "examples/scenarios/busy-call-status.json"
  },
  {
    name: "failed",
    input: "examples/scenarios/failed-call-status.json"
  },
  {
    name: "disconnected",
    input: "examples/scenarios/disconnected-call-status.json"
  }
];

function retryDelayMinutes(attempt) {
  if (attempt <= 1) return retryConfig.RETRY_DELAY_ATTEMPT_1_MINUTES;
  return retryConfig.RETRY_DELAY_ATTEMPT_2_MINUTES;
}

function buildRetryDecision(payload, processed) {
  const retryAttempt = Number(payload.retry_attempt || 1);
  const canRetry = retryAttempt <= retryConfig.MAX_RETRY_ATTEMPTS;
  const base = {
    scenario: payload.call_status,
    lead_id: payload.lead_id,
    client_id: payload.client_id,
    provider_call_id: payload.provider_call_id,
    call_status: payload.call_status,
    internal_disposition: processed.internal_disposition,
    retry_attempt: retryAttempt,
    max_retry_attempts: retryConfig.MAX_RETRY_ATTEMPTS,
    retry_delay_minutes: canRetry ? retryDelayMinutes(retryAttempt) : null,
    retry_allowed: canRetry,
    caller_phone_masked: maskPhone(payload.caller_phone)
  };

  if (payload.call_status === "no_answer") {
    return {
      ...base,
      internal_disposition: "no_answer_retry",
      next_action: canRetry ? "retry_call" : "final_no_answer"
    };
  }

  if (payload.call_status === "busy") {
    return {
      ...base,
      internal_disposition: "retry_required",
      next_action: canRetry ? "retry_call" : "manual_review"
    };
  }

  if (payload.call_status === "failed") {
    return {
      ...base,
      internal_disposition: "retry_required",
      next_action: "check_provider_error",
      provider_error: payload.provider_error || "{{provider_error}}"
    };
  }

  if (payload.call_status === "disconnected") {
    return {
      ...base,
      internal_disposition: "call_disconnected",
      next_action: "manual_review_or_retry"
    };
  }

  return base;
}

function assertScenario(name, decision) {
  const expected = {
    no_answer: {
      internal_disposition: "no_answer_retry",
      next_action: "retry_call",
      retry_delay_minutes: 15
    },
    busy: {
      internal_disposition: "retry_required",
      next_action: "retry_call",
      retry_delay_minutes: 15
    },
    failed: {
      internal_disposition: "retry_required",
      next_action: "check_provider_error"
    },
    disconnected: {
      internal_disposition: "call_disconnected",
      next_action: "manual_review_or_retry"
    }
  }[name];

  if (!expected) throw new Error(`Unknown retry scenario: ${name}`);

  for (const [key, value] of Object.entries(expected)) {
    if (decision[key] !== value) {
      throw new Error(`${name}: expected ${key}=${value}, got ${decision[key]}`);
    }
  }
}

function runScenario(scenario) {
  const payload = readJson(path.join(ROOT, scenario.input));
  const processed = processCallStatus(payload);
  const decision = buildRetryDecision(payload, processed);
  assertScenario(scenario.name, decision);

  console.log(
    [
      `scenario=${scenario.name}`,
      `lead_id=${decision.lead_id}`,
      `client_id=${decision.client_id}`,
      `caller_phone=${decision.caller_phone_masked}`,
      `internal_disposition=${decision.internal_disposition}`,
      `next_action=${decision.next_action}`,
      `retry_attempt=${decision.retry_attempt}`,
      `retry_delay_minutes=${decision.retry_delay_minutes}`
    ].join(" ")
  );

  return decision;
}

function main() {
  const decisions = scenarios.map(runScenario);
  const result = {
    event: "retry_scenario_result",
    mode: "mock",
    no_live_exotel_call: true,
    no_live_ghl_call: true,
    no_live_wabb_call: true,
    retry_config: retryConfig,
    scenarios: decisions
  };

  fs.writeFileSync(
    path.join(ROOT, "examples/scenarios/retry-result.json"),
    `${JSON.stringify(result, null, 2)}\n`
  );

  console.log(`Retry scenarios passed: ${decisions.length}`);
  console.log("output=examples/scenarios/retry-result.json");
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
  buildRetryDecision,
  retryConfig
};
