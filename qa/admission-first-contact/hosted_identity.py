"""Identity checks for this temporary, nonpublishing GitHub Actions workflow."""

from email.utils import parsedate_to_datetime
import math
import copy
import hashlib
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
WORKFLOW = ".github/workflows/qa-qualcomm-careers-details-r3-dec05.yml"
BRANCH = "qa/qualcomm-careers-details-r3-dec05"
REF = "refs/heads/" + BRANCH
SOURCES = frozenset(("qualcomm235",))
PIPELINE = "YouthOpps/data-pipeline"
ISSUE = 235
SUBTREE = "qa/admission-first-contact"
PIPELINE_SHA = "1438ca04a02fb3f7f8287eafb7ba9a6d2e35bf59"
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
    head_line = f"Approved Qualcomm careers details inventory rescan head {scope['head_sha']}"
    scope_line = f"Qualcomm careers details inventory rescan scope {scope_sha256}"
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
        raise IdentityFailure("Incomplete approval comment pagination", {})
    require(len(matches) == 1, "Expected exactly one pre-run unedited maintainer grant")
    return matches[0]


def public_pipeline_json(path):
    """Authenticate the approved read-only public pipeline control endpoints."""
    return control_json(PIPELINE, path)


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
    # A newly created run can precede its branch index. Retry only an exact empty inventory.
    deadline = time.monotonic() + 12
    for poll in range(STATE_POLLS):
        history = github_json(f"/actions/runs?branch={branch}&event=push&per_page=2")
        if history.get("total_count") != 0 or history.get("workflow_runs") != []:
            break
        if poll + 1 == STATE_POLLS or time.monotonic() + POLL_GAP_SECONDS >= deadline:
            raise IdentityFailure("New run missing from branch index", {"checks": poll + 1})
        time.sleep(POLL_GAP_SECONDS)
    require(history["total_count"] == 1 and [x["id"] for x in history["workflow_runs"]] == [run_id],
            "Branch already has a run or history is ambiguous")

    def select_job(jobs):
        selected = [job for job in jobs["jobs"] if job["name"] == f"First contact {source}"]
        if len(selected) != 1:
            raise IdentityFailure("Active job inventory mismatch", {"exact_matches": len(selected)})
        return selected[0]

    job = poll_active(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=10", {
        "run_id": run_id, "head_sha": sha,
    }, "Job API", select_job)
    require(type(run.get("workflow_id")) is int and type(job.get("id")) is int,
            "Unexpected current workflow or job identifier")
    require(public_pipeline_json("/git/ref/heads/main")["object"]["sha"] == PIPELINE_SHA,
            "Published producer inventory changed since scope review")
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


class InventoryChanged(IdentityFailure):
    """Only cumulative workflow count drift permits a fresh bounded scan."""


def verify_workflow_inventory(repository, known_ids):
    found, identifiers, total = set(), set(), None
    for page in range(1, 21):
        reader = github_json if repository == REPOSITORY else public_pipeline_json
        listing = reader(f"/actions/workflows?per_page=100&page={page}")
        rows = listing.get("workflows")
        require(type(rows) is list and len(rows) <= 100 and type(listing.get("total_count")) is int,
                "Unknown workflow inventory")
        if total is None:
            total = listing["total_count"]
        for workflow in rows:
            identifier = workflow.get("id")
            require(type(identifier) is int and identifier not in identifiers,
                    "Duplicate or malformed workflow identifier")
            identifiers.add(identifier)
            if "qualcomm" not in (str(workflow.get("name", "")) + str(workflow.get("path", ""))).lower():
                continue
            require(repository == REPOSITORY and identifier in known_ids,
                    "Unreviewed Qualcomm publisher owner exists")
            found.add(identifier)
        if total != listing["total_count"]:
            raise InventoryChanged("Workflow inventory changed during scan", {
                "repository": repository, "page": page, "expected_total": total,
                "observed_total": listing["total_count"],
            })
        if len(rows) < 100:
            break
    else:
        raise IdentityFailure("Incomplete Qualcomm owner inventory", {})
    require(len(identifiers) == total, "Incomplete workflow inventory")
    require(found == (known_ids if repository == REPOSITORY else set()),
            "Prior Qualcomm owner inventory changed")


