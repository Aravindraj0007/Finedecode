# FinDecode Frontend

React 19 + Vite 8 single-page app for asking banking questions and reading cited answers.
Plain CSS, no UI framework, no runtime dependencies beyond `react` and `react-dom`.

Users may be first-time, non-technical, Hindi or Tamil speakers, so the wording is plain,
every answer shows where it comes from, and long waits and failures are explained.

## Run and build

```bash
cd frontend
cp .env.example .env        # optional, see below
npm ci
npm run dev                 # http://localhost:5173
npm run lint                # oxlint
npm test                    # Node's built-in test runner, no extra packages
npm run build               # production bundle in dist/
npm run preview             # serve dist/ locally
```

### Environment variable

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | dev: `http://localhost:8000`; production build: `''` (same origin) | Base URL of the FastAPI backend, without a trailing slash. Read at build time. |

The rule in `services/api.js` is `VITE_API_BASE_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')`.
An empty value means "same origin": deploy `dist/` behind the same host as the API (or a reverse
proxy that forwards `/api/*`). Set the variable when the API lives on another origin; that origin
must then allow the frontend in its CORS settings.

## Structure

```
frontend/
  index.html                 page shell, favicon, preload of the self-hosted font
  .env.example               VITE_API_BASE_URL
  public/fonts/              Inter + Fraunces WOFF2 (latin subsets) and their OFL licences
  src/
    main.jsx                 mounts <ErrorBoundary><App /></ErrorBoundary>
    App.jsx                  conversation state + calls to the API
    App.css                  component styles
    index.css                @font-face, design tokens, light/dark theme, base styles
    i18n.js                  en / hi / ta labels shown around an answer
    utils.js                 pure helpers (PDF validation, waiting text, dates, debug flag, …)
    useHealthStatus.js       polls /api/health every 60 s (paused while the tab is hidden)
    utils.test.js            tests for utils.js and i18n.js (node --test)
    services/
      api.js                 fetch wrapper + one function per endpoint
      api.test.js            api.js tests with a stubbed fetch
      audio.js               voice note -> base64, audio_base64 -> playable URL
    components/
      ErrorBoundary.jsx      "Something went wrong — Reload" fallback
      WelcomePanel.jsx       first run: what it does, what it can't do, coverage, examples
      ChatMessage.jsx        one user / assistant / note message (copy, listen, audio)
      ThinkingBubble.jsx     staged waiting text + Cancel
      Citations.jsx          "Where this comes from": publisher, title, page, date, exact text
      AgentTrace.jsx         "How this answer was found" (debug only)
      LanguageChoice.jsx     English / हिन्दी / தமிழ் buttons when the language is unclear
      Composer.jsx           text box, attach PDF, microphone, send, offline / reply banners
      UploadStatus.jsx       status chips: uploading, active PDF (Remove PDF), voice note ready
      HealthBadge.jsx        status pill in the header
```

`App.jsx` owns the message list. Components receive data and callbacks as props; only `App`
and `useHealthStatus` call the API, always through `services/api.js`.

## API contract used

All requests go through `request()` in `services/api.js`, which:

- prefixes the base URL above;
- sends a client-generated `X-Request-ID` (the backend accepts `[A-Za-z0-9._-]{1,64}` and echoes it);
- aborts after a timeout (chat 3 min, upload 200 s, speech 60 s, health 10 s, others 30 s) and
  also accepts an `AbortSignal`, so the user's Cancel button stops the request. A user cancel
  throws `ApiError` with `cancelled: true` (not shown as an error); a timeout throws with a
  call-specific message, e.g. "No answer after 3 minutes, so I stopped waiting. Please try again.";
