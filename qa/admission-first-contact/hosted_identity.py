"""Identity checks for this temporary, nonpublishing GitHub Actions workflow."""

import copy
import hashlib
import math
import zipfile
from email.utils import parsedate_to_datetime
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPOSITORY = "YouthOpps/ai-workspace"
WORKFLOW = ".github/workflows/qa-salesforce-rep-compatibility-558.yml"
BRANCH = "qa/salesforce-rep-compatibility-558"
REF = "refs/heads/" + BRANCH
SOURCES = frozenset(("salesforce558redirect",))
PIPELINE = "YouthOpps/data-pipeline"
ISSUE = 558
SUBTREE = "qa/admission-first-contact"
PIPELINE_SHA = "e6e2599f9dabc8eb1ed0ba4f3110e39f8d7f590c"
MAINTAINER_ID = 12278069
UTC_SECOND = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
STARTUP_STATES = frozenset(("queued", "requested", "pending", "waiting"))
STATE_POLLS = 5
POLL_GAP_SECONDS = 2


class IdentityFailure(RuntimeError):
    """Carry only explicit, sanitized GitHub identity mismatches."""

    def __init__(self, reason, fields):
        self.reason = reason
        self.fields = fields
        super().__init__(f"{reason}: {json.dumps(fields, sort_keys=True)}")


class GitHubControlFailure(IdentityFailure):
    """Report the requested GitHub control and safe status metadata only."""


def require(condition, message):
    if not condition:
        raise IdentityFailure(message, {})


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Cache entries remain process-local and are never authority without a fresh 304.
CONTROL_CACHE = {}
CONTROL_POLL_AFTER = {}
CONTROL_AUTH_AFTER = {}
CONTROL_MONOTONIC_AFTER = {}
CONTROL_OPERATION_DEADLINE = time.monotonic() + 600
CONTROL_WAIT_LIMIT = 120
CONTROL_WAIT_METRICS = {"waits": 0, "slept_seconds": 0.0}
CONTROL_METRICS = {
    "requests": 0, "status_200": 0, "status_304": 0,
    "etag_present": 0, "validated_cache_hits": 0,
    "minimum_rate_remaining": None,
}


def control_metrics():
    """Return aggregate counters without endpoints, credentials or body data."""
    return dict(CONTROL_METRICS, **CONTROL_WAIT_METRICS)


def response_etag(headers):
    values = headers.get_all("ETag", [])
    require(len(values) <= 1, "Ambiguous GitHub ETag")
    if not values:
        return None
    value = values[0].strip()
    require(len(value) <= 514 and re.fullmatch(r'(?:W/)?"[\x21\x23-\x7e]*"', value),
            "Invalid GitHub ETag")
    return value


def retain_poll_constraints(headers, key, auth, endpoint):
    """Retain server-directed waits; a long wait defers this finite operation."""
    stamp = time.time()
    for header, target, target_key in (
        ("Retry-After", CONTROL_AUTH_AFTER, auth),
        ("X-Poll-Interval", CONTROL_POLL_AFTER, key),
    ):
        values = headers.get_all(header, [])
        require(len(values) <= 1, "Ambiguous GitHub polling constraint")
        if not values:
            continue
        value = values[0].strip()
        if re.fullmatch(r"[0-9]{1,12}", value):
            deadline = stamp + int(value)
        elif header == "Retry-After":
            try:
                parsed = parsedate_to_datetime(value)
                require(parsed.tzinfo is not None, "Missing GitHub retry timezone")
                deadline = parsed.timestamp()
            except (TypeError, ValueError, OverflowError):
                raise GitHubControlFailure("Unassessed GitHub Retry-After", {"endpoint": endpoint}) from None
        else:
            raise GitHubControlFailure("Unassessed GitHub polling interval", {"endpoint": endpoint})
        require(math.isfinite(deadline) and 0 <= deadline <= 253402300799,
                "Unsupported GitHub polling deadline")
        target[target_key] = max(target.get(target_key, 0), deadline)
        monotonic_key = ("auth", auth) if header == "Retry-After" else ("endpoint", key)
        CONTROL_MONOTONIC_AFTER[monotonic_key] = max(
            CONTROL_MONOTONIC_AFTER.get(monotonic_key, 0),
            time.monotonic() + max(0, deadline - stamp))


def polling_binding():
    """Same hosted job/authentication and boot; no credential leaves memory."""
    token = hashlib.sha256(os.environ["GITHUB_TOKEN"].encode()).hexdigest()
    names = ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT",
             "GITHUB_SHA", "GITHUB_WORKFLOW_REF", "GITHUB_JOB")
    return {"auth": token, "job": {name: os.environ.get(name) for name in names},
            "boot": hashlib.sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest()}


def export_polling_state():
    return {"schema": 1, "binding": polling_binding(),
            "operation_deadline": CONTROL_OPERATION_DEADLINE,
            "auth": [[key, value, CONTROL_MONOTONIC_AFTER.get(("auth", key), 0)]
                     for key, value in CONTROL_AUTH_AFTER.items()],
            "endpoints": [[list(key), value, CONTROL_MONOTONIC_AFTER.get(("endpoint", key), 0)]
                          for key, value in CONTROL_POLL_AFTER.items()]}


