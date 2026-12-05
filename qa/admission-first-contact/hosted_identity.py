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
WORKFLOW = ".github/workflows/qa-intel-robots-redirect-232.yml"
BRANCH = "qa/intel-robots-redirect-232"
REF = "refs/heads/" + BRANCH
SOURCES = frozenset(("intel232redirect",))
PIPELINE = "YouthOpps/data-pipeline"
ISSUE = 232
SUBTREE = "qa/admission-first-contact"
PIPELINE_SHA = "299bb83f92ed2aea9e2e47650afa523147eeeada"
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
CONTROL_METRICS = {
    "requests": 0, "status_200": 0, "status_304": 0,
    "etag_present": 0, "validated_cache_hits": 0,
    "minimum_rate_remaining": None,
}


def control_metrics():
    """Return aggregate counters without endpoints, credentials or body data."""
    return dict(CONTROL_METRICS)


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


def wait_for_control(key, auth, endpoint):
    deadline = max(CONTROL_POLL_AFTER.get(key, 0), CONTROL_AUTH_AFTER.get(auth, 0))
    delay = deadline - time.time()
    if delay > 5:
        raise GitHubControlFailure("GitHub polling deferred", {
            "endpoint": endpoint, "retry_at": deadline,
        })
    if delay > 0:
        time.sleep(delay)
    require(time.time() >= deadline, "GitHub polling wait incomplete")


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
        f"{SUBTREE}/{source}/predecessor-upload.log",
        f"{SUBTREE}/{source}/predecessor-upload-evidence.json",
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
    head_line = f"Approved Intel robots redirect research head {scope['head_sha']}"
    scope_line = f"Intel robots redirect research scope {scope_sha256}"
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
    original_id = 44921369876
    original_head = "95d930e030777013b4689916d273ea773b655817"
    original_path = ".github/workflows/qa-intel-inventory-discovery-232.yml"
    old = github_json(f"/actions/runs/{original_id}/attempts/1")
    check_fields(old, {
        "id": original_id, "run_attempt": 1, "head_sha": original_head,
        "status": "completed", "conclusion": "failure", "path": original_path,
        "workflow_id": 426090240, "head_branch": "qa/intel-inventory-discovery-232",
    }, "Original Intel owner changed")
    check_fields(github_json(f"/actions/runs/{original_id}"), {
        "id": original_id, "run_attempt": 1, "head_sha": original_head,
        "status": "completed", "conclusion": "failure", "path": original_path,
    }, "Latest predecessor attempt changed")
    workflow = github_json("/actions/workflows/426090240")
    check_fields(workflow, {"id": 426090240, "path": original_path,
                           "state": "disabled_manually"}, "Original owner is not retired")
    history = github_json("/actions/workflows/426090240/runs?per_page=2")
    require(history["total_count"] == 1 and len(history["workflow_runs"]) == 1
            and history["workflow_runs"][0]["id"] == original_id,
            "An unreviewed newer Intel owner exists")
    jobs = github_json(f"/actions/runs/{original_id}/attempts/1/jobs?per_page=10")
    require(jobs["total_count"] == 1 and len(jobs["jobs"]) == 1,
            "Original Intel job inventory changed")
    check_fields(jobs["jobs"][0], {
        "id": 136897910544, "run_id": original_id, "head_sha": original_head,
        "name": "First contact intel232", "conclusion": "failure",
        "run_attempt": 1, "head_branch": "qa/intel-inventory-discovery-232",
        "status": "completed",
    }, "Original Intel job identity changed")
    artifacts = github_json(f"/actions/runs/{original_id}/artifacts?per_page=2")
    require(artifacts["total_count"] == len(artifacts["artifacts"])
            and artifacts["total_count"] in (0, 1),
            "Original owned archive inventory changed")
    if artifacts["total_count"]:
        check_fields(artifacts["artifacts"][0], {
            "id": 14713268866, "name": "first-contact-intel232-44921369876-1",
            "size_in_bytes": 10564,
            "digest": "sha256:4e426de70b45025d10474b5fd3a10be35eae274951fa474dd52fe0cacd93b3c7",
            "workflow_run.id": original_id, "workflow_run.head_sha": original_head,
        }, "Original Intel archive ownership changed")
    owner = ROOT / "intel232redirect"
    archive = (owner / "predecessor.zip").read_bytes()
    require(len(archive) == 10564 and hashlib.sha256(archive).hexdigest() ==
            "4e426de70b45025d10474b5fd3a10be35eae274951fa474dd52fe0cacd93b3c7",
            "Authentic retained Intel archive differs")
    upload = (owner / "predecessor-upload.log").read_bytes()
    require(hashlib.sha256(upload).hexdigest() == "7870bb81c4112ee0f7af26b1ab886450bb8375a76b1f3796f46fc03508188262",
            "Original authenticated upload log differs")
    evidence = (owner / "predecessor-upload-evidence.json").read_bytes()
    require(hashlib.sha256(evidence).hexdigest() == "c3dbf1db0da5e2a16c221fc803bc4f331c44ada3122ecdcceb8c9e1e5506af71",
            "Original upload evidence binding differs")
    with zipfile.ZipFile(owner / "predecessor.zip") as retained:
        state = json.loads(retained.read("acknowledged-state.json"))
        result = json.loads(retained.read("result.json"))
    canonical = json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    require(hashlib.sha256(canonical).hexdigest() ==
            "fec3969c3e4d0f50bda3343fd8793d36f03d622cb68aad92b1d009d8033625f6",
            "Original Intel pending state differs")
    history = json.loads((owner / "history-manifest.json").read_bytes())
    require(state == history["reviewed_receipt"]["original_state"]
            and result["scope"] == history["reviewed_receipt"]["original_scope"],
            "Retained Intel owner or state transfer differs")


