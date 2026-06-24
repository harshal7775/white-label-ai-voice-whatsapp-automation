#!/usr/bin/env node

const fs = require("fs");

function parseEnvFile(filePath) {
  const values = {};
  if (!filePath) return values;
  for (const rawLine of fs.readFileSync(filePath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const index = line.indexOf("=");
    values[line.slice(0, index).trim()] = line
      .slice(index + 1)
      .trim()
      .replace(/^["']|["']$/g, "");
  }
  return values;
}

function isPlaceholder(value) {
  const text = String(value || "").trim();
  return (
    !text ||
    /^\{\{.+\}\}$/.test(text) ||
    /replace_with|change_me|example/i.test(text)
  );
}

function requireValues(env, names, errors) {
  for (const name of names) {
    if (isPlaceholder(env[name])) errors.push(`${name} is missing or still a placeholder`);
  }
}

function validateEnvironment(env = process.env) {
  const errors = [];
  const warnings = [];

  if (env.EXOTEL_LIVE_MODE === "true") {
    requireValues(
      env,
      [
        "EXOTEL_SID",
        "EXOTEL_API_KEY",
        "EXOTEL_API_TOKEN",
        "EXOTEL_SUBDOMAIN",
        "EXOTEL_CALLER_ID",
        "EXOTEL_APP_ID_OR_FLOW_ID",
        "EXOTEL_STATUS_CALLBACK_URL"
      ],
      errors
    );
    if (env.EXOTEL_LIVE_CALL_APPROVED !== "true") {
      warnings.push("Exotel live mode is configured but live calls remain approval-gated");
    }
  }

  if (env.GHL_LIVE_MODE === "true") {
    if (isPlaceholder(env.GHL_PRIVATE_INTEGRATION_TOKEN) && isPlaceholder(env.GHL_TOKEN_FILE)) {
      errors.push("Set GHL_PRIVATE_INTEGRATION_TOKEN or GHL_TOKEN_FILE");
    }
    requireValues(env, ["GHL_MAPPING_PATH"], errors);
  }

  if (env.WABB_LIVE_MODE === "true") {
    requireValues(env, ["WABB_WEBHOOK_URL"], errors);
    if (
      env.WABB_WEBHOOK_URL &&
      !/^https:\/\//i.test(env.WABB_WEBHOOK_URL) &&
      env.ALLOW_INSECURE_WEBHOOKS !== "true"
    ) {
      errors.push("WABB_WEBHOOK_URL must use HTTPS");
    }
  }

  if (env.BOT1_DIRECT_VOICE_ENABLED === "true") {
    requireValues(env, ["ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID"], errors);
  }

  const dedupeTtl = Number(env.LEAD_DEDUPE_TTL_SECONDS || 86400);
  if (!Number.isFinite(dedupeTtl) || dedupeTtl < 60) {
    errors.push("LEAD_DEDUPE_TTL_SECONDS must be at least 60");
  }

  return { ok: errors.length === 0, errors, warnings };
}

function main() {
  const envFileIndex = process.argv.indexOf("--env-file");
  const envFile =
    envFileIndex >= 0 && process.argv[envFileIndex + 1]
      ? process.argv[envFileIndex + 1]
      : "";
  const env = { ...process.env, ...parseEnvFile(envFile) };
  const result = validateEnvironment(env);
  for (const warning of result.warnings) console.warn(`WARNING: ${warning}`);
  if (!result.ok) {
    for (const error of result.errors) console.error(`ERROR: ${error}`);
    process.exitCode = 1;
    return;
  }
  console.log("Production environment validation passed.");
}

if (require.main === module) main();

module.exports = { isPlaceholder, parseEnvFile, validateEnvironment };
