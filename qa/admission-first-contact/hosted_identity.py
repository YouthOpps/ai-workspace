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
WORKFLOW = ".github/workflows/qa-amd-us-listing-233-dec05.yml"
BRANCH = "qa/amd-us-listing-233-dec05"
REF = "refs/heads/" + BRANCH
SOURCES = frozenset(("amd233",))
PIPELINE = "YouthOpps/data-pipeline"
ISSUE = 233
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


def _control_json_once(repository, path):
    allowed = (
        repository == REPOSITORY and re.fullmatch(r"/actions/[a-zA-Z0-9/?=_&%-]+", path)
        or repository == PIPELINE and (
            path == "/git/ref/heads/main"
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
        fields = {"endpoint": endpoint, "status": failure.code,
                  "retry_after_present": failure.headers is not None
                  and failure.headers.get_all("Retry-After") is not None}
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
    head_line = f"Approved AMD US listing research head {scope['head_sha']}"
    scope_line = f"AMD US listing research scope {scope_sha256}"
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


def verify_predecessor(current_workflow):
    """Reject new attempts on all owners; require the latest authentic state artifact."""
    predecessors = ((426077440, 44919779094, 136893073360, '469b58d11ec18a18c3a12184c1e46081f722552f', 'qa/amd-inventory-discovery-233', '.github/workflows/qa-amd-inventory-discovery-233.yml', 'success', 'First contact amd233', 14713023434, 'first-contact-amd233-44919779094-1', 642033, 'a607a4eb050d2a0f3fb3f64895e8c0c8671653e7772461bdaf455645851472f2'), (431481439, 45803623927, 139852980183, 'b114cd0a96c190e2f93dcc2995075424535058eb', 'qa/amd-student-inventory-233', '.github/workflows/qa-amd-student-inventory-233.yml', 'failure', 'First contact amd233', 15109000816, 'first-contact-amd233-45803623927-1', 51875, 'add11f474ee4c4deb00b55e6bfb515387b9514186738de28405638ae67c0fc98'), (431486019, 45804418485, 139855758115, '5d9b8d179dcf59cb649fa783b8a0e39182f02cfe', 'qa/233-amd-student-redirect-settlement', '.github/workflows/qa-amd-student-redirect-settlement.yml', 'success', 'settle', 15107579523, 'amd233-redirect-settlement', 1453, '5c1f0fef57e94d941fdf10ef535d5204977d269fcf8401a72132f258a2cba266'), (431488037, 45804743890, 139856888944, 'db9eb05eac4b1610caf76c07f6bbdb5edbec6277', 'qa/amd-canonical-student-233', '.github/workflows/qa-amd-canonical-student-233.yml', 'failure', 'First contact amd233', 15109280236, 'first-contact-amd233-45804743890-1', 548, '6f87f276f71dc1168f19b026502917d66b817d1221a93d30d4f6a8b3d9ea69e3'), (431492450, 45805407788, 139859215743, 'f69fdfdb4259d57dbe940a545a255d98be4549da', 'qa/amd-reviewed-category-233', '.github/workflows/qa-amd-reviewed-category-233.yml', 'success', 'First contact amd233', 15109117249, 'first-contact-amd233-45805407788-1', 620199, '20c796ac399ff8fe8fc0db6e7cb8f2a0f03f10d7de728347327a7716ca8c013e'), (442362730, 47565606392, 145816552529, 'e8a1aa112b58266a5dbb4843c70970e0e0387394', 'qa/amd-search-script-233-dec05', '.github/workflows/qa-amd-search-script-233-dec05.yml', 'success', 'First contact amd233', 15951872182, 'first-contact-amd233-47565606392-1', 65841, '60fc00f64636ba0944ae87cc23697b6073936d823bccaefff04086d445ebbeb0'), (442372124, 47566866741, 145820487308, '15fbf33dff64c1b53f00e21637251f1eb863a3bd', 'qa/amd-search-bundle-233-dec05', '.github/workflows/qa-amd-search-bundle-233-dec05.yml', 'failure', 'First contact amd233', 15952292484, 'first-contact-amd233-47566866741-1', 39532, 'a9abc3d0b7734a2f90f0467ee73aa3a38354b5be3f9d309ef2647e2c5eaa0925'), (442378023, 47567710168, 145823152729, '51f27d0ff964bafc0d70570139ec3c63c50cd87d', 'qa/amd-search-bundle-resume-233-dec05', '.github/workflows/qa-amd-search-bundle-resume-233-dec05.yml', 'success', 'First contact amd233', 15952946923, 'first-contact-amd233-47567710168-1', 852806, '54cd7d9068960fd2c3d160693e2959146a1739ad11de5bd099c85a68e71512d7'))
    known_ids = {row[0] for row in predecessors} | {current_workflow}
    observed_ids = set()
    for page in range(1, 11):
        listing = github_json(f"/actions/workflows?per_page=100&page={page}")
        rows = listing.get("workflows")
        require(type(rows) is list, "Workflow inventory is unavailable")
        for item in rows:
            if "amd" in (str(item.get("name", "")) + " " + str(item.get("path", ""))).casefold():
                require(type(item.get("id")) is int and item["id"] in known_ids,
                        "Unreviewed AMD workflow owner")
                observed_ids.add(item["id"])
        if len(rows) < 100:
            break
    else:
        raise IdentityFailure("AMD workflow inventory pagination is incomplete", {})
    require(observed_ids == known_ids, "AMD owner inventory changed")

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
        check_fields(github_json(f"/actions/runs/{run_id}/attempts/1"), expected, "Predecessor run differs")
        inventory = github_json(f"/actions/workflows/{workflow}/runs?per_page=2")
        require(inventory["total_count"] == 1 and len(inventory["workflow_runs"]) == 1,
                "Exact predecessor run inventory differs")
        check_fields(inventory["workflow_runs"][0], expected, "Predecessor workflow inventory differs")
        jobs = github_json(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=2")
        require(jobs["total_count"] == 1 and len(jobs["jobs"]) == 1, "Exact predecessor job inventory differs")
        check_fields(jobs["jobs"][0], {
            "id": job_id, "run_id": run_id, "head_sha": head, "name": job_name,
            "head_branch": branch, "run_attempt": 1, "status": "completed", "conclusion": conclusion,
        }, "Predecessor job differs")
        # Older archives can expire without superseding this exact latest
        # completed owner. Their full run/attempt/job/retirement checks above
        # remain mandatory; only the latest archive can restore access state.
        if run_id != 47567710168:
            continue
        artifacts = github_json(f"/actions/runs/{run_id}/artifacts?per_page=2")
        require(artifacts["total_count"] == 1 and len(artifacts["artifacts"]) == 1,
                "Exact predecessor artifact inventory differs")
        check_fields(artifacts["artifacts"][0], {
            "id": artifact_id, "name": artifact_name, "size_in_bytes": size,
            "expired": False, "digest": "sha256:" + archive_digest,
            "workflow_run.id": run_id, "workflow_run.head_sha": head, "workflow_run.head_branch": branch,
        }, "Predecessor artifact differs")


def verify_authority(source):
    raw = (ROOT / "scope-OFF.json").read_bytes()
    manifest = json.loads(raw)
    require(__debug__ and manifest.get("enabled") is True and set(manifest["sources"]) == SOURCES,
            "AMD careers inventory contact is OFF")
    row = dict(manifest["sources"][source])
    require(row.get("issue") == ISSUE and "decision" not in row, "Invalid committed maintainer gate")
    scope = verify_run(source)
    verify_predecessor(scope["workflow_id"])
    exact_checkout(scope["head_sha"], source, raw)
    scope["scope_sha256"] = hashlib.sha256(raw).hexdigest()
    row["decision"] = verify_approval(scope, scope["scope_sha256"])
    return scope, manifest, row
