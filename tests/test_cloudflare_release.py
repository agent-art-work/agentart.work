"""Offline checks for the release workflow's artifact and environment boundaries."""
from contextlib import ExitStack, redirect_stderr
from email.message import Message
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_cloudflare_release as release


def alias_events(log):
    prefix = "HOME_ALIAS_404_V1 "
    return [json.loads(line[len(prefix):]) for line in log.getvalue().splitlines() if line.startswith(prefix)]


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

    def test_immutable_alias_without_stage_uses_default_retry_delay(self):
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
            (True, "/?other=1", 404, self.cloudflare),
            (True, "/index.html?other=1", 404, self.cloudflare),
        ):
            url = self.fixture_origin + route
            with HTTPError(url, status, "", headers, None) as response:
                failed = release.UnexpectedHTTPStatus(url, response)
            with (self.subTest(enabled=enabled, route=route, status=status, headers=headers),
                  patch.object(release, "request", side_effect=failed) as read,
                  patch.object(release, "sleep") as wait, redirect_stderr(StringIO()) as log,
                  self.assertRaisesRegex(ValueError, f"HTTP {status}")):
                release.HomeAliasReadiness(self.fixture_origin, enabled).read(route, 200)
            read.assert_called_once_with(url, 200)
            wait.assert_not_called()
            self.assertEqual(len(alias_events(log)), int(route == "/index.html?ops_m72_off=1"))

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
            order = Mock()
            with (self.subTest(target=target),
                  patch.object(release, "monotonic", side_effect=[100, 102.25]),
                  patch.object(release, "pages_api", side_effect=[deployed, project]) as api,
                  patch.object(release, "sleep") as wait,
                  patch.object(release, "check_served") as check):
                order.attach_mock(api, "api")
                order.attach_mock(wait, "wait")
                order.attach_mock(check, "check")
                release.verify_deployment(args, files, pages)

            self.assertEqual(order.mock_calls[:3], [
                call.api(f"/deployments/{deployment_id}"), call.wait(7.75), call.api(),
            ])
            self.assertEqual(api.call_count, 2)
            wait.assert_called_once()
            if target == "production":
                expected = [call(self.fixture_origin, files, production=False, retry_alias_404=True,
                                 deployment_id=deployment_id, stage="production-immutable"),
                            call(release.SITE, files, production=True, extra_pages=pages,
                                 deployment_id=deployment_id, stage="production-canonical")]
            else:
                expected = [call(self.fixture_origin, files, production=False, retry_alias_404=True,
                                 extra_pages=pages, deployment_id=deployment_id, stage="preview-immutable")]
            self.assertEqual(check.call_args_list, expected)

    def test_slow_snapshot_needs_no_delay_and_project_drift_still_blocks_served_checks(self):
        deployment_id = "abcdabcd-0000-4000-8000-000000000002"
        args = SimpleNamespace(
            target="preview", branch="ci-12-1", deployment_environment="preview",
            prior_production=self.prior_id, deployment_id=deployment_id,
            deployment_url=self.fixture_origin, commit="fixture", manifest_sha256="fixture",
        )
        deployed = self.snapshot(deployment_id, args.target, args.branch)
        moved = {**self.project, "canonical_deployment": {"id": deployment_id}}
        for elapsed in (1, 10, 13):
            with (self.subTest(elapsed=elapsed),
                  patch.object(release, "monotonic", side_effect=[100, 100 + elapsed]),
                  patch.object(release, "pages_api", side_effect=[deployed, moved]),
                  patch.object(release, "sleep") as wait,
                  patch.object(release, "check_served") as check,
                  self.assertRaisesRegex(ValueError, "Unexpected active Production deployment")):
                release.verify_deployment(args, {})
            self.assertEqual(wait.call_args_list, [call(9)] if elapsed == 1 else [])
            check.assert_not_called()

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

        with patch.object(release, "request", side_effect=respond) as read, redirect_stderr(StringIO()) as log:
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
            self.assertEqual(log.getvalue(), "")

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
        for invalid in ({"Location": "/wrong"}, {"CF-Ray": ""}, {"CDN-Cache-Control": "public"}):
            redirect = {**common, "Location": "/", **invalid}
            with (self.subTest(invalid=invalid),
                  patch.object(release, "request", side_effect=[failed, (redirect, b"")]) as read,
                  patch.object(release, "sleep"), redirect_stderr(StringIO()) as log,
                  self.assertRaisesRegex(ValueError, "Unexpected Home alias redirect")):
                release.check_served(self.fixture_origin, inventory, production=False,
                                     retry_alias_404=True, stage="production-immutable")
            self.assertEqual(read.call_count, 2)
            self.assertEqual(len(alias_events(log)), 1)

    def test_preview_query_alias_retry_requires_exact_response_and_shares_single_read(self):
        args = SimpleNamespace(
            target="preview", branch="ci-12-1", deployment_environment="preview",
            prior_production=self.prior_id, deployment_id="abcdabcd-0000-4000-8000-000000000002",
            deployment_url=self.fixture_origin, commit="fixture", manifest_sha256="fixture",
        )
        deployed = self.snapshot(args.deployment_id, args.target, args.branch)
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
            ("wrong CDN", "Home no-store policy differs", 2),
            ("wrong server", "provenance", 2),
            ("missing ray", "provenance", 2),
            ("rehearsal", "Rehearsal marker", 2),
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
                if route == query:
                    override = {"wrong cache": {"Cache-Control": "public"},
                                "wrong CDN": {"CDN-Cache-Control": "public"},
                                "wrong server": {"Server": "other"}, "missing ray": {"CF-Ray": ""},
                                "rehearsal": {release.REHEARSAL_HEADER: "1"}}.get(scenario, {})
                    return {**common, **override}, home
                return common, by_route[route]

            with (self.subTest(scenario=scenario), patch.object(release, "request", side_effect=respond) as read,
                  patch.object(release, "pages_api", side_effect=[deployed, self.project]),
                  patch.object(release, "monotonic", side_effect=[0, 10, 11, 16, 17]),
                  patch.object(release, "sleep") as wait, redirect_stderr(StringIO()) as log):
                if expected_error:
                    with self.assertRaisesRegex(ValueError, expected_error):
                        release.verify_deployment(args, inventory)
                else:
                    release.verify_deployment(args, inventory)
                    self.assertEqual(read.call_count, 10)
                wait.assert_called_once_with(5)
                self.assertEqual(log.getvalue().count("retrying the immutable Preview"), 1)
                self.assertEqual(visits.count(query), expected_alias_reads)
                expected = [("query", 1, "retry", True)]
                if scenario == "persistent":
                    expected.append(("query", 2, "terminal", True))
                if scenario == "clean spent retry":
                    expected = [("clean", 1, "retry", True), ("query", 1, "spent", False)]
                events = alias_events(log)
                self.assertEqual([(e["route"], e["attempt"], e["decision"], e["retry_started"])
                                  for e in events], expected)
                for event in events:
                    self.assertEqual(event["stage"], "preview-immutable")
                    self.assertEqual(event["deployment"], args.deployment_id)
                    self.assertEqual(event["expected"], 200 if event["route"] == "query" else 308)
                    self.assertIsNone(event["ray"])  # Synthetic exception has no HTTPError context.


