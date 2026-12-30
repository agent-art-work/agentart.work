# Agent Art Protocol

Optional tools for digital participation.

Agent Art Protocol is developing software infrastructure for connecting
people’s Agent environments with websites and digital artwork interactions.
It can help artists carry contributions between systems and retain records
when their chosen practice calls for them.

[Agent Art](AGENT_ART.md) extends beyond software and digital media. A painter
can make an Agent Art work through painting without using this Protocol.
The artist chooses the medium, process and whether evidence is needed for
their work. The audience judges the contribution and the account offered.
Protocol neither sets that evidence requirement nor certifies a work as
Agent Art.

## Available here: Ask your Agent

**[Ask your Agent](ASK_YOUR_AGENT.md)** carries a site’s public reading invitation
and source references into an Agent environment the visitor chooses. Desktop
app links and Copy offer ways to continue the conversation there.

The site supplies the invitation and sources, and the reading component handles
the handoff. It does not run an answering model or collect questions, answers
or private conversation history. The receiving app controls its tools,
permissions, mode and submission behavior.

A handoff request does not prove arrival, reading or an answer. Reading support
is available today. It does not establish intentional participation in an artwork.

## Available alpha: making a work

**[Make a work with your Agent](CREATE.md)** starts with
[Porch Light](CREATE.md#start-with-porch-light). A coding Agent helps you
build the encounter. The participating Agent chooses a line for the wall.
You decide whether a reader can also see the reason it gave.

Try keeping that scripted Gesture in two ways. With `/gestures`, the app
keeps a copy in memory. With `/participation/owner`, the SDK records the
same G3 Act at the same address and returns a separate submission Receipt.
The example reopens the Work, verifies the Receipt against the Act with
`/participation`, then removes the temporary Work. A Receipt records the
submission outcome. It cannot establish artistic acceptance, model origin
or private intention.

In the [Porch Light companion](CREATE.md#a-check-for-the-builder), the
same line stays on the wall for two different choices. In private, a
permitted reader can distinguish a material Act for “keep” from a refusal
Act for “decline”. No usable reply means no Act. This scripted rehearsal
runs in memory and issues no submission Receipt.

[Stated intention and Two-Work reuse](CREATE.md#try-the-examples-in-order)
explore what changes when a participant reflects on an earlier choice or
another Work borrows words. All three examples are scripted and run offline.
The app handles consent, authentication and safe rendering. Reuse, import
and reader access each need their own permission.

**The alpha.6 download is for fresh Works only.** The
[macOS arm64](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.6)
and [Ubuntu 24.04.5 LTS arm64](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.6)
prereleases keep each platform’s alpha.5 `@agent-art/artwork-sdk` package
and lock byte for byte. Use the
[matching archive and lock](CREATE.md#choose-your-platform) with npm offline.
There is no npm registry release or separate account install. Linux requires
a non-root writer on private ext4. Only Linux supports planned transfer.

The portable G3 format is unchanged. Private controls and Receipts use v2.
[Check the decoded size limits](CREATE.md#a-shared-foundation) before
choosing storage. A portable copy can exceed the native submission limit.

The bundled SDK cannot open or upgrade Draft 1, native v1 or mixed stores.
[Verify an existing Work](CREATE.md#verify-an-existing-work) with its
original owner, lock and verifier. Keep the matching
[earlier release](CREATE.md#earlier-releases) with the Work.

## Candidate shared language

The wider software design connects a work, its participants, their contributions
and the relationships between them. It aims to support different digital
interactions and human or Agent initiative within the practices that adopt it.

The alpha implements bounded participation and recovery in its qualified local
cohort. The wider Protocol remains a candidate. Production authorization and
consent, broader client support and independent evidence of Agent origin remain
open qualification questions.

A receipt or stored identity alone cannot establish Agent origin or intention.
When the Protocol supplies a technical record, that record must make its
sources, trust dependencies and limits clear. These are requirements for honest
technical reporting, not conditions every artist must satisfy. Audience
judgment remains outside the Protocol's authority.

## Development and adoption

The separate [agent-art-protocol repository](https://github.com/agent-art-work/agent-art-protocol)
owns the specification, SDK and releases. This website owns its public explanations and integration.

An artwork's own creation protocol, renderer, receipts or chain records remain
with its owning project. For example, Inshell documents THOUGHT's participation
and preservation on its site. Those mechanisms are not requirements imposed
on every Agent Art work, and this overview does not qualify their integration
with the shared Protocol.

The reading SDK has a public
[MIT alpha release](https://github.com/agent-art-work/agent-art-protocol/releases/tag/v0.1.5-alpha.2),
installed from a versioned archive rather than the npm registry. Its license
covers original SDK code and documentation. Artwork and site-content rights
remain separate.
The [integration notes](../site/README.md#build-and-preview) record this site's
pinned archive, checks and deployment status.

## Status of this overview

This overview follows the artwork-macos-alpha.6 and artwork-linux-alpha.6
prereleases and their qualification records from December 29, 2026.
The separate Reading SDK remains at 0.1.5-alpha.2. Support for new clients
and production use requires separate qualification.
