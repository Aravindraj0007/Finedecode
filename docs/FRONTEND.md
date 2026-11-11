# FinDecode Frontend

React 19 + Vite 8 single-page app for asking banking questions and reading cited answers.
Plain CSS, no UI framework, no runtime dependencies beyond `react` and `react-dom`.

## Run and build

```bash
cd frontend
cp .env.example .env        # then edit VITE_API_BASE_URL if the backend is not on localhost:8000
npm ci
npm run dev                 # http://localhost:5173
npm run lint                # oxlint
npm test                    # Node's built-in test runner (src/utils.test.js), no extra packages
npm run build               # production bundle in dist/
npm run preview             # serve dist/ locally
```

### Environment variable

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Base URL of the FastAPI backend, without a trailing slash. Read at build time. |

## Structure

```
frontend/
  index.html                 page shell, Google Fonts (Fraunces + Inter), favicon
  .env.example               VITE_API_BASE_URL
  src/
    main.jsx                 mounts <App />
    App.jsx                  conversation state + calls to the API (no markup details)
    App.css                  component styles
    index.css                design tokens (colours, radii, shadows, fonts), light/dark theme, base styles
    utils.js                 pure helpers: PDF validation, error formatting, clarified query, bank colours
    utils.test.js            tests for utils.js (node --test)
    services/
      api.js                 fetch wrapper + one function per endpoint
      audio.js               voice note -> base64, audio_base64 -> playable URL
    components/
      WelcomePanel.jsx       first-run empty state: intro, example questions, how it works
      ChatMessage.jsx        one user / assistant / note message (incl. synthetic comparison table)
      Citations.jsx          source cards: bank badge, document, "Page N", quoted clause
      AgentTrace.jsx         collapsible "How this answer was found" (agent steps + timings)
      LanguageChoice.jsx     English / हिन्दी / தமிழ் buttons when voice language is unclear
      Composer.jsx           text box, attach PDF, microphone, send, @compare shortcut
      UploadStatus.jsx       chips: uploading, active PDF scope (removable), voice note ready
      HealthBadge.jsx        polls /api/health every 60 s
      ComparePanel.jsx       @compare form (synthetic demo data)
```

### Data flow

`App.jsx` owns the message list. Components receive data and callbacks as props; only
`App`, `ComparePanel` and `HealthBadge` call the API, always through `services/api.js`.

## API contract used

All requests go through `request()` in `services/api.js`, which:

- prefixes `VITE_API_BASE_URL`;
- sends a client-generated `X-Request-ID` (the backend accepts `[A-Za-z0-9._-]{1,64}` and echoes it);
- aborts after a timeout (chat 190 s, upload 180 s, health 10 s, others 30 s);
- on HTTP 4xx/5xx reads `{detail}` (string, or FastAPI's validation list) and throws an
  `ApiError` whose message ends with `Reference: <request id>` so users can report the issue.

| Function | Endpoint | Notes |
| --- | --- | --- |
| `askQuestion(payload)` | `POST /api/chat/query` | Body: `query`, or `audio_base64` + `audio_filename`, or `confirmed_english_text` + `language`; plus optional `document_name`, `include_audio_response`. |
| `uploadDocument(file)` | `POST /api/upload/document` | multipart `file`. Client checks `.pdf` extension, PDF MIME type and size ≤ 20 MB first; the server also checks the `%PDF` magic bytes. |
| `getHealth()` | `GET /api/health` | 200 `healthy` or 503 `degraded` (both have a body). Network failure = offline. |
| `getCompareCategories()`, `getCompareBanks()`, `runComparison()` | `/api/compare/*` | Synthetic demo dataset; always labelled "Synthetic demo data — not official bank offers". |

How chat response fields are shown:

| Field | UI |
| --- | --- |
| `answer` | Plain text (`white-space: pre-wrap`). Never rendered as HTML; no `dangerouslySetInnerHTML`. |
| `warning` | Amber callout "Please double-check this answer" above the answer. |
| `no_results` | Calm grey callout "Not found in the documents". |
| `citations[]` | Source cards: bank badge (colour per bank), `document_name`, `Page {page}` (1-based PDF page), quoted `clause_text`. |
| `agent_trace[]`, `timings_ms` | Collapsed `<details>` "How this answer was found". |
| `needs_clarification`, `clarifying_question` | Shown as an assistant question; the composer shows "Replying to …". The reply is sent as a new query `"<original question> — <reply>"`. |
| `needs_language_selection`, `pending_english_text` | Language buttons; the choice is sent as `confirmed_english_text` + `language`. |
| `disclaimer` | Small muted note under the answer. |
| `audio_base64`, `audio_content_type` | `<audio>` player. "Listen" on an earlier text answer re-sends that query with `include_audio_response: true`. |
| `language` | Small tag (English / हिन्दी / தமிழ்). |

Uploading a PDF scopes later questions to it (`document_name`). The scope chip under the
composer has a × button to go back to searching all documents.

## Behaviour and accessibility

- Enter sends, Shift+Enter inserts a newline; Enter is ignored while an IME (Hindi/Tamil keyboard) is composing.
- Double submit is blocked with a ref (not just disabled state), and Send shows a spinner while waiting.
- The message list is `role="log"` (polite live region); errors use `role="alert"` and can be dismissed.
- Icon buttons have `aria-label`s and tooltips; all controls have visible `:focus-visible` rings.
- Layout works from 360 px wide; the comparison table scrolls horizontally inside its card.
- Animations are disabled when the user prefers reduced motion.

## Design choices

- **Palette:** deep navy ink (`#0f2233`) and deep teal primary (`#145c66`) for a calm, trustworthy
  feel, on a warm off-white background, with one saffron accent (`#a94f1b`) for highlights such as
  step numbers, quoted clauses and the "synthetic data" label. All tokens are CSS variables in
  `index.css`; dark mode redefines them under `prefers-color-scheme: dark`.
- **Contrast:** every text/background pair in both themes was checked at ≥ 4.5:1 (most ≥ 6:1).
- **Typography:** Fraunces (a soft serif) for headings, Inter for interface text; system and Noto
  fallbacks cover Devanagari and Tamil.
- **First run:** a welcome card explains what FinDecode does, offers example questions (including
  Hindi and Tamil) that send on click, and shows a three-step "How it works" strip.
- **Answers:** rounded cards with soft shadows; sources are listed (not hidden) because the page
  citation is the product's main promise. Warnings and "not found" are visually distinct but calm.

## Known limitations

- At the time of writing the backend's CORS middleware does not list `X-Request-ID` in
  `expose_headers`, so the browser cannot read that response header cross-origin. The frontend
  therefore sends its own ID, which the backend reuses, so the "Reference" shown to users still
  matches the server logs. Adding `expose_headers=["X-Request-ID"]` on the backend is harmless.
- "Listen" on an old answer re-runs the full query to get audio, so the spoken text can differ slightly
  from the displayed answer.
- There are no component (DOM) tests; adding them would need new dev dependencies (e.g. Vitest + Testing Library).
