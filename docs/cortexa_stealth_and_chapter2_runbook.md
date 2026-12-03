Gemini said
Cortexa Stealth & Meta Measurement Architecture (Chapter 2)

Scope & Accuracy Note: Cortexa (stealth_open_page / click / type) is an internal/custom or specialized automation interface rather than a single universal public CLI with fixed flags—treat the stealth_* calls and pacing rules below as a reference operational pattern aligned with standard stealth-browser and anti-bot hygiene. Likewise, Chapter 2 (2.1–2.6) is mapped to Meta's Events Manager / Ads Manager measurement stack; exact button labels and menu placements in Meta's UI shift periodically.

Part 1: Configuring & Running Cortexa Stealth Without Bot Flags

Meta's anti-automation and session-integrity systems evaluate both environment/fingerprint consistency (browser properties, TLS/proxy alignment, session persistence) and behavioral telemetry (timing cadence, pointer/focus patterns, request bursts).
   
Anchor Browser

1. API-First Architecture (Keep Browser Automation Minimal)

Use a headless/stealth browser only when JavaScript execution, interactive UI state, or authenticated session flows require a real DOM.

Prefer direct APIs for data & events: Send server events, conversion payloads, and reporting pulls via authenticated HTTP/API endpoints (such as Meta Conversions API / Graph API) rather than clicking through web UIs on a schedule.

Isolate browser tasks to interactive boundaries: Use stealth_open_page, click, and type only for steps that genuinely depend on rendered client state, and cache/reuse session state across runs instead of re-logging in repeatedly.

Eliminate high-frequency polling: Never run tight while loops or sub-second status checks against live pages; poll APIs with backoff if async jobs are involved.

2. Environment, Profile & Proxy Hygiene

Behavioral pacing fails if the underlying browser session looks synthetic or unstable.

Persistent profile per identity/workspace: Reuse a dedicated browser profile directory so cookies, localStorage, fonts, and browser history accumulate naturally rather than starting blank every run.

Consistent geo, timezone, and language: Align proxy exit IP location with the browser's timezone, locale/Accept-Language, and viewport expectations; avoid mid-session IP rotation or datacenter subnets commonly flagged for automation.

Clean launch/fingerprint posture: Ensure automation flags are suppressed and hardware/WebGL/user-agent signals match a standard desktop or mobile profile without contradictory overrides.

3. Pacing & Action Patterns (stealth_open_page, click, type)

Avoid uniform sleep(1000) intervals, instant form fills, or rapid multi-tab bursts.

Navigation (stealth_open_page):

Wait for meaningful content readiness (domcontentloaded / networkidle or target element visibility) rather than firing actions before layout settles.

Add jittered dwell time (e.g., randomized 1.8s–5.5s pauses) after page load before interacting, mimicking a human scanning the viewport.

Space consecutive navigations naturally; avoid opening dozens of pages in parallel from one profile.

Pointer & Clicks (click):

Scroll targets into view smoothly before clicking instead of jumping straight to coordinates.

Use human-like pre-click pauses (e.g., 250ms–900ms after hover/scroll) and realistic post-click settle delays (600ms–2000ms) before the next action.

Never fire rapid duplicate clicks on submit/save buttons; wait for UI confirmation or state change.

Text Entry (type):

Focus the input field first, pause briefly (150ms–500ms), and type character-by-character with variable inter-keystroke intervals (e.g., 45ms–160ms with occasional longer pauses at word/field boundaries) rather than instantaneous value injection.

When replacing existing text, select/clear naturally and pause briefly before typing the new value.

4. Operational Guardrails & Fail-Safes

Jitter + bounded backoff: Apply randomized jitter to every delay and exponential backoff (30s → 2m → 10m, capped) on HTTP 429/rate limits, timeouts, or verification challenges.

Hard stop on challenges/checkpoints: If a CAPTCHA, unusual-activity checkpoint, or login wall appears, halt automated clicks immediately, log the session state, and hand off for manual review rather than retrying in a loop.

Rate budgets: Cap actions per minute and per session, and distribute runs across realistic active hours instead of 24/7 metronomic cron jobs.

Plaintext
[Scheduled Trigger]
       │
       ├──► Direct API / CAPI / Graph API? ──► Yes ──► Authenticated Request + Jitter/Backoff
       │
       └──► UI / JS Required?
                 │
                 ▼
       [Persistent Profile + Matching Proxy/Locale]
                 │
                 ▼
       stealth_open_page ──► Settle & Random Dwell (1.8s–5.5s)
                 │
                 ▼
       Scroll into View ──► Pre-Action Pause (0.25s–0.9s)
                 │
                 ▼
       click / type (variable keystroke & step jitter)
                 │
                 ▼
       Checkpoint / Challenge? ──► Yes ──► Stop & Alert (No Retry Loop)

Part 2: Chapter 2 (2.1–2.6) — Step-by-Step Navigation & UI Actions

Note on Chapter 2 Numbering: "Chapter 2 (2.1–2.6)" refers to the measurement modules listed in your prompt (Identity Graph, Attribution Window, AEM, Offline Conversions). Because Meta's interface updates labels over time, verify exact screen names in your active Meta Business Suite / Events Manager / Ads Manager view before saving changes.

2.1 Identity Graph & Event Match Quality (EMQ)

Meta's identity graph links browser, app, and server events to user accounts using deterministic identifiers (fbclid, fbc, fbp, external IDs) and hashed customer parameters (em, ph, fn, ln, ct, st, zp, country).
   
Ryze AI

