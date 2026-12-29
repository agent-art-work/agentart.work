"""Offline checks for the release workflow's artifact and environment boundaries."""
from contextlib import redirect_stderr
import hashlib
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_cloudflare_release as release


class CloudflareReleaseTests(unittest.TestCase):
    prior_id = "00000000-0000-4000-8000-000000000001"
    fixture_origin = "https://abcdabcd.agentart-work.pages.dev"
    cloudflare = {"Server": "cloudflare", "CF-Ray": "0123456789abcdef-SEA"}

    def setUp(self):
        self.project = {
            "name": release.PROJECT, "subdomain": release.PAGES_HOST,
            "production_branch": "main", "domains": ["agentart.work"],
            "canonical_deployment": {"id": self.prior_id},
            "deployment_configs": {"preview": {}, "production": {}},
        }

    def test_project_preflight_rejects_wrong_target_and_enabled_measurement(self):
        self.assertEqual(release.verify_project(self.project, "preview", "ci-12-1"), self.prior_id)
        self.assertEqual(release.verify_project(self.project, "production", "main"), self.prior_id)
        with self.assertRaisesRegex(ValueError, "target or branch"):
            release.verify_project(self.project, "preview", "main")
        self.project["deployment_configs"]["production"]["env_vars"] = {
            "AGENTART_HOME_MEASUREMENT_MODE": {"type": "plain_text", "value": "inert"},
        }
        with self.assertRaisesRegex(ValueError, "activation keys"):
            release.verify_project(self.project, "production", "main")
        self.project["build_config"] = {"web_analytics_token": "fixture"}
        with self.assertRaisesRegex(ValueError, "Analytics injection"):
            release.verify_project(self.project, "preview", "ci-12-1")

    def test_both_environments_accept_only_null_entries_after_variable_deletion(self):
        deleted = dict.fromkeys(release.ACTIVATION_KEYS)
        self.project["deployment_configs"]["preview"]["env_vars"] = deleted.copy()
        self.assertEqual(release.verify_project(self.project, "preview", "ci-12-1"), self.prior_id)
        self.project["deployment_configs"]["production"]["env_vars"] = deleted.copy()
        self.assertEqual(release.verify_project(self.project, "production", "main"), self.prior_id)

        key = "AGENTART_HOME_MEASUREMENT_MODE"
        for value in ({"type": "plain_text", "value": ""}, {"type": "secret_text"}, False, ""):
            with self.subTest(value=value):
                self.project["deployment_configs"]["preview"]["env_vars"] = {**deleted, key: value}
                with self.assertRaisesRegex(ValueError, "activation keys"):
                    release.verify_project(self.project, "preview", "ci-12-1")
                with self.assertRaisesRegex(ValueError, "activation keys"):
                    release.verify_project(self.project, "production", "main")
        with self.assertRaisesRegex(ValueError, "Invalid environment variables"):
            release.check_off({"env_vars": []}, None, "preview")
        with self.assertRaisesRegex(ValueError, "Analytics injection"):
            release.check_off({"env_vars": deleted}, {"web_analytics_tag": "fixture"}, "preview")

    def snapshot(self, deployment_id, target="production", branch="main"):
        return {
            "id": deployment_id, "project_name": release.PROJECT, "environment": target,
            "deployment_trigger": {"metadata": {"branch": branch, "commit_hash": "fixture"}},
            "latest_stage": {"name": "deploy", "status": "success"},
        }

    def test_production_preflight_requires_exact_successful_off_rollback_snapshot(self):
        snapshot = self.snapshot(self.prior_id)
        with patch.object(release, "pages_api", side_effect=[self.project, snapshot]) as read:
            self.assertEqual(release.preflight_release("production", "main", self.prior_id), self.prior_id)
        self.assertEqual(read.call_args_list, [call(), call(f"/deployments/{self.prior_id}")])
        with patch.object(release, "pages_api", return_value=self.project) as read:
            with self.assertRaisesRegex(ValueError, "approved rollback ID"):
                release.preflight_release("production", "main", "abcdabcd-0000-4000-8000-000000000002")
        read.assert_called_once_with()
        for override, error in (
            ({"latest_stage": {"name": "deploy", "status": "failure"}}, "successful Pages snapshot"),
            ({"env_vars": {"AGENTART_HOME_MEASUREMENT_MODE": {"value": "pilot"}}}, "activation keys"),
            ({"project_name": "other-project"}, "approved deployment"),
            ({"build_config": {"web_analytics_token": "fixture"}}, "Analytics injection"),
        ):
            with (self.subTest(override=override),
                  patch.object(release, "pages_api", side_effect=[self.project, {**snapshot, **override}]),
                  self.assertRaisesRegex(ValueError, error)):
                release.preflight_release("production", "main", self.prior_id)

    def test_promotion_checks_the_baseline_before_preview_upload(self):
        with patch.object(release, "pages_api", return_value=self.project) as read:
            self.assertEqual(release.preflight_release("preview", "ci-12-1", ""), self.prior_id)
            self.assertEqual(release.preflight_release("preview", "ci-12-1", self.prior_id), self.prior_id)
            with self.assertRaisesRegex(ValueError, "approved rollback ID"):
                release.preflight_release("preview", "ci-12-1", "different")
            self.assertEqual(read.call_args_list, [call()] * 3)

    def test_changed_pages_use_final_bytes_not_source_or_fixed_checks(self):
        old = dict.fromkeys((*release.FIXED_PAGES, "protocol/index.html", "documents/docs-protocol.json",
                             "unchanged/index.html", "assets/font.woff2", "_routes.json"), "old")
        self.assertEqual(release.changed_pages(old, old), [])
        new = dict.fromkeys(old, "new")
        new["unchanged/index.html"] = "old"
        names = release.changed_pages(old, new)
        self.assertEqual(names, ["documents/docs-protocol.json", "protocol/index.html"])
        self.assertEqual(release.checked_routes(names, new), {
            "/protocol/": ("protocol/index.html", 200),
            "/documents/docs-protocol.json": ("documents/docs-protocol.json", 200),
        })
        for name in names + ["blog/index.html", "projects/a/studies/1-test.html", "templates/project.html"]:
            with self.subTest(name=name):
                self.assertEqual(release.changed_pages(old, {**old, name: "new"}), [name])
        self.assertEqual(release.page_routes({"templates/project.html": "new"}),
                         {"templates/project.html": "/templates/project"})
        with self.assertRaisesRegex(ValueError, "Removed pages"):
            release.changed_pages(old, {"protocol/index.html": "new"})

    def test_changed_pages_reject_unsafe_paths_collisions_and_unreviewed_members(self):
        for name in ("../outside.html", "/absolute.html", "a%2fb.html", "a//b.html",
                     "documents/../private.json", "a?query.html", "a#frag.html",
                     "https://example.test/x.html", "agentart-ci-missing/index.html",
                     "create.html", "protocol.html"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.changed_pages({}, {"protocol/index.html": "a", name: "b"})
        files = {"protocol/index.html": "a", "assets/private.js": "b"}
        for names in (None, {}, "protocol/index.html", [1], ["protocol/index.html"] * 2,
                      ["assets/private.js"], ["unknown/index.html"], ["index.html"], ["404.html"]):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "Invalid changed-page"):
                release.checked_routes(names, files)

    def test_previous_manifest_requires_exact_off_inventory(self):
        digest = "a" * 64
        files = dict.fromkeys((*release.FIXED_PAGES, "_worker.js", "_routes.json", "_headers", ".nojekyll"), digest)
        manifest = dict(schema="agentart.pages-off.local.v1", collection="OFF", files=files, source={})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "previous.json"
            raw = json.dumps(manifest).encode()
            path.write_bytes(raw)
            self.assertEqual(release.read_manifest(path, hashlib.sha256(raw).hexdigest()), files)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                release.read_manifest(path, "b" * 64)
            for override in ({"collection": "ON"}, {"schema": "wrong"}, {"files": {}},
                             {"files": {**files, "protocol/index.html": "bogus"}}):
                path.write_text(json.dumps({**manifest, **override}))
                with self.subTest(override=override), self.assertRaises(ValueError):
                    release.read_manifest(path, hashlib.sha256(path.read_bytes()).hexdigest())
            path.write_bytes(b'{"files":{},' + raw[1:])
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                release.read_manifest(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_verified_artifact_rejects_manifest_file_and_inventory_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            root = directory / "_site"
            assets = {
                "index.html": release.OFF_CONFIG + b'{"countryEligible":false}',
                "404.html": b"missing", "create/index.html": b"create",
                "agent-index.json": b"{}", "_worker.js": b"", "_routes.json": b"{}",
                "_headers": b"", ".nojekyll": b"",
            }
            for name, data in assets.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            inventory = {name: hashlib.sha256(data).hexdigest() for name, data in assets.items()}
            manifest = json.dumps({"schema": "agentart.pages-off.local.v1",
                                   "collection": "OFF", "files": inventory}).encode()
            (directory / "manifest.json").write_bytes(manifest)
            digest = hashlib.sha256(manifest).hexdigest()
            self.assertEqual(release.verify_artifact(directory, digest), inventory)
            config = directory / "wrangler.json"
            config.write_text("{}")
            with self.assertRaisesRegex(ValueError, "Unexpected file alongside"):
                release.verify_artifact(directory, digest)
            config.unlink()
            with self.assertRaisesRegex(ValueError, "manifest digest"):
                release.verify_artifact(directory, "0" * 64)
            (root / ".nojekyll").unlink()
            with self.assertRaisesRegex(ValueError, "file set or file digest"):
                release.verify_artifact(directory, digest)
            (root / ".nojekyll").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "file set or file digest"):
                release.verify_artifact(directory, digest)

    def test_request_identifies_the_release_verifier(self):
        with patch.object(release, "build_opener") as build_opener:
            open_request = build_opener.return_value.open
            response = open_request.return_value
            response.status = 200
            response.read.return_value = b"preview"
            release.request("https://preview.example.test/create/")

        request = open_request.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "AgentArtWork-ReleaseVerifier/1.0")

    def test_first_immutable_production_alias_rechecks_one_cloudflare_404(self):
        url = self.fixture_origin + "/index.html"
        failed = HTTPError(url, 404, "Not Found", self.cloudflare, None)
        log = StringIO()
        with (patch.object(release, "build_opener") as opener,
              patch.object(release, "sleep") as wait,
              patch.object(release, "monotonic", side_effect=[100, 105, 106]),
              redirect_stderr(log)):
            response = opener.return_value.open.return_value
            response.status = 308
            response.headers = {"Location": "/"}
            response.read.return_value = b""
            opener.return_value.open.side_effect = [failed, response]
            readiness = release.HomeAliasReadiness(self.fixture_origin, True)
            self.assertEqual(readiness.read("/index.html", 308), ({"Location": "/"}, b""))

        wait.assert_called_once_with(5)
        self.assertEqual([entry.args[0].full_url for entry in opener.return_value.open.call_args_list],
                         [url, url])
        self.assertRegex(log.getvalue(), r"\d{4}-\d\d-\d\dT\S+ HTTP 404")
        self.assertIn("CF-Ray 0123456789abcdef-SEA", log.getvalue())

    def test_alias_does_not_retry_other_status_unrecognized_edge_or_other_origins(self):
        for enabled, route, status, headers in (
            (True, "/index.html", 503, self.cloudflare),
            (True, "/index.html?ops_m72_off=1", 404, {"Server": "cloudflare"}),
            (True, "/index.html?ops_m72_off=1", 404, {**self.cloudflare, "Server": "other"}),
            (False, "/index.html?ops_m72_off=1", 404, self.cloudflare),
            (True, "/?ops_m72_off=1", 404, self.cloudflare),
            (True, "/index.html?other=1", 404, self.cloudflare),
        ):
            url = self.fixture_origin + route
            with HTTPError(url, status, "", headers, None) as response:
                failed = release.UnexpectedHTTPStatus(url, response)
            with (self.subTest(enabled=enabled, route=route, status=status, headers=headers),
                  patch.object(release, "request", side_effect=failed) as read,
                  patch.object(release, "sleep") as wait,
                  self.assertRaisesRegex(ValueError, f"HTTP {status}")):
                release.HomeAliasReadiness(self.fixture_origin, enabled).read(route, 200)
            read.assert_called_once_with(url, 200)
            wait.assert_not_called()

    def test_alias_retry_still_fails_on_persistent_404_or_after_deadline(self):
        url = self.fixture_origin + "/index.html"
        with HTTPError(url, 404, "", self.cloudflare, None) as response:
            failed = release.UnexpectedHTTPStatus(url, response)
        accepted = ({"Location": "/"}, b"")
        for responses, times, attempts, message in (
            ([failed, failed], [100, 105], 2, "HTTP 404"),
            ([failed, accepted], [100, 118], 1, "retry deadline exceeded"),
            ([failed, accepted], [100, 105, 119], 2, "retry deadline exceeded"),
        ):
            with (self.subTest(times=times, message=message),
                  patch.object(release, "request", side_effect=responses) as read,
                  patch.object(release, "sleep") as wait,
                  patch.object(release, "monotonic", side_effect=times),
                  redirect_stderr(StringIO()),
                  self.assertRaisesRegex(ValueError, message)):
                release.HomeAliasReadiness(self.fixture_origin, True).read("/index.html", 308)
            self.assertEqual(read.call_count, attempts)
            wait.assert_called_once_with(5)

    def test_changed_pages_go_to_preview_and_canonical_only_and_alias_retry_stays_immutable(self):
        deployment_id = "abcdabcd-0000-4000-8000-000000000002"
        for target, branch in (("preview", "ci-12-1"), ("production", "main")):
            args = SimpleNamespace(
                target=target, branch=branch, deployment_environment=target,
                prior_production=self.prior_id, deployment_id=deployment_id,
                deployment_url=self.fixture_origin, commit="fixture", manifest_sha256="fixture",
            )
            deployed = self.snapshot(deployment_id, target, branch)
            active = deployment_id if target == "production" else self.prior_id
            project = {**self.project, "canonical_deployment": {"id": active}}
            pages = ["protocol/index.html"]
            files = {pages[0]: "fixture"}
            with (self.subTest(target=target),
                  patch.object(release, "pages_api", side_effect=[deployed, project]),
                  patch.object(release, "check_served") as check):
                release.verify_deployment(args, files, pages)

            if target == "production":
                expected = [call(self.fixture_origin, files, production=False, retry_alias_404=True),
                            call(release.SITE, files, production=True, extra_pages=pages)]
            else:
                expected = [call(self.fixture_origin, files, production=False, extra_pages=pages)]
            self.assertEqual(check.call_args_list, expected)

    def test_changed_responses_must_match_once_and_stop_on_first_error(self):
        pages = ["protocol/index.html", "documents/docs-protocol.json"]
        home = release.OFF_CONFIG + b'{"countryEligible":false}'
        data = {"index.html": home, "create/index.html": b"create", "404.html": b"missing",
                "agent-index.json": b"index", pages[0]: b"protocol", pages[1]: b"json",
                f"assets/agent-art-create.{'a' * 64}.mjs": b"module",
                f"assets/agent-art-create-work.{'b' * 64}.mjs": b"work"}
        files = {key: hashlib.sha256(body).hexdigest() for key, body in data.items()}
        common = {**self.cloudflare, "CDN-Cache-Control": "no-store", "CF-Cache-Status": "DYNAMIC",
                  "Cache-Control": "private, no-store, no-transform"}
        fixed = [({**common, "Location": "/"}, b"")] + [(common, body) for body in
                 (home, home, home, b"create", b"index", b"missing", b"work", b"module")]
        for production, origin in ((False, self.fixture_origin), (True, release.SITE)):
            first, second = origin + "/protocol/", origin + "/documents/docs-protocol.json"
            for extra, error, count in (
                ([(common, b"protocol"), (common, b"json")], None, 11),
                ([(common, b"stale")], "Served bytes differ", 10),
                ([(common, b"protocol"), (common, b"wrong")], "Served bytes differ", 11),
                ([({}, b"protocol")], "provenance", 10),
                ([({**common, release.REHEARSAL_HEADER: "present"}, b"protocol")], "Rehearsal marker", 10),
                ([ValueError("HTTP 308")], "HTTP 308", 10),
            ):
                with (self.subTest(production=production, error=error, count=count),
                      patch.object(release, "request", side_effect=fixed + extra) as read):
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            release.check_served(origin, files, production, extra_pages=pages)
                    else:
                        release.check_served(origin, files, production, extra_pages=pages)
                    self.assertEqual(read.call_count, count)
                    self.assertEqual(read.call_args_list[9:], [call(first, 200), call(second, 200)][:count - 9])

    def test_served_version_requires_exact_bytes_and_off_cache_headers(self):
        common = {"CF-Ray": "fixture", "Server": "cloudflare",
                  "CDN-Cache-Control": "no-store", "CF-Cache-Status": "DYNAMIC",
                  "Cache-Control": "private, no-store, no-transform"}
        home = release.OFF_CONFIG + b'{"countryEligible":false}'
        modules = [f"assets/agent-art-create.{64 * 'a'}.mjs",
                   f"assets/agent-art-create-work.{64 * 'b'}.mjs"]
        data = {"index.html": home, "create/index.html": b"create", "404.html": b"missing",
                "agent-index.json": b"{}", **dict.fromkeys(modules, b"work")}
        snapshots = Path(__file__).resolve().parents[1] / "site/create-snapshot"
        pairs = [[f"assets/{name}" for name in pair] for pair in release.RETAINED_PAIRS]
        retained = [path for pair in pairs for path in pair]
        for path in retained:
            data[path] = (snapshots / Path(path).name).read_bytes()
        inventory = {name: hashlib.sha256(content).hexdigest() for name, content in data.items()}
        origin = "http://127.0.0.1:8765"

        def respond(url, status):
            route = url.removeprefix(origin)
            if route == "/index.html":
                self.assertEqual(status, 308)
                return {**common, "Location": "/"}, b""
            file = {"": "index.html", "create/": "create/index.html",
                    "agentart-ci-missing/": "404.html"}.get(route.split("?")[0][1:], route[1:])
            if route.startswith("/index.html?"):
                file = "index.html"
            self.assertEqual(status, 404 if file == "404.html" else 200)
            return common, data[file]

        with patch.object(release, "request", side_effect=respond) as read:
            for name in retained:
                with self.subTest(altered=name), self.assertRaisesRegex(ValueError, "altered retained Create"):
                    release.check_served(origin, {**inventory, name: '0' * 64}, production=True)
            for missing in [[name] for name in retained] + pairs:
                incomplete = {name: digest for name, digest in inventory.items() if name not in missing}
                with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "Missing or altered retained Create"):
                    release.check_served(origin, incomplete, production=True)
            read.assert_not_called()
            versions = pairs + [modules]
            for i, active in enumerate(versions):
                newer = {path for pair in versions[i + 1:] for path in pair}
                with self.subTest(active=active):
                    read.reset_mock()
                    files = {name: digest for name, digest in inventory.items() if name not in newer}
                    release.check_served(origin, files, production=True)
                    self.assertEqual(read.call_count, 9)
                    self.assertEqual(read.call_args_list[-2:],
                                     [call(origin + "/" + name, 200) for name in sorted(active)])
            common["CF-Cache-Status"] = "HIT"
            with self.assertRaisesRegex(ValueError, "cache status"):
                release.check_served(origin, inventory, production=True)
            common["CF-Cache-Status"] = "DYNAMIC"

        for route, file, expected_status, request_count, cache_status, age, altered_body in (
            ("/create/", "create/index.html", 200, 5, "HIT", "60", b"older version"),
            ("/create/", "create/index.html", 200, 5, "DYNAMIC", "", b"modified html"),
            ("/agentart-ci-missing/", "404.html", 404, 7, "HIT", "60", b"older 404"),
            ("/agentart-ci-missing/", "404.html", 404, 7, "DYNAMIC", "", b"modified 404"),
        ):
            failed_url = origin + route
            times = [99, 100, 100.125] if expected_status == 404 else [100, 100.125]

            def respond_with_mismatch(url, status):
                if url == failed_url:
                    return {**common, "CF-Cache-Status": cache_status, "Age": age,
                            "ETag": '"old"', "Content-Type": "text/html",
                            "Set-Cookie": "private=fixture"}, altered_body
                return respond(url, status)

            with (self.subTest(route=route, cache_status=cache_status),
                  patch.object(release, "request", side_effect=respond_with_mismatch) as read,
                  patch.object(release, "monotonic", side_effect=times),
                  self.assertRaisesRegex(ValueError, f"Served bytes differ for {route}:") as failure):
                release.check_served(origin, inventory, production=True)
            self.assertEqual(read.call_count, request_count)
            self.assertEqual(read.call_args, call(failed_url, expected_status))
            message = str(failure.exception)
            evidence = json.loads(message.split(": ", 1)[1])
            self.assertEqual(evidence["url"], failed_url)
            self.assertEqual(evidence["status"], expected_status)
            self.assertRegex(evidence["observed_at"], r"\d{4}-\d\d-\d\dT.*\+00:00$")
            self.assertEqual(evidence["elapsed_ms"], 125)
            self.assertEqual(evidence["expected_sha256"], inventory[file])
            self.assertEqual(evidence["actual_sha256"], hashlib.sha256(altered_body).hexdigest())
            self.assertEqual(evidence["actual_bytes"], len(altered_body))
            self.assertEqual(evidence["headers"]["CF-Cache-Status"], cache_status)
            self.assertEqual(evidence["headers"]["CF-Ray"], common["CF-Ray"])
            self.assertEqual(evidence["headers"]["Age"], age)
            self.assertEqual(evidence["headers"]["ETag"], '"old"')
            self.assertNotIn("Set-Cookie", evidence["headers"])
            self.assertNotIn(altered_body.decode(), message)

        missing_route = "/agentart-ci-missing/"

        def respond_from_immutable(url, status):
            if url.endswith(missing_route):
                return common, b"modified immutable 404"
            return respond(url.replace(self.fixture_origin, origin, 1), status)

        with (patch.object(release, "request", side_effect=respond_from_immutable) as read,
              self.assertRaisesRegex(ValueError, f"^Served bytes differ for {missing_route}$")):
            release.check_served(self.fixture_origin, inventory, production=False)
        self.assertEqual(read.call_count, 7)
        self.assertEqual(read.call_args, call(self.fixture_origin + missing_route, 404))

        url = self.fixture_origin + "/index.html"
        with HTTPError(url, 404, "", self.cloudflare, None) as response:
            failed = release.UnexpectedHTTPStatus(url, response)
        with (patch.object(release, "request",
                           side_effect=[failed, ({**common, "Location": "/wrong"}, b"")]) as read,
              patch.object(release, "sleep"),
              redirect_stderr(StringIO()),
              self.assertRaisesRegex(ValueError, "Unexpected Home alias redirect")):
            release.check_served(self.fixture_origin, inventory, production=False,
                                 retry_alias_404=True)
        self.assertEqual(read.call_count, 2)

    def test_query_alias_retry_requires_exact_response_and_shares_single_read(self):
        clean = "/index.html"
        query = clean + "?ops_m72_off=1"
        home = release.OFF_CONFIG + b'{"countryEligible":false}'
        first_module = f"/assets/agent-art-create.{64 * 'a'}.mjs"
        second_module = f"/assets/agent-art-create-work.{64 * 'b'}.mjs"
        by_route = {"/": home, "/?ops_m72_off=1": home, query: home, "/create/": b"create",
                    "/agent-index.json": b"{}", "/agentart-ci-missing/": b"missing",
                    first_module: b"module", second_module: b"work"}
        by_file = {"index.html": home, "create/index.html": b"create", "agent-index.json": b"{}",
                   "404.html": b"missing", first_module[1:]: b"module", second_module[1:]: b"work"}
        inventory = {name: hashlib.sha256(body).hexdigest() for name, body in by_file.items()}
        common = {**self.cloudflare, "CDN-Cache-Control": "no-store",
                  "Cache-Control": "private, no-store, no-transform"}

        for scenario, expected_error, expected_alias_reads in (
            ("recovered", None, 2),
            ("wrong bytes", "Served bytes differ", 2),
            ("wrong cache", "Home no-store policy differs", 2),
            ("persistent", "HTTP 404", 2),
            ("clean spent retry", "HTTP 404", 1),
        ):
            visits = []

            def respond(url, expected_status, **options):
                route = url.removeprefix(self.fixture_origin)
                visits.append(route)
                self.assertEqual(expected_status, 308 if route == clean else
                                 404 if route == "/agentart-ci-missing/" else 200)
                if (route == query and (visits.count(query) == 1 or scenario == "persistent")) or (
                        route == clean and scenario == "clean spent retry" and visits.count(clean) == 1):
                    with HTTPError(url, 404, "", self.cloudflare, None) as response:
                        raise release.UnexpectedHTTPStatus(url, response)
                if route == clean:
                    return {**common, "Location": "/"}, b""
                if route == query and scenario == "wrong bytes":
                    return common, b"wrong"
                if route == query and scenario == "wrong cache":
                    return {**common, "Cache-Control": "public"}, home
                return common, by_route[route]

            with (self.subTest(scenario=scenario), patch.object(release, "request", side_effect=respond) as read,
                  patch.object(release, "sleep") as wait, redirect_stderr(StringIO())):
                if expected_error:
                    with self.assertRaisesRegex(ValueError, expected_error):
                        release.check_served(self.fixture_origin, inventory, production=False, retry_alias_404=True)
                else:
                    release.check_served(self.fixture_origin, inventory, production=False, retry_alias_404=True)
                    self.assertEqual(read.call_count, 10)
                wait.assert_called_once_with(5)
                self.assertEqual(visits.count(query), expected_alias_reads)
