# GHL Client Onboarding

Onboard a new GoHighLevel client from one intake form, get a checklist that shows what is blocked, and audit the sub-account before you launch.

![Hero](docs/hero.svg)

Three pieces:

- **Intake form:** a single static HTML page you send the client. They fill it in and send you back an `intake.json`.
- **Checklist:** `onboard.py checklist` turns that file into a step-by-step markdown checklist. Anything the client forgot to give you shows up as blocked.
- **Audit:** `onboard.py audit` reads the GHL sub-account and scores it pass, warn, or fail. It only reads. It never writes.

```bash
python onboard.py checklist intake.json
python onboard.py audit --location LOCATION_ID
python onboard.py all intake.json --location LOCATION_ID
```

---

## Why this exists

A new client onboarding usually runs on email threads. The EIN comes on day six, the brand colors never arrive, and nobody notices the calendar has no team member until the first booking goes nowhere. A2P registration stalls for a week because the legal name did not match the website.

The fix is to ask for everything once, in one form, and to check the finished account the same way every time. The intake form collects what you need. The checklist tells you which steps cannot start yet and exactly what to ask for. The audit catches the things that are easy to miss in a cloned snapshot: blank custom values, calendars with nobody assigned, and the previous client's name still sitting in a workflow.

---

## How it works

![Workflow](docs/workflow.svg)

```mermaid
flowchart LR
    A[intake.html] --> B[intake.json]
    B --> C[onboard.py checklist]
    C --> D[output/slug-onboarding-checklist.md]
    E[onboard.py audit] -->|GET only| F[(GHL sub-account)]
    F --> G[output/location-audit.md]
```

---

## Install

Python 3.10 or later.

```bash
git clone https://github.com/yousiful/ghl-client-onboarding.git
cd ghl-client-onboarding
pip install -r requirements.txt
```

Only `requests` is needed, and only for the audit. The checklist runs on the standard library.

---

## Step 1: send the intake form

Open `intake/intake.html` in a browser to see it. To send it to a client, host the file anywhere that serves static pages, or attach it to an email. There is no backend. Nothing is submitted to a server.

The form asks for:

- business name, legal name, website, phone, email, address, time zone
- offer, price, ideal customer, current ad spend
- Meta ad account id and Facebook page id
- brand colors and logo link
- calendar availability, call length, who joins calls
- EIN and business type for A2P / 10DLC text registration
- terms and privacy links

On submit it checks the fields, then the client can **download `intake.json`** or **copy it to the clipboard** and paste it in a message. See `examples/intake.example.json` for the shape of the file.

---

## Step 2: build the checklist

```bash
python onboard.py checklist intake.json
```

This writes `output/<slug>-onboarding-checklist.md`, where the slug comes from the business name. The checklist has nine sections: access, A2P registration, calendar, pipeline, custom values, workflows, ads, test lead, launch.

Each item lists the intake fields it needs. If one is empty, the item is marked **BLOCKED** and says what is missing. For example, no EIN blocks the A2P brand registration:

```markdown
## 2. A2P registration

- [ ] **BLOCKED** Submit the brand registration (legal name, EIN, business type) (missing: EIN, business type)
- [ ] Confirm the website and address match the brand registration
```

At the bottom is an "Ask the client for" list you can paste straight into a message. Try it with `examples/intake.incomplete.json`.

---

## Step 3: audit the sub-account

The audit is read-only. It sends GET requests and nothing else.

```bash
python onboard.py audit --location LOCATION_ID
```

| Check | Pass | Warn | Fail |
|---|---|---|---|
| Calendars | all have a team member | some have none | no calendars |
| Pipelines | at least one | | none |
| Custom values | none blank | some blank | |
| Phone numbers | at least one | none | |
| Workflows | at least one | | none |
| Contacts | at least one | zero | |
| Old branding | no old brand words found | no words configured | a word was found |

If an endpoint errors (wrong scope, rate limit, outage), that check reports **could not check** and the rest still run. Items that could not be checked are left out of the score.

The score is the percent of checked items passing, with a warn counting as half.

### Getting a Private Integration Token

1. In the sub-account, go to **Settings > Private Integrations**.
2. Create an integration and grant read access for calendars, opportunities, locations (custom values), contacts, workflows, and phone numbers.
3. Copy the token and put it in `.env`. Never put it in code or commit it.

```bash
cp .env.example .env
```

