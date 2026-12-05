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
- Use the exact Production deployment from the separately approved active
  Home-only pilot as `expected_production` for the first pilot-preserving
  release. Keep the full ID in the private release receipt. Reconfirm it is
  active and eligible for native rollback at release time. For subsequent
  releases, pin the then-active, verified pilot deployment. Cloudflare Pages
  project defaults and the packaged artifact remain OFF.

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
   approval. Preflight requires the exact approved active Production ID,
   OFF project defaults and its successful deployment snapshot with the four
   approved Home bindings. The runner must see the approved ON configuration
   on a normal canonical Home GET before upload. If its request is ineligible
   or the snapshot is unreadable, stop before upload.
   Wrangler takes the four existing values through a temporary Production-only
   configuration beside `_site`. The configuration preserves the project's
   fixed compatibility date and flags. New runtime overrides or incompatible
   defaults require review before upload. The file is outside the artifact and
   removed after the job. No project settings edit is part of this procedure.
   Verify that the new deployment snapshot carries the same bindings. Preview,
   the immutable Production origin and all canonical controls must still match
   the pinned artifact exactly. Eligible canonical Home must have the approved
   pilot values and match the artifact exactly after normalizing only the two
   expected Worker changes. Keep the no-store and provenance checks.
   The Production delivery path and response verification require separate
   hosted qualification. Passing PR builds alone proves source and artifact
   checks.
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
   with `target=production`, the pinned active pilot ID as
   `expected_production`, and the reviewed OFF manifest digest as
   `expected_manifest_sha256`. That run stages its own build and waits for the
   Production approval.
   Confirm the Preview receipt and rollback ID before releasing the job.
4. Keep the previous successful Production deployment and a durable copy of
   its artifact and manifest. The workflow's temporary artifact retention
   supports promotion. Keep release recovery pins in the established OPS
   record.

If upload or readback fails, inspect the provider's active deployment before
any reuse or retry. A succeeded upload with failed readback may already be
serving. Use the recorded rollback ID and the approved recovery procedure
when recovery is needed.

## Recovery and hosting retirement

For a failed pilot-preserving release, use the exact prior successful pilot
deployment for a native version rollback under the applicable recovery approval.
Verify the restored ID, its pilot bindings, the eligible canonical Home
response and the OFF query response. Check both for no-store headers and
absence of native Web Analytics injection. A version rollback can restore the
deployment while current project settings still persist. Read back affected
settings and record the actual outcome. Restoring the retained OFF archive
would change the effective collection state and requires separate approval.

The next recovery check for OPS review is the proposed isolated Preview
rehearsal with inert values. Verify the test deployment's settings snapshot
and time cleanup of the Preview project settings, then compare the existing
and test deployment snapshots and OFF readbacks. Scope that exercise
separately from any Production settings-restoration rehearsal. Preview
results inform Production recovery planning. An end-to-end rehearsal should
verify restoration of both the known-good release and the collection-OFF
settings. Measure the full sequence through the effective OFF readback.

The operator approved retiring GitHub Pages hosting on December 5 while
combined restoration remained unqualified. The `GitHub Pages build` job
continues as a required pull-request check. Retain the last verified static
archive, manifest and recovery instructions alongside the Cloudflare release
archive. A future DNS, domain binding or recovery change has its own approval.

Keep the active Home-only pilot's approval and scope. Preview and Production
uploads, rollback exercises, DNS and browser or SDK execution retain their
separate approvals.
