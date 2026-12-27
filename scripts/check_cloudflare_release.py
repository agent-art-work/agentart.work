"""Verify the OFF Pages artifact, provider settings, and served file bytes."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

if __package__:
    from .check import unique_object
    from .check_create_assets import RETAINED_PAIRS
else:
    from check import unique_object
    from check_create_assets import RETAINED_PAIRS

PROJECT = "agentart-work"
PAGES_HOST = f"{PROJECT}.pages.dev"
SITE = "https://agentart.work"
ACTIVATION_KEYS = {
    "AGENTART_HOME_COUNTRY_MODE", "AGENTART_HOME_MEASUREMENT_MODE",
    "AGENTART_HOME_MEASUREMENT_POLICY", "AGENTART_HOME_BEACON_TOKEN",
}
OFF_CONFIG = b'{"enabled":false,"siteToken":null,"production":false,"policy":"home-native-v1"}'
REHEARSAL_HEADER = "x-agentart-off-rehearsal"
ANALYTICS_MARKERS = (b"data-cf-beacon", b"cloudflareinsights.com", b"site-privacy", b"data-analytics-action")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
CREATION_MODULE = re.compile(r"assets/agent-art-create(-work)?\.[0-9a-f]{64}\.mjs")
FIXED_PAGES = {"index.html", "create/index.html", "404.html", "agent-index.json"}
REQUEST_TIMEOUT = 12
PRODUCTION_ALIAS_RETRY_DELAY = 5
PRODUCTION_ALIAS_RETRY_WINDOW = 18


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class UnexpectedHTTPStatus(ValueError):
    def __init__(self, url, error):
        super().__init__(f"HTTP {error.code} for {url}")
        self.status = error.code
        headers = error.headers or {}
        ray = headers.get("CF-Ray", "")
        self.cloudflare_ray = (
            ray if headers.get("Server", "").lower() == "cloudflare"
            and re.fullmatch(r"[0-9a-fA-F]{16,32}-[A-Z]{3}", ray) else None
        )


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_manifest(path, expected_hash):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected_hash, "Artifact manifest digest mismatch")
    manifest = json.loads(data, object_pairs_hook=unique_object)
    require(isinstance(manifest, dict) and manifest.get("schema") == "agentart.pages-off.local.v1"
            and manifest.get("collection") == "OFF", "Invalid OFF release manifest")
    files = manifest.get("files")
    require(isinstance(files, dict) and FIXED_PAGES <= files.keys()
            and {"_worker.js", "_routes.json", "_headers", ".nojekyll"} <= files.keys()
            and all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                    for value in files.values()), "Invalid Pages file inventory")
    return files


def verify_artifact(directory, expected_hash):
    require({entry.name for entry in directory.iterdir()} == {"_site", "manifest.json"},
            "Unexpected file alongside the Pages artifact")
    files = read_manifest(directory / "manifest.json", expected_hash)
    root = directory / "_site"
    require(root.is_dir() and not root.is_symlink(), "Missing or linked Pages directory")
    actual = {}
    for file in root.rglob("*"):
        require(not file.is_symlink(), "Linked file in Pages artifact")
        if file.is_file():
            actual[file.relative_to(root).as_posix()] = sha256(file.read_bytes()).hexdigest()
    require(actual == files, "Pages file set or file digest changed")
    home = (root / "index.html").read_bytes()
    require(OFF_CONFIG in home and b'{"countryEligible":false}' in home,
            "Packaged Home measurement is not OFF")
    require(REHEARSAL_HEADER.encode() not in (root / "_worker.js").read_bytes().lower(),
            "Recovery rehearsal Worker supplied to the release workflow")
    for name in actual:
        if name.endswith(".html"):
            html = (root / name).read_bytes()
            require(not any(mark in html for mark in ANALYTICS_MARKERS),
                    f"Unexpected public analytics marker in {name}")
    print(f"OFF artifact verified: {len(actual)} files, manifest {expected_hash}", file=sys.stderr)
    return actual


def page_routes(files):
    """Only derive public paths from package members, never accept a URL as input."""
    routes = {}
    seen = {"/agentart-ci-missing", "/create"}
    for name in sorted(files.keys() - FIXED_PAGES):
        if name.endswith(".html"):
            require(re.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.html", name),
                    "Unsafe HTML page path")
            # Pages serves directory indexes with a slash and other HTML without .html.
            path = name.removesuffix("index.html" if name.endswith("/index.html") else ".html")
        elif name.startswith("documents/") and name.endswith(".json"):
            require(re.fullmatch(r"documents/[A-Za-z0-9_-]+\.json", name),
                    "Unsafe document path")
            path = name
        else:
            continue
        route = "/" + path
        require(route.rstrip("/") not in seen, f"Conflicting Pages route: {route}")
        seen.add(route.rstrip("/"))
        routes[name] = route
    return routes


def changed_pages(previous, files):
    pages = page_routes(files)
    removed = page_routes(previous).keys() - pages.keys()
    require(not removed, f"Removed pages need a redirect or 404 review: {sorted(removed)}")
    return [name for name in pages if previous.get(name) != files[name]]


def checked_routes(names, files):
    pages = page_routes(files)
    require(isinstance(names, list) and all(isinstance(n, str) and n in pages for n in names)
            and len(set(names)) == len(names), "Invalid changed-page selection")
    return {pages[name]: (name, 200) for name in names}


def request(url, expected_status=200, token=None, *, timeout=REQUEST_TIMEOUT):
    headers = {
        "Accept-Encoding": "identity",
        "User-Agent": "AgentArtWork-ReleaseVerifier/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    opener = build_opener(NoRedirect())
    try:
        response = opener.open(Request(url, headers=headers), timeout=timeout)
    except HTTPError as error:
        if error.code != expected_status:
            error.close()
            raise UnexpectedHTTPStatus(url, error) from None
        response = error
    with response:
        require(response.status == expected_status, f"Expected HTTP {expected_status} for {url}")
        data = response.read(2_000_001)
        require(len(data) <= 2_000_000, f"Response exceeds verification limit for {url}")
        return response.headers, data


def pages_api(suffix=""):
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
    require(token and re.fullmatch(r"[0-9a-f]{32}", account),
            "Configure the scoped Cloudflare token and account ID in this GitHub environment")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/{PROJECT}{suffix}"
    _, data = request(url, token=token)
    response = json.loads(data)
    require(response.get("success") is True and isinstance(response.get("result"), dict),
            "Cloudflare Pages API did not return a successful record")
    return response["result"]


def check_off(settings, build_config, label):
    variables = settings.get("env_vars")
    require(variables is None or isinstance(variables, dict),
            f"Invalid environment variables in {label}")
    variables = variables or {}
    activation_keys = ACTIVATION_KEYS.intersection(variables)
    bound_keys = {key for key in activation_keys if variables[key] is not None}
    # Pages can retain JSON null entries for deleted variables.
    require(not bound_keys, f"Measurement activation keys found in {label}")
    build_config = build_config or {}
    require(not any(build_config.get(key) for key in ("web_analytics_tag", "web_analytics_token")),
            f"Cloudflare Web Analytics injection configured in {label}")
    if activation_keys:
        print(f"{label}: verified {len(activation_keys)} deleted measurement entries (JSON null)",
              file=sys.stderr)


def verify_project(project, target, branch):
    require(project.get("name") == PROJECT and project.get("subdomain") == PAGES_HOST
            and project.get("production_branch") == "main" and "agentart.work" in project.get("domains", []),
            "Unexpected Pages project, domain or production branch")
    require((target == "production" and branch == "main")
            or (target == "preview" and re.fullmatch(r"ci-[0-9]+-[0-9]+", branch)),
            "Unexpected release target or branch")
    configurations = project.get("deployment_configs") or {}
    for environment in ("production", "preview") if target == "production" else ("preview",):
        settings = configurations.get(environment)
        require(isinstance(settings, dict), f"No Pages configuration for {environment}")
        check_off(settings, project.get("build_config"), environment)
    active = (project.get("canonical_deployment") or {}).get("id", "")
    require(isinstance(active, str) and UUID.fullmatch(active), "Cannot read the existing Production deployment ID")
    return active


def verify_snapshot(deployed, deployment_id, target, branch, commit=None):
    metadata = (deployed.get("deployment_trigger") or {}).get("metadata") or {}
    stage = deployed.get("latest_stage") or {}
    require(deployed.get("project_name") == PROJECT
            and deployed.get("id") == deployment_id and deployed.get("environment") == target
            and metadata.get("branch") == branch
            and (commit is None or metadata.get("commit_hash") == commit)
            and stage.get("name") == "deploy" and stage.get("status") == "success",
            "Expected a successful Pages snapshot for the approved deployment, branch and source")
    check_off(deployed, deployed.get("build_config"), "the deploy snapshot")


def preflight_release(target, branch, expected_production):
    active = verify_project(pages_api(), target, branch)
    if target == "production" or expected_production:
        require(active == expected_production, "Production has moved from the approved rollback ID")
    if target == "production":
        verify_snapshot(pages_api(f"/deployments/{active}"), active, "production", "main")
    return active


class HomeAliasReadiness:
    """Share one extra immutable Production read between both Home aliases."""

    def __init__(self, origin, retry_404):
        self.origin = origin
        self.retry_available = retry_404

    def read(self, route, expected_status):
        url = self.origin + route
        try:
            return request(url, expected_status)
        except UnexpectedHTTPStatus as error:
            if (not self.retry_available or route not in ("/index.html", "/index.html?ops_m72_off=1")
                    or error.status != 404 or not error.cloudflare_ray):
                raise
            self.retry_available = False
            deadline = monotonic() + PRODUCTION_ALIAS_RETRY_WINDOW
            at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            print(f"{at} {error} (CF-Ray {error.cloudflare_ray}); retrying the immutable "
                  f"Production Home alias once after {PRODUCTION_ALIAS_RETRY_DELAY}s.", file=sys.stderr)
            sleep(PRODUCTION_ALIAS_RETRY_DELAY)
            remaining = deadline - monotonic()
            require(remaining > 0, f"Production Home alias retry deadline exceeded for {url}")
            result = request(url, expected_status, timeout=min(REQUEST_TIMEOUT, remaining))
            require(monotonic() <= deadline, f"Production Home alias retry deadline exceeded for {url}")
            return result


def check_served(origin, files, production, *, retry_alias_404=False, extra_pages=()):
    routes = {
        "/": ("index.html", 200), "/?ops_m72_off=1": ("index.html", 200),
        "/index.html?ops_m72_off=1": ("index.html", 200),
        "/create/": ("create/index.html", 200), "/agent-index.json": ("agent-index.json", 200),
        "/agentart-ci-missing/": ("404.html", 404),
    }
    current = {name for name in files if CREATION_MODULE.fullmatch(name)}
    # The four-file alpha.4 release and its successor both include all four pins.
    # A two-file release can still select its original pair.
    has_predecessors = len(current) > 2
    for pair in RETAINED_PAIRS:
        retained = {f"assets/{name}": name.split('.')[1] for name in pair}
        if not has_predecessors and current.isdisjoint(retained):
            continue
        require(all(files.get(path) == digest for path, digest in retained.items()),
                "Missing or altered retained Create modules")
        if current != retained.keys():
            current.difference_update(retained)
    require(len(current) == 2 and {CREATION_MODULE.fullmatch(name)[1] for name in current}
            == {None, "-work"}, "Missing or extra immutable Create modules")
    routes.update({f"/{name}": (name, 200) for name in sorted(current)})
    if extra_pages:
        routes.update(checked_routes(extra_pages, files))
    readiness = HomeAliasReadiness(origin, retry_alias_404 and not production)
    headers, _ = readiness.read("/index.html", 308)
    require(headers.get("Location") == "/" and headers.get("CF-Ray")
            and headers.get("CDN-Cache-Control", "").lower() == "no-store",
            "Unexpected Home alias redirect")
    print("- `/index.html` returned the no-store Home redirect")
    for route, (file, status) in routes.items():
        start = monotonic() if file in extra_pages or (
            production and route in {"/create/", "/agentart-ci-missing/"}) else None
        headers, body = readiness.read(route, status)
        require(headers.get("CF-Ray") and headers.get("Server", "").lower() == "cloudflare",
                f"Missing Cloudflare provenance for {route}")
        actual = sha256(body).hexdigest()
        if actual != files[file]:
            message = f"Served bytes differ for {route}"
            if start is not None:
                evidence = {
                    "url": origin + route,
                    "status": status,
                    "observed_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    "elapsed_ms": round((monotonic() - start) * 1000),
                    "expected_sha256": files[file],
                    "actual_sha256": actual,
                    "actual_bytes": len(body),
                    "headers": {
                        name: (headers.get(name) or "")[:256] for name in (
                            "CF-Ray", "CF-Cache-Status", "Age", "ETag", "Last-Modified",
                            "Cache-Control", "CDN-Cache-Control", "Cloudflare-CDN-Cache-Control",
                            "Content-Type", "Content-Encoding", "Content-Length", "Vary",
                        )
                    },
                }
                message += ": " + json.dumps(evidence)
            raise ValueError(message)
        require(not headers.get(REHEARSAL_HEADER), f"Rehearsal marker present for {route}")
        if file == "index.html":
            require(OFF_CONFIG in body and b'{"countryEligible":false}' in body,
                    f"Home is not OFF on {route}")
            require(headers.get("Cache-Control", "").lower() == "private, no-store, no-transform"
                    and headers.get("CDN-Cache-Control", "").lower() == "no-store",
                    f"Home no-store policy differs on {route}")
            if production:
                require(headers.get("CF-Cache-Status", "").upper() in {"DYNAMIC", "BYPASS"},
                        f"Unexpected canonical Home cache status for {route}")
        print(f"- `{route}` returned HTTP {status} with exact artifact bytes")


def verify_deployment(args, files, extra_pages=()):
    require(UUID.fullmatch(args.deployment_id)
            and args.deployment_environment.lower() == args.target, "Unexpected deployment receipt")
    origin = f"https://{args.deployment_id[:8]}.{PAGES_HOST}"
    require(args.deployment_url.rstrip("/") == origin, "Expected an immutable Pages URL")
    verify_snapshot(pages_api(f"/deployments/{args.deployment_id}"),
                    args.deployment_id, args.target, args.branch, args.commit)
    expected_active = args.deployment_id if args.target == "production" else args.prior_production
    require(verify_project(pages_api(), args.target, args.branch) == expected_active,
            "Unexpected active Production deployment")
    print(f"{args.target.title()} deployment: {origin} (`{args.deployment_id}`)")
    print(f"Source: `{args.commit}` · manifest: `{args.manifest_sha256}`")
    if args.target == "production":
        check_served(origin, files, production=False, retry_alias_404=True)
        check_served(SITE, files, production=True, extra_pages=extra_pages)
    else:
        check_served(origin, files, production=False, extra_pages=extra_pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("artifact", "verify"):
        sub = commands.add_parser(command)
        sub.add_argument("directory", type=Path)
        sub.add_argument("manifest_sha256")
        sub.add_argument("--changed-pages", type=json.loads, default=[])
        if command == "verify":
            for name in ("target", "branch", "prior_production", "deployment_id",
                         "deployment_url", "deployment_environment", "commit"):
                sub.add_argument(name)
    plan = commands.add_parser("changes")
    plan.add_argument("previous_manifest", type=Path)
    plan.add_argument("previous_sha256")
    plan.add_argument("manifest", type=Path)
    plan.add_argument("manifest_sha256")
    preflight = commands.add_parser("preflight")
    for name in ("target", "branch", "expected_production"):
        preflight.add_argument(name)
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            print(preflight_release(args.target, args.branch, args.expected_production))
        elif args.command == "changes":
            previous = read_manifest(args.previous_manifest, args.previous_sha256)
            files = read_manifest(args.manifest, args.manifest_sha256)
            names = changed_pages(previous, files)
            routes = checked_routes(names, files)
            print(f"Previous OFF manifest: `{args.previous_sha256}`", file=sys.stderr)
            print(f"Additional checks per selected origin: {len(routes)}", file=sys.stderr)
            for route in routes:
                print(f"- `{route}`", file=sys.stderr)
            print(json.dumps(names, separators=(",", ":")))
        else:
            files = verify_artifact(args.directory, args.manifest_sha256)
            checked_routes(args.changed_pages, files)
            if args.command == "verify":
                verify_deployment(args, files, args.changed_pages)
    except (ValueError, OSError, URLError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