def verify_predecessor(current_workflow, immutable_verified):
    """Reject new attempts on all owners; require the latest authentic state artifact."""
    predecessors = ((426077529, 44919791044, 136893107715, 'a1ed001eb9dd3983324225a59d9c19c5abda458d', 'qa/qualcomm-inventory-discovery-235', '.github/workflows/qa-qualcomm-inventory-discovery-235.yml', 'success', 'First contact qualcomm235', 14713078527, 'first-contact-qualcomm235-44919791044-1', 66202, 'c60cfc4e8a00b79df56105ff7d5c09bce58f267a5dd3c9f855205eb2b5b8fa27'), (442365319, 47565927303, 145817535509, 'ded8065e09abf1e97a86ad052b548e478b956f6a', 'qa/qualcomm-americas-markdown-dec05', '.github/workflows/qa-qualcomm-americas-markdown-dec05.yml', 'success', 'First contact qualcomm235', 15952440631, 'first-contact-qualcomm235-47565927303-1', 70297, '2d666f1929a746d896c3db7b865b95489c9173a0a35fa34126af79aedb9b5015'), (442372518, 47566932221, 145820695131, '9ece6c132e7fa608c47859cbc84b2dec5a756950', 'qa/qualcomm-intern-search-dec05', '.github/workflows/qa-qualcomm-intern-search-dec05.yml', 'success', 'First contact qualcomm235', 15952476668, 'first-contact-qualcomm235-47566932221-1', 465847, 'ffb835470a1159aa7e7630ec0674443dc5c086648fcfef9a2e3bedd7d3a3267c'), (442376988, 47567558317, 145822671938, 'e83824d1d8111709d7d86121fc094a42e9ba550a', 'qa/qualcomm-careers-sitemap-dec05', '.github/workflows/qa-qualcomm-careers-sitemap-dec05.yml', 'success', 'First contact qualcomm235', 15953315558, 'first-contact-qualcomm235-47567558317-1', 68091, '0e714322b54927e6f089801fbe87d3368ef92093ae9738b9e4055b0abfcfd4a8'), (442382127, 47568212023, 145824751026, '6e179c49536d884d0ff5f3d969600d050ef0962b', 'qa/qualcomm-careers-children-dec05', '.github/workflows/qa-qualcomm-careers-children-dec05.yml', 'success', 'First contact qualcomm235', 15952603618, 'first-contact-qualcomm235-47568212023-1', 819277, '43a5d7590b358a3ea03b6b486aae3d69119ef94572c21f40ffbb3dd18cf7cea2'), (442386786, 47568857505, 145826784857, '7b71303647a834dc476ec54de820cff098127a3b', 'qa/qualcomm-careers-details-dec05', '.github/workflows/qa-qualcomm-careers-details-dec05.yml', 'failure', 'First contact qualcomm235', 15952799196, 'first-contact-qualcomm235-47568857505-1', 689, '98813682beea1ec68e864b9a7d3f6adb8bed5e5fcda9c69b0caaa5c2ef2217e0'), (442434425, 47575790254, 145848682151, 'bf3a7082139ad292c1ad1ed72ca3f1b06bf35d39', 'qa/qualcomm-careers-details-r2-dec05', '.github/workflows/qa-qualcomm-careers-details-r2-dec05.yml', 'failure', 'First contact qualcomm235', 15955724026, 'first-contact-qualcomm235-47575790254-1', 735, '770a8dd84926b48858e2af0c3acf3aad0b1ba47cf4079c0c559633f7a619ec2f'))
    known_ids = {row[0] for row in predecessors} | {current_workflow}
    for attempt in range(3):
        try:
            for repository in (REPOSITORY, PIPELINE):
                verify_workflow_inventory(repository, known_ids)
            break
        except InventoryChanged:
            if attempt == 2:
                raise
            time.sleep(2)

    for (workflow, run_id, job_id, head, branch, path, conclusion, job_name,
         artifact_id, artifact_name, size, archive_digest) in predecessors:
        expected = {
            "id": run_id, "workflow_id": workflow, "run_attempt": 1, "event": "push",
            "head_sha": head, "head_branch": branch, "path": path,
            "status": "completed", "conclusion": conclusion,
            "repository.full_name": REPOSITORY, "head_repository.full_name": REPOSITORY,
            "actor.id": MAINTAINER_ID, "actor.type": "User",
            "triggering_actor.id": MAINTAINER_ID, "triggering_actor.type": "User",
        }
        check_fields(github_json(f"/actions/workflows/{workflow}"), {
            "id": workflow, "path": path, "state": "disabled_manually",
        }, "Exact predecessor owner or retirement differs")
        check_fields(github_json(f"/actions/runs/{run_id}"), expected, "Latest predecessor attempt differs")
        if not immutable_verified:
            check_fields(github_json(f"/actions/runs/{run_id}/attempts/1"), expected, "Predecessor run differs")
        inventory = github_json(f"/actions/workflows/{workflow}/runs?per_page=2")
        require(inventory["total_count"] == 1 and len(inventory["workflow_runs"]) == 1,
                "Exact predecessor run inventory differs")
        check_fields(inventory["workflow_runs"][0], expected, "Predecessor workflow inventory differs")
        if not immutable_verified:
            jobs = github_json(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=2")
            require(jobs["total_count"] == 1 and len(jobs["jobs"]) == 1, "Exact predecessor job inventory differs")
            check_fields(jobs["jobs"][0], {
                "id": job_id, "run_id": run_id, "head_sha": head, "name": job_name,
                "head_branch": branch, "run_attempt": 1, "status": "completed", "conclusion": conclusion,
            }, "Predecessor job differs")
        # Always check the latest genuine state, failed successor and expired original.
        # Older, already verified archives cannot authorize a different current owner.
        if immutable_verified and run_id not in (44919791044, 47568212023, 47568857505, 47575790254):
            continue
        archived = github_json(f"/actions/runs/{run_id}/artifacts?per_page=2")
        if run_id == 44919791044:
            require(archived.get("total_count") == 0 and archived.get("artifacts") == [],
                    "Expired original inventory differs")
            if not immutable_verified:
                verify_retained_receipt()
        else:
            require(archived.get("total_count") == 1 and len(archived.get("artifacts", [])) == 1,
                    "Most recent issuer archive inventory differs")
            check_fields(archived["artifacts"][0], {
                "id": artifact_id, "name": artifact_name, "size_in_bytes": size,
                "digest": "sha256:" + archive_digest, "expired": False,
                "workflow_run.id": run_id, "workflow_run.head_sha": head,
                "workflow_run.head_branch": branch,
            }, "Most recent archived state has changed")


def verify_retained_receipt():
    # The original uploader's private retrieval URL expired. Its authenticated
    # job log still carries the ZIP digest, final size and primary artifact ID.
    url = f"https://api.github.com/repos/{REPOSITORY}/actions/jobs/136893107715/logs"
    opener = urllib.request.build_opener(RejectRedirect())
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        response = opener.open(request, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        require(response.status == 302, "Original GitHub job log not available")
        locations = response.headers.get_all("Location", [])
        require(len(locations) == 1, "Ambiguous original job log redirect")
        target = urllib.parse.urlsplit(locations[0])
        require(target.scheme == "https"
                and re.fullmatch(r"productionresultssa[0-9]+\.blob\.core\.windows\.net", target.netloc)
                and target.path.endswith("/logs/job/job-logs.txt")
                and target.query and not target.fragment, "Original job log destination changed")
    with opener.open(urllib.request.Request(locations[0]), timeout=15) as delivered:
        require(delivered.status == 200, "Original job log retrieval failed")
        raw = delivered.read(300001)
    require(0 < len(raw) <= 300000
            and raw.count(b"SHA256 digest of uploaded artifact zip is c60cfc4e8a00b79df56105ff7d5c09bce58f267a5dd3c9f855205eb2b5b8fa27") == 1
            and raw.count(b"first-contact-qualcomm235-44919791044-1.zip successfully finalized. Artifact ID 14713078527") == 1
            and raw.count(b"Final size is 66202 bytes. Artifact ID is 14713078527") == 1,
            "Original authenticated artifact receipt does not match")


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
            "Qualcomm careers inventory contact is OFF")
    require(manifest.get("admission_lease_seconds") == 300, "Unreviewed admission lease duration")
    row = dict(manifest["sources"][source])
    require(row.get("issue") == ISSUE and "decision" not in row, "Invalid committed maintainer gate")
    immutable_verified = _LOCAL_AUTHORITY is not None and local_binding(source, raw) == _LOCAL_BINDING
    AUTHORITY_PHASE = "current_run"
    scope = verify_run(source)
    AUTHORITY_PHASE = "predecessors"
    verify_predecessor(scope["workflow_id"], immutable_verified)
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
