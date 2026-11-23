#!/usr/bin/env python3
"""GoHighLevel client onboarding: checklist generator and read-only sub-account audit.

  python onboard.py checklist intake.json
  python onboard.py audit --location LOCATION_ID
  python onboard.py all intake.json --location LOCATION_ID

The audit only sends GET requests. It never writes to GoHighLevel.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_CONFIG = {
    "old_brand_words": [],
    "base_url": "https://services.leadconnectorhq.com",
    "api_version": "2021-07-28",
    "blank_value_warn_limit": 0,
}
USER_AGENT = "ghl-client-onboarding/1.0 (+https://github.com/yousiful/ghl-client-onboarding)"

PASS, WARN, FAIL, UNKNOWN = "pass", "warn", "fail", "could not check"


# ---------------------------------------------------------------------------
# Config and env
# ---------------------------------------------------------------------------

def load_env(path=".env"):
    """Load KEY=value lines from a .env file into os.environ (existing vars win)."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path=None):
    cfg = dict(DEFAULT_CONFIG)
    p = Path(path) if path else Path("config.json")
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf-8")))
    elif path:
        raise SystemExit(f"Config file not found: {path}")
    return cfg


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "client"


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------

FIELD_LABELS = {
    "business_name": "business name",
    "legal_name": "legal name",
    "website": "website",
    "phone": "phone",
    "email": "email",
    "address": "address",
    "timezone": "time zone",
    "offer": "offer",
    "price": "price",
    "ideal_customer": "ideal customer",
    "ad_spend": "current ad spend",
    "meta_ad_account_id": "Meta ad account id",
    "meta_page_id": "Meta page id",
    "brand_colors": "brand colors",
    "logo_url": "logo link",
    "availability": "calendar availability",
    "call_length_minutes": "call length",
    "call_attendees": "who joins calls",
    "ein": "EIN",
    "business_type": "business type",
    "terms_url": "terms link",
    "privacy_url": "privacy link",
}

# (section, item text, intake fields the item needs)
CHECKLIST = [
    ("1. Access", "Create the sub-account and set the time zone", ["business_name", "timezone"]),
    ("1. Access", "Invite the client owner as a user", ["email"]),
    ("1. Access", "Get Meta ad account and page access (partner request)", ["meta_ad_account_id", "meta_page_id"]),
    ("2. A2P registration", "Submit the brand registration (legal name, EIN, business type)", ["legal_name", "ein", "business_type"]),
    ("2. A2P registration", "Confirm the website and address match the brand registration", ["website", "address"]),
    ("2. A2P registration", "Publish terms and privacy pages with the SMS consent language", ["terms_url", "privacy_url"]),
    ("2. A2P registration", "Submit the campaign use case and sample messages", ["offer", "legal_name"]),
    ("3. Calendar", "Create the booking calendar with the right availability", ["availability", "timezone"]),
    ("3. Calendar", "Set the call length and buffer", ["call_length_minutes"]),
    ("3. Calendar", "Assign team members who join calls", ["call_attendees"]),
    ("4. Pipeline", "Build the sales pipeline stages for this offer", ["offer"]),
    ("4. Pipeline", "Set the offer price on the opportunity value", ["price"]),
    ("5. Custom values", "Fill business name, phone, email, address, website", ["business_name", "phone", "email", "address", "website"]),
    ("5. Custom values", "Fill brand colors and logo", ["brand_colors", "logo_url"]),
    ("5. Custom values", "Fill terms and privacy links", ["terms_url", "privacy_url"]),
    ("5. Custom values", "Search the account for leftover snapshot branding", []),
    ("6. Workflows", "Turn on the new-lead follow-up workflow", ["offer", "phone"]),
    ("6. Workflows", "Turn on booking confirmation and reminder workflows", ["availability"]),
    ("6. Workflows", "Turn on SMS steps only after A2P is approved", ["ein", "business_type"]),
    ("7. Ads", "Connect the Meta ad account and page in the sub-account", ["meta_ad_account_id", "meta_page_id"]),
    ("7. Ads", "Agree on starting budget and build the first campaign", ["ad_spend", "ideal_customer"]),
    ("8. Test lead", "Submit a test lead and confirm it lands in the pipeline", ["email", "phone"]),
    ("8. Test lead", "Book a test call and check the reminders", ["availability", "call_attendees"]),
    ("9. Launch", "Run `python onboard.py audit` and clear every fail", []),
    ("9. Launch", "Send the client the launch summary and turn ads on", []),
]


