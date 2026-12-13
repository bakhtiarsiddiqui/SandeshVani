/**
 * aiConstants.js
 * Shared channel limits, supported languages, content types, and personalization token definitions.
 * Matches backend ai/schemas.py and ai/validators.py constraints.
 */

export const SUPPORTED_LANGUAGES = [
  { code: "hi", name: "Hindi", native: "हिन्दी", script: "Devanagari" },
  { code: "en", name: "English", native: "English", script: "Latin" },
  { code: "mr", name: "Marathi", native: "मराठी", script: "Devanagari" },
  { code: "pa", name: "Punjabi", native: "ਪੰਜਾਬੀ", script: "Gurmukhi" },
  { code: "bn", name: "Bengali", native: "বাংলা", script: "Bengali" },
  { code: "ta", name: "Tamil", native: "தமிழ்", script: "Tamil" },
  { code: "te", name: "Telugu", native: "తెలుగు", script: "Telugu" },
  { code: "gu", name: "Gujarati", native: "ગુજરાતી", script: "Gujarati" },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", script: "Kannada" },
];

export const CONTENT_TYPES = [
  { value: "public_announcement", label: "Public Announcement" },
  { value: "emergency_notice", label: "Emergency / Urgent Public Notice" },
  { value: "event_invitation", label: "Event Invitation" },
  { value: "public_service_reminder", label: "Public Service Reminder" },
  { value: "awareness_campaign", label: "Awareness Campaign" },
];

export const TONE_OPTIONS = [
  { value: "official", label: "Official & Authoritative" },
  { value: "urgent", label: "Urgent Public Advisory" },
  { value: "informative", label: "Informative Community Guidance" },
  { value: "empathetic", label: "Empathetic & Supportive" },
  { value: "professional", label: "Professional & Concise" },
];

export const CHANNEL_CONFIGS = {
  sms: {
    apiKey: "sms",
    label: "SMS",
    limit: 160,
    hint: "160 characters (single GSM segment)",
    icon: "M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z",
  },
  whatsapp: {
    apiKey: "whatsapp",
    label: "WhatsApp",
    limit: 1024,
    hint: "1,024 characters (rich text)",
    icon: "M17 8h2a2 2 0 012 2v6a2 2 0 01-2 2h-2v4l-4-4H9a1.994 1.994 0 01-1.414-.586m0 0L11 14h4a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2v4l.586-.586z",
  },
  email: {
    apiKey: "email",
    label: "Email",
    limit: 10000,
    hint: "10,000 characters",
    icon: "M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z",
  },
  push: {
    apiKey: "push",
    label: "Push",
    limit: 256,
    hint: "256 characters",
    icon: "M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9",
  },
};

export const PERSONALIZATION_VARS = [
  { token: "{{recipient_name}}", description: "Contact full name", sample: "Asha" },
  { token: "{{recipient_district}}", description: "Contact district", sample: "Meerut" },
  ...["full_name","organization","city","state_code","event","venue","time","cost","contact"].map(name=>({token:"{{"+name+"}}",description:name.replace("_"," "),sample:"Pending value"})),
  { token: "{{name}}", description: "Recipient name or title", sample: "Ramesh Kumar" },
  { token: "{{district}}", description: "Administrative district", sample: "Meerut" },
  { token: "{{location}}", description: "Booth or service location", sample: "Ward 4 PHC" },
  { token: "{{date}}", description: "Scheduled event date", sample: "2026-12-15" },
  { token: "{{village_name}}", description: "Village or locality", sample: "Kalyanpur" },
];

export const DEFAULT_BRIEF_STATE = {
  campaignName: "Pulse Polio Immunization Drive 2026",
  objective: "Protect all children aged 0-5 years through free oral polio drops",
  purposeCode: "public_health",
  contentType: "public_announcement",
  channel: "sms",
  language: "en",
  tone: "official",
  audienceProfile: "",
  facts: {
    event: "Pulse Polio Drive",
    date: "2026-12-15",
    venue: "District PHCs",
    cost: "Free",
    contact: "1075",
  },
};
