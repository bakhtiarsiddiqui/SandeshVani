/**
 * sampleData.js
 * High-fidelity deterministic demonstration data for SandeshVani AI Studio (Milestone 2).
 * Covers public health, disaster management, and citizen awareness campaigns across
 * 10 Indian languages, 4 communication channels, and 6 audience profiles.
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
  { code: "ur", name: "Urdu", native: "اردو", script: "Perso-Arabic" },
];

export const CHANNEL_CONFIGS = {
  SMS: {
    label: "SMS",
    limit: 160,
    hint: "160 characters (GSM standard single segment)",
    icon: "M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z",
  },
  WhatsApp: {
    label: "WhatsApp",
    limit: 1024,
    hint: "1,024 characters (rich text: bold, bullet points, emojis)",
    icon: "M17 8h2a2 2 0 012 2v6a2 2 0 01-2 2h-2v4l-4-4H9a1.994 1.994 0 01-1.414-.586m0 0L11 14h4a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2v4l.586-.586z",
  },
  Email: {
    label: "Email",
    limit: 10000,
    hint: "10,000 characters (Subject header + formatted body)",
    icon: "M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z",
  },
  Push: {
    label: "Push Notification",
    limit: 256,
    hint: "256 characters (Title: 40 chars, Body: 216 chars)",
    icon: "M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9",
  },
};

export const AUDIENCE_PROFILES = [
  {
    id: "rural",
    name: "Rural Communities",
    description: "Emphasis on local Primary Health Centers, Anganwadi booths, radio broadcasts, and accessible language.",
    toneMod: "Simple, community-centric vernacular with prominent local PHC references.",
  },
  {
    id: "urban",
    name: "Urban Citizens",
    description: "Emphasis on digital registration, municipal health portals, transit hubs, and QR code access.",
    toneMod: "Concise, modern public service advisory with online link callouts.",
  },
  {
    id: "seniors",
    name: "Senior Citizens",
    description: "Emphasis on home visits, priority queues, family accompaniment, and caregiver contact lines.",
    toneMod: "Respectful, clear step-by-step guidance highlighting zero-stair access and comfort.",
  },
  {
    id: "youth",
    name: "Youth & Students",
    description: "Action-oriented messaging focusing on volunteering, digital verification, and peer safety.",
    toneMod: "Energizing, civic-duty focused call to action.",
  },
  {
    id: "parents",
    name: "Parents & Caregivers",
    description: "Focused on infant and child health, age eligibility, maternal reassurance, and clinical safety.",
    toneMod: "Reassuring, protective, and scientifically reassuring with explicit age ranges.",
  },
  {
    id: "flood_affected",
    name: "Flood-Affected Communities",
    description: "Emergency relief, safe drinking water, elevated relief camps, and urgent rescue helplines.",
    toneMod: "High-urgency, calm directive guidance prioritizing life safety and ration centers.",
  },
];

export const PERSONALIZATION_VARS = [
  { token: "{{name}}", description: "Recipient full name or title", sample: "Ramesh Kumar" },
  { token: "{{district}}", description: "Administrative district", sample: "Meerut" },
  { token: "{{location}}", description: "Primary booth or relief center", sample: "Ward 4 PHC" },
  { token: "{{date}}", description: "Event or drive scheduled date", sample: "Sunday, 30 Nov" },
  { token: "{{village_name}}", description: "Village or mohalla sector", sample: "Kalyanpur" },
];

export const DEFAULT_CAMPAIGN_BRIEF = {
  name: "Pulse Polio Immunization Drive 2026",
  objective: "Public Health Advisory",
  channel: "SMS",
  language: "hi",
  tone: "Official",
  audienceProfile: "parents",
  facts: {
    event: "Pulse Polio Immunization Campaign 2026",
    date: "Sunday, 30 November 2026",
    venue: "All Primary Health Centers, Anganwadi booths & mobile booths",
    cost: "Completely Free",
    contact: "Toll-Free 1075 or Meerut Helpline 0121-2600100",
    notes: "Mandatory two drops of oral polio vaccine for all children aged 0 to 5 years.",
  },
};

/**
 * Deterministic generation engine providing channel and language tailored copy.
 */
