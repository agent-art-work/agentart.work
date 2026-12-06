"""Verify the OFF Pages artifact and preserve the approved Production Home pilot."""
import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROJECT = "agentart-work"
PAGES_HOST = f"{PROJECT}.pages.dev"
SITE = "https://agentart.work"
PILOT_MODES = {
    "AGENTART_HOME_COUNTRY_MODE": "production-home-country-v1",
    "AGENTART_HOME_MEASUREMENT_MODE": "production-home-v1",
    "AGENTART_HOME_MEASUREMENT_POLICY": "home-native-v1",
}
BEACON_KEY = "AGENTART_HOME_BEACON_TOKEN"
ACTIVATION_KEYS = PILOT_MODES.keys() | {BEACON_KEY}
PILOT_PROJECT_BASELINE = "pilot-project-baseline.json"
RUNTIME_OVERRIDES = (
    "ai_bindings", "analytics_engine_datasets", "browsers", "d1_databases",
    "durable_object_namespaces", "hyperdrive_bindings", "kv_namespaces", "limits",
    "mtls_certificates", "placement", "queue_producers", "r2_buckets", "services",
    "vectorize_bindings",
)
OFF_CONFIG = b'{"enabled":false,"siteToken":null,"production":false,"policy":"home-native-v1"}'
OFF_COUNTRY = b'{"countryEligible":false}'
REHEARSAL_HEADER = "x-agentart-off-rehearsal"
ANALYTICS_MARKERS = (b"data-cf-beacon", b"cloudflareinsights.com", b"site-privacy", b"data-analytics-action")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
CREATION_MODULE = re.compile(r"assets/agent-art-create(-work)?\.[0-9a-f]{64}\.mjs")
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