def _filled(intake, key):
    value = intake.get(key)
    return value is not None and str(value).strip() != ""


def build_checklist(intake):
    """Return a list of (section, text, missing_field_labels) tuples."""
    rows = []
    for section, text, needs in CHECKLIST:
        missing = [FIELD_LABELS[k] for k in needs if not _filled(intake, k)]
        rows.append((section, text, missing))
    return rows


def render_checklist(intake):
    name = intake.get("business_name") or "New client"
    rows = build_checklist(intake)
    blocked = sum(1 for _, _, m in rows if m)
    lines = [
        f"# Onboarding checklist: {name}",
        "",
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d')}. "
        f"{len(rows) - blocked} ready, {blocked} blocked by missing intake info.",
        "",
    ]
    current = None
    for section, text, missing in rows:
        if section != current:
            lines += ["", f"## {section}", ""]
            current = section
        if missing:
            lines.append(f"- [ ] **BLOCKED** {text} (missing: {', '.join(missing)})")
        else:
            lines.append(f"- [ ] {text}")
    if blocked:
        lines += ["", "## Ask the client for", ""]
        needed = []
        for _, _, missing in rows:
            for m in missing:
                if m not in needed:
                    needed.append(m)
        lines += [f"- {m}" for m in needed]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# GHL client (read-only, injectable HTTP)
# ---------------------------------------------------------------------------

class GHLError(Exception):
    pass


def default_http(method, url, headers, params):
    import requests  # imported here so tests never need the network layer

    resp = requests.request(method, url, headers=headers, params=params, timeout=30)
    try:
        body = resp.json()
    except ValueError:
        body = {}
    return resp.status_code, body