```
GHL_PIT=your_private_integration_token_here
```

The location id is in the sub-account URL.

### Catching leftover snapshot branding

Copy `config.example.json` to `config.json` and list the words from the old client or the template:

```json
{
  "old_brand_words": ["Old Agency Name", "Snapshot Template Co"]
}
```

The audit searches calendar names, pipeline names, workflow names, and custom value names and values for those words, ignoring case.

| Key | Default | What it does |
|---|---|---|
| `old_brand_words` | [] | Words that should not appear anywhere in the new account |
| `base_url` | `https://services.leadconnectorhq.com` | API base |
| `api_version` | `2021-07-28` | Sent as the `Version` header |
| `blank_value_warn_limit` | 0 | How many blank custom values you tolerate before a warning |

---

## Run both

```bash
python onboard.py all intake.json --location LOCATION_ID
```

This writes one combined report, `output/<slug>-onboarding-report.md`, with the checklist first and the audit after it.

Use `--output-dir` to put reports somewhere else and `--config` to point at a config file.

---

## FAQ

**Does the audit change anything in my account?**
No. The client only sends GET requests, and a test checks that. Give the token read-only scopes anyway.

**The API returns 403.**
GoHighLevel rejects requests with no User-Agent header. This tool sets one. If you still get a 403, the token is missing a scope for that endpoint, and that check will show as could not check.

**Can I add my own checklist items?**
Yes. Add a line to the `CHECKLIST` list at the top of the checklist section in `onboard.py`. Each line is a section, the item text, and the intake fields it needs.

**Does the intake form store anything?**
No. It runs entirely in the browser. The file only leaves the page when the client downloads it or copies it.

**Is it safe to commit client intakes?**
No. They hold legal names and tax ids. `.gitignore` already excludes `intake.json` and `output/`.

---

## Running the tests

```bash
python -m pytest tests/
# or without pytest:
python tests/test_checklist.py
python tests/test_audit.py
```

The tests use fake responses. No network calls, no credentials needed.

---

## Want client onboarding done for you?

We set up GoHighLevel sub-accounts end-to-end: A2P registration, calendars, pipelines, workflows, and ads.

- **Sign up:** [freedom.kenjiai.com/finishhere](https://freedom.kenjiai.com/finishhere?utm_source=github&utm_medium=readme&utm_campaign=ghl-client-onboarding)
- **Book a call:** [go.mediatraffics.com/leads](https://go.mediatraffics.com/leads?utm_source=github&utm_medium=readme&utm_campaign=ghl-client-onboarding)
- **Learn more:** [kenjiai.com](https://kenjiai.com/?utm_source=github&utm_medium=readme&utm_campaign=ghl-client-onboarding)

---

## More free tools from us

- **[Kenji Free Websites](https://github.com/yousiful/kenji-free-websites)**: build free sites for local businesses with no website and earn monthly as a Kenji affiliate. Guide in 7 languages.
- **[Kenji Clip Engine](https://github.com/yousiful/kenji-clip-engine)**: turn any YouTube video into captioned vertical clips and post them everywhere through Kenji.
- **[No-Website Finder](https://github.com/yousiful/no-website-finder)**: find local businesses on Google Maps with no website and push them into Kenji to pitch.
- **[Meta Ads Kill Switch](https://github.com/yousiful/meta-ads-kill-switch)**: auto-pause any ad, ad set, or campaign that hits your spend threshold with zero results.
- **[Reel Editing Toolkit](https://github.com/yousiful/reel-editing-toolkit)**: our full animated reel pipeline.
- **[Options Trade Toolkit](https://github.com/yousiful/options-trade-toolkit)**: options pricing, greeks, position sizing and a trade journal.
- **[AI Voice Agent Playbook](https://github.com/yousiful/ai-voice-agent-playbook)**: prompt templates and a linter for AI setter, closer, and receptionist agents.
- **[Voice AI White Label Kit](https://github.com/yousiful/voice-ai-whitelabel-kit)**: agreement template and rebilling margin calculator.
- **[GHL Failed Payment Recovery](https://github.com/yousiful/ghl-failed-payment-recovery)**: win back failed payments from your GoHighLevel clients.

## Feedback and bugs

Something broke, or you want a feature? **[Open an issue](https://github.com/yousiful/ghl-client-onboarding/issues/new/choose)**. We read every one and fix what we can. If this saved you time, a star helps other people find it.

MIT License.