class AliasDiagnosticTests(unittest.TestCase):
    """Exercise the real exception and close paths with an inert urllib opener."""

    deployment = "abcdabcd-0000-4000-8000-000000000002"
    origin = "https://abcdabcd.agentart-work.pages.dev"
    edge = {"Server": "cloudflare", "CF-Ray": "0123456789abcdef-MSP"}

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.opener = stack.enter_context(patch.object(release, "build_opener"))
        self.send = self.opener.return_value.open
        self.wait = stack.enter_context(patch.object(release, "sleep"))
        self.log = stack.enter_context(redirect_stderr(StringIO()))
        stack.enter_context(patch.dict(release.os.environ, GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="2"))

    def reader(self, stage="production-immutable"):
        origin = release.SITE if stage == "production-canonical" else self.origin
        return release.HomeAliasReadiness(origin, stage in {"production-immutable", "preview-immutable"},
                                          stage=stage, deployment_id=self.deployment)

    def unexpected(self, headers, *, status=404, route="/index.html", origin=None):
        stream = Mock(spec=BytesIO)
        stream.read.side_effect = AssertionError("Unexpected error body read")
        self.addCleanup(stream.read.assert_not_called)
        self.addCleanup(stream.close.assert_called_once)
        return HTTPError((origin or self.origin) + route, status, "fixture", headers, stream)

    def test_canonical_home_routes_never_retry_even_with_valid_provenance(self):
        for route, status in (("/index.html", 308), ("/index.html?ops_m72_off=1", 200),
                              ("/?ops_m72_off=1", 200)):
            for headers in ({}, self.edge):
                reader = self.reader("production-canonical")
                self.send.side_effect = [self.unexpected(headers, origin=reader.origin, route=route)]
                with self.subTest(route=route, headers=headers), self.assertRaisesRegex(ValueError, "HTTP 404"):
                    reader.read(route, status)
                event = alias_events(self.log)[-1]
                self.assertEqual(event["stage"], "production-canonical")
                self.assertEqual(event["decision"], "disabled")
                self.assertEqual(event["ray"], headers.get("CF-Ray"))
                self.assertIsNone(event["age_s"])
                self.assertFalse(event["retry_started"])
        self.wait.assert_not_called()
        self.assertEqual(len(alias_events(self.log)), 6)
        self.assertEqual(self.send.call_count, 6)

    def test_immutable_home_404_retry_delays_and_persistent_failures(self):
        for stage in ("production-immutable", "preview-immutable"):
            for route, label, status in (("/index.html", "clean", 308),
                                         ("/index.html?ops_m72_off=1", "query", 200),
                                         ("/?ops_m72_off=1", "root-query", 200)):
                with self.subTest(stage=stage, route=route):
                    delay = 10 if stage == "production-immutable" and label != "query" else 5
                    url = self.origin + route
                    self.wait.reset_mock()
                    self.send.reset_mock()
                    self.send.side_effect = [self.unexpected(self.edge, route=route),
                                             self.unexpected(self.edge, route=route)]
                    with (patch.object(release, "monotonic", side_effect=[0, delay]),
                          redirect_stderr(StringIO()) as log,
                          self.assertRaisesRegex(ValueError, "HTTP 404")):
                        self.reader(stage).read(route, status)
                    self.wait.assert_called_once_with(delay)
                    self.assertIn(f"Home alias once after {delay}s.", log.getvalue())
                    self.assertEqual([(c.args[0].full_url, c.kwargs["timeout"])
                                      for c in self.send.call_args_list],
                                     [(url, 12), (url, min(12, 18 - delay))])
                    events = alias_events(log)
                    self.assertEqual([(e["route"], e["expected"], e["attempt"], e["decision"], e["retry_started"])
                                      for e in events],
                                     [(label, status, 1, "retry", True), (label, status, 2, "terminal", True)])
                    self.assertNotIn("?ops_m72_off=1", log.getvalue())

    def test_pr49_production_root_query_recovery_requires_verified_home(self):
        clean, root_query, index_query = "/index.html", "/?ops_m72_off=1", "/index.html?ops_m72_off=1"
        home = release.OFF_CONFIG + b'{"countryEligible":false}'
        headers = {**self.edge, "Cache-Control": "private, no-store, no-transform",
                   "CDN-Cache-Control": "no-store"}
        module = f"assets/agent-art-create.{64 * 'a'}.mjs"
        work = f"assets/agent-art-create-work.{64 * 'b'}.mjs"
        tail = [(index_query, home, 200), ("/create/", b"create", 200),
                ("/agent-index.json", b"{}", 200), ("/agentart-ci-missing/", b"missing", 404),
                ("/" + work, b"work", 200), ("/" + module, b"module", 200)]
        bodies = {"index.html": home, "create/index.html": b"create", "404.html": b"missing",
                  "agent-index.json": b"{}", module: b"module", work: b"work"}
        files = {name: hashlib.sha256(body).hexdigest() for name, body in bodies.items()}

        def response(body, status=200, **overrides):
            stream = BytesIO(body)
            stream.status = status
            stream.headers = {**headers, **overrides}
            return stream

        for scenario, expected in (("recovered", None), ("wrong status", "HTTP 308"),
                                   ("wrong bytes", "Served bytes differ"),
                                   ("wrong cache", "Home no-store policy differs"),
                                   ("wrong CDN", "Home no-store policy differs"),
                                   ("not OFF", "Home is not OFF")):
            self.send.reset_mock()
            self.wait.reset_mock()
            activated = home.replace(b'"enabled":false', b'"enabled":true')

            def digest(data):
                # Isolate the OFF guard after the byte check; a real altered body fails the hash.
                return hashlib.sha256(home if scenario == "not OFF" and data == activated else data)

            retry = {"wrong bytes": lambda: response(b"wrong"),
                     "wrong cache": lambda: response(home, **{"Cache-Control": "public"}),
                     "wrong CDN": lambda: response(home, **{"CDN-Cache-Control": "public"}),
                     "wrong status": lambda: self.unexpected(headers, status=308, route=root_query),
                     "not OFF": lambda: response(activated)}.get(scenario, lambda: response(home))()
            self.send.side_effect = [response(b"", 308, Location="/"), response(home),
                                     self.unexpected(self.edge, route=root_query), retry,
                                     *(response(body, status) for _, body, status in tail)]
            with (self.subTest(scenario=scenario), patch.object(release, "sha256", side_effect=digest),
                  patch.object(release, "monotonic", side_effect=[11.56, 21.56, 22]),
                  redirect_stderr(StringIO()) as log):
                def check():
                    release.check_served(self.origin, files, production=False, retry_alias_404=True,
                                         deployment_id=self.deployment, stage="production-immutable")

                if expected:
                    with self.assertRaisesRegex(ValueError, expected):
                        check()
                else:
                    check()
                event, = alias_events(log)
                self.assertEqual((event["route"], event["expected"], event["decision"], event["ray"]),
                                 ("root-query", 200, "retry", self.edge["CF-Ray"]))
            self.wait.assert_called_once_with(10)
            routes = [clean, "/", root_query, root_query] + ([] if expected else [r for r, _, _ in tail])
            self.assertEqual([c.args[0].full_url for c in self.send.call_args_list],
                             [self.origin + route for route in routes])
            self.assertAlmostEqual(self.send.call_args_list[3].kwargs["timeout"], 8)

    def test_root_query_shares_the_single_retry_with_each_alias_in_both_directions(self):
        root_query = ("/?ops_m72_off=1", 200, "root-query")
        for alias in (("/index.html", 308, "clean"), ("/index.html?ops_m72_off=1", 200, "query")):
            for first, second in ((root_query, alias), (alias, root_query)):
                self.send.reset_mock()
                self.wait.reset_mock()
                route, status, label = first
                response = BytesIO(b"")
                response.status = status
                response.headers = self.edge
                self.send.side_effect = [self.unexpected(self.edge, route=route), response,
                                         self.unexpected(self.edge, route=second[0])]
                with (self.subTest(first=first, second=second), redirect_stderr(StringIO()) as log,
                      patch.object(release, "monotonic", side_effect=[0, 5, 6])):
                    reader = self.reader("preview-immutable")
                    reader.read(route, status)
                    with self.assertRaisesRegex(ValueError, "HTTP 404"):
                        reader.read(*second[:2])
                self.wait.assert_called_once_with(5)
                self.assertEqual([c.args[0].full_url for c in self.send.call_args_list],
                                 [self.origin + r for r in (route, route, second[0])])
                self.assertEqual([(e["route"], e["decision"], e["retry_started"]) for e in alias_events(log)],
                                 [(label, "retry", True), (second[2], "spent", False)])

    def test_immutable_404_twice_keeps_separate_headers_and_timings_after_close(self):
        first = self.unexpected({**self.edge, "Cf-Cache-Status": "miss", "Age": "0",
                                 "Cache-Control": "private, No-Store", "Content-Type": "text/html; charset=UTF-8"})
        second = self.unexpected({"Server": "Cloudflare", "CF-RAY": "0123456789abcdef-LAX", "Age": "13",
                                  "Content-Length": "456", "cdn-cache-control": "max-age=0",
                                  "Cloudflare-CDN-Cache-Control": "no-store", "CF-Cache-Status": "HIT"})
        self.send.side_effect = [first, second]
        with (patch.object(release, "perf_counter_ns",
                           side_effect=[0, 21_000_000, 10_021_000_000, 10_063_000_000]),
              patch.object(release, "monotonic", side_effect=[100, 110]) as clock,
              self.assertRaises(release.UnexpectedHTTPStatus) as caught):
            self.reader().read("/index.html", 308)
        self.assertEqual(str(caught.exception), f"HTTP 404 for {self.origin}/index.html")
        self.assertIs(caught.exception.__context__, second)
        self.assertEqual(clock.call_count, 2)
        self.assertEqual(self.send.call_count, 2)
        self.wait.assert_called_once_with(10)
        self.assertEqual(self.log.getvalue().count("retrying the immutable Production"), 1)
        a, b = alias_events(self.log)
        for attempt, event in enumerate((a, b), 1):
            self.assertEqual(event["run_id"], 123)
            self.assertEqual(event["run_attempt"], 2)
            self.assertEqual(event["deployment"], self.deployment)
            self.assertEqual(event["stage"], "production-immutable")
            self.assertEqual((event["method"], event["route"], event["expected"], event["status"]),
                             ("GET", "clean", 308, 404))
            self.assertTrue(event["retry_started"])
            self.assertEqual(event["attempt"], attempt)
            self.assertRegex(event["observed_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\+00:00$")
        self.assertEqual((a["decision"], a["elapsed_ms"], a["ray"], a["cache"], a["age_s"], a["media"]),
                         ("retry", 21, self.edge["CF-Ray"], "MISS", 0, "html"))
        self.assertTrue(a["no_store"])
        self.assertIsNone(a["declared_bytes"])
        self.assertEqual((b["decision"], b["elapsed_ms"], b["ray"], b["cache"], b["age_s"], b["declared_bytes"]),
                         ("terminal", 42, "0123456789abcdef-LAX", "HIT", 13, 456))
        self.assertIsNone(b["no_store"])
        self.assertIs(b["cdn_no_store"], False)
        self.assertIs(b["cf_cdn_no_store"], True)

    def test_retry_308_keeps_request_policy_and_emits_only_after_deadline_check(self):
        url = self.origin + "/index.html"
        headers = {"Location": "/", "CF-Ray": "fixture", "CDN-Cache-Control": "no-store"}
        self.send.side_effect = [self.unexpected(self.edge), HTTPError(url, 308, "", headers, BytesIO())]
        with (patch.object(release, "monotonic", side_effect=[100, 110.25, 118]) as clock,
              patch.object(release, "_write_alias_event", wraps=release._write_alias_event) as write):
            order = Mock()
            order.attach_mock(clock, "clock")
            order.attach_mock(write, "write")
            self.assertEqual(self.reader().read("/index.html", 308), (headers, b""))
        self.assertEqual([c[0] for c in order.mock_calls][:4], ["clock", "clock", "clock", "write"])
        self.assertEqual(self.opener.call_count, 2)
        for entry in self.opener.call_args_list:
            handler, = entry.args
            self.assertIsInstance(handler, release.NoRedirect)
            self.assertIsNone(handler.redirect_request())
        self.assertEqual([c.kwargs for c in self.send.call_args_list], [{"timeout": 12}, {"timeout": 7.75}])
        for entry in self.send.call_args_list:
            req = entry.args[0]
            self.assertEqual((req.full_url, req.get_method()), (url, "GET"))
            self.assertEqual(dict(req.header_items()), {"Accept-encoding": "identity",
                                                         "User-agent": "AgentArtWork-ReleaseVerifier/1.0"})
        event, = alias_events(self.log)
        self.assertEqual(event["decision"], "retry")
        self.assertTrue(event["retry_started"])
        self.wait.assert_called_once_with(10)

    def test_scheduled_retry_is_distinct_from_started_retry_at_deadline(self):
        for times, attempts in (([100, 118], 1), ([100, 110, 118.001], 2)):
            self.send.reset_mock()
            responses = [self.unexpected(self.edge)]
            if attempts == 2:
                responses.append(HTTPError(self.origin + "/index.html", 308, "", {}, BytesIO()))
            self.send.side_effect = responses
            with (self.subTest(times=times), patch.object(release, "monotonic", side_effect=times),
                  self.assertRaisesRegex(ValueError, "retry deadline exceeded")):
                self.reader().read("/index.html", 308)
            self.assertEqual(self.send.call_count, attempts)
            self.assertEqual(alias_events(self.log)[-1]["retry_started"], attempts == 2)
            if attempts == 2:
                self.assertEqual(self.send.call_args.kwargs, {"timeout": 8})

    def test_preview_query_retry_rejects_late_success(self):
        route = "/index.html?ops_m72_off=1"
        response = BytesIO(b"home")
        response.status = 200
        response.headers = self.edge
        self.send.side_effect = [self.unexpected(self.edge, route=route), response]
        with (patch.object(release, "monotonic", side_effect=[100, 107, 118.001]),
              self.assertRaisesRegex(ValueError, "Preview Home alias retry deadline exceeded")):
            self.reader("preview-immutable").read(route, 200)
        self.wait.assert_called_once_with(5)
        self.assertEqual([(c.args[0].full_url, c.kwargs["timeout"]) for c in self.send.call_args_list],
                         [(self.origin + route, 12), (self.origin + route, 11)])
        event, = alias_events(self.log)
        self.assertEqual((event["stage"], event["route"], event["decision"]),
                         ("preview-immutable", "query", "retry"))
        self.assertTrue(event["retry_started"])

    def test_root_query_deadline_limits_both_immutable_hosts(self):
        route = "/?ops_m72_off=1"
        for stage, delay in (("production-immutable", 10), ("preview-immutable", 5)):
            for times, count in (([100, 118], 1), ([100, 100 + delay, 118.001], 2)):
                self.wait.reset_mock()
                self.send.reset_mock()
                response = BytesIO(b"home")
                response.status = 200
                response.headers = self.edge
                self.send.side_effect = [self.unexpected(self.edge, route=route), response]
                with (self.subTest(stage=stage, times=times),
                      patch.object(release, "monotonic", side_effect=times),
                      self.assertRaisesRegex(ValueError, "retry deadline exceeded")):
                    self.reader(stage).read(route, 200)
                self.wait.assert_called_once_with(delay)
                self.assertEqual(self.send.call_count, count)
                event = alias_events(self.log)[-1]
                self.assertEqual((event["stage"], event["route"], event["retry_started"]),
                                 (stage, "root-query", count == 2))
                if count == 2:
                    self.assertEqual(self.send.call_args.kwargs, {"timeout": min(12, 18 - delay)})

    def test_ineligible_404_other_routes_statuses_and_transport_failures(self):
        for headers in ({"Server": "cloudflare"}, {**self.edge, "CF-Ray": "invalid"},
                        {**self.edge, "Server": "other"}):
            for route, status in (("/index.html", 308), ("/?ops_m72_off=1", 200)):
                self.send.side_effect = [self.unexpected(headers, route=route)]
                with self.assertRaisesRegex(ValueError, "HTTP 404"):
                    self.reader().read(route, status)
                self.assertIsNone(alias_events(self.log)[-1]["ray"])
        for route in ("/", "/?other=1", "/?ops_m72_off=0", "/?ops_m72_off=1&other=1",
                      "/?ops_m72_off=%31", "/index.html?other=1", "/create/"):
            self.send.side_effect = [self.unexpected(self.edge, route=route)]
            with self.assertRaisesRegex(ValueError, "HTTP 404"):
                self.reader().read(route, 200)
        for failure in (self.unexpected(self.edge, status=503), URLError("TLS"), TimeoutError()):
            self.send.side_effect = [failure]
            with self.assertRaises((release.UnexpectedHTTPStatus, URLError, TimeoutError)):
                self.reader().read("/index.html", 308)
        self.send.side_effect = [self.unexpected(self.edge)]
        with self.assertRaisesRegex(ValueError, "HTTP 404"):
            release.request(self.origin + "/index.html", token="fixture")
        self.assertEqual(self.send.call_count, 17)
        self.assertEqual([e["decision"] for e in alias_events(self.log)], ["unqualified"] * 6)
        self.wait.assert_not_called()

    def test_non_404_retry_error_keeps_only_first_event_and_original_failure(self):
        for failure, kind in ((self.unexpected(self.edge, status=302), release.UnexpectedHTTPStatus),
                              (URLError("TLS"), URLError), (TimeoutError(), TimeoutError)):
            self.send.side_effect = [self.unexpected(self.edge), failure]
            with self.assertRaises(kind):
                self.reader().read("/index.html", 308)
        self.assertEqual(self.send.call_count, 6)
        self.assertEqual([e["attempt"] for e in alias_events(self.log)], [1] * 3)

    def test_expected_404_still_reads_bounded_body_and_never_emits_alias_event(self):
        route = "/agentart-ci-missing/"
        for size in (2_000_000, 2_000_001):
            stream = Mock(spec=BytesIO)
            stream.closed = False
            stream.read.return_value = b"x" * size
            self.send.side_effect = [HTTPError(self.origin + route, 404, "", self.edge, stream)]
            if size == 2_000_000:
                self.assertEqual(len(self.reader().read(route, 404)[1]), size)
            else:
                with self.assertRaisesRegex(ValueError, "exceeds verification limit"):
                    self.reader().read(route, 404)
            stream.read.assert_called_once_with(2_000_001)
            stream.close.assert_called_once()
        self.wait.assert_not_called()
        self.assertEqual(self.log.getvalue(), "")

    def test_public_fields_are_bounded_and_duplicate_or_ambiguous_headers_stay_unknown(self):
        fields = Message()
        for key, value in self.edge.items():
            fields[key] = value
        fields["cf-ray"] = "feedfacefeedface-SEA"
        fields["AGE"] = "0"
        fields["Age"] = "1"
        fields["Content-Length"] = "1" * 11
        fields["Cache-Control"] = 'private="x,no-store,y"'
        fields["CDN-Cache-Control"] = "no-store=0"
        fields["Cloudflare-CDN-Cache-Control"] = "x" * 257
        fields["CF-Cache-Status"] = "HIT\r\n::error::private-fixture"
        fields["Content-Type"] = "text/html\x00"
        for name in ("Location", "Set-Cookie", "ETag", "Authorization"):
            fields[name] = "##[error]private-fixture"
        # urllib's original first-value eligibility remains independent of reporting.
        self.send.side_effect = [self.unexpected(fields), self.unexpected({})]
        with (patch.dict(release.os.environ, GITHUB_RUN_ID="1" * 21, GITHUB_RUN_ATTEMPT="１２"),
              self.assertRaisesRegex(ValueError, "HTTP 404")):
            self.reader().read("/index.html", 308)
        self.wait.assert_called_once_with(10)
        first, second = alias_events(self.log)
        for event in (first, second):
            for key in ("run_id", "run_attempt", "ray", "cache", "age_s", "declared_bytes",
                        "no_store", "cdn_no_store", "cf_cdn_no_store", "media"):
                self.assertIsNone(event[key], key)
        self.assertIsNone(second["server"])
        self.assertEqual(len(self.log.getvalue().splitlines()), 3)
        for line in self.log.getvalue().splitlines()[1:]:
            self.assertLessEqual(len(line.encode("ascii")) + 1, 1024)
            for denied in ("private-fixture", "##[", "::", "https://", "index.html", "feedface", "MSP"):
                self.assertNotIn(denied, line)

    def test_foreign_context_and_missing_fields_do_not_fabricate_evidence(self):
        for route in ("/", "/?other=1", "/index.html?other=1"):
            with self.subTest(route=route), self.assertRaisesRegex(ValueError, "HTTP 404"):
                self.send.side_effect = [self.unexpected(self.edge, route=route, origin=release.SITE)]
                self.reader("production-canonical").read("/index.html", 308)
        for event in alias_events(self.log):
            self.assertIsNone(event["server"])
            self.assertIsNone(event["ray"])

    def test_observer_failures_never_replace_failure_or_change_retry_success(self):
        class BrokenSink(StringIO):
            def write(self, text):
                if text.startswith("HOME_ALIAS_404_V1 "):
                    raise OSError("fixture")
                return super().write(text)

        for target, method in [(release, "perf_counter_ns"), (release, "_alias_headers"),
                               (release, "_alias_signals"), (release.json, "dumps"), (None, "stderr")]:
            for success in (True, False):
                fault = (patch.object(target, method, side_effect=RuntimeError("fixture"))
                         if target else redirect_stderr(BrokenSink()))
                self.send.reset_mock()
                self.wait.reset_mock()
                second = (HTTPError(self.origin + "/index.html", 308, "", {"Location": "/"}, BytesIO())
                          if success else self.unexpected(self.edge))
                self.send.side_effect = [self.unexpected(self.edge), second]
                reader = self.reader()
                with self.subTest(method=method, success=success), fault:
                    if success:
                        self.assertEqual(reader.read("/index.html", 308), ({"Location": "/"}, b""))
                    else:
                        with self.assertRaises(release.UnexpectedHTTPStatus) as failure:
                            reader.read("/index.html", 308)
                        self.assertIs(failure.exception.__context__, second)
                self.wait.assert_called_once_with(10)
                self.assertEqual(self.send.call_count, 2)
                self.assertFalse(reader.retry_available)

    def test_observation_faults_do_not_retry_unattributed_preview_404(self):
        self.send.side_effect = [self.unexpected({}), self.unexpected({})]
        with (patch.object(release, "perf_counter_ns", side_effect=OSError),
              patch.object(release, "datetime") as utc, self.assertRaises(release.UnexpectedHTTPStatus)):
            utc.now.side_effect = OSError()
            self.reader("preview-immutable").read("/index.html", 308)
        with (patch.object(release.json, "dumps", return_value="0" * 1024),
              self.assertRaises(release.UnexpectedHTTPStatus)):
            self.reader("preview-immutable").read("/index.html", 308)
        event, = alias_events(self.log)
        self.assertEqual(event["decision"], "unqualified")
        self.assertIsNone(event["observed_at"])
        self.assertIsNone(event["elapsed_ms"])
        self.assertEqual(self.send.call_count, 2)
        self.wait.assert_not_called()
