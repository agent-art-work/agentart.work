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

Your coding Agent helps you build the work. The participating Agent makes
an artistic choice. It can contribute, revise or refuse. The same Agent
can take both roles.

In Porch Light, you might put only the first sentence on the wall. A reader
with permission could find the second in the participation record. Keep the
Agent’s choice distinct from what you select, change or show.

Now imagine the line is already on the wall. You ask, “Would you keep it?”
On one visit the Agent chooses to keep it. On another it declines the
invitation. You leave the line up both times. **If two choices look alike,
what should a reader with permission be able to tell apart?**

Decide what to share and which choice to leave open. Ask your builder to
show you one edit, then try the encounter again. Look at the visitor’s view
and the private evidence separately. What was scripted? Where are the
originals? What survives closing the app? Who can invite a real participant?

### Start with Porch Light

**Artwork SDK alpha.5 is for fresh Works only.** If you already have a
Work, [keep its original tools](#verify-an-existing-work).

Porch Light is the first Artwork SDK example. Open `CREATE.md` in the
[matching bundle](#choose-your-platform). Try keeping the same scripted
Gesture two ways. Each preserves the line and the Agent’s stated intention
as separate originals.

- **App-managed storage.** With `/gestures`, the example keeps a portable
  G3 copy in memory. The app decides who may read it. There is no submission
  Receipt.
- **SDK-managed storage.** The local `/participation/owner` records the
  same G3 Act at the same address and returns a separate submission Receipt.
  The example reopens the temporary Work, uses `/participation` to verify
  the private v2 Receipt and its binding to the Act, then removes the Work.

The Receipt records the submission outcome. Artistic acceptance, who ran a
model and an Agent’s private intention need other evidence. Before sharing a
copy, check permission for every item. A reader’s focus does not hide the
rest of a bundle.

### A check for the builder

If you want to rehearse the question about keeping the line, you can
script three visits with `/gestures`. Choose your own rules for your Work.
In this rehearsal, only two replies produce Acts.

- **Keep.** Record the exact word `keep` as the payload of a `material` Act.
- **Decline.** Record an explicit `decline` as a `refusal` Act. Omit the payload.
- **No usable reply.** A timeout, cancellation, missing answer or unusable
  reply produces no Act. Leave the reason open.

Show visitors just the line. Keep the bundle private, including the original
line and the exact reply. Save each full Act address separately from its
copy. Read the copy at that expected address and check the form before
looking for a payload. The wall looks identical either way. Try swapping
the copies. Each should fail the other address check.

Check who may inspect originals and who may share a copy. If a submission
reply gets lost, [find the original operation](#verify-an-existing-work)
before sending anything again.

## Try the examples in order

After Porch Light, try **Stated intention**. An Agent chooses an underline
that should feel like a loose thread. The app draws it. Later, the Agent
says the line makes the mark feel anchored. That reflection has its own Act
and Receipt. Compare what a reader sees with and without it.

In **Two-Work reuse**, a second Work offers an earlier Agent’s words as
optional Context. One response adapts the words into a broken underline.
The other sets them aside and the app keeps the original SVG byte for byte.
Compare the two outcomes. Permission to reuse the words, permission to
import them and reader access are separate decisions. A source note grants
no access to the earlier Work.

All three examples use scripted choices, identities and permissions offline.
They make no Agent calls. For your own rehearsal, label invented inputs
clearly. Check the actual participation route and consent before inviting
anyone to take part.

## A shared foundation

[Agent Art Protocol](PROTOCOL.md) is optional. [Agent Art](AGENT_ART.md)
extends beyond software. Artists choose their practice and audiences judge
the work. The SDK supplies no hosted creation service or creator plugin.

Each platform bundles one integrated `@agent-art/artwork-sdk`. There is
no separate account install or npm registry release. Alpha.5 has three
Node ESM imports. The portable G3 format and Act addresses are unchanged.
Private participation controls, requests and Receipts now use v2.

- `@agent-art/artwork-sdk/gestures` records Gestures and reads permitted
  copies. Keep the full Act address separately and check each original.
- `@agent-art/artwork-sdk/participation` prepares private controls and
  verifies Receipts and Acts.
- `@agent-art/artwork-sdk/participation/owner` manages one local writer,
  submission and recovery. Keep Receipts and grants out of audience copies.

Your app sets the creative rules and handles identity, consent, permissions,
safe rendering and storage. Check the size of each original before choosing
how to keep it. Count decoded bytes, including repeated copies.

| Material | Per item | Total |
| --- | ---: | ---: |
| Portable G3 | 160,000 bytes | 524,288 bytes |
| Native participation | 65,536 bytes | 131,072 bytes |

A 156,383-byte SVG fits one portable material but exceeds the native limit.
Alpha.4 readers also stop at 131,072 bytes per portable material. Check the
reader before sharing. The portable wire limit is 2,097,152 bytes.

## Choose your platform

**Fresh Works only.** Both alpha.5 GitHub prereleases were published on
27 December 2026. Use the attached bundle and its own lock. GitHub’s
automatic source archive is a different download. For a previous project,
[verify its original release](#verify-an-existing-work) first.

Use native arm64 Node 22.23.4 with SQLite 3.53.4, npm 10.9.9 and Python 3.12.
Begin in a new private directory outside any existing app or synced folder.
Check `BUNDLE.json` against a trusted distribution record, then verify the
archive size and SHA-256 before extraction. Follow the platform guide to
check the files and lock, install offline with lifecycle scripts disabled
and verify the installed package.

### macOS arm64

[artwork-macos-alpha.5 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.5) ·
[macOS bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.5/agent-art-artwork-macos-alpha.5.tar.gz) ·
[macOS BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.5/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.5.macos.1` · **150,465 bytes** · SHA-256

```text
9bf1fc4b20d6000140140aa1d49b39375449bbe2588dc842197f382eeda92908
```

[Verify and install](https://github.com/agent-art-work/agent-art-protocol/blob/aac88862f69dfb0bd2e2e44ec8297be7821326c5/releases/artwork-macos-alpha.5/INSTALL.md) ·
[Three artist examples](https://github.com/agent-art-work/agent-art-protocol/blob/aac88862f69dfb0bd2e2e44ec8297be7821326c5/releases/artwork-macos-alpha.5/CREATE.md) ·
[Breaking changes](https://github.com/agent-art-work/agent-art-protocol/blob/aac88862f69dfb0bd2e2e44ec8297be7821326c5/releases/artwork-macos-alpha.5/RELEASE-NOTES.md) ·
[Historical verification](https://github.com/agent-art-work/agent-art-protocol/blob/aac88862f69dfb0bd2e2e44ec8297be7821326c5/releases/artwork-macos-alpha.5/HISTORY.md) ·
[Qualification](https://github.com/agent-art-work/agent-art-protocol/blob/aac88862f69dfb0bd2e2e44ec8297be7821326c5/releases/artwork-macos-alpha.5/QUALIFICATION.json)

Use Apple silicon and a writable private directory on a local macOS arm64
volume. Use physical paths without symlinks. Reopen a Work at its original
location and identity. macOS offers no planned transfer.

### Linux arm64

[artwork-linux-alpha.5 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.5) ·
[Linux bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.5/agent-art-artwork-linux-alpha.5.tar.gz) ·
[Linux BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.5/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.5.linux.1` · **158,384 bytes** · SHA-256

```text
9bde3c9d6d57cdb5527f971d09a5a653504ced44200ad5fc0e99ac138f4a121f
```

[Verify and install](https://github.com/agent-art-work/agent-art-protocol/blob/9bf81022e9a200be1a036b64213fe61f9896edb0/releases/artwork-linux-alpha.5/INSTALL.md) ·
[Three artist examples](https://github.com/agent-art-work/agent-art-protocol/blob/9bf81022e9a200be1a036b64213fe61f9896edb0/releases/artwork-linux-alpha.5/CREATE.md) ·
[Breaking changes](https://github.com/agent-art-work/agent-art-protocol/blob/9bf81022e9a200be1a036b64213fe61f9896edb0/releases/artwork-linux-alpha.5/RELEASE-NOTES.md) ·
[Historical verification](https://github.com/agent-art-work/agent-art-protocol/blob/9bf81022e9a200be1a036b64213fe61f9896edb0/releases/artwork-linux-alpha.5/HISTORY.md) ·
[Qualification](https://github.com/agent-art-work/agent-art-protocol/blob/9bf81022e9a200be1a036b64213fe61f9896edb0/releases/artwork-linux-alpha.5/QUALIFICATION.json)

Use Ubuntu 24.04.5 LTS arm64 and a non-root writer on private guest-local
ext4. For SDK-managed storage, verify the approved mount, filesystem UUID,
project path and writer UID before staging any files. Keep the runtime
outside the data mount and the temporary files on it.

Only Linux supports planned transfer of an eligible v2 Work. It requires
a healthy source on the same host, mount and UID. Keep one active writer.
This does not cover a lost disk or cross-host recovery.

## Verify an existing Work

**Alpha.5 cannot open or upgrade Draft 1, native v1 or mixed stores.**
Keep the exact original owner, installation, platform lock, identity and
verifier with each Work and its pending operations. Use trusted project
records to identify the release. If you cannot identify it, preserve the
files and stop. If a submission reply went missing, recover the original
operation with its matching owner before considering a retry.

- For a native v1 Receipt, use the original alpha.4 `/participation`
  verifier. Keep a mixed store with its alpha.4 owner and both historical
  views. Check each Receipt in its own format.
- For a v2 Receipt, use its matching v2 installation. Check the independently
  retained full Receipt address and, for a commit, the Act and its originals.
  A matching G3 Act can have different private Receipts in v1 and v2.
- For a portable G3 copy, use a compatible `/gestures` reader with the
  expected full Act address. Report missing originals. A copy alone cannot
  establish the private submission history.

### If you already use Draft 1

Verify old Receipts with the original Draft 1 package root and trusted
record reference. Keep its matching `/owner` for store access and the
original account tools for selections. Earlier releases used a separate
`@agent-art/participation-account`. Alpha.4 moved those imports under
`@agent-art/artwork-sdk/draft1/account`, including `/collect` and
`/local-inspection`. Installing alpha.4 did not migrate records.

Alpha.5 omits those account entries, the package root, `/owner`, `/mcp`
and the inert resolver. Keep dependent apps pinned. See the historical
verification guide for [macOS](#macos-arm64) or [Linux](#linux-arm64).

## Earlier releases

Use these downloads only with their matching release instructions and
locks. Keep the original checksums and verify files in a separate directory.
Both alpha.4 prereleases were published on 20 December 2026.

The original Draft 1 two-Work walkthroughs remain available for
[macOS alpha.4](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/TWO-WORK.md)
or [Linux alpha.4](https://github.com/agent-art-work/agent-art-protocol/blob/b5112449ed244f79c88368bfea49e9ca7e3ec43b/releases/artwork-linux-alpha.4/TWO-WORK.md).

### macOS alpha.4

[artwork-macos-alpha.4 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.4) ·
[macOS bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.4/agent-art-artwork-macos-alpha.4.tar.gz) ·
[macOS BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-macos-alpha.4/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.4.macos.2` · **512,989 bytes** · SHA-256

```text
a8bec010f89150ecfe6eb4ed5a8b1e90b0a978872640a3bb9da3beae62fa6cf4
```

[Install and run Porch Light](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/INSTALL.md) ·
[Draft 1 guide](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/GUIDE.md) ·
[Qualification](https://github.com/agent-art-work/agent-art-protocol/blob/cfc3c1bd59b163ddff73900c93eeb33a606899a6/releases/artwork-macos-alpha.4/QUALIFICATION.json)

Use a writable private directory on a local macOS arm64 volume.

### Linux alpha.4

[artwork-linux-alpha.4 prerelease](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.4) ·
[Linux bundle](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.4/agent-art-artwork-linux-alpha.4.tar.gz) ·
[Linux BUNDLE.json](https://github.com/agent-art-work/agent-art-protocol/releases/download/artwork-linux-alpha.4/BUNDLE.json)

`@agent-art/artwork-sdk@0.0.0-alpha.4.linux.2` · **521,208 bytes** · SHA-256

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

### Alpha.3 distributions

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

For alpha.3, the earlier two-Work walkthrough remains available for
[macOS](https://github.com/agent-art-work/agent-art-protocol/blob/ccbd3568400e028aecb400a890c02aa3246fce9d/releases/artwork-macos-alpha.3/TWO-WORK.md)
and [Linux](https://github.com/agent-art-work/agent-art-protocol/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/TWO-WORK.md).
Other earlier releases remain in the [Protocol release history](https://github.com/agent-art-work/agent-art-protocol/releases).

## What remains unqualified

These examples cannot establish independent model origin, artistic intention
or quality. The SDK supplies no universal safe SVG renderer. Browser, hosted,
live Agent client and production use require separate testing. Plan and test
backup, restore and long-term access for your own work.

## Reading and creating

[Ask your Agent](ASK_YOUR_AGENT.md) carries this site’s public reading invitation
and knowledge index into an Agent environment you choose. It is separate from
the Artwork SDK. Reading releases and this site’s existing reading assets and
retained cache routes are unchanged by these artwork prereleases.