- on HTTP 4xx/5xx reads `{detail}` (string, or FastAPI's validation list), else a generic sentence;
- treats a 2xx whose body is not a JSON object as an error: "The server sent an unreadable reply.";
- keeps the request ID on `error.requestId`; the UI shows it on a second line as
  "Reference for support: <id>".

| Function | Endpoint | Notes |
| --- | --- | --- |
| `askQuestion(payload, {signal})` | `POST /api/chat/query` | Body: `query`, or `audio_base64` + `audio_filename`, or `confirmed_english_text` + `language`, or `query` + `language`; plus optional `document_name`, `include_audio_response`. |
| `requestSpeech(text, language)` | `POST /api/chat/speech` | `{text, language}` → `{audio_base64, audio_content_type}`. Used by "Listen". |
| `uploadDocument(file)` | `POST /api/upload/document` | multipart `file`. Client checks `.pdf`, PDF MIME type and size ≤ 20 MB first. |
| `deleteDocument(name)` | `DELETE /api/upload/document/{document_name}` | `{status: "deleted"}`. A 404 is treated as already removed. |
| `getHealth()` | `GET /api/health` | 200 `healthy` or 503 `degraded` (both have a body). Network failure = offline. |

How chat response fields are shown:

| Field | UI |
| --- | --- |
| `answer` | Plain text (`white-space: pre-wrap`). Never rendered as HTML. Copy and Listen buttons. |
| `language` | Language tag, `lang` attribute on the bubble, and the language of the labels around the answer. |
| `warning` | Amber callout "Some details need checking". |
| `no_results` | Grey callout "Not found in the documents", or "No confirmed answer" when the answer says it could not be verified. If a PDF was attached: "I only searched <file>." + "Search all bank documents instead" (clears the scope and re-sends the question). |
| `citations[]` | "Where this comes from (N)": bank badge (or "Your PDF" when `is_upload`), `display_title` (falls back to `document_name`), "Page N of the PDF", "Updated d Mon yyyy" when `effective_date` is set, and "Exact text from the document" (+ "(English)" for hi-IN / ta-IN answers) above `clause_text`. |
| `understood_question` | Under a voice question: "We heard: “…”". Also kept as the original question for a clarification. |
| `needs_clarification`, `clarifying_question` | Assistant question; the composer shows "Replying to …" with "Ask something else instead" (or Esc). The reply is sent as `"<original question> — <reply>"`. |
| `needs_language_selection`, `pending_english_text` | Language buttons (focused when shown, disabled after a choice). Sends `{confirmed_english_text, language}`, or `{query: <typed text>, language}` when `pending_english_text` is null. |
| `disclaimer` | "Please note: …" under the answer (0.9 rem). |
| `audio_base64`, `audio_content_type` | `<audio>` player. Voice questions always request audio (`include_audio_response: true`) and try to play it; the "Read answers aloud" box does the same for typed questions. |
| `agent_trace[]`, `timings_ms`, `llm_usage` | "How this answer was found", only in `npm run dev` or with `?debug=1` in the URL. |

Defensive handling: `citations` and `agent_trace` are used only when they are arrays (non-object
entries are dropped), `answer` only when it is a string, and broken audio never hides the text.

## Behaviour

- **Waiting:** "Searching official documents…" → after 15 s "Reading the matching pages… this
  usually takes 1–2 minutes." → after 60 s "Still working — checking the answer against the
  source. Please keep this page open." A Cancel button stops waiting.
- **Errors:** friendly sentence, "Reference for support: <id>", and "Try again" (re-sends the last
  request without adding another bubble). When `/api/health` is unreachable a banner above the
  composer says "FinDecode is not reachable. Your questions won't be answered until it is back."
- **PDF upload:** sending is blocked while a PDF uploads. Afterwards: "<file> (<N> pages) is ready.
  I'll answer only from this PDF until you remove it. Aadhaar, PAN, account and phone numbers are
  hidden before it is stored." The chip's "Remove PDF" deletes it on the server, then searches all
  documents again.
- **Voice:** one recording at a time, stops automatically after 60 s; the file extension follows
  the recorder's MIME type (webm / ogg / m4a); microphone tracks are released on stop, error and
  unmount. Sending a voice question clears a pending clarification.
- **Listen:** calls `/api/chat/speech` with the exact text on screen; repeated clicks are ignored
  while audio is being prepared, and `play()` rejections (autoplay rules) are ignored.
- **Labels in the answer's language:** `i18n.js` has ~17 labels in English, Hindi and Tamil
  (callout titles, "Where this comes from", "Exact text from the document", "Page", "Updated",
  "Listen", "Try again", "Please note", copy, "Your PDF", search-all). The rest of the UI is English.

## Accessibility

- Enter sends, Shift+Enter inserts a newline; Enter is ignored while an IME is composing;
  `enterKeyHint="send"` on mobile keyboards.
- Focus returns to the question box after an answer, an error, an example-chip click, an upload
  and removing a PDF; language buttons take focus when they appear; Esc cancels a clarification.
- The message list is `role="log"`; the upload/status chip area is an always-rendered
  `role="status"` region; errors and the offline banner use `role="alert"`.
- Input borders use `--line-strong` (≥ 3:1 against the surface in both themes); the composer
  shows a 2 px focus ring on `:focus-within`; other controls have `:focus-visible` rings.
- `scroll-padding` keeps scrolled-to content clear of the sticky header and composer.
- `lang` is set on assistant bubbles, on Hindi/Tamil example chips and on quoted English text.
- Layout works from 360 px wide; animations are disabled with `prefers-reduced-motion`.

## Design choices

- **Palette:** deep navy ink (`#0f2233`) and deep teal primary (`#145c66`) on a warm off-white
  background, with one saffron accent (`#a94f1b`) for step numbers, quotes and the limits box.
  All tokens are CSS variables in `index.css`; dark mode redefines them.
- **Contrast:** text/background pairs are ≥ 4.5:1 in both themes; input borders ≥ 3:1.
- **Typography:** Fraunces (headings) and Inter (interface), self-hosted from `public/fonts/`
  with `font-display: swap` — no requests to third-party font services, which matters for a
  banking app. Only the Latin subsets are shipped (Inter's Latin-Extended covers ₹);
  Devanagari and Tamil use the system's Noto / native fonts.
- **Answers:** sources are listed, not hidden, because the page citation is the product's main
  promise. Warnings and "not found" are visually distinct but calm.

## Tests

`npm test` runs `node --test` on `src/utils.test.js` (PDF validation, waiting text, date
formatting, recording extension, debug flag, callout choice, i18n) and `src/services/api.test.js`
(`request()` with a stubbed `fetch`: success, `{detail}` errors, unreadable 2xx, 503 allowed,
network failure, timeout message, user cancel).

## Known limitations

- There are no component (DOM) tests; adding them would need new dev dependencies
  (e.g. Vitest + Testing Library).
- "No confirmed answer" vs "Not found" is guessed from the answer text (`/verif/`), which only
  works for English answers; an explicit outcome field from the backend would be better.
- "Search all bank documents instead" clears the PDF scope but does not delete the uploaded PDF
  from the server; only "Remove PDF" does.
- The backend's CORS middleware may not list `X-Request-ID` in `expose_headers`, so cross-origin
  the browser cannot read that header. The frontend sends its own ID, which the backend reuses,
  so the reference shown to users still matches the server logs.