export function generateDeterministicDraft(channel, langCode, tone, facts, audienceProfile = "general") {
  const f = facts || DEFAULT_CAMPAIGN_BRIEF.facts;
  const isEmergency = audienceProfile === "flood_affected";
  const emergencyPrefix = isEmergency ? (langCode === "hi" ? "आपदा राहत सूचना: " : "Emergency Notice: ") : "";

  if (channel === "SMS") {
    const shortDate = f.date?.includes("30") ? (langCode === "hi" ? "30 नवंबर" : "30 Nov") : (f.date?.slice(0, 10) || "30 Nov");
    const shortContact = f.contact?.includes("1075") ? "1075" : (f.contact || "1075");

    if (langCode === "hi") {
      return `${emergencyPrefix}राष्ट्रीय स्वास्थ्य मिशन: ${shortDate} को 0-5 वर्ष के बच्चों को पोलियो खुराक जरूर पिलाएं। सभी पीएचसी पर निःशुल्क। हेल्पलाइन: ${shortContact}`;
    }
    if (langCode === "mr") {
      return `आरोग्य विभाग: ${shortDate} रोजी सर्व प्राथमिक केंद्रांवर 0-5 वर्षे बालकांना पोलिओ डोस द्या. विनामूल्य. हेल्पलाइन: ${shortContact}`;
    }
    if (langCode === "pa") {
      return `ਸਿਹਤ ਵਿਭਾਗ: ${shortDate} ਨੂੰ ਪ੍ਰਾਇਮਰੀ ਹੈलਥ ਸੈਂਟਰਾਂ ਤੇ 0-5 ਸਾਲ ਦੇ ਬੱਚਿਆਂ ਨੂੰ ਪੋਲੀਓ ਬੂੰਦਾਂ ਪਿਲਾਓ। ਮੁਫ਼ਤ। ਹੈਲਪਲਾਈਨ: ${shortContact}`;
    }
    if (langCode === "ta") {
      return `சுகாதாரத் துறை: ${shortDate} அன்று ஆரம்ப சுகாதார நிலையங்களில் 5 வயதுக்குட்பட்ட குழந்தைகளுக்கு போலியோ சொட்டு மருந்து வழங்கவும். உதவி: ${shortContact}`;
    }
    if (langCode === "te") {
      return `వైద్య ఆరోగ్య శాఖ: ${shortDate}న ప్రాథమిక ఆరోగ్య కేంద్రాలలో 0-5 ఏళ్ల పిల్లలకు పోలియో చుక్కలు వేయించండి. ఉచితం. హెల్ప్‌లైన్: ${shortContact}`;
    }
    if (langCode === "bn") {
      return `স্বাস্থ্য বিভাগ: ${shortDate} তারিখে সমস্ত স্বাস্থ্যকেন্দ্রে ০-৫ বছর বয়সী শিশুদের পোলিও টিকা খাওয়ান। সম্পূর্ণ বিনামূল্যে। হেল্পলাইন: ${shortContact}`;
    }
    if (langCode === "gu") {
      return `આરોગ્ય વિભાગ: ${shortDate} ના રોજ પીએચસી પર 0-5 વર્ષના બાળકોને પોલિયોના ટીપાં પીવડાવો. તદ્દન મફત. હેલ્પલાઈન: ${shortContact}`;
    }
    if (langCode === "kn") {
      return `ಆರೋಗ್ಯ ಇಲಾಖೆ: ${shortDate} ರಂದು ಪ್ರಾಥಮಿಕ ಕೇಂದ್ರಗಳಲ್ಲಿ 0-5 ವರ್ಷದ ಮಕ್ಕಳಿಗೆ ಪೋಲಿಯೋ ಹನಿ ಹಾಕಿ. ಉಚಿತ. ಸಹಾಯವಾಣಿ: ${shortContact}`;
    }
    if (langCode === "ur") {
      return `محکمہ صحت: ${shortDate} کو مراکز صحت پر 0 تا 5 سال کے بچوں کو پولیو کے قطرے پلائیں۔ مفت۔ ہیلپ لائن: ${shortContact}`;
    }
    // Default English
    return `Health Dept: Ensure oral polio drops for children under 5 on ${shortDate} at nearby PHCs. Completely Free. Helpline: ${shortContact}`;
  }

  if (channel === "WhatsApp") {
    if (langCode === "hi") {
      return `📢 *सार्वजनिक स्वास्थ्य सूचना: ${f.event}*\n\nप्रिय नागरिक,\n\n${f.date} को मेरठ जिले के सभी प्राथमिक स्वास्थ्य केंद्रों एवं आंगनवाड़ी केंद्रों पर सघन पोलियो टीकाकरण अभियान आयोजित किया जा रहा है।\n\n📌 *महत्वपूर्ण विवरण:*\n• *स्थान:* ${f.venue}\n• *पात्रता व शुल्क:* ${f.cost} (0 से 5 वर्ष के सभी बच्चे)\n• *मुख्य निर्देश:* ${f.notes}\n\n📞 अधिक जानकारी व सहायता के लिए संपर्क करें: *${f.contact}*.\n\n_स्वास्थ्य एवं परिवार कल्याण विभाग, उत्तर प्रदेश सरकार_`;
    }
    return `📢 *Public Health Advisory: ${f.event}*\n\nDear Resident,\n\nA district-wide intensive polio immunization drive is scheduled on *${f.date}* across all health sectors.\n\n📌 *Key Highlights:*\n• *Venues:* ${f.venue}\n• *Eligibility & Fee:* ${f.cost} (All children under 5 years)\n• *Directives:* ${f.notes}\n\n📞 Official Helpline & Inquiries: *${f.contact}*\n\n_Issued in Public Interest by the Department of Health and Family Welfare_`;
  }

  if (channel === "Email") {
    return `Subject: Institutional Advisory: ${f.event} — Schedule & Guidelines\n\nDear Citizen,\n\nThe Department of Health and Family Welfare announces the rollout of the ${f.event}.\n\nKEY CAMPAIGN DETAILS:\n• Scheduled Date: ${f.date}\n• Operational Venues: ${f.venue}\n• Participation Fee: ${f.cost}\n• Departmental Directives: ${f.notes}\n\nWe urge all resident families to actively participate and safeguard child immunization coverage across the district.\n\nFor official inquiries or mobile booth assistance, reach our 24x7 control room at ${f.contact}.\n\nWarm regards,\nChief Medical Officer\nDistrict Health Directorate`;
  }

  // Push Notification
  return `Title: ${f.event}\nBody: Protect children under 5 years on ${f.date} at your nearest booth. ${f.cost}. Helpline: ${f.contact}.`;
}