def import_polling_state(state):
    """Import only exact-job same-boot MAX constraints; never source authority."""
    global CONTROL_OPERATION_DEADLINE
    require(type(state) is dict and set(state) ==
            {"schema", "binding", "operation_deadline", "auth", "endpoints"}
            and state["schema"] == 1 and state["binding"] == polling_binding(),
            "Polling handoff identity differs")
    deadline = state["operation_deadline"]
    require(type(deadline) in (int, float) and math.isfinite(deadline)
            and 0 <= deadline <= time.monotonic() + 600,
            "Invalid polling operation budget")
    parsed = []
    seen = set()
    for kind in ("auth", "endpoints"):
        require(type(state[kind]) is list and len(state[kind]) <= 1000,
                "Invalid polling handoff capacity")
        for row in state[kind]:
            require(type(row) is list and len(row) == 3, "Invalid polling handoff row")
            key, wall, mono = row
            if kind == "auth":
                require(key == state["binding"]["auth"], "Polling auth binding differs")
                mono_key = ("auth", key)
            else:
                require(type(key) is list and len(key) == 5
                        and key[0] in (REPOSITORY, PIPELINE)
                        and type(key[1]) is str and key[1].startswith("/")
                        and key[2:] == [state["binding"]["auth"], "application/vnd.github+json", "2022-11-28"],
                        "Polling endpoint binding differs")
                key = tuple(key)
                mono_key = ("endpoint", key)
            require(mono_key not in seen, "Duplicate polling handoff entry")
            seen.add(mono_key)
            require(all(type(value) in (int, float) and math.isfinite(value)
                        and 0 <= value <= 253402300799 for value in (wall, mono)),
                    "Invalid polling deadline")
            parsed.append((kind, key, wall, mono, mono_key))
    CONTROL_OPERATION_DEADLINE = min(CONTROL_OPERATION_DEADLINE, deadline)
    for kind, key, wall, mono, mono_key in parsed:
        target = CONTROL_AUTH_AFTER if kind == "auth" else CONTROL_POLL_AFTER
        target[key] = max(target.get(key, 0), wall)
        CONTROL_MONOTONIC_AFTER[mono_key] = max(CONTROL_MONOTONIC_AFTER.get(mono_key, 0), mono)


def wait_for_control(key, auth, endpoint):
    wall = max(CONTROL_POLL_AFTER.get(key, 0), CONTROL_AUTH_AFTER.get(auth, 0))
    mono = max(CONTROL_MONOTONIC_AFTER.get(("endpoint", key), 0),
               CONTROL_MONOTONIC_AFTER.get(("auth", auth), 0))
    start = time.monotonic()
    bound = min(start + CONTROL_WAIT_LIMIT, CONTROL_OPERATION_DEADLINE)
    while True:
        now_mono = time.monotonic()
        delay = max(wall - time.time(), mono - now_mono, 0)
        require(now_mono < CONTROL_OPERATION_DEADLINE, "GitHub control operation budget exhausted")
        if delay <= 0:
            return
        if delay > bound - now_mono:
            raise GitHubControlFailure("GitHub polling deferred", {
                "endpoint": endpoint, "retry_at": wall,
                "bounded_wait_seconds": CONTROL_WAIT_LIMIT,
            })
        CONTROL_WAIT_METRICS["waits"] += 1
        before = time.monotonic()
        time.sleep(min(delay, 30))
        elapsed = time.monotonic() - before
        require(elapsed > 0, "GitHub polling monotonic clock did not advance")
        CONTROL_WAIT_METRICS["slept_seconds"] += elapsed


def _control_json_once(repository, path):
    allowed = (
        repository == REPOSITORY and re.fullmatch(r"/actions/[a-zA-Z0-9/?=_&%-]+", path)
        or repository == PIPELINE and (
            path == "/git/ref/heads/main"
            or re.fullmatch(r"/actions/workflows\?per_page=100&page=[0-9]+", path)
            or re.fullmatch(rf"/issues/{ISSUE}/comments\?per_page=100&page=[1-5]", path)))
    require(allowed, "Unreviewed GitHub control endpoint")
    token = os.environ["GITHUB_TOKEN"]
    auth = hashlib.sha256(token.encode()).hexdigest()
    accept = "application/vnd.github+json"
    api_version = "2022-11-28"
    key = (repository, path, auth, accept, api_version)
    endpoint = f"/repos/{repository}{path}"
    wait_for_control(key, auth, endpoint)
    cached = CONTROL_CACHE.get(key)
    headers = {
        "Accept": accept, "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": api_version,
    }
    if cached:
        require(hashlib.sha256(cached[1]).hexdigest() == cached[2], "Corrupt GitHub cached body")
        headers["If-None-Match"] = cached[0]
    request = urllib.request.Request("https://api.github.com" + endpoint, headers=headers, method="GET")
    response = None
    primary = None
    CONTROL_METRICS["requests"] += 1
    try:
        try:
            response = urllib.request.build_opener(RejectRedirect()).open(request, timeout=15)
        except urllib.error.HTTPError as error:
            response = error
        except urllib.error.URLError:
            raise GitHubControlFailure("GitHub control connection failure", {"endpoint": endpoint}) from None
        status = response.status
        remaining = response.headers.get("X-RateLimit-Remaining")
        if isinstance(remaining, str) and re.fullmatch(r"[0-9]{1,12}", remaining):
            number = int(remaining)
            previous = CONTROL_METRICS["minimum_rate_remaining"]
            CONTROL_METRICS["minimum_rate_remaining"] = number if previous is None else min(number, previous)
        retain_poll_constraints(response.headers, key, auth, endpoint)
        if status not in (200, 304):
            fields = {"endpoint": endpoint, "status": status,
                      "retry_after_present": response.headers.get_all("Retry-After") is not None}
            for header, field in (("X-RateLimit-Limit", "rate_limit"),
                                  ("X-RateLimit-Remaining", "rate_limit_remaining"),
                                  ("X-RateLimit-Reset", "rate_limit_reset"),
                                  ("Retry-After", "retry_after_seconds")):
                value = response.headers.get(header)
                if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value):
                    fields[field] = int(value)
            if (status in (403, 429) and fields.get("rate_limit_remaining") == 0
                    and isinstance(fields.get("rate_limit_reset"), int)):
                reset = fields["rate_limit_reset"] + 2
                require(reset <= 253402300799, "Unsupported GitHub reset deadline")
                CONTROL_AUTH_AFTER[auth] = max(CONTROL_AUTH_AFTER.get(auth, 0), reset)
                mono_key = ("auth", auth)
                CONTROL_MONOTONIC_AFTER[mono_key] = max(
                    CONTROL_MONOTONIC_AFTER.get(mono_key, 0),
                    time.monotonic() + max(0, reset - time.time()))
            raise GitHubControlFailure("GitHub control HTTP failure", fields)
        CONTROL_METRICS["status_" + str(status)] += 1
        etag = response_etag(response.headers)
        if etag is not None:
            CONTROL_METRICS["etag_present"] += 1
        if status == 304:
            require(cached is not None
                    and request.get_header("If-none-match") == cached[0]
                    and (etag is None or etag == cached[0]),
                    "Unmatched GitHub 304 validator")
            require(response.read(1) == b"", "Unexpected GitHub 304 response body")
            payload = cached[1]
        else:
            payload = response.read(2_000_001)
            require(len(payload) <= 2_000_000, "GitHub control response too large")
        parsed = json.loads(payload)
    except BaseException as error:
        primary = error
        raise
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:
                if isinstance(primary, GitHubControlFailure):
                    primary.fields["close_error"] = True
                elif primary is None:
                    raise GitHubControlFailure("GitHub control close failure", {
                        "endpoint": endpoint, "close_error": True,
                    }) from None
    # Only complete, parsed, closed 200 responses may replace the cached body.
    if status == 200:
        if etag is None:
            CONTROL_CACHE.pop(key, None)
        else:
            CONTROL_CACHE[key] = (etag, payload, hashlib.sha256(payload).hexdigest())
    else:
        CONTROL_METRICS["validated_cache_hits"] += 1
    return parsed


