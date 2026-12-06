"""Offline checks for the release workflow's artifact and environment boundaries."""
from contextlib import redirect_stderr
from copy import deepcopy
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
    next_id = "abcdabcd-0000-4000-8000-000000000002"
    fixture_origin = "https://abcdabcd.agentart-work.pages.dev"
    cloudflare = {"Server": "cloudflare", "CF-Ray": "0123456789abcdef-SEA"}
    token = "0" * 32
    bindings = {**release.PILOT_MODES, release.BEACON_KEY: token}
    home = (b'<script type="application/json" id="home-country-config">' + release.OFF_COUNTRY
            + b'</script><script type="application/json" id="home-measurement-config">'
            + release.OFF_CONFIG + b"</script>")
    pilot_home = home.replace(release.OFF_COUNTRY, b'{"countryEligible":true}').replace(
        release.OFF_CONFIG,
        b'{"enabled":true,"siteToken":"' + token.encode() + b'","production":true,"policy":"home-native-v1"}',
    )

    def setUp(self):
        self.project = {
            "name": release.PROJECT, "subdomain": release.PAGES_HOST,
            "production_branch": "main", "domains": ["agentart.work"],
            "canonical_deployment": {"id": self.prior_id},
            "deployment_configs": {"preview": {}, "production": {}},
        }

    def snapshot(self, deployment_id):
        return {
            "id": deployment_id, "project_name": release.PROJECT, "environment": "production",
            "deployment_trigger": {"metadata": {"branch": "main", "commit_hash": "fixture"}},
            "latest_stage": {"name": "deploy", "status": "success"},
            "env_vars": {key: {"type": "plain_text", "value": value}
                         for key, value in self.bindings.items()},
        }

    def test_production_preflight_carries_only_pinned_pilot_into_private_upload_config(self):
        self.project["deployment_configs"]["production"] = {
            "compatibility_date": "2026-01-01T00:00:00Z",
            "compatibility_flags": ["url_standard"],
        }
        headers = {**self.cloudflare, "Cache-Control": "private, no-store, no-transform",
                   "CDN-Cache-Control": "no-store", "CF-Cache-Status": "DYNAMIC"}
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(release, "pages_api", side_effect=[self.project, self.snapshot(self.prior_id)]) as api,
              patch.object(release, "request", return_value=(headers, self.pilot_home)) as read):
            directory = Path(tmp)
            self.assertEqual(release.preflight_release("production", "main", self.prior_id, directory),
                             self.prior_id)
            config = directory / "wrangler.json"
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(config.read_text()), {
                "name": "agentart-work", "pages_build_output_dir": "./_site", "send_metrics": False,
                "compatibility_date": "2026-01-01", "compatibility_flags": ["url_standard"],
                "env": {"production": {"vars": self.bindings}},
            })
            baseline = directory / release.PILOT_PROJECT_BASELINE
            self.assertEqual(baseline.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(baseline.read_text()), {
                "prior_production": self.prior_id,
                "defaults_sha256": release.project_defaults_digest(self.project),
            })
            self.assertEqual(api.call_args_list, [call(), call(f"/deployments/{self.prior_id}")])
            read.assert_called_once_with(release.SITE + "/")

        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(release, "pages_api", return_value=self.project) as api,
              patch.object(release, "request") as read):
            directory = Path(tmp)
            self.assertEqual(release.preflight_release("preview", "ci-12-1", "", directory), self.prior_id)
            with self.assertRaisesRegex(ValueError, "approved rollback ID"):
                release.preflight_release("production", "main", "wrong-id", directory)
            self.assertEqual(api.call_args_list, [call(), call()])
            read.assert_not_called()
            self.assertFalse((directory / "wrangler.json").exists())
            self.assertFalse((directory / release.PILOT_PROJECT_BASELINE).exists())

    def test_preflight_refuses_a_wrong_or_unreadable_snapshot_and_an_ineligible_runner(self):
        settings = {"compatibility_date": "2026-01-01"}
        self.project["deployment_configs"]["production"] = settings
        for overrides, message in (
            ({"id": "another-id"}, "exact deployment ID"),
            ({"latest_stage": {"name": "deploy", "status": "failure"}}, "successful Production"),
            ({"env_vars": {}}, "four Home pilot bindings"),
            ({"env_vars": {**self.snapshot(self.prior_id)["env_vars"],
                           release.BEACON_KEY: {"type": "secret_text"}}}, "plain-text bindings"),
            ({"env_vars": {**self.snapshot(self.prior_id)["env_vars"],
                           release.BEACON_KEY: {"type": "plain_text", "value": "fixture"}}}, "approved policy"),
            ({"build_config": {"web_analytics_token": "fixture"}}, "Analytics injection"),
        ):
            with (self.subTest(message=message), tempfile.TemporaryDirectory() as tmp,
                  patch.object(release, "pages_api",
                               side_effect=[self.project, {**self.snapshot(self.prior_id), **overrides}]),
                  patch.object(release, "request") as read,
                  self.assertRaisesRegex(ValueError, message)):
                release.preflight_release("production", "main", self.prior_id, Path(tmp))
            read.assert_not_called()
        for changed in ({"env_vars": {"FOREIGN": {}}}, {"services": {"FOREIGN": {}}},
                        {"always_use_latest_compatibility_date": True}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                release.pilot_config({**settings, **changed}, self.bindings)
        headers = {**self.cloudflare, "Cache-Control": "private, no-store, no-transform",
                   "CDN-Cache-Control": "no-store", "CF-Cache-Status": "DYNAMIC"}
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(release, "pages_api", side_effect=[self.project, self.snapshot(self.prior_id)]),
              patch.object(release, "request", return_value=(headers, self.home))):
            with self.assertRaisesRegex(ValueError, "approved Home pilot"):
                release.preflight_release("production", "main", self.prior_id, Path(tmp))
            self.assertFalse((Path(tmp) / "wrangler.json").exists())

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

    def test_project_defaults_accept_only_null_entries_left_by_cloudflare_variable_deletion(self):
        deleted = dict.fromkeys(release.ACTIVATION_KEYS)
        key = "AGENTART_HOME_MEASUREMENT_MODE"
        for target, branch in (("preview", "ci-12-1"), ("production", "main")):
            settings = self.project["deployment_configs"][target]
            settings["env_vars"] = deleted.copy()
            self.assertEqual(release.verify_project(self.project, target, branch), self.prior_id)
            for value in ({"type": "plain_text", "value": ""}, {"type": "secret_text"}, False, ""):
                with self.subTest(target=target, value=value), self.assertRaisesRegex(ValueError, "activation keys"):
                    settings["env_vars"] = {**deleted, key: value}
                    release.verify_project(self.project, target, branch)
        with self.assertRaisesRegex(ValueError, "Invalid environment variables"):
            release.check_off({"env_vars": []}, None, "preview")
        with self.assertRaisesRegex(ValueError, "Analytics injection"):
            release.check_off({"env_vars": deleted}, {"web_analytics_tag": "fixture"}, "preview")

    def prepare_defaults_cleanup(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        self.project["deployment_configs"]["preview"]["env_vars"] = {
            "UNRELATED_PREVIEW": {"type": "plain_text", "value": "fixture"},
        }
        self.project["deployment_configs"]["production"]["wrangler_config_hash"] = "old-config"
        release.write_private_json(directory / release.PILOT_PROJECT_BASELINE, {
            "prior_production": self.prior_id, "defaults_sha256": release.project_defaults_digest(self.project),
        })
        release.write_private_json(directory / "wrangler.json", {"env": {"production": {"vars": self.bindings}}})
        staged = deepcopy(self.project)
        staged["canonical_deployment"]["id"] = self.next_id
        new = self.snapshot(self.next_id)
        staged["deployment_configs"]["production"].update(
            env_vars=deepcopy(new["env_vars"]), wrangler_config_hash="new-config",
        )
        restored = deepcopy(staged)
        restored["deployment_configs"]["production"]["env_vars"] = dict.fromkeys(release.ACTIVATION_KEYS)
        return directory, staged, restored, new

    def test_reconciles_exact_copied_defaults_and_rechecks_unchanged_snapshot(self):
        directory, staged, restored, snapshot = self.prepare_defaults_cleanup()
        patch_body = {"deployment_configs": {"production": {"env_vars": dict.fromkeys(release.ACTIVATION_KEYS)}}}
        with patch.object(release, "pages_api", side_effect=[staged, snapshot, {}, restored, snapshot]) as api:
            release.reconcile_pilot_defaults(directory, self.prior_id, self.next_id, "fixture", "success")
        self.assertEqual(api.call_args_list, [call(), call(f"/deployments/{self.next_id}"),
                                             call(patch=patch_body), call(), call(f"/deployments/{self.next_id}")])

    def test_cleanup_skips_write_when_no_defaults_were_copied(self):
        directory, _, restored, snapshot = self.prepare_defaults_cleanup()
        with patch.object(release, "pages_api", side_effect=[restored, snapshot]) as api:
            release.reconcile_pilot_defaults(directory, self.prior_id, self.next_id, "fixture", "success")
        self.assertEqual(api.call_args_list, [call(), call(f"/deployments/{self.next_id}")])

    def test_cleanup_handles_failed_upload_with_pinned_prior_still_active(self):
        directory, staged, restored, _ = self.prepare_defaults_cleanup()
        for project in (staged, restored):
            project["canonical_deployment"]["id"] = self.prior_id
        snapshot = self.snapshot(self.prior_id)
        with patch.object(release, "pages_api", side_effect=[staged, snapshot, {}, restored, snapshot]) as api:
            release.reconcile_pilot_defaults(directory, self.prior_id, "", "fixture", "failure")
        self.assertEqual(api.call_args_list[1], call(f"/deployments/{self.prior_id}"))
        self.assertEqual(sum("patch" in request.kwargs for request in api.call_args_list), 1)

    def test_cleanup_refuses_unconfirmed_deployment_or_unexpected_settings(self):
        directory, staged, _, snapshot = self.prepare_defaults_cleanup()
        changed = deepcopy(staged)
        changed["deployment_configs"]["preview"]["limits"] = {"cpu_ms": 25}
        mismatch = deepcopy(staged)
        mismatch["deployment_configs"]["production"]["env_vars"][release.BEACON_KEY]["value"] = "1" * 32
        other_commit = deepcopy(snapshot)
        other_commit["deployment_trigger"]["metadata"]["commit_hash"] = "foreign"
        for receipt, values, message in (
            ("", [staged], "matching upload receipt"),
            (self.next_id, [changed, snapshot], "Unrelated Pages settings"),
            (self.next_id, [mismatch, snapshot], "defaults do not match"),
            (self.next_id, [staged, other_commit], "commit does not match"),
        ):
            with (self.subTest(message=message), patch.object(release, "pages_api", side_effect=values) as api,
                  self.assertRaisesRegex(ValueError, message)):
                release.reconcile_pilot_defaults(directory, self.prior_id, receipt, "fixture", "success")
            self.assertTrue(all("patch" not in request.kwargs for request in api.call_args_list))

    def test_ambiguous_cleanup_response_is_never_retried_and_requires_fresh_readback(self):
        directory, staged, restored, snapshot = self.prepare_defaults_cleanup()
        for saved, succeeds in ((restored, True), (staged, False)):
            with (self.subTest(succeeds=succeeds), redirect_stderr(StringIO()),
                  patch.object(release, "pages_api",
                               side_effect=[staged, snapshot, TimeoutError(), saved, snapshot]) as api):
                if succeeds:
                    release.reconcile_pilot_defaults(directory, self.prior_id, self.next_id, "fixture", "success")
                else:
                    with self.assertRaisesRegex(ValueError, "activation keys"):
                        release.reconcile_pilot_defaults(directory, self.prior_id, self.next_id, "fixture", "success")
                self.assertEqual(sum("patch" in request.kwargs for request in api.call_args_list), 1)

    def test_cleanup_fails_if_deployment_changes_after_settings_write(self):
        directory, staged, restored, snapshot = self.prepare_defaults_cleanup()
        restored["canonical_deployment"]["id"] = self.prior_id
        with (patch.object(release, "pages_api", side_effect=[staged, snapshot, {}, restored]) as api,
              self.assertRaisesRegex(ValueError, "Production changed during")):
            release.reconcile_pilot_defaults(directory, self.prior_id, self.next_id, "fixture", "success")
        self.assertEqual(sum("patch" in request.kwargs for request in api.call_args_list), 1)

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

    def test_settings_patch_uses_only_the_pages_project_endpoint(self):
        payload = {"deployment_configs": {"production": {"env_vars": {release.BEACON_KEY: None}}}}
        with (patch.dict(release.os.environ, {"CLOUDFLARE_ACCOUNT_ID": "0" * 32,
                                             "CLOUDFLARE_API_TOKEN": "fixture"}),
              patch.object(release, "build_opener") as opener):
            open_request = opener.return_value.open
            response = open_request.return_value
            response.status = 200
            response.read.return_value = b'{"success":true,"result":{}}'
            release.pages_api(patch=payload)
            with self.assertRaisesRegex(ValueError, "only project defaults"):
                release.pages_api(f"/deployments/{self.prior_id}", patch=payload)
        open_request.assert_called_once()
        request = open_request.call_args.args[0]
        self.assertEqual(request.get_method(), "PATCH")
        self.assertTrue(request.full_url.endswith("/pages/projects/agentart-work"))
        self.assertEqual(json.loads(request.data), payload)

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
            self.assertEqual(release.read_home_redirect(self.fixture_origin, True), {"Location": "/"})

        wait.assert_called_once_with(5)
        self.assertEqual([entry.args[0].full_url for entry in opener.return_value.open.call_args_list],
                         [url, url])
        self.assertRegex(log.getvalue(), r"\d{4}-\d\d-\d\dT\S+ HTTP 404")
        self.assertIn("CF-Ray 0123456789abcdef-SEA", log.getvalue())

    def test_alias_does_not_retry_other_status_unrecognized_edge_or_other_origins(self):
        url = self.fixture_origin + "/index.html"
        for enabled, status, headers in (
            (True, 503, self.cloudflare),
            (True, 404, {"Server": "cloudflare"}),
            (True, 404, {**self.cloudflare, "Server": "other"}),
            (False, 404, self.cloudflare),
        ):
            with HTTPError(url, status, "", headers, None) as response:
                failed = release.UnexpectedHTTPStatus(url, response)
            with (self.subTest(enabled=enabled, status=status, headers=headers),
                  patch.object(release, "request", side_effect=failed) as read,
                  patch.object(release, "sleep") as wait,
                  self.assertRaisesRegex(ValueError, f"HTTP {status}")):
                release.read_home_redirect(self.fixture_origin, enabled)
            read.assert_called_once_with(url, 308)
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
                release.read_home_redirect(self.fixture_origin, True)
            self.assertEqual(read.call_count, attempts)
            wait.assert_called_once_with(5)

    def test_only_immutable_production_receives_the_alias_recheck(self):
        deployment_id = "abcdabcd-0000-4000-8000-000000000002"
        for target, branch in (("preview", "ci-12-1"), ("production", "main")):
            args = SimpleNamespace(
                target=target, branch=branch, deployment_environment=target,
                prior_production=self.prior_id, deployment_id=deployment_id,
                deployment_url=self.fixture_origin, commit="fixture", manifest_sha256="fixture",
            )
            deployed = {"id": deployment_id, "environment": target, "deployment_trigger": {
                "metadata": {"branch": branch, "commit_hash": args.commit},
            }}
            if target == "production":
                deployed = self.snapshot(deployment_id)
            active = deployment_id if target == "production" else self.prior_id
            project = {**self.project, "canonical_deployment": {"id": active}}
            files = {}
            with (self.subTest(target=target), tempfile.TemporaryDirectory() as tmp,
                  patch.object(release, "pages_api", side_effect=[deployed, project]),
                  patch.object(release, "check_served") as check):
                args.directory = Path(tmp)
                (args.directory / "wrangler.json").write_text(json.dumps(
                    {"env": {"production": {"vars": self.bindings}}},
                ))
                release.verify_deployment(args, files)

            expected = [call(self.fixture_origin, files, production=False,
                             retry_initial_alias_404=target == "production")]
            if target == "production":
                expected.append(call(release.SITE, files, production=True, pilot_token=self.token))
            self.assertEqual(check.call_args_list, expected)

    def test_new_production_binding_drift_stops_before_served_checks(self):
        deployment_id = "abcdabcd-0000-4000-8000-000000000002"
        deployed = self.snapshot(deployment_id)
        deployed["env_vars"][release.BEACON_KEY]["value"] = "1" * 32
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(release, "pages_api", return_value=deployed) as api,
              patch.object(release, "check_served") as check):
            directory = Path(tmp)
            (directory / "wrangler.json").write_text(json.dumps(
                {"env": {"production": {"vars": self.bindings}}},
            ))
            args = SimpleNamespace(
                target="production", branch="main", deployment_environment="production",
                deployment_id=deployment_id, deployment_url=self.fixture_origin, commit="fixture",
                directory=directory,
            )
            with self.assertRaisesRegex(ValueError, "bindings differ from the pinned pilot"):
                release.verify_deployment(args, {})
            api.assert_called_once_with(f"/deployments/{deployment_id}")
            check.assert_not_called()

    def test_served_version_requires_exact_bytes_and_off_cache_headers(self):
        common = {"CF-Ray": "fixture", "Server": "cloudflare",
                  "CDN-Cache-Control": "no-store", "CF-Cache-Status": "DYNAMIC",
                  "Cache-Control": "private, no-store, no-transform"}
        modules = [f"assets/agent-art-create.{64 * 'a'}.mjs",
                   f"assets/agent-art-create-work.{64 * 'b'}.mjs"]
        data = {"index.html": self.home, "create/index.html": b"create", "404.html": b"missing",
                "agent-index.json": b"{}", **dict.fromkeys(modules, b"work")}
        inventory = {name: hashlib.sha256(content).hexdigest() for name, content in data.items()}

        def respond(url, status):
            route = url.removeprefix(release.SITE)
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
            release.check_served(release.SITE, inventory, production=True)
            self.assertEqual(read.call_count, 9)
            common["CF-Cache-Status"] = "HIT"
            with self.assertRaisesRegex(ValueError, "cache status"):
                release.check_served(release.SITE, inventory, production=True)
            common["CF-Cache-Status"] = "DYNAMIC"

        def respond_with_pilot(url, status):
            if url == release.SITE + "/":
                return common, self.pilot_home
            return respond(url, status)

        with patch.object(release, "request", side_effect=respond_with_pilot) as read:
            release.check_served(release.SITE, inventory, production=True, pilot_token=self.token)
            self.assertEqual(read.call_count, 9)
            with self.assertRaisesRegex(ValueError, "approved Home pilot"):
                release.check_served(release.SITE, inventory, production=True, pilot_token="1" * 32)
        for pilot_body in (self.home, self.pilot_home + self.pilot_home,
                           self.pilot_home + b'<script data-cf-beacon></script>'):
            with self.subTest(length=len(pilot_body)), self.assertRaises(ValueError):
                release.normalize_pilot_home(pilot_body, self.token)
        for route, altered, message in (
            ("/", self.pilot_home + b"html changed", "Served bytes differ for /"),
            ("/?ops_m72_off=1", self.pilot_home, "Served bytes differ for /"),
        ):
            def respond_with_leak(url, status):
                if url == release.SITE + route:
                    return common, altered
                return respond_with_pilot(url, status)

            with (self.subTest(route=route), patch.object(release, "request", side_effect=respond_with_leak),
                  self.assertRaisesRegex(ValueError, message)):
                release.check_served(release.SITE, inventory, production=True, pilot_token=self.token)

        for route, file, expected_status, request_count, cache_status, age, altered_body in (
            ("/create/", "create/index.html", 200, 5, "HIT", "60", b"older version"),
            ("/create/", "create/index.html", 200, 5, "DYNAMIC", "", b"modified html"),
            ("/agentart-ci-missing/", "404.html", 404, 7, "HIT", "60", b"older 404"),
            ("/agentart-ci-missing/", "404.html", 404, 7, "DYNAMIC", "", b"modified 404"),
        ):
            failed_url = release.SITE + route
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
                release.check_served(release.SITE, inventory, production=True)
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
            return respond(url.replace(self.fixture_origin, release.SITE, 1), status)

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
                                 retry_initial_alias_404=True)
        self.assertEqual(read.call_count, 2)