/**
 * Deterministic multilingual translation matrix for sample messages.
 */
export const TRANSLATION_MATRIX = {
  hi: "राष्ट्रीय स्वास्थ्य मिशन: 30 नवंबर 2026 को मेरठ के सभी प्राथमिक स्वास्थ्य केंद्रों पर 0-5 वर्ष के बच्चों को पोलियो खुराक पिलाएं। निःशुल्क। हेल्पलाइन: 1075.",
  en: "National Health Mission: Ensure polio drops for children 0-5 years on 30 Nov 2026 across all Meerut PHCs. Free. Helpline: 1075.",
  mr: "राष्ट्रीय आरोग्य अभियान: 30 नोव्हेंबर 2026 रोजी मेरठमधील सर्व प्राथमिक आरोग्य केंद्रांवर 0-5 वर्षे वयोगटातील बालकांना पोलिओ डोस द्या. मोफत. हेल्पलाइन: 1075.",
  pa: "ਰਾਸ਼ਟਰੀ ਸਿਹਤ ਮਿਸ਼ਨ: 30 ਨਵੰਬਰ 2026 ਨੂੰ ਮੇਰਠ ਦੇ ਸਾਰੇ ਸਿਹਤ ਕੇਂਦਰਾਂ ਤੇ 0-5 ਸਾਲ ਦੇ ਬੱਚਿਆਂ ਨੂੰ ਪੋਲੀਓ ਬੂੰਦਾਂ ਪਿਲਾਓ। ਮੁਫ਼ਤ। ਹੈਲਪਲਾਈਨ: 1075.",
  bn: "জাতীয় স্বাস্থ্য মিশন: ৩০ নভেম্বর ২০২৬ তারিখে মিরাটের সমস্ত স্বাস্থ্যকেন্দ্রে ০-৫ বছর বয়সী শিশুদের পোলিও টিকা খাওয়ান। বিনামূল্যে। হেল্পলাইন: 1075।",
  ta: "தேசிய சுகாதார இயக்கம்: 30 நவம்பர் 2026 அன்று மீரட்டின் அனைத்து சுகாதார நிலையங்களிலும் 0-5 வயது குழந்தைகளுக்கு போலியோ சொட்டு மருந்து வழங்கவும். இலவசம். உதவி எண்: 1075.",
  te: "జాతీయ ఆరోగ్య మిషన్: 30 నవంబర్ 2026న మీరట్ లోని అన్ని కేంద్రాలలో 0-5 ఏళ్ల పిల్లలకు పోలియో చుక్కలు వేయించండి. ఉచితం. హెల్ప్‌లైన్: 1075.",
  gu: "રાષ્ટ્રીય સ્વાસ્થ્ય મિશન: 30 નવેમ્બર 2026 ના રોજ મેરઠના તમામ કેન્દ્રો પર 0-5 વર્ષના બાળકોને પોલિયોના ટીપાં પીવડાવો. મફત. હેલ્પલાઈન: 1075.",
  kn: "ರಾಷ್ಟ್ರೀಯ ಆರೋಗ್ಯ ಅಭಿಯಾನ: 30 ನವೆಂಬರ್ 2026 ರಂದು ಮೀರತ್‌ನ ಎಲ್ಲಾ ಕೇಂದ್ರಗಳಲ್ಲಿ 0-5 ವರ್ಷದ ಮಕ್ಕಳಿಗೆ ಪೋಲಿಯೋ ಲಸಿಕೆ ನೀಡಿ. ಉಚಿತ. ಸಹಾಯವಾಣಿ: 1075.",
  ur: "قومی مشن برائے صحت: 30 نومبر 2026 کو میرٹھ کے تمام مراکز پر 0 تا 5 سال کے بچوں کو پولیو کے قطرے پلائیں۔ مفت۔ ہیلپ لائن: 1075۔",
};