def control_json(repository, path):
    """Retry only transient read-only GitHub gateway failures, never publishers."""
    for attempt in range(3):
        try:
            return _control_json_once(repository, path)
        except GitHubControlFailure as error:
            if (error.fields.get("status") not in (502, 503, 504)
                    or error.fields.get("retry_after_present")
                    or error.fields.get("close_error") or attempt == 2):
                raise
            time.sleep(attempt + 1)
    raise IdentityFailure("GitHub metadata retry exhausted", {})


def github_json(path):
    return control_json(REPOSITORY, path)


def nested(row, field):
    for key in field.split("."):
        if type(row) is not dict:
            return None
        row = row.get(key)
    return row


def display(value):
    if type(value) in (bool, int) or value is None:
        return value
    if type(value) is str and re.fullmatch(r"[a-zA-Z0-9_. /@-]{1,165}", value):
        return value
    return f"invalid {type(value).__name__}"


def check_fields(row, expected, reason):
    fields = {}
    for field, wanted in expected.items():
        observed = nested(row, field)
        if type(observed) is not type(wanted) or observed != wanted:
            fields[field] = {"expected": display(wanted), "observed": display(observed)}
    if fields:
        raise IdentityFailure(reason, fields)


def poll_active(path, immutable, kind, select=lambda rows: rows):
    for poll in range(STATE_POLLS):
        row = select(github_json(path))
        check_fields(row, immutable, f"{kind} immutable identity mismatch")
        state = nested(row, "status")
        if state == "in_progress":
            return row
        # Poll only an exact immutable match with a recognized startup status.
        # Terminal states, missing fields or unrelated jobs are not eventuality.
        if type(state) is not str or state not in STARTUP_STATES or poll == STATE_POLLS - 1:
            raise IdentityFailure(
                f"{kind} not active",
                {"status": {"expected": "in_progress", "observed": display(state)},
                 "checks": poll + 1},
            )
        time.sleep(POLL_GAP_SECONDS)


def exact_checkout(head, source, scope_bytes):
    workspace = Path(os.environ["GITHUB_WORKSPACE"])
    required = (
        WORKFLOW, f"{SUBTREE}/hosted_identity.py", f"{SUBTREE}/run.py",
        f"{SUBTREE}/scope-OFF.json", f"{SUBTREE}/reviewer.pem",
        f"{SUBTREE}/{source}/foundation.py", f"{SUBTREE}/{source}/history-manifest.json",
        f"{SUBTREE}/{source}/README.md",
        f"{SUBTREE}/{source}/predecessor.zip",
        f"{SUBTREE}/{source}/canonical-predecessor.zip",
        f"{SUBTREE}/{source}/rep-predecessor.zip",
        f"{SUBTREE}/{source}/reviewed-robots.txt",
    )
    checked_out = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=workspace, timeout=10, text=True,
    ).strip()
    require(checked_out == head, "Checkout head differs from the authorized Actions run")
    for relative in required:
        committed = subprocess.check_output(
            ["git", "show", f"{head}:{relative}"], cwd=workspace, timeout=10,
        )
        local = workspace / relative
        require(local.resolve() == local and local.read_bytes() == committed,
                "Immutable checked-out input differs: " + relative)
        if relative == f"{SUBTREE}/scope-OFF.json":
            require(scope_bytes == committed, "Scope bytes used to authorize differ from the commit")


