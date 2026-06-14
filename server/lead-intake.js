const crypto = require("crypto");

const DEFAULT_DEDUPE_TTL_SECONDS = 24 * 60 * 60;

function text(value) {
  return value === undefined || value === null ? "" : String(value).trim();
}

function first(...values) {
  for (const value of values) {
    const candidate = text(value);
    if (candidate) return candidate;
  }
  return "";
}

function normalizePhone(value, defaultCountryCode = "91") {
  const raw = text(value);
  if (!raw) {
    return { valid: false, normalized: "", reason: "phone_missing" };
  }

  let digits = raw.replace(/\D/g, "");
  if (digits.startsWith("00")) digits = digits.slice(2);
  if (digits.length === 11 && digits.startsWith("0")) digits = digits.slice(1);
  if (digits.length === 10 && defaultCountryCode) {
    digits = `${defaultCountryCode}${digits}`;
  }

  if (digits.length < 8 || digits.length > 15) {
    return { valid: false, normalized: "", reason: "phone_invalid_length" };
  }
  if (/^0+$/.test(digits)) {
    return { valid: false, normalized: "", reason: "phone_invalid" };
  }

  return { valid: true, normalized: `+${digits}`, reason: "" };
}

function normalizeLeadPayload(payload = {}, sourceHint = "generic") {
  const contact = payload.contact || payload.lead || payload.data || payload;
  const custom =
    payload.customData ||
    payload.custom_data ||
    contact.customData ||
    contact.custom_data ||
    {};
  const source = first(
    payload.source,
    payload.lead_source,
    contact.source,
    custom.source,
    sourceHint
  );
  const phoneResult = normalizePhone(
    first(contact.phone, contact.phone_number, payload.phone, payload.phone_number),
    process.env.DEFAULT_PHONE_COUNTRY_CODE || "91"
  );
  const receivedAt = first(
    payload.lead_received_at,
    payload.created_at,
    contact.dateAdded,
    contact.created_at,
    new Date().toISOString()
  );
  const leadId = first(
    payload.lead_id,
    payload.contact_id,
    contact.id,
    payload.id
  );
  const clientId = first(payload.client_id, custom.client_id, process.env.CLIENT_ID);
  const agencyId = first(payload.agency_id, custom.agency_id, process.env.AGENCY_ID);

  return {
    event: "lead_created",
    mode: `${sourceHint}_webhook`,
    agency_id: agencyId,
    agency_name: first(payload.agency_name, custom.agency_name, process.env.AGENCY_NAME),
    client_id: clientId,
    client_name: first(payload.client_name, custom.client_name, process.env.CLIENT_NAME),
    lead_id:
      leadId ||
      `${sourceHint}-${crypto
        .createHash("sha256")
        .update(`${clientId}|${phoneResult.normalized}|${receivedAt}`)
        .digest("hex")
        .slice(0, 16)}`,
    lead_received_at: receivedAt,
    lead: {
      name: first(
        contact.name,
        contact.fullName,
        contact.full_name,
        [contact.firstName || contact.first_name, contact.lastName || contact.last_name]
          .filter(Boolean)
          .join(" ")
      ),
      phone: phoneResult.normalized,
      email: first(contact.email, payload.email),
      city: first(contact.city, payload.city, custom.city),
      service_interest: first(
        payload.service_interest,
        contact.service_interest,
        custom.service_interest
      ),
      source_channel: first(payload.source_channel, custom.source_channel, sourceHint),
      lead_source: source
    },
    campaign: {
      ad_platform: first(payload.ad_platform, custom.ad_platform),
      campaign_id: first(payload.campaign_id, custom.campaign_id),
      campaign_name: first(payload.campaign_name, custom.campaign_name),
      lead_form_name: first(payload.lead_form_name, custom.lead_form_name)
    },
    validation: {
      phone_valid: phoneResult.valid,
      phone_error: phoneResult.reason
    }
  };
}

function validateLeadEvent(leadEvent) {
  const errors = [];
  if (!leadEvent.agency_id) errors.push("agency_id is required");
  if (!leadEvent.client_id) errors.push("client_id is required");
  if (!leadEvent.lead || !leadEvent.lead.phone) {
    errors.push(
      leadEvent.validation && leadEvent.validation.phone_error
        ? leadEvent.validation.phone_error
        : "phone_missing"
    );
  }
  if (!leadEvent.validation || leadEvent.validation.phone_valid !== true) {
    if (!errors.includes(leadEvent.validation && leadEvent.validation.phone_error)) {
      errors.push(
        (leadEvent.validation && leadEvent.validation.phone_error) || "phone_invalid"
      );
    }
  }
  return errors.filter(Boolean);
}

class LeadDedupeStore {
  constructor(ttlSeconds = Number(process.env.LEAD_DEDUPE_TTL_SECONDS || DEFAULT_DEDUPE_TTL_SECONDS)) {
    this.ttlMs = Math.max(1, ttlSeconds) * 1000;
    this.entries = new Map();
  }

  keyFor(leadEvent) {
    return [
      leadEvent.client_id,
      leadEvent.lead_id || "",
      leadEvent.lead && leadEvent.lead.phone,
      leadEvent.lead && leadEvent.lead.lead_source
    ].join("|");
  }

  prune(now = Date.now()) {
    for (const [key, expiresAt] of this.entries.entries()) {
      if (expiresAt <= now) this.entries.delete(key);
    }
  }

  reserve(leadEvent, now = Date.now()) {
    this.prune(now);
    const key = this.keyFor(leadEvent);
    if (this.entries.has(key)) return { duplicate: true, key };
    this.entries.set(key, now + this.ttlMs);
    return { duplicate: false, key };
  }

  release(key) {
    this.entries.delete(key);
  }
}

module.exports = {
  LeadDedupeStore,
  normalizeLeadPayload,
  normalizePhone,
  validateLeadEvent
};