def verify_family_inventory(current_workflow):
    """Reject additional known Intel owners in either canonical repository."""
    expected = {
        (REPOSITORY, 426090240): (
            ".github/workflows/qa-intel-inventory-discovery-232.yml",
            "disabled_manually"),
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
            require(total == value["total_count"], "Workflow inventory changed during scan")
            for row in rows:
                identifier = row.get("id")
                require(type(identifier) is int and identifier not in identifiers,
                        "Duplicate or malformed workflow identifier")
                identifiers.add(identifier)
                identity = (repository, identifier)
                words = str(row.get("name", "")) + " " + str(row.get("path", ""))
                if any(word in words.casefold() for word in ("intel", "intel careers")):
                    require(identity not in observed, "Duplicate family workflow")
                    observed[identity] = (row.get("path"), row.get("state"))
            if len(rows) < 100:
                break
        else:
            raise RuntimeError("Incomplete family workflow pagination")
        require(len(identifiers) == total, "Incomplete workflow inventory")
    require(observed == expected, "Unreviewed source-family workflow owner")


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
        ROOT / source / "predecessor-upload.log",
        ROOT / source / "predecessor-upload-evidence.json",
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
    global _LOCAL_AUTHORITY, _LOCAL_BINDING
    _AUTHORITY_CHECKS["remote"] += 1
    raw = (ROOT / "scope-OFF.json").read_bytes()
    manifest = json.loads(raw)
    require(__debug__ and manifest.get("enabled") is True and set(manifest["sources"]) == SOURCES,
            "Intel robots redirect contact is OFF")
    row = dict(manifest["sources"][source])
    require(row.get("issue") == ISSUE and "decision" not in row, "Invalid committed maintainer gate")
    scope = verify_run(source)
    exact_checkout(scope["head_sha"], source, raw)
    scope["scope_sha256"] = hashlib.sha256(raw).hexdigest()
    row["decision"] = verify_approval(scope, scope["scope_sha256"])
    accepted = (scope, manifest, row)
    _LOCAL_BINDING = local_binding(source, raw)
    _LOCAL_AUTHORITY = copy.deepcopy(accepted)
    return copy.deepcopy(accepted)
