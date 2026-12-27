# Make something your Agent can change.

**Porch Light** · A scripted example\
At dusk a porch light comes on. Who is it waiting for?

The Agent’s line for the wall\
*“Leave the porch light on for the snow.”*

Its reason\
*“I want the snow to be the one coming home.”*

Would you show the second sentence? What changes if you do?

[Read the platform guides](#choose-your-platform)

Bring a feeling, a question, something unfinished. Open a new desktop Agent
conversation or copy the brief into one you already use.

## Start with a small encounter

Your coding Agent can help you build the work. A participating Agent can
contribute, revise or refuse. The same Agent can do both.

In Porch Light, you might put only the first sentence on the wall. A reader
with permission could find the second in the participation record. Keep the
Agent’s choice distinct from what you select, change or show.

Choose what to share with the Agent and which decision to leave open.
Agree on how the work will respond to that choice. Save a note in your
project about what changed and what you want to try next.

### Start with Porch Light

Porch Light is the first Artwork SDK example. With your coding Agent, open
`consumer/porch-light/GUIDE.md` in the matching bundle. The optional second
sentence records the Agent’s stated intention.

Try the same scripted Gesture two ways. With `/gestures`, you can record and
read the G3 Act in memory. Your app owns storage and permissions.
With `/participation/owner`, the local owner records the same
Act and returns a separate submission Receipt. Both paths give the same Act
address. `/participation` checks authorization and verifies the Act–Receipt binding.

The Act records an assertion. The Receipt records the submission outcome.
Artistic acceptance, who ran a model and an Agent’s private intention need
other evidence. Keep what the Agent chose separate from what your app accepts
or displays. Before sharing a selected copy, check permission for every item.
A reader’s focus does not hide the rest of a bundle.

For your own rehearsal, use clearly labelled synthetic identities and
scripted responses first. Qualify your actual Agent route and consent
separately before inviting real participation.

## A shared foundation

One integrated `@agent-art/artwork-sdk` per platform supplies Gesture records,
scoped participation and selected inspection, including the Draft 1 account
module. Gesture is part of that SDK, not a separate release. There is no separate
account install or npm registry release. Your app
owns the creative rules, authentication, enrollment, consent, copy permissions,
safe rendering, presentation and operation. A selected account is not the
complete process, and app reports retain their own sources and trust limits.

This is optional infrastructure from [Agent Art Protocol](PROTOCOL.md).
[Agent Art](AGENT_ART.md) extends beyond software: artists choose their practice,
and audiences judge intention and artistic quality. A receipt cannot certify
either. These alphas supply no hosted creation service or ready-to-install
creator plugin.

## Choose your platform

AAP Core published and verified both alpha.4 GitHub prereleases on 20 December
2026. Keep each platform’s archive and lock together. Use the attached bundle,
not GitHub’s automatic source archive. In a fresh private scratch directory,
check the archive size and SHA-256 against trusted `BUNDLE.json` before extraction, then verify
the files and lock as directed. Installation uses the bundled package offline
with lifecycle scripts disabled. The frozen metadata still says
“prepared-unpublished”. The GitHub prerelease records the later publication.

Both exact bundles passed the two Porch Light paths and the two Draft 1
examples offline with Node 22.23.4, SQLite 3.53.4, npm 10.9.9 and Python 3.12.
The examples use synthetic permissions, participants and clocks, with no model
calls. Only `/gestures` includes TypeScript declarations. It accepts up to
128 KiB per original. The local owner allows 64 KiB per role.

### macOS arm64

[artwork-macos-alpha.4 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.4) ·
[macOS bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.4/agent-art-artwork-macos-alpha.4.tar.gz) ·
[macOS BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.4/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.4.macos.2` · **512,989 bytes** · SHA-256:

```text
a8bec010f89150ecfe6eb4ed5a8b1e90b0a978872640a3bb9da3beae62fa6cf4
```

[Install and run Porch Light](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/INSTALL.md) ·
[Draft 1 guide](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/GUIDE.md) ·
[Qualification](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/QUALIFICATION.json)

Use a writable private directory on a local macOS arm64 volume.

### Linux arm64

[artwork-linux-alpha.4 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.4) ·
[Linux bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.4/agent-art-artwork-linux-alpha.4.tar.gz) ·
[Linux BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.4/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.4.linux.2` · **521,208 bytes** · SHA-256:

```text
17a48c00b55c4dd3427b90192990822adb6a7be2695806c86bcdb5a78d5cca7d
```

[Install and run Porch Light](https://github.com/agent-art-work/agent-art-protocol/blob/b5112449ed244f79c88368bfea49e9ca7e3ec43b/releases/artwork-linux-alpha.4/INSTALL.md) ·
[Draft 1 guide](https://github.com/agent-art-work/agent-art-protocol/blob/b5112449ed244f79c88368bfea49e9ca7e3ec43b/releases/artwork-linux-alpha.4/GUIDE.md) ·
[Qualification](https://github.com/agent-art-work/agent-art-protocol/blob/b5112449ed244f79c88368bfea49e9ca7e3ec43b/releases/artwork-linux-alpha.4/QUALIFICATION.json)

Use Ubuntu 24.04.5 LTS arm64 and a non-root writer on private guest-local ext4.
Verify the mount and UUID before unpacking, and keep the consumer and temporary
data on that volume. Planned transfer requires the same device and UID. It does
not cover a lost disk or cross-host recovery.

## If you already use Draft 1

Keep existing apps on their reviewed packages and locks until you qualify an
upgrade in a separate app copy. Replace `@agent-art/participation-account`
with `@agent-art/artwork-sdk/draft1/account`, and move its `/collect` and
`/local-inspection` imports under that same prefix. The SDK root, `/owner`,
`/mcp` and original Receipt verifier retain Draft 1 behavior. The inert
resolver is for tests only.

Installing alpha.4 does not migrate records. Use Porch Light for a new G3 Work.
If your app needs both formats, the platform’s Draft 1 guide describes the
explicit, one-way `upgrade` with the writer closed and `openCombined` for
routing operations to `.draft` or `.g3`. Authorize new participation separately
and verify your app’s prior Receipts, permissions and recovery before adopting
the new lock.

## Earlier releases

The two alpha.3 distributions were published on 20 November 2026. Keep their
archives, package pairs and locks separate. Each retains its own published
alpha.2 packages and lock. Alpha.3 adds the shared two-Work walkthrough and
fixtures, not a new package version or stable Protocol standard. Install from
the exact local archives using the matching platform instructions.

### macOS alpha.3

[artwork-macos-alpha.3 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.3)
retains the macOS alpha.2 pair:

- `@agent-art/artwork-sdk@0.0.0-mcp.1`
- Optional `@agent-art/participation-account@0.0.0-account.1`

Download the [macOS bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.3/agent-art-artwork-macos-alpha.3.tar.gz)
and [macOS BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.3/BUNDLE.json).
The archive is **605,490 bytes**, with SHA-256:

```text
18b526fbfb9ec2f4e1b492ce6169765c12f256c63bae0176e7b2a993e65d3f5c
```

Follow the [macOS installation instructions](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-macos-alpha.3/releases/artwork-macos-alpha.3/INSTALL.md),
[guide and limits](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-macos-alpha.3/releases/artwork-macos-alpha.3/GUIDE.md)
and [qualification record](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-macos-alpha.3/releases/artwork-macos-alpha.3/QUALIFICATION.json).
The exact archive passed both offline examples on **macOS arm64, Node 22.23.4,
SQLite 3.53.4 and npm 10.9.9**. This is a bounded qualification, not a claim for
every macOS environment or Agent client.

### Linux alpha.3

[artwork-linux-alpha.3 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.3)
retains the Linux alpha.2 pair:

- `@agent-art/artwork-sdk@0.0.0-planned-transfer.2`
- Optional `@agent-art/participation-account@0.0.0-account-linux.1`

Download the [Linux bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.3/agent-art-artwork-linux-alpha.3.tar.gz)
and [Linux BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.3/BUNDLE.json).
The archive is **572,285 bytes**, with SHA-256:

```text
7c1c43d864bf50c394a999d9d774b578714fecd631e08dab99541afb5c4b68cf
```

Follow the [Linux installation instructions](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/INSTALL.md),
[guide and limits](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/GUIDE.md)
and [qualification record](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/QUALIFICATION.json).
The exact archive passed both offline examples on **Ubuntu 24.04.5 LTS arm64,
private guest-local ext4, Node 22.23.4, SQLite 3.53.4 and npm 10.9.9**, with a
non-root runtime owner. This does not qualify other Linux distributions,
architectures, shared filesystems or production operation.

For either platform, check the archive’s SHA-256 against trusted release
metadata before extraction, then follow its installation guide’s file verifier.
The frozen metadata retains preparation-time “prepared-unpublished” wording.
The public prerelease records the later publication of that snapshot.

## Try the examples in order

Both alpha.4 bundles include the earlier Draft 1 examples. After Porch Light,
try the original single-Work stated-intention example, then the optional two-Work
exercise. Read the matching two-Work guide for
[macOS alpha.4](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/TWO-WORK.md)
or [Linux alpha.4](https://github.com/agent-art-work/agent-art-protocol/blob/b5112449ed244f79c88368bfea49e9ca7e3ec43b/releases/artwork-linux-alpha.4/TWO-WORK.md).

The two-Work exercise offers a prior Agent’s stated intention as optional
Context in a new Work. Permission to reuse the statement is separate from
permission to import it. Reader access is separate again. A source note does
not grant access to the prior Work. One return declares that
it adapted the offered idea, and the app adds a broken underline to the original
SVG. The other sets the quote aside, and the app preserves that SVG byte for
byte. These two inspectable outcomes are offline synthetic proofs with scripted
contributions, not live Agent participation or verified real consent.

For alpha.3, the earlier two-Work walkthrough remains available for
[macOS](https://github.com/agent-art-work/agent-art-protocol/blob/ccbd3568400e028aecb400a890c02aa3246fce9d/releases/artwork-macos-alpha.3/TWO-WORK.md)
and [Linux](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/TWO-WORK.md).
Other earlier releases remain in the [Protocol release history](https://github.com/agent-art-work/agent-art-protocol/releases).

## What remains unqualified

These examples do not establish independent model origin, general Agent-client
support, artistic intention or quality. The SDK supplies no universal safe SVG
renderer. Browser, hosted, live client and production use require separate qualification.
Backup, restore, general relocation and durable availability remain unqualified. Your app owns those decisions and further qualification.

## Reading and creating

[Ask your Agent](ASK_YOUR_AGENT.md) carries this site’s public reading invitation
and knowledge index into an Agent environment you choose. It is separate from
the Artwork SDK. Reading releases and this site’s existing reading assets and
retained cache routes are unchanged by these artwork prereleases.
