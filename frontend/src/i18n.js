// Labels shown around an answer, in the answer's language (message.language).
// The rest of the interface stays in English. Keep the wording plain: many
// readers are first-time users of a banking app.

const STRINGS = {
  'en-IN': {
    notFound: 'Not found in the documents',
    noConfirmed: 'No confirmed answer',
    needsChecking: 'Some details need checking',
    sources: 'Where this comes from',
    exactText: 'Exact text from the document',
    inEnglish: '(English)',
    page: 'Page {n} of the PDF',
    updated: 'Updated {date}',
    listen: 'Listen',
    preparingAudio: 'Preparing audio…',
    tryAgain: 'Try again',
    disclaimer: 'Please note',
    yourPdf: 'Your PDF',
    copy: 'Copy answer',
    copied: 'Copied',
    onlySearched: 'I only searched {name}.',
    searchAll: 'Search all bank documents instead',
  },
  'hi-IN': {
    notFound: 'दस्तावेज़ों में यह जानकारी नहीं मिली',
    noConfirmed: 'पक्का जवाब नहीं मिल सका',
    needsChecking: 'कुछ बातों की पुष्टि ज़रूरी है',
    sources: 'यह जानकारी कहाँ से है',
    exactText: 'दस्तावेज़ में लिखा मूल पाठ',
    inEnglish: '(अंग्रेज़ी में)',
    page: 'PDF का पेज {n}',
    updated: 'अपडेट: {date}',
    listen: 'सुनें',
    preparingAudio: 'ऑडियो तैयार हो रहा है…',
    tryAgain: 'फिर से कोशिश करें',
    disclaimer: 'ध्यान दें',
    yourPdf: 'आपकी PDF',
    copy: 'जवाब कॉपी करें',
    copied: 'कॉपी हो गया',
    onlySearched: 'मैंने सिर्फ़ {name} में खोजा।',
    searchAll: 'इसके बजाय सभी बैंक दस्तावेज़ों में खोजें',
  },
  'ta-IN': {
    notFound: 'ஆவணங்களில் இந்தத் தகவல் கிடைக்கவில்லை',
    noConfirmed: 'உறுதியான பதில் கிடைக்கவில்லை',
    needsChecking: 'சில விவரங்களைச் சரிபார்க்க வேண்டும்',
    sources: 'இந்தத் தகவல் எங்கிருந்து வந்தது',
    exactText: 'ஆவணத்தில் உள்ளபடியே',
    inEnglish: '(ஆங்கிலத்தில்)',
    page: 'PDF-இன் பக்கம் {n}',
    updated: 'புதுப்பித்தது: {date}',
    listen: 'கேளுங்கள்',
    preparingAudio: 'ஒலி தயாராகிறது…',
    tryAgain: 'மீண்டும் முயலவும்',
    disclaimer: 'கவனிக்கவும்',
    yourPdf: 'உங்கள் PDF',
    copy: 'பதிலை நகலெடு',
    copied: 'நகலெடுக்கப்பட்டது',
    onlySearched: 'நான் {name} ஆவணத்தில் மட்டுமே தேடினேன்.',
    searchAll: 'எல்லா வங்கி ஆவணங்களிலும் தேடுங்கள்',
  },
}

/** Label `key` in `language` (falls back to English), with {placeholders} filled in. */
export function t(language, key, values = {}) {
  const text = STRINGS[language]?.[key] ?? STRINGS['en-IN'][key] ?? key
  return text.replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ''))
}

/** Answers in Hindi or Tamil quote English source text, so the quote is labelled. */
export function isTranslated(language) {
  return language === 'hi-IN' || language === 'ta-IN'
}