class GHLClient:
    """Read-only GoHighLevel client. Only GET is ever sent."""

    def __init__(self, token, config=None, http=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.base = cfg["base_url"].rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Version": cfg["api_version"],
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        self.http = http or default_http

    def get(self, path, params=None):
        status, body = self.http("GET", self.base + path, self.headers, params or {})
        if status < 200 or status >= 300:
            raise GHLError(f"HTTP {status} on {path}")
        return body


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

def _items(body, *keys):
    """Pull a list out of a response that may be a list or a dict with one of keys."""
    if isinstance(body, list):
        return body
    for k in keys:
        if isinstance(body.get(k), list):
            return body[k]
    return []


def _check_calendars(client, loc, cfg, ctx):
    cals = _items(client.get("/calendars/", {"locationId": loc}), "calendars")
    ctx["texts"] += [c.get("name", "") for c in cals]
    if not cals:
        return FAIL, "No calendars found."
    bare = [c.get("name", "(unnamed)") for c in cals if not c.get("teamMembers")]
    if bare:
        return WARN, f"{len(cals)} calendars, no team member on: {', '.join(bare)}"
    return PASS, f"{len(cals)} calendars, all have team members."


def _check_pipelines(client, loc, cfg, ctx):
    pipes = _items(client.get("/opportunities/pipelines", {"locationId": loc}), "pipelines")
    ctx["texts"] += [p.get("name", "") for p in pipes]
    if not pipes:
        return FAIL, "No pipelines found."
    return PASS, f"{len(pipes)} pipelines."


def _check_custom_values(client, loc, cfg, ctx):
    vals = _items(client.get(f"/locations/{loc}/customValues"), "customValues")
    for v in vals:
        ctx["texts"] += [str(v.get("name", "")), str(v.get("value", ""))]
    if not vals:
        return WARN, "No custom values found."
    blank = [v.get("name", "(unnamed)") for v in vals if not str(v.get("value") or "").strip()]
    if len(blank) > cfg["blank_value_warn_limit"]:
        return WARN, f"{len(blank)} of {len(vals)} blank: {', '.join(blank[:10])}"
    return PASS, f"{len(vals)} custom values, {len(blank)} blank."


def _check_phones(client, loc, cfg, ctx):
    nums = _items(client.get(f"/phone-system/numbers/location/{loc}"), "numbers", "phoneNumbers")
    if not nums:
        return WARN, "No phone numbers on the account."
    return PASS, f"{len(nums)} phone numbers."


def _check_workflows(client, loc, cfg, ctx):
    wfs = _items(client.get("/workflows/", {"locationId": loc}), "workflows")
    ctx["texts"] += [w.get("name", "") for w in wfs]
    if not wfs:
        return FAIL, "No workflows found."
    return PASS, f"{len(wfs)} workflows."


def _check_contacts(client, loc, cfg, ctx):
    body = client.get("/contacts/", {"locationId": loc, "limit": 1})
    total = (body.get("meta") or {}).get("total")
    if total is None:
        total = len(_items(body, "contacts"))
    if total == 0:
        return WARN, "0 contacts. Expected before the test lead, not after."
    return PASS, f"{total} contacts."


AUDIT_CHECKS = [
    ("Calendars", _check_calendars),
    ("Pipelines", _check_pipelines),
    ("Custom values", _check_custom_values),
    ("Phone numbers", _check_phones),
    ("Workflows", _check_workflows),
    ("Contacts", _check_contacts),
]


def _check_branding(cfg, ctx):
    words = [w for w in cfg["old_brand_words"] if w.strip()]
    if not words:
        return WARN, "No old_brand_words set in config, branding not checked."
    blob = "\n".join(ctx["texts"]).lower()
    hits = [w for w in words if w.lower() in blob]
    if hits:
        return FAIL, f"Found old branding: {', '.join(hits)}"
    return PASS, "No old brand words found in calendars, pipelines, workflows, or custom values."


def run_audit(client, location, config=None):
    """Run every check. Returns a list of (name, status, detail). Never raises on API errors."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    ctx = {"texts": []}
    results = []
    for name, fn in AUDIT_CHECKS:
        try:
            status, detail = fn(client, location, cfg, ctx)
        except Exception as exc:  # any endpoint error becomes "could not check"
            status, detail = UNKNOWN, f"{type(exc).__name__}: {exc}"
        results.append((name, status, detail))
    results.append(("Old branding", *_check_branding(cfg, ctx)))
    return results


def score(results):
    """Percent score. pass = 1, warn = 0.5, fail = 0. Unchecked items are left out."""
    weights = {PASS: 1.0, WARN: 0.5, FAIL: 0.0}
    scored = [weights[s] for _, s, _ in results if s in weights]
    if not scored:
        return None
    return round(100 * sum(scored) / len(scored))


def render_audit(results, location):
    pct = score(results)
    counts = {s: sum(1 for _, x, _ in results if x == s) for s in (PASS, WARN, FAIL, UNKNOWN)}
    lines = [
        f"# GHL sub-account audit: {location}",
        "",
        f"Score: **{pct if pct is not None else 'n/a'}%** "
        f"({counts[PASS]} pass, {counts[WARN]} warn, {counts[FAIL]} fail, {counts[UNKNOWN]} could not check)",
        "",
        "Read-only. Nothing in the account was changed.",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for name, status, detail in results:
        lines.append(f"| {name} | {status.upper()} | {detail.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def read_intake(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"Intake file not found: {path}")
    except ValueError as exc:
        raise SystemExit(f"Intake file is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise SystemExit("Intake file must be a JSON object.")
    return data


def write_output(outdir, filename, text):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / filename
    path.write_text(text, encoding="utf-8")
    return path


def make_client(config):
    token = os.environ.get("GHL_PIT", "").strip()
    if not token:
        raise SystemExit("GHL_PIT is not set. Put it in .env or export it. See README.")
    return GHLClient(token, config)


def main(argv=None):
    parser = argparse.ArgumentParser(description="GoHighLevel client onboarding tools.")
    parser.add_argument("--config", help="path to config.json (default: ./config.json if present)")
    parser.add_argument("--output-dir", default="output", help="where reports go (default: output)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("checklist", help="build a checklist from intake.json")
    p.add_argument("intake")
    p = sub.add_parser("audit", help="read-only audit of a sub-account")
    p.add_argument("--location", required=True)
    p = sub.add_parser("all", help="checklist and audit in one report")
    p.add_argument("intake")
    p.add_argument("--location", required=True)

    args = parser.parse_args(argv)
    load_env()
    config = load_config(args.config)

    if args.cmd == "checklist":
        intake = read_intake(args.intake)
        path = write_output(args.output_dir, f"{slugify(intake.get('business_name'))}-onboarding-checklist.md",
                            render_checklist(intake))
        print(f"Wrote {path}")
    elif args.cmd == "audit":
        results = run_audit(make_client(config), args.location, config)
        report = render_audit(results, args.location)
        path = write_output(args.output_dir, f"{slugify(args.location)}-audit.md", report)
        print(report)
        print(f"Wrote {path}")
    else:
        intake = read_intake(args.intake)
        results = run_audit(make_client(config), args.location, config)
        combined = render_checklist(intake) + "\n---\n\n" + render_audit(results, args.location)
        path = write_output(args.output_dir, f"{slugify(intake.get('business_name'))}-onboarding-report.md", combined)
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