Navigate: Open Meta Events Manager ([business.facebook.com/events_manager2](https://business.facebook.com/events_manager2)) and select your Data Source / Dataset (Pixel).

Inspect Match Quality: Go to the Events tab (or Overview), select a key conversion event (e.g., Purchase, Lead, CompleteRegistration), and open its Event Match Quality / details panel.

Configure Automatic Advanced Matching (Browser):

Open Settings for the selected Dataset/Pixel.

Locate Automatic Advanced Matching, toggle it On, and expand the parameter list to enable matching fields (such as Email, Phone, First Name, Last Name, City, State, Zip, External ID) where compliant with your privacy policy.

Verify Server / CAPI Identity Parameters: Confirm your server/CAPI integration forwards event_id (for deduplication with browser events), fbc/fbp cookies or fbclid, and normalized SHA-256 hashed user parameters, then check Test Events to confirm matching signals arrive cleanly.
   
Medium

2.2 Attribution Window Configuration

Attribution windows define how long after an ad click or view Meta credits a conversion to an ad.

Navigate: Open Meta Ads Manager (adsmanager.facebook.com) and select Create (for a new campaign) or open an existing Ad Set and click Edit.

Choose Conversion Location & Performance Goal: In the Ad Set setup, select your Conversion location (e.g., Website, App, Messenger/Calls) and Performance goal (e.g., Maximize number of conversions or Maximize conversion value).

Set the Attribution Setting:

Scroll to the Attribution setting section inside the Ad Set.

Click Edit (or open the attribution window selector).

Select your desired Click-through window (e.g., 7-day click or 1-day click) and View-through window (e.g., 1-day view or Off, depending on your campaign/objective availability).

Save & Align Reporting Columns: Click Publish / Save on the Ad Set. In Ads Manager, click Columns → Customize Columns → Attribution to verify your reporting columns match the attribution windows you are evaluating.

2.3 Aggregated Event Measurement (AEM)

Aggregated Event Measurement governs privacy-safe event measurement and prioritization across web/app signals.

Navigate: Go to Meta Events Manager and select your Dataset / Pixel.
   
Stape

Open AEM / Event Configuration:

Go to the Settings tab (or Aggregated Event Measurement section if displayed in your Events Manager navigation).

Click Configure events / Manage events (or View event setup depending on the current Events Manager layout).

Select & Prioritize Conversion Events:

Choose the Dataset / Pixel and Domain (if prompted).

Add or order your priority conversion events (such as Purchase at highest priority, followed by key funnel events like InitiateCheckout, AddToCart, or Lead) and set any required value/conversion parameters shown in the modal.

Apply Changes: Click Save / Apply and confirm the status shows active without configuration warnings.

2.4 Offline Conversions Setup (Dataset, CRM/CAPI & Upload)

Offline conversions connect post-click or non-web outcomes (CRM deals, phone sales, store/POS transactions) back to Meta ad interactions.
   
Medium

Create or Select a Dataset:

In Meta Events Manager, go to Data Sources and click Add / Connect data (or select an existing Dataset).
   
Stape

Choose Offline / CRM / Dataset as prompted, enter a clear Dataset name (e.g., CRM Offline Conversions), and click Create.

Assign Permissions & Access Token (for API / CRM Sync):

In Meta Business Settings → Data Sources → Datasets (or Events Manager → Settings), assign the dataset to the relevant Ad Account(s) and People/Partners.

Generate a Conversions API access token under Events Manager → Settings (or via your partner/CRM integration) and store it securely.
   
Ryze AI

Send Offline Events (Automated API/CRM or Manual CSV):

Automated (Recommended): Connect your CRM, webhook, or server pipeline via Conversions API / partner integration, sending event_name, event_time (ISO/epoch timestamp), hashed customer fields (em, ph, etc.), fbclid (when captured), and value/currency.
   
Medium

Manual upload: Inside the dataset, click Upload events / Upload offline events, select your CSV/TSV file, map columns to Meta's fields (Email, Phone, Event Name, Event Time, Value, Currency), and click Start upload.

Verify in Test Events & Ads Manager: Check Test Events for incoming offline events, then in Ads Manager open Columns → Customize Columns to include offline/conversion metrics and confirm attribution.

2.5 End-to-End Verification Checklist (Chapter 2)

Identity Graph: Confirm Event Match Quality is active with clean hashed fields and event_id deduplication.

Attribution Window: Confirm the Ad Set attribution setting matches your sales cycle and reporting columns.

AEM: Confirm priority events are saved with zero validation errors.

Offline Conversions: Confirm timestamps are accurate, PII is properly formatted/hashed, and events appear in Events Manager and Ads Manager.

2.6 Quick Reference Matrix (2.1–2.4)
Module	Primary Surface	Key Action / Setting	Primary Verification View
2.1 Identity Graph	Events Manager → Dataset → Settings	Enable Automatic Advanced Matching & pass hashed user data / event_id	Event Match Quality & Test Events
2.2 Attribution Window	Ads Manager → Ad Set → Attribution setting	Select click-through & view-through windows	Ad Set summary & Customize Columns
2.3 AEM	Events Manager → Settings / AEM	Configure & order priority conversion events	Events Manager event status
2.4 Offline Conversions	Events Manager / Business Settings	Create Dataset, link Ad Account, send via CAPI/CRM or CSV	Test Events & Ads Manager columns
How would you like to build on this next?
Draft a Cortexa pacing and retry config
Map CRM fields to Meta offline events
Troubleshoot low Event Match Quality