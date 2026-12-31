# Cloudflare Pages release and recovery

GitHub holds the source and review history. Cloudflare Pages `agentart-work`
hosts staging as Preview and serves `agentart.work` as Production. The same
checked artifact moves through both environments. The GitHub Actions
[release workflow](../../.github/workflows/cloudflare-pages.yml) uses Wrangler
Direct Upload to the existing Pages project. Pull requests build and check the
artifact. The migration branch `codex/cloudflare-pages-ci` can start the
Preview job on push before the workflow reaches the default branch. The
protected Preview environment still requires a reviewer to release that job.
Production requires a workflow dispatch on `main` and its own environment
approval.

## Verified release and recovery baseline

- The November 25 cutover established collection-OFF Home and Create on
  Cloudflare. During the November 26 recovery rehearsal, OPS staged the
  marked OFF archive, uploaded the same archive to Production, and used
  native rollback to restore the original OFF deployment `35ec70af`.
  The original deployment, unchanged OFF settings and two canonical Home
  responses passed readback in about 2 minutes 32 seconds. The original-archive
  reupload path was prepared and unused.
- OPS made zero settings changes in that rehearsal. Combined version and
  settings restoration still needs qualification.
- The December 2 [Cloudflare release](https://github.com/agent-art-work/agentart.work/actions/runs/46828303363)
  verified the 101-file OFF artifact on Preview and Production. Its canonical
  checks included exact Home, Create and 404 responses. Preserve its archive
  and the previous known-good deployment records.

## Release procedure

1. **Pin the source.** Use a clean checkout of a reviewed Git commit in the
   source repository and the pinned lockfile. Record the commit, tree, build
   commands, tool versions and checks. GitHub pull-request checks verify the
   source before merge. A separate approval controls release to Cloudflare.
2. **Build and retain the OFF artifact.** Run the repository checks and produce
   a root-path static build. Run `node scripts/build-cloudflare-pages.mjs`
   from the checkout. Submit only `local/cloudflare-pages/_site/`, keeping
   `_worker.js`, `_routes.json` and `_headers` at the archive root. Record the
   artifact manifest hash, entry count and per-file SHA-256 manifest. Preserve the
   separate collector-free static output for recovery.
   Check the packager's OFF guard, private browser exclusion, reading assets
   and absence of local fixtures, capture material and credentials.
3. **Verify staging.** With the release's Preview approval, confirm the
   project, Preview branch and exposure, empty measurement variables and
   bindings, and disabled Web Analytics injection. Upload the pinned archive
   and record the immutable deployment ID and URL. Use the approved read
   set to compare expected bodies and hashes and check Home, its query and
   alias behavior, no-store, OFF markers, the changed routes and a true
   404. For Create, include its two immutable modules and the knowledge
   index. Native SDK execution and analytics collection have their own scope.
4. **Promote the same bytes.** The Production job downloads the same build
   artifact and checks the exact manifest and every file before uploading.
   It starts only after Preview verification and Production environment
   approval. Recheck the active successful OFF Production snapshot, OFF defaults
   in both environments, and the approved recovery route. Leave Wrangler
   configuration out of the upload directory. Record the new ID, its
   successful OFF snapshot, and canonical HTTPS
   readback. Compare the release's public bodies and key headers to its
   manifest, including the exact OFF canonical Home with and without the
   fixed query.
5. **Keep only the required evidence.** Retain the source pin, archive and
   file manifest, Preview and Production IDs, readbacks, previous known-good
   Production ID and recovery instructions together. Keep provider identifiers,
   settings receipts and private output in the local OPS or owner record.

## Enable GitHub Actions delivery

1. Create the `cloudflare-preview` and `cloudflare-production` GitHub
   environments. Limit Preview to reviewed release branches, limit Production
   to `main`, and require an authorized reviewer before the Production job can
   access its secret. Configure the protection before attaching credentials.
2. In each environment, set the `CLOUDFLARE_ACCOUNT_ID` variable and the
   `CLOUDFLARE_PAGES_API_TOKEN` secret. Use managed, account-scoped Pages
   Edit credentials for the existing Gallery account. Keep credentials out
   of repository-level secrets and artifacts. Preview and Production use
   separate approvals and environment secrets. Cloudflare Pages Edit is
   account-scoped. GitHub environment rules control which jobs receive it.
3. Once the workflow is available on GitHub's default branch, dispatch with
   `target=build` for a dry run or `target=preview` for the approved Preview
   delivery. With separate Production authorization, dispatch from `main`
   with `target=production`, the active OFF deployment ID as
   `expected_production`, and the reviewed OFF manifest SHA-256 as
   `expected_manifest_sha256`. Supply the [previous OFF manifest and its
   digest](#changed-page-checks) from the same record as the rollback ID.
   That run stages its own build and waits for the Production approval.
   Confirm the Preview receipt and rollback ID before releasing the job.
4. Keep the previous successful Production deployment and a durable copy of
   its artifact and manifest. The workflow's temporary artifact retention
   supports promotion. Keep release recovery pins in the established OPS
   record.

If upload or readback fails, inspect the provider's active deployment before
any reuse or retry. A succeeded upload with failed readback may already be
serving. Use the recorded rollback ID and the approved recovery procedure
when recovery is needed.

## Changed-page checks

Use the `manifest.json` retained from the **active** OFF release, including
after a rollback. Compare its SHA-256 and deployment ID together against
the release record. The workflow checks the supplied digest and asks Pages
for the active ID before each upload. Pages does not attest that the supplied
manifest belongs to that ID. Keep the original file including its final newline.

To see the additional requests offline, use the two checked artifact manifests
and their independently recorded digests.

```sh
python3 -B scripts/check_cloudflare_release.py changes \
  "$previous/manifest.json" "$previous_sha256" \
  "$candidate/manifest.json" "$expected_manifest_sha256"
```

For an approved Production dispatch, add these GitHub CLI inputs to the
existing target, rollback ID and candidate digest. Only the generated public
file manifest belongs in this input. Keep private receipts and tokens out.

```sh
-F "previous_manifest=@$previous/manifest.json" \
-f "previous_manifest_sha256=$previous_sha256"
```

The build compares the final Pages `files` maps before uploading the artifact.
The summary lists added or changed HTML pages and `documents/*.json` exports.
The nine fixed checks already cover Home, Create, the Agent index and the
real missing-route 404. Each additional file gets one GET on immutable Preview
and one on canonical Production. Directory indexes use trailing slashes and
other HTML pages use extensionless URLs. Exact bytes, status and Cloudflare
provenance are required. Redirects, stale bodies and rehearsal markers fail.
Removed pages require an explicit redirect or 404 review before release.
Assets outside the fixed checks need separate verification when relevant.

Review the list and timing before approving Preview. For N additional files,
budget 9 + N Preview reads, 9 immutable Production reads and 9 + N canonical
reads. Each immutable host has a ten-second settling period that includes
the deployment snapshot read. Check the active project after this wait.

Each immutable deployment gets at most one extra GET, shared across these
three literal routes. Only a Cloudflare 404 with a valid CF-Ray qualifies.
Repeat the exact GET. Plain `/`, any other query variant and all other
routes are ineligible.

| Route | Expected HTTP | `HOME_ALIAS_404_V1` label | Preview wait | Immutable Production wait |
| --- | --- | --- | --- | --- |
| `/index.html` | 308 | `clean` | 5s | 10s |
| `/index.html?ops_m72_off=1` | 200 | `query` | 5s | 5s |
| `/?ops_m72_off=1` | 200 | `root-query` | 5s | 10s |

The ten-second wait aims to sample later than the second Production 404
in #48. The recovery interval is unknown. Diagnostic events use fixed
route labels and distinguish a scheduled retry from one that started.

The retry must finish within 18 seconds of the first 404, including the
wait. Each socket timeout is capped at 12 seconds or the time remaining,
whichever is shorter. The ten-second wait leaves at most eight seconds.
All response checks still apply. A second 404 stops that stage. Canonical
checks never retry. Budget up to two extra GETs across Preview and
Production and check each job's 15-minute timeout.

Build-only and standalone Preview dispatches can supply the same two inputs
to exercise the comparison. Without them, the build skips the comparison
and standalone Preview verifies the fixed routes only.

## Recovery and hosting retirement

Use the exact prior successful Production deployment for a native version
rollback. Track the deployment snapshot, project defaults, separately scoped
bindings and project Web Analytics injection. A version rollback can restore
the deployment while current project settings still persist. Account for each
setting that affected the release and verify the effective OFF result. Confirm
the active version and applicable settings, then verify the pinned canonical
Home and query bodies, public no-store headers, OFF markers and absence of
analytics injection. Use the paired HTTPS receipts to establish the end of the
recovery. A separately authorized reupload of the exact retained OFF archive
can restore content on a new ID if native return is unavailable. Record the
actual method and settings outcome.

The Home-only browser analytics pilot was retired on December 7 by
returning to the byte-identical OFF deployment. Future releases use OFF
snapshots and OFF project defaults. If pilot variables are still present
in project defaults, clear them under a separately scoped settings action
before uploading and verify that the active OFF deployment is unchanged.

The operator approved retiring GitHub Pages hosting on December 5 while
combined restoration remained unqualified. The `GitHub Pages build` job
continues as a required pull-request check. Retain the last verified static
archive, manifest and recovery instructions alongside the Cloudflare release
archive. A future DNS, domain binding or recovery change has its own approval.

Collection remains OFF. These procedures describe future scoped approvals for
uploads, production changes, rollback exercises, DNS and browser or SDK
execution.