def verify_approval(scope, scope_sha256):
    head_line = f"Approved Salesforce REP compatibility research head {scope['head_sha']}"
    scope_line = f"Salesforce REP compatibility research scope {scope_sha256}"
    matches = []
    for page in range(1, 6):
        rows = public_pipeline_json(f"/issues/{ISSUE}/comments?per_page=100&page={page}")
        require(type(rows) is list, "Invalid approval comment inventory")
        for comment in rows:
            user = comment.get("user") or {}
            if user.get("id") != MAINTAINER_ID or user.get("type") != "User":
                continue
            lines = (comment.get("body") or "").splitlines()
            if head_line not in lines or scope_line not in lines:
                continue
            comment_id = comment.get("id")
            url = f"https://github.com/{PIPELINE}/issues/{ISSUE}#issuecomment-{comment_id}"
            created = comment.get("created_at")
            require(
                type(comment_id) is int and comment_id > 0
                and comment.get("html_url") == url
                and comment.get("issue_url") == f"https://api.github.com/repos/{PIPELINE}/issues/{ISSUE}"
                and type(created) is str and UTC_SECOND.fullmatch(created)
                and created < scope["created_at"] and comment.get("updated_at") == created
                and lines.count(head_line) == lines.count(scope_line) == 1,
                "Exact maintainer grant is late, altered or malformed",
            )
            matches.append(url)
        if len(rows) < 100:
            break
    else:
        raise RuntimeError("Incomplete approval comment pagination")
    require(len(matches) == 1, "Expected exactly one pre-run unedited maintainer grant")
    return matches[0]


def public_pipeline_json(path):
    """Authenticate the approved read-only public pipeline control endpoints."""
    return control_json(PIPELINE, path)


def verify_predecessor():
    """Require the real sole retired first contact and its intact owned archive."""
    original_id = 47566958560
    original_head = "675650e23dee3a924912399a194d371d12429ee4"
    original_path = ".github/workflows/qa-salesforce-inventory-discovery-558.yml"
    old = github_json(f"/actions/runs/{original_id}/attempts/1")
    check_fields(old, {
        "id": original_id, "run_attempt": 1, "head_sha": original_head,
        "status": "completed", "conclusion": "failure", "path": original_path,
        "workflow_id": 442372663, "head_branch": "qa/salesforce-inventory-discovery-558",
    }, "Original Salesforce owner changed")
    check_fields(github_json(f"/actions/runs/{original_id}"), {
        "id": original_id, "run_attempt": 1, "head_sha": original_head,
        "status": "completed", "conclusion": "failure", "path": original_path,
    }, "Latest predecessor attempt changed")
    workflow = github_json("/actions/workflows/442372663")
    check_fields(workflow, {"id": 442372663, "path": original_path,
                           "state": "disabled_manually"}, "Original owner is not retired")
    history = github_json("/actions/workflows/442372663/runs?per_page=2")
    require(history["total_count"] == 1 and len(history["workflow_runs"]) == 1
            and history["workflow_runs"][0]["id"] == original_id,
            "An unreviewed newer Salesforce owner exists")
    jobs = github_json(f"/actions/runs/{original_id}/attempts/1/jobs?per_page=10")
    require(jobs["total_count"] == 1 and len(jobs["jobs"]) == 1,
            "Original Salesforce job inventory changed")
    check_fields(jobs["jobs"][0], {
        "id": 145820778820, "run_id": original_id, "head_sha": original_head,
        "name": "First contact salesforce558", "conclusion": "failure",
        "run_attempt": 1, "head_branch": "qa/salesforce-inventory-discovery-558",
        "status": "completed",
    }, "Original Salesforce job identity changed")
    artifacts = github_json(f"/actions/runs/{original_id}/artifacts?per_page=2")
    require(artifacts["total_count"] == 1 and len(artifacts["artifacts"]) == 1,
            "Original owned archive inventory changed")
    check_fields(artifacts["artifacts"][0], {
        "id": 15952990016, "expired": False,
        "name": "first-contact-salesforce558-47566958560-1",
        "size_in_bytes": 10868,
        "digest": "sha256:ed9c18e1b344cdbd80daaafb641752ebd56a75edaa4e48f384a93c9ba4797b7c",
        "workflow_run.id": original_id, "workflow_run.head_sha": original_head,
    }, "Original Salesforce archive ownership changed")