def verify_artifact(directory, expected_hash):
    data = (directory / "manifest.json").read_bytes()
    require(sha256(data).hexdigest() == expected_hash, "Artifact manifest digest mismatch")
    manifest = json.loads(data)
    require(manifest.get("schema") == "agentart.pages-off.local.v1"
            and manifest.get("collection") == "OFF", "Invalid OFF release manifest")
    root = directory / "_site"
    require(root.is_dir() and not root.is_symlink(), "Missing or linked Pages directory")
    actual = {}
    for file in root.rglob("*"):
        require(not file.is_symlink(), "Linked file in Pages artifact")
        if file.is_file():
            actual[file.relative_to(root).as_posix()] = sha256(file.read_bytes()).hexdigest()
    require(actual == manifest.get("files"), "Pages file set or file digest changed")
    require({"index.html", "404.html", "create/index.html", "agent-index.json",
             "_worker.js", "_routes.json", "_headers", ".nojekyll"} <= actual.keys(),
            "Incomplete Pages artifact")
    home = (root / "index.html").read_bytes()
    require(OFF_CONFIG in home and OFF_COUNTRY in home,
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


def request(url, expected_status=200, token=None, *, timeout=REQUEST_TIMEOUT, patch=None):
    headers = {
        "Accept-Encoding": "identity",
        "User-Agent": "AgentArtWork-ReleaseVerifier/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if patch is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(patch).encode()
    opener = build_opener(NoRedirect())
    try:
        response = opener.open(Request(url, headers=headers, data=body,
                                       method="PATCH" if body is not None else "GET"), timeout=timeout)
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


def pages_api(suffix="", *, patch=None):
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
    require(token and re.fullmatch(r"[0-9a-f]{32}", account),
            "Configure the scoped Cloudflare token and account ID in this GitHub environment")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/{PROJECT}{suffix}"
    require(patch is None or not suffix, "The cleanup may update only project defaults")
    _, data = request(url, token=token, patch=patch)
    response = json.loads(data)
    require(response.get("success") is True and isinstance(response.get("result"), dict),
            "Cloudflare Pages API did not return a successful record")
    return response["result"]


def check_injection(build_config, label):
    build_config = build_config or {}
    require(not any(build_config.get(key) for key in ("web_analytics_tag", "web_analytics_token")),
            f"Cloudflare Web Analytics injection configured in {label}")


def environment_variables(settings, label):
    variables = settings.get("env_vars")
    require(variables is None or isinstance(variables, dict),
            f"Invalid environment variables in {label}")
    return variables or {}


def check_off(settings, build_config, label):
    variables = environment_variables(settings, label)
    activation_keys = ACTIVATION_KEYS.intersection(variables)
    # Cloudflare can retain null entries for deleted variables. They carry no binding.
    require(all(variables[key] is None for key in activation_keys),
            f"Measurement activation keys found in {label}")
    check_injection(build_config, label)
    if activation_keys:
        print(f"{label}: verified {len(activation_keys)} deleted measurement entries (JSON null)",
              file=sys.stderr)


def project_settings(project, target):
    configurations = project.get("deployment_configs")
    require(isinstance(configurations, dict), "Invalid Pages deployment configurations")
    settings = configurations.get(target)
    require(isinstance(settings, dict), f"No Pages configuration for {target}")
    return settings


def project_target(project, target, branch):
    require(project.get("name") == PROJECT and project.get("subdomain") == PAGES_HOST
            and project.get("production_branch") == "main" and "agentart.work" in project.get("domains", []),
            "Unexpected Pages project, domain or production branch")
    require((target == "production" and branch == "main")
            or (target == "preview" and re.fullmatch(r"ci-[0-9]+-[0-9]+", branch)),
            "Unexpected release target or branch")
    active = (project.get("canonical_deployment") or {}).get("id", "")
    require(isinstance(active, str) and UUID.fullmatch(active), "Cannot read the existing Production deployment ID")
    return project_settings(project, target), active


def verify_project(project, target, branch):
    settings, active = project_target(project, target, branch)
    check_off(settings, project.get("build_config"), target)
    return active


def pilot_bindings(deployment, expected_id):
    metadata = (deployment.get("deployment_trigger") or {}).get("metadata") or {}
    stage = deployment.get("latest_stage") or {}
    require(deployment.get("project_name") == PROJECT and deployment.get("id") == expected_id
            and deployment.get("environment") == "production" and metadata.get("branch") == "main"
            and stage.get("name") == "deploy" and stage.get("status") == "success",
            "Expected a successful Production main snapshot for the exact deployment ID")
    check_injection(deployment.get("build_config"), "the pilot snapshot")
    entries = deployment.get("env_vars")
    require(isinstance(entries, dict) and entries.keys() == ACTIVATION_KEYS,
            "Expected exactly the four Home pilot bindings in the snapshot")
    require(all(isinstance(entry, dict) and entry.get("type") == "plain_text"
                and isinstance(entry.get("value"), str) for entry in entries.values()),
            "Home pilot snapshot does not expose the expected plain-text bindings")
    values = {key: entry["value"] for key, entry in entries.items()}
    require(all(values[key] == value for key, value in PILOT_MODES.items())
            and re.fullmatch(r"[a-f0-9]{32}", values[BEACON_KEY]),
            "Home pilot binding values do not match the approved policy")
    return values


def pilot_config(settings, bindings):
    variables = environment_variables(settings, "production")
    require(not any(key not in ACTIVATION_KEYS or value is not None for key, value in variables.items())
            and not any(settings.get(key) for key in RUNTIME_OVERRIDES),
            "Production defaults contain runtime overrides that this release would replace")
    compatibility = settings.get("compatibility_date")
    flags = settings.get("compatibility_flags") or []
    require(isinstance(compatibility, str)
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T00:00:00Z)?", compatibility)
            and not settings.get("always_use_latest_compatibility_date")
            and isinstance(flags, list) and all(isinstance(flag, str) for flag in flags),
            "Production needs a fixed compatibility date and its existing flags")
    return {
        "name": PROJECT,
        "pages_build_output_dir": "./_site",
        "compatibility_date": date.fromisoformat(compatibility[:10]).isoformat(),
        "compatibility_flags": flags,
        "send_metrics": False,
        "env": {"production": {"vars": bindings}},
    }


def check_home_headers(headers, canonical, route):
    require(headers.get("Cache-Control", "").lower() == "private, no-store, no-transform"
            and headers.get("CDN-Cache-Control", "").lower() == "no-store",
            f"Home no-store policy differs on {route}")
    if canonical:
        require(headers.get("CF-Cache-Status", "").upper() in {"DYNAMIC", "BYPASS"},
                f"Unexpected canonical Home cache status for {route}")


def normalize_pilot_home(body, token):
    # This is the exact pair of script changes made by the Home Worker.
    on_config = json.dumps(
        {"enabled": True, "siteToken": token, "production": True, "policy": "home-native-v1"},
        separators=(",", ":"),
    ).encode()
    for marker, enabled, disabled in (
        (b"home-country-config", b'{"countryEligible":true}', OFF_COUNTRY),
        (b"home-measurement-config", on_config, OFF_CONFIG),
    ):
        opening = b'<script type="application/json" id="' + marker + b'">'
        tag = opening + enabled + b"</script>"
        require(body.count(b'id="' + marker + b'"') == 1 and body.count(tag) == 1,
                "Canonical Home did not serve exactly the approved Home pilot configuration")
        body = body.replace(tag, opening + disabled + b"</script>", 1)
    require(not any(mark in body.lower() for mark in ANALYTICS_MARKERS),
            "Unexpected analytics injection in canonical Home")
    return body


def project_defaults_digest(project):
    configs = project["deployment_configs"]
    stable = {key: project.get(key) for key in ("domains", "build_config", "source")}
    stable["deployment_configs"] = dict(configs)
    for target in ("production", "preview"):
        settings = project_settings(project, target)
        normalized = dict(settings)
        variables = environment_variables(settings, target)
        if target == "production":
            # An upload updates the fingerprint of the Wrangler configuration it used.
            normalized.pop("wrangler_config_hash", None)
            variables = {key: value for key, value in variables.items() if key not in ACTIVATION_KEYS}
        normalized["env_vars"] = variables
        stable["deployment_configs"][target] = normalized
    return sha256(json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_preview_defaults(project):
    check_off(project_settings(project, "preview"), project.get("build_config"), "preview")


def write_private_json(path, value):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
        json.dump(value, handle)


def preflight_release(target, branch, expected_production, directory):
    project = pages_api()
    active = verify_project(project, target, branch)
    if target == "production":
        require(active == expected_production, "Production has moved from the approved rollback ID")
        require(directory is not None, "Production needs the verified release directory")
        check_preview_defaults(project)
        bindings = pilot_bindings(pages_api(f"/deployments/{active}"), active)
        config = pilot_config(project["deployment_configs"]["production"], bindings)
        # Confirm this runner can see the eligible canonical response before Production moves.
        headers, body = request(SITE + "/")
        require(headers.get("CF-Ray") and headers.get("Server", "").lower() == "cloudflare",
                "Missing Cloudflare provenance for the current pilot Home response")
        check_home_headers(headers, canonical=True, route="/")
        normalize_pilot_home(body, bindings[BEACON_KEY])
        write_private_json(directory / PILOT_PROJECT_BASELINE, {
            "prior_production": active, "defaults_sha256": project_defaults_digest(project),
        })
        write_private_json(directory / "wrangler.json", config)
    return active


def approved_pilot_bindings(directory):
    config = json.loads((directory / "wrangler.json").read_text())
    return config.get("env", {}).get("production", {}).get("vars")


def check_defaults_baseline(project, expected_digest):
    check_preview_defaults(project)
    require(project_defaults_digest(project) == expected_digest,
            "Unrelated Pages settings changed during the upload; review the project defaults")


def verify_active_pilot(active, prior, commit, expected_bindings):
    snapshot = pages_api(f"/deployments/{active}")
    bindings = pilot_bindings(snapshot, active)
    require(bindings == expected_bindings, "Active Production bindings differ from the pinned pilot")
    if active != prior:
        metadata = snapshot["deployment_trigger"]["metadata"]
        require(metadata.get("commit_hash") == commit, "Active Production commit does not match the upload")


def reconcile_pilot_defaults(directory, prior, deployed_id, commit, upload_outcome):
    require(upload_outcome in {"success", "failure", "cancelled"}, "Invalid Pages upload outcome")
    baseline = json.loads((directory / PILOT_PROJECT_BASELINE).read_text())
    require(UUID.fullmatch(prior) and baseline.get("prior_production") == prior,
            "Production cleanup requires the pinned pre-upload deployment")
    bindings = approved_pilot_bindings(directory)
    project = pages_api()
    settings, active = project_target(project, "production", "main")
    require((active == deployed_id and active != prior)
            or (upload_outcome != "success" and active == prior),
            "Production changed without a matching upload receipt; review manually")
    verify_active_pilot(active, prior, commit, bindings)
    check_defaults_baseline(project, baseline["defaults_sha256"])

    variables = environment_variables(settings, "production")
    present = sorted(key for key in ACTIVATION_KEYS if variables.get(key) is not None)
    if not present:
        print("Production pilot settings are already scoped to its deployment.")
        return
    require(all(isinstance(variables[key], dict) and variables[key].get("type") == "plain_text"
                and variables[key].get("value") == bindings[key] for key in present),
            "Production defaults do not match the pinned pilot; review manually")
    patch = {"deployment_configs": {"production": {"env_vars": dict.fromkeys(present)}}}
    try:
        pages_api(patch=patch)
    except (OSError, ValueError):
        print("The defaults update was not confirmed; checking the persisted settings once.", file=sys.stderr)

    saved = pages_api()
    require(verify_project(saved, "production", "main") == active,
            "Production changed during the defaults cleanup; review manually")
    check_defaults_baseline(saved, baseline["defaults_sha256"])
    verify_active_pilot(active, prior, commit, bindings)
    print("Verified clean Production defaults and preserved the active pilot bindings.")


def read_home_redirect(origin, retry_initial_alias_404):
    url = origin + "/index.html"
    try:
        return request(url, 308)[0]
    except UnexpectedHTTPStatus as error:
        if not retry_initial_alias_404 or error.status != 404 or not error.cloudflare_ray:
            raise
        deadline = monotonic() + PRODUCTION_ALIAS_RETRY_WINDOW
        at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        print(f"{at} {error} (CF-Ray {error.cloudflare_ray}); retrying the immutable "
              f"Production Home alias once after {PRODUCTION_ALIAS_RETRY_DELAY}s.", file=sys.stderr)
        sleep(PRODUCTION_ALIAS_RETRY_DELAY)
        remaining = deadline - monotonic()
        require(remaining > 0, f"Production Home alias retry deadline exceeded for {url}")
        headers, _ = request(url, 308, timeout=min(REQUEST_TIMEOUT, remaining))
        require(monotonic() <= deadline, f"Production Home alias retry deadline exceeded for {url}")
        return headers


def check_served(origin, files, production, *, retry_initial_alias_404=False, pilot_token=None):
    require(pilot_token is None or (production and origin == SITE),
            "The Home pilot is only expected on canonical Production")
    routes = {
        "/": ("index.html", 200), "/?ops_m72_off=1": ("index.html", 200),
        "/index.html?ops_m72_off=1": ("index.html", 200),
        "/create/": ("create/index.html", 200), "/agent-index.json": ("agent-index.json", 200),
        "/agentart-ci-missing/": ("404.html", 404),
    }
    modules = [name for name in sorted(files) if CREATION_MODULE.fullmatch(name)]
    require(len(modules) == 2 and {CREATION_MODULE.fullmatch(name)[1] for name in modules}
            == {None, "-work"}, "Missing or extra immutable Create modules")
    routes.update({f"/{name}": (name, 200) for name in modules})
    headers = read_home_redirect(origin, retry_initial_alias_404 and not production)
    require(headers.get("Location") == "/" and headers.get("CF-Ray")
            and headers.get("CDN-Cache-Control", "").lower() == "no-store",
            "Unexpected Home alias redirect")
    print("- `/index.html` returned the no-store Home redirect")
    for route, (file, status) in routes.items():
        start = monotonic() if production and route in {"/create/", "/agentart-ci-missing/"} else None
        headers, body = request(origin + route, status)
        require(headers.get("CF-Ray") and headers.get("Server", "").lower() == "cloudflare",
                f"Missing Cloudflare provenance for {route}")
        pilot_home = pilot_token is not None and route == "/"
        verified_body = normalize_pilot_home(body, pilot_token) if pilot_home else body
        actual = sha256(verified_body).hexdigest()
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
            require(OFF_CONFIG in verified_body and OFF_COUNTRY in verified_body,
                    f"Home is not OFF on {route}")
            check_home_headers(headers, production, route)
        evidence = "the approved pilot and exact normalized artifact bytes" if pilot_home else "exact artifact bytes"
        print(f"- `{route}` returned HTTP {status} with {evidence}")


def verify_deployment(args, files):
    require(UUID.fullmatch(args.deployment_id)
            and args.deployment_environment.lower() == args.target, "Unexpected deployment receipt")
    origin = f"https://{args.deployment_id[:8]}.{PAGES_HOST}"
    require(args.deployment_url.rstrip("/") == origin, "Expected an immutable Pages URL")
    deployed = pages_api(f"/deployments/{args.deployment_id}")
    metadata = (deployed.get("deployment_trigger") or {}).get("metadata") or {}
    require(deployed.get("id") == args.deployment_id and deployed.get("environment") == args.target
            and metadata.get("branch") == args.branch and metadata.get("commit_hash") == args.commit,
            "Deployment does not match the approved branch and commit")
    if args.target == "production":
        bindings = pilot_bindings(deployed, args.deployment_id)
        require(bindings == approved_pilot_bindings(args.directory),
                "New Production bindings differ from the pinned pilot")
    else:
        check_off(deployed, deployed.get("build_config"), "the deploy snapshot")
    expected_active = args.deployment_id if args.target == "production" else args.prior_production
    require(verify_project(pages_api(), args.target, args.branch) == expected_active,
            "Unexpected active Production deployment")
    print(f"{args.target.title()} deployment: {origin} (`{args.deployment_id}`)")
    print(f"Source: `{args.commit}` · manifest: `{args.manifest_sha256}`")
    check_served(origin, files, production=False, retry_initial_alias_404=args.target == "production")
    if args.target == "production":
        check_served(SITE, files, production=True, pilot_token=bindings[BEACON_KEY])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("artifact", "verify"):
        sub = commands.add_parser(command)
        sub.add_argument("directory", type=Path)
        sub.add_argument("manifest_sha256")
        if command == "verify":
            for name in ("target", "branch", "prior_production", "deployment_id",
                         "deployment_url", "deployment_environment", "commit"):
                sub.add_argument(name)
    preflight = commands.add_parser("preflight")
    for name in ("target", "branch", "expected_production"):
        preflight.add_argument(name)
    preflight.add_argument("--release-directory", type=Path)
    reconcile = commands.add_parser("reconcile-pilot-defaults")
    reconcile.add_argument("release_directory", type=Path)
    reconcile.add_argument("prior_production")
    reconcile.add_argument("deployment_id")
    reconcile.add_argument("commit")
    reconcile.add_argument("upload_outcome", choices=("success", "failure", "cancelled"))
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            print(preflight_release(args.target, args.branch, args.expected_production, args.release_directory))
        elif args.command == "reconcile-pilot-defaults":
            reconcile_pilot_defaults(args.release_directory, args.prior_production, args.deployment_id,
                                     args.commit, args.upload_outcome)
        else:
            files = verify_artifact(args.directory, args.manifest_sha256)
            if args.command == "verify":
                verify_deployment(args, files)
    except (ValueError, OSError, URLError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
