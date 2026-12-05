"""Identity checks for this temporary, nonpublishing GitHub Actions workflow."""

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
WORKFLOW = ".github/workflows/qa-salesforce-robots-redirect-558.yml"
BRANCH = "qa/salesforce-robots-redirect-558"
REF = "refs/heads/" + BRANCH
SOURCES = frozenset(("salesforce558redirect",))
PIPELINE = "YouthOpps/data-pipeline"
ISSUE = 558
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
        raise RuntimeError(message)


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def control_json(repository, path):
    allowed = (
        repository == REPOSITORY and re.fullmatch(r"/actions/[a-zA-Z0-9/?=_&%-]+", path)
        or repository == PIPELINE and (
            path == "/git/ref/heads/main"
            or re.fullmatch(r"/actions/workflows\?per_page=100&page=[1-9]", path)
            or re.fullmatch(rf"/issues/{ISSUE}/comments\?per_page=100&page=[1-5]", path)))
    require(allowed, "Unreviewed GitHub control endpoint")
    request = urllib.request.Request(
        "https://api.github.com/repos/" + repository + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    endpoint = f"/repos/{repository}{path}"
    try:
        with urllib.request.build_opener(RejectRedirect()).open(request, timeout=15) as response:
            require(response.status == 200, "Unexpected GitHub control response")
            payload = response.read(2_000_001)
    except urllib.error.HTTPError as failure:
        fields = {"endpoint": endpoint, "status": failure.code}
        for header, field in (
            ("X-RateLimit-Limit", "rate_limit"),
            ("X-RateLimit-Remaining", "rate_limit_remaining"),
            ("X-RateLimit-Reset", "rate_limit_reset"),
            ("Retry-After", "retry_after_seconds"),
        ):
            value = failure.headers.get(header) if failure.headers is not None else None
            if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value):
                fields[field] = int(value)
        try:
            failure.close()
        except Exception:
            fields["close_error"] = True
        raise GitHubControlFailure("GitHub control HTTP failure", fields) from None
    except urllib.error.URLError:
        raise GitHubControlFailure("GitHub control connection failure", {"endpoint": endpoint}) from None
    require(len(payload) <= 2_000_000, "GitHub control response too large")
    return json.loads(payload)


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
    head_line = f"Approved Salesforce robots redirect research head {scope['head_sha']}"
    scope_line = f"Salesforce robots redirect research scope {scope_sha256}"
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


def verify_family_inventory(current_workflow):
    """Reject additional known Salesforce owners in either canonical repository."""
    expected = {
        (REPOSITORY, 442372663): (
            ".github/workflows/qa-salesforce-inventory-discovery-558.yml",
            "disabled_manually"),
        (REPOSITORY, current_workflow): (WORKFLOW, "active"),
    }
    observed = {}
    for repository in (REPOSITORY, PIPELINE):
        for page in range(1, 10):
            value = control_json(repository, f"/actions/workflows?per_page=100&page={page}")
            rows = value.get("workflows")
            require(isinstance(rows, list) and len(rows) <= 100,
                    "Invalid source-family workflow inventory")
            for row in rows:
                identity = (repository, row.get("id"))
                words = str(row.get("name", "")) + " " + str(row.get("path", ""))
                if any(word in words.casefold() for word in ("salesforce", "futureforce")):
                    require(identity not in observed, "Duplicate family workflow")
                    observed[identity] = (row.get("path"), row.get("state"))
            if len(rows) < 100:
                break
        else:
            raise RuntimeError("Incomplete family workflow pagination")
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


def verify_authority(source):
    raw = (ROOT / "scope-OFF.json").read_bytes()
    manifest = json.loads(raw)
    require(__debug__ and manifest.get("enabled") is True and set(manifest["sources"]) == SOURCES,
            "Salesforce robots redirect contact is OFF")
    row = dict(manifest["sources"][source])
    require(row.get("issue") == ISSUE and "decision" not in row, "Invalid committed maintainer gate")
    scope = verify_run(source)
    exact_checkout(scope["head_sha"], source, raw)
    scope["scope_sha256"] = hashlib.sha256(raw).hexdigest()
    row["decision"] = verify_approval(scope, scope["scope_sha256"])
    return scope, manifest, row