def verify_latest_predecessor():
    """Keep the newest acknowledged settlement and both original owners."""
    run_id = 47572393777
    head = "4f1c3ff29fa6abc94994c6fb7e1d54eecf7c1e98"
    path = ".github/workflows/qa-salesforce-robots-redirect-558.yml"
    branch = "qa/salesforce-robots-redirect-558"
    expected = {"id": run_id, "run_attempt": 1, "head_sha": head,
                "status": "completed", "conclusion": "failure", "path": path,
                "head_branch": branch, "workflow_id": 442410938}
    for suffix in ("", "/attempts/1"):
        check_fields(github_json(f"/actions/runs/{run_id}{suffix}"), expected,
                     "Newest Salesforce owner differs")
    check_fields(github_json("/actions/workflows/442410938"), {
        "id": 442410938, "path": path, "state": "disabled_manually",
    }, "Newest Salesforce owner is not retired")
    runs = github_json("/actions/workflows/442410938/runs?per_page=2")
    require(runs["total_count"] == len(runs["workflow_runs"]) == 1,
            "Newest Salesforce workflow inventory differs")
    check_fields(runs["workflow_runs"][0], expected, "Newest attempt history differs")
    jobs = github_json(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=10")
    require(jobs["total_count"] == len(jobs["jobs"]) == 1,
            "Newest Salesforce job inventory differs")
    check_fields(jobs["jobs"][0], {
        "id": 145837963795, "run_id": run_id, "head_sha": head,
        "name": "First contact salesforce558redirect", "run_attempt": 1,
        "head_branch": branch, "status": "completed", "conclusion": "failure",
    }, "Newest Salesforce job differs")
    artifacts = github_json(f"/actions/runs/{run_id}/artifacts?per_page=2")
    require(artifacts["total_count"] == len(artifacts["artifacts"]) == 1,
            "Newest Salesforce artifact inventory differs")
    check_fields(artifacts["artifacts"][0], {
        "id": 15954633315, "expired": False,
        "name": "first-contact-salesforce558redirect-47572393777-1",
        "size_in_bytes": 5319,
        "digest": "sha256:d9aa840bdc50f8dadc3be13ee25a217b5b3ce14b52f3ad140069ab2598fda0a8",
        "workflow_run.id": run_id, "workflow_run.head_sha": head,
    }, "Newest Salesforce archive differs")
    owner = ROOT / "salesforce558redirect"
    require(hashlib.sha256((owner / "predecessor.zip").read_bytes()).hexdigest() ==
            "d9aa840bdc50f8dadc3be13ee25a217b5b3ce14b52f3ad140069ab2598fda0a8",
            "Exact newest retained archive differs")
    with zipfile.ZipFile(owner / "predecessor.zip") as retained:
        state = json.loads(retained.read("acknowledged-state.json"))
        result = json.loads(retained.read("result.json"))
    history = json.loads((owner / "history-manifest.json").read_bytes())
    require(state == history["latest_acknowledged_state"]
            and result["scope"] == history["latest_scope"]
            and result["requests"] == [], "Newest state transfer differs")


def verify_canonical_predecessor():
    """Keep the newest acknowledged settlement and both original owners."""
    run_id = 47578062958
    head = "74479bdee935ec4309eaaddc1f14e83d2d257473"
    path = ".github/workflows/qa-salesforce-robots-continuation-558.yml"
    branch = "qa/salesforce-robots-continuation-558"
    expected = {"id": run_id, "run_attempt": 1, "head_sha": head,
                "status": "completed", "conclusion": "failure", "path": path,
                "head_branch": branch, "workflow_id": 442448883}
    for suffix in ("", "/attempts/1"):
        check_fields(github_json(f"/actions/runs/{run_id}{suffix}"), expected,
                     "Newest Salesforce owner differs")
    check_fields(github_json("/actions/workflows/442448883"), {
        "id": 442448883, "path": path, "state": "disabled_manually",
    }, "Newest Salesforce owner is not retired")
    runs = github_json("/actions/workflows/442448883/runs?per_page=2")
    require(runs["total_count"] == len(runs["workflow_runs"]) == 1,
            "Newest Salesforce workflow inventory differs")
    check_fields(runs["workflow_runs"][0], expected, "Newest attempt history differs")
    jobs = github_json(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=10")
    require(jobs["total_count"] == len(jobs["jobs"]) == 1,
            "Newest Salesforce job inventory differs")
    check_fields(jobs["jobs"][0], {
        "id": 145855913467, "run_id": run_id, "head_sha": head,
        "name": "First contact salesforce558redirect", "run_attempt": 1,
        "head_branch": branch, "status": "completed", "conclusion": "failure",
    }, "Newest Salesforce job differs")
    artifacts = github_json(f"/actions/runs/{run_id}/artifacts?per_page=2")
    require(artifacts["total_count"] == len(artifacts["artifacts"]) == 1,
            "Newest Salesforce artifact inventory differs")
    check_fields(artifacts["artifacts"][0], {
        "id": 15957461625, "expired": False,
        "name": "first-contact-salesforce558redirect-47578062958-1",
        "size_in_bytes": 36976,
        "digest": "sha256:a7fb0adfd430d19e98816039537b41d668b9d314ceb4ec94a214b4006a6c7aa1",
        "workflow_run.id": run_id, "workflow_run.head_sha": head,
    }, "Newest Salesforce archive differs")
    owner = ROOT / "salesforce558redirect"
    require(hashlib.sha256((owner / "canonical-predecessor.zip").read_bytes()).hexdigest() ==
            "a7fb0adfd430d19e98816039537b41d668b9d314ceb4ec94a214b4006a6c7aa1",
            "Exact newest retained archive differs")
    with zipfile.ZipFile(owner / "canonical-predecessor.zip") as retained:
        state = json.loads(retained.read("acknowledged-state.json"))
        result = json.loads(retained.read("result.json"))
    history = json.loads((owner / "history-manifest.json").read_bytes())
    require(state == history["canonical_pending_state"]
            and result["scope"] == history["canonical_predecessor_scope"]
            and len(result["requests"]) == 2, "Newest state transfer differs")


def verify_rep_predecessor():
    """Keep the newest acknowledged settlement and both original owners."""
    run_id = 47579802041
    head = "0a4a97c64f0ea650c9058504ce0b4cfeb440b82c"
    path = ".github/workflows/qa-salesforce-canonical-university-558.yml"
    branch = "qa/salesforce-canonical-university-558"
    expected = {"id": run_id, "run_attempt": 1, "head_sha": head,
                "status": "completed", "conclusion": "failure", "path": path,
                "head_branch": branch, "workflow_id": 442460398}
    for suffix in ("", "/attempts/1"):
        check_fields(github_json(f"/actions/runs/{run_id}{suffix}"), expected,
                     "Newest Salesforce owner differs")
    check_fields(github_json("/actions/workflows/442460398"), {
        "id": 442460398, "path": path, "state": "disabled_manually",
    }, "Newest Salesforce owner is not retired")
    runs = github_json("/actions/workflows/442460398/runs?per_page=2")
    require(runs["total_count"] == len(runs["workflow_runs"]) == 1,
            "Newest Salesforce workflow inventory differs")
    check_fields(runs["workflow_runs"][0], expected, "Newest attempt history differs")
    jobs = github_json(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=10")
    require(jobs["total_count"] == len(jobs["jobs"]) == 1,
            "Newest Salesforce job inventory differs")
    check_fields(jobs["jobs"][0], {
        "id": 145861423382, "run_id": run_id, "head_sha": head,
        "name": "First contact salesforce558redirect", "run_attempt": 1,
        "head_branch": branch, "status": "completed", "conclusion": "failure",
    }, "Newest Salesforce job differs")
    artifacts = github_json(f"/actions/runs/{run_id}/artifacts?per_page=2")
    require(artifacts["total_count"] == len(artifacts["artifacts"]) == 1,
            "Newest Salesforce artifact inventory differs")
    check_fields(artifacts["artifacts"][0], {
        "id": 15957916318, "expired": False,
        "name": "first-contact-salesforce558redirect-47579802041-1",
        "size_in_bytes": 34374,
        "digest": "sha256:09b2692c7dc20fcc36803c14df3b955a62a155317b5fc3342f65674ee36cf31f",
        "workflow_run.id": run_id, "workflow_run.head_sha": head,
    }, "Newest Salesforce archive differs")
    owner = ROOT / "salesforce558redirect"
    require(hashlib.sha256((owner / "rep-predecessor.zip").read_bytes()).hexdigest() ==
            "09b2692c7dc20fcc36803c14df3b955a62a155317b5fc3342f65674ee36cf31f",
            "Exact newest retained archive differs")
    with zipfile.ZipFile(owner / "rep-predecessor.zip") as retained:
        state = json.loads(retained.read("acknowledged-state.json"))
        result = json.loads(retained.read("result.json"))
    history = json.loads((owner / "history-manifest.json").read_bytes())
    require(state == history["rep_pending_state"]
            and result["scope"] == history["rep_predecessor_scope"]
            and len(result["requests"]) == 1, "Newest state transfer differs")


class InventoryChanged(IdentityFailure):
    """Only workflow total drift permits a bounded complete inventory rescan."""


def verify_family_inventory_once(current_workflow):
    """Reject additional known Salesforce owners in either canonical repository."""
    expected = {
        (REPOSITORY, 442372663): (
            ".github/workflows/qa-salesforce-inventory-discovery-558.yml",
            "disabled_manually"),
        (REPOSITORY, 442410938): (
            ".github/workflows/qa-salesforce-robots-redirect-558.yml", "disabled_manually"),
        (REPOSITORY, 442448883): (
            ".github/workflows/qa-salesforce-robots-continuation-558.yml", "disabled_manually"),
        (REPOSITORY, 442460398): (
            ".github/workflows/qa-salesforce-canonical-university-558.yml", "disabled_manually"),
        (REPOSITORY, current_workflow): (WORKFLOW, "active"),
    }
    observed = {}
    for repository in (REPOSITORY, PIPELINE):
        identifiers, total = set(), None
        for page in range(1, 21):
            value = control_json(repository, f"/actions/workflows?per_page=100&page={page}")
            rows = value.get("workflows")
            require(isinstance(rows, list) and len(rows) <= 100,
                    "Invalid source-family workflow inventory")
            require(type(value.get("total_count")) is int, "Unknown workflow total")
            if total is None:
                total = value["total_count"]
            for row in rows:
                identifier = row.get("id")
                require(type(identifier) is int and identifier not in identifiers,
                        "Duplicate or malformed workflow identifier")
                identifiers.add(identifier)
                identity = (repository, identifier)
                words = str(row.get("name", "")) + " " + str(row.get("path", ""))
                if any(word in words.casefold() for word in ("salesforce", "futureforce")):
                    require(identity not in observed, "Duplicate family workflow")
                    require(identity in expected and expected[identity] ==
                            (row.get("path"), row.get("state")),
                            "Unreviewed source-family workflow owner")
                    observed[identity] = (row.get("path"), row.get("state"))
            if total != value["total_count"]:
                raise InventoryChanged("Workflow inventory changed during scan", {
                    "repository": repository, "page": page, "expected_total": total,
                    "observed_total": value["total_count"],
                })
            if len(rows) < 100:
                break
        else:
            raise RuntimeError("Incomplete family workflow pagination")
        require(len(identifiers) == total, "Incomplete workflow inventory")
    require(observed == expected, "Unreviewed source-family workflow owner")


def verify_family_inventory(current_workflow):
    """Restart both complete inventories only for unrelated count drift."""
    for attempt in range(3):
        try:
            verify_family_inventory_once(current_workflow)
            return
        except InventoryChanged:
            if attempt == 2:
                raise
            time.sleep(2)


def verify_run(source):
    """Accept only the sole, actual first-creation run and its active named job."""
    env = os.environ
    require(source in SOURCES and env.get("SOURCE") == source, "Source identity mismatch")
    required = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_REF": REF,
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_WORKFLOW_REF": f"{REPOSITORY}/{WORKFLOW}@{REF}",
        "GITHUB_JOB": "contact",
        "GITHUB_ACTOR_ID": str(MAINTAINER_ID),
    }
    check_fields(dict(env), required, "Wrong hosted scope")
    require("DATA_SOURCE_TOKEN" not in env and "GITHUB_TOKEN" in env, "Wrong credential scope")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    sha, run_text = env["GITHUB_SHA"], env["GITHUB_RUN_ID"]
    require(re.fullmatch(r"[0-9a-f]{40}", sha) and re.fullmatch(r"[1-9][0-9]*", run_text),
            "Invalid hosted identity")
    require(env.get("GITHUB_WORKFLOW_SHA") == sha, "Workflow revision differs from job head")
    check_fields(event, {
        "created": True, "deleted": False, "ref": REF, "before": "0" * 40,
        "after": sha, "repository.full_name": REPOSITORY,
        "sender.id": MAINTAINER_ID, "sender.type": "User",
    }, "Not an exact first branch creation")
    run_id = int(run_text)
    run = poll_active(f"/actions/runs/{run_id}", {
        "id": run_id, "event": "push", "run_attempt": 1, "head_branch": BRANCH,
        "head_sha": sha, "path": WORKFLOW, "head_repository.full_name": REPOSITORY,
        "repository.full_name": REPOSITORY, "actor.id": MAINTAINER_ID,
        "triggering_actor.id": MAINTAINER_ID, "actor.type": "User",
        "triggering_actor.type": "User",
    }, "Run API")
    branch = urllib.parse.quote(BRANCH, safe="")
    history = github_json(f"/actions/runs?branch={branch}&event=push&per_page=2")
    require(history["total_count"] == 1 and [x["id"] for x in history["workflow_runs"]] == [run_id],
            "Branch already has a run or history is ambiguous")

    def select_job(jobs):
        require(jobs.get("total_count") == 1 and len(jobs.get("jobs", [])) == 1,
                "Current source job inventory is incomplete")
        selected = [job for job in jobs["jobs"] if job["name"] == f"First contact {source}"]
        if len(selected) != 1:
            raise IdentityFailure("Active job inventory mismatch", {"exact_matches": len(selected)})
        return selected[0]

    job = poll_active(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=10", {
        "run_id": run_id, "head_sha": sha, "run_attempt": 1, "head_branch": BRANCH,
    }, "Job API", select_job)
    require(type(run.get("workflow_id")) is int and type(job.get("id")) is int,
            "Unexpected current workflow or job identifier")
    require(public_pipeline_json("/git/ref/heads/main")["object"]["sha"] == PIPELINE_SHA,
            "Published producer inventory changed since scope review")
    verify_predecessor()
    verify_latest_predecessor()
    verify_canonical_predecessor()
    verify_rep_predecessor()
    verify_family_inventory(run["workflow_id"])
    registered = github_json(f"/actions/workflows/{run['workflow_id']}")
    check_fields(registered, {"id": run["workflow_id"], "path": WORKFLOW, "state": "active"},
                 "Current discovery workflow differs")
    created = run.get("created_at")
    require(type(created) is str and UTC_SECOND.fullmatch(created), "Invalid run creation time")
    return {
        "repository": REPOSITORY, "ref": REF, "workflow": WORKFLOW, "head_sha": sha,
        "run_id": run_id, "run_attempt": 1, "workflow_id": run["workflow_id"],
        "job_id": job["id"], "source": source, "created_at": created,
    }


AUTHORITY_PHASE = "not_started"
_ADMISSION_FAILED = False
_ADMISSION_LEASE = None
_AUTHORITY_STARTED = False
_LOCAL_AUTHORITY = None
_LOCAL_BINDING = None
_AUTHORITY_CHECKS = {"remote": 0, "local": 0}


def local_binding(source, raw):
    """Bind an accepted remote decision to the exact local execution inputs."""
    names = (
        "SOURCE", "GITHUB_ACTIONS", "GITHUB_REPOSITORY", "GITHUB_REF",
        "GITHUB_EVENT_NAME", "GITHUB_RUN_ATTEMPT", "GITHUB_RUN_ID",
        "GITHUB_SHA", "GITHUB_WORKFLOW_SHA", "GITHUB_WORKFLOW_REF",
        "GITHUB_JOB", "GITHUB_ACTOR_ID", "GITHUB_EVENT_PATH",
    )
    environment = tuple((name, os.environ.get(name)) for name in names)
    token = hashlib.sha256(os.environ.get("GITHUB_TOKEN", "").encode()).hexdigest()
    event = Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()
    files = (
        ROOT / "hosted_identity.py", ROOT / "run.py", ROOT / "reviewer.pem",
        ROOT / source / "foundation.py", ROOT / source / "history-manifest.json",
        ROOT / source / "README.md",
        ROOT / source / "predecessor.zip",
        ROOT / source / "canonical-predecessor.zip",
        ROOT / source / "rep-predecessor.zip",
        ROOT / source / "reviewed-robots.txt",
        ROOT.parent.parent / WORKFLOW,
    )
    digests = []
    for path in files:
        require(path.resolve() == path, "Accepted local path became indirect")
        digests.append((str(path), hashlib.sha256(path.read_bytes()).hexdigest()))
    return (source, hashlib.sha256(raw).hexdigest(), environment, token,
            hashlib.sha256(event).hexdigest(), tuple(digests))


def verify_local_authority(source):
    """Check only immutable local custody; this never admits a new request."""
    require(_LOCAL_AUTHORITY is not None, "No accepted remote authority")
    raw = (ROOT / "scope-OFF.json").read_bytes()
    require(local_binding(source, raw) == _LOCAL_BINDING,
            "Accepted local execution binding changed")
    require("DATA_SOURCE_TOKEN" not in os.environ,
            "Publication credential appeared during research")
    _AUTHORITY_CHECKS["local"] += 1
    return copy.deepcopy(_LOCAL_AUTHORITY)


def verify_authority(source):
    global _LOCAL_AUTHORITY, _LOCAL_BINDING, AUTHORITY_PHASE, _ADMISSION_LEASE, _AUTHORITY_STARTED
    require(not _AUTHORITY_STARTED and _ADMISSION_LEASE is None, "Admission lease cannot renew")
    _AUTHORITY_STARTED = True
    started_wall, started_mono = time.time(), time.monotonic()
    _AUTHORITY_CHECKS["remote"] += 1
    AUTHORITY_PHASE = "local_scope"
    raw = (ROOT / "scope-OFF.json").read_bytes()
    manifest = json.loads(raw)
    require(__debug__ and manifest.get("enabled") is True and set(manifest["sources"]) == SOURCES,
            "Salesforce research is OFF")
    require(manifest.get("admission_lease_seconds") == 300, "Unreviewed admission lease duration")
    row = dict(manifest["sources"][source])
    require(row.get("issue") == ISSUE and "decision" not in row, "Invalid committed maintainer gate")
    immutable_verified = _LOCAL_AUTHORITY is not None and local_binding(source, raw) == _LOCAL_BINDING
    AUTHORITY_PHASE = "current_run"
    scope = verify_run(source)
    AUTHORITY_PHASE = "predecessors"
    AUTHORITY_PHASE = "checkout"
    exact_checkout(scope["head_sha"], source, raw)
    scope["scope_sha256"] = hashlib.sha256(raw).hexdigest()
    AUTHORITY_PHASE = "approval"
    row["decision"] = verify_approval(scope, scope["scope_sha256"])
    accepted = (scope, manifest, row)
    binding = local_binding(source, raw)
    require(time.time() < started_wall + 300 and time.monotonic() < started_mono + 300,
            "Fresh authority verification exhausted lease")
    _LOCAL_AUTHORITY = copy.deepcopy(accepted)
    _LOCAL_BINDING = binding
    _ADMISSION_LEASE = {"source": source, "started_wall": started_wall,
                        "started_mono": started_mono, "expires_wall": started_wall + 300,
                        "expires_mono": started_mono + 300, "binding": polling_binding()}
    return copy.deepcopy(accepted)


def lease_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def verify_admission(source):
    """Admit one reservation within the coordinator-frozen exclusive lease."""
    global _ADMISSION_FAILED
    try:
        require(not _ADMISSION_FAILED, "Admission lease is latched closed")
        accepted = verify_local_authority(source)
        lease = _ADMISSION_LEASE
        require(type(lease) is dict and lease["source"] == source
                and lease["binding"] == polling_binding(), "Admission lease binding differs")
        require(time.time() < lease["expires_wall"] and time.monotonic() < lease["expires_mono"],
                "Admission lease expired before reservation")
        return accepted
    except BaseException:
        _ADMISSION_FAILED = True
        raise


def export_admission_context(source):
    accepted = verify_admission(source)
    return {"schema": 1, "accepted": accepted,
            "local_binding_sha256": lease_digest(_LOCAL_BINDING),
            "lease": copy.deepcopy(_ADMISSION_LEASE),
            "polling_state": export_polling_state()}


def import_admission_context(source, raw, expected_sha256):
    """Child only: exact RAM-bound parent decision, never a new remote lease."""
    global _LOCAL_AUTHORITY, _LOCAL_BINDING, _ADMISSION_LEASE, _AUTHORITY_STARTED
    require(not _AUTHORITY_STARTED and _LOCAL_AUTHORITY is None,
            "Admission context is already initialized")
    _AUTHORITY_STARTED = True
    require(hashlib.sha256(raw).hexdigest() == expected_sha256,
            "Parent admission bytes changed")
    packet = json.loads(raw)
    require(type(packet) is dict and set(packet) ==
            {"schema", "accepted", "local_binding_sha256", "lease", "polling_state"}
            and packet["schema"] == 1, "Invalid parent admission packet")
    binding = local_binding(source, (ROOT / "scope-OFF.json").read_bytes())
    require(lease_digest(binding) == packet["local_binding_sha256"],
            "Parent admission local binding differs")
    lease = packet["lease"]
    require(type(lease) is dict and set(lease) ==
            {"source", "started_wall", "started_mono", "expires_wall", "expires_mono", "binding"}
            and lease["source"] == source and lease["binding"] == polling_binding(),
            "Parent admission lease owner differs")
    for key in ("started_wall", "started_mono", "expires_wall", "expires_mono"):
        require(type(lease[key]) in (int, float) and math.isfinite(lease[key])
                and lease[key] >= 0, "Invalid admission lease clock")
    require(lease["expires_wall"] == lease["started_wall"] + 300
            and lease["expires_mono"] == lease["started_mono"] + 300
            and lease["started_wall"] <= time.time()
            and lease["started_mono"] <= time.monotonic(), "Parent admission duration differs")
    accepted = packet["accepted"]
    require(type(accepted) is list and len(accepted) == 3
            and accepted[1] == json.loads((ROOT / "scope-OFF.json").read_bytes())
            and accepted[1].get("enabled") is True
            and accepted[1].get("admission_lease_seconds") == 300
            and accepted[0]["source"] == source
            and accepted[0]["scope_sha256"] == hashlib.sha256((ROOT / "scope-OFF.json").read_bytes()).hexdigest()
            and {key: value for key, value in accepted[2].items() if key != "decision"}
                == accepted[1]["sources"][source]
            and type(accepted[2].get("decision")) is str
            and accepted[0]["head_sha"] == os.environ["GITHUB_SHA"]
            and str(accepted[0]["run_id"]) == os.environ["GITHUB_RUN_ID"]
            and accepted[0]["run_attempt"] == 1, "Parent admitted scope differs")
    import_polling_state(packet["polling_state"])
    _LOCAL_AUTHORITY = copy.deepcopy(accepted)
    _LOCAL_BINDING = binding
    _ADMISSION_LEASE = copy.deepcopy(lease)
    return verify_admission(source)
