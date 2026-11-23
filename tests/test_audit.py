"""Tests for the read-only audit. The HTTP layer is faked, so no network is used.

Run with:
  python -m pytest tests/
  python tests/test_audit.py      # also works without pytest
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import onboard

LOC = "LOC_EXAMPLE_123"


def make_http(routes, calls=None):
    """routes maps a path substring to a body, or to an int status code to simulate an error."""

    def http(method, url, headers, params):
        if calls is not None:
            calls.append((method, url, headers, params))
        for needle, body in routes.items():
            if needle in url:
                if isinstance(body, int):
                    return body, {}
                return 200, body
        return 404, {}

    return http


GOOD = {
    "/calendars/": {"calendars": [{"name": "Strategy Call", "teamMembers": [{"userId": "u1"}]}]},
    "/opportunities/pipelines": {"pipelines": [{"name": "Sales"}]},
    "/customValues": {"customValues": [{"name": "Business Name", "value": "Acme Fitness"}]},
    "/phone-system/numbers": {"numbers": [{"phoneNumber": "+15550100199"}]},
    "/workflows/": {"workflows": [{"name": "New lead follow-up"}]},
    "/contacts/": {"contacts": [{"id": "c1"}], "meta": {"total": 12}},
}


def _run(routes, config=None, calls=None):
    client = onboard.GHLClient("fake-token", http=make_http(routes, calls))
    return {n: (s, d) for n, s, d in onboard.run_audit(client, LOC, config)}


def test_clean_account_scores_high():
    res = _run(GOOD, {"old_brand_words": ["Old Agency Name"]})
    assert all(s == onboard.PASS for s, _ in res.values())
    assert onboard.score([(n, s, d) for n, (s, d) in res.items()]) == 100


def test_calendar_without_team_member_warns():
    routes = dict(GOOD)
    routes["/calendars/"] = {"calendars": [{"name": "Strategy Call", "teamMembers": []}]}
    assert _run(routes)["Calendars"][0] == onboard.WARN


def test_no_pipelines_fails():
    routes = dict(GOOD)
    routes["/opportunities/pipelines"] = {"pipelines": []}
    assert _run(routes)["Pipelines"][0] == onboard.FAIL


def test_blank_custom_values_warn():
    routes = dict(GOOD)
    routes["/customValues"] = {"customValues": [{"name": "Phone", "value": ""}, {"name": "Name", "value": "Acme"}]}
    status, detail = _run(routes)["Custom values"]
    assert status == onboard.WARN and "Phone" in detail


def test_old_branding_fails():
    routes = dict(GOOD)
    routes["/workflows/"] = {"workflows": [{"name": "Old Agency Name welcome text"}]}
    status, detail = _run(routes, {"old_brand_words": ["old agency name"]})["Old branding"]
    assert status == onboard.FAIL and "old agency name" in detail


def test_endpoint_error_becomes_could_not_check():
    routes = dict(GOOD)
    routes["/workflows/"] = 500
    res = _run(routes)
    assert res["Workflows"][0] == onboard.UNKNOWN
    assert res["Calendars"][0] == onboard.PASS  # the rest still ran


def test_unchecked_items_are_left_out_of_score():
    results = [("A", onboard.PASS, ""), ("B", onboard.UNKNOWN, "")]
    assert onboard.score(results) == 100
    assert onboard.score([("A", onboard.UNKNOWN, "")]) is None


def test_only_get_requests_with_required_headers():
    calls = []
    _run(GOOD, calls=calls)
    assert calls
    for method, url, headers, _ in calls:
        assert method == "GET"
        assert url.startswith("https://services.leadconnectorhq.com")
        assert headers["Authorization"] == "Bearer fake-token"
        assert headers["Version"] == "2021-07-28"
        assert headers["User-Agent"]


def test_report_renders_table():
    results = onboard.run_audit(onboard.GHLClient("t", http=make_http(GOOD)), LOC)
    text = onboard.render_audit(results, LOC)
    assert "| Calendars | PASS |" in text and "Score:" in text


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"FAIL {name}: {exc!r}")
    sys.exit(1 if failed else 0)
