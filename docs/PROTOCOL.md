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

**[Make a work with your Agent](CREATE.md)** introduces the experimental
Artwork SDK for artists working with a coding Agent. Start with [**Porch Light**](CREATE.md#start-with-porch-light):
a scripted Agent offers a line for the wall. The same Gesture gives the same G3 Act
and address when recorded in memory via `/gestures` or submitted to the local
`/participation/owner`. The owner records a separate Receipt of the submission
outcome, and `/participation` checks its binding to the Act. Neither record proves
model origin, artistic acceptance or private intention. The app still owns creative rules,
authentication, consent, copy permissions, safe rendering and operation.

The published [macOS alpha.4](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-macos-alpha.4)
and [Linux alpha.4](https://github.com/agent-art-work/agent-art-protocol/releases/tag/artwork-linux-alpha.4)
bundles each provide one integrated `@agent-art/artwork-sdk`. Install it locally
with npm in offline mode, using the matching archive and platform lock. There
is no npm registry publication and no separate account install.

If you already use Draft 1, keep your reviewed packages and lockfile until
you [test the upgrade in a separate copy](CREATE.md#if-you-already-use-draft-1).
In that copy, move account imports to `@agent-art/artwork-sdk/draft1/account`
and its subpaths. Installing alpha.4 does not migrate records.

The original single-Work example and an optional two-Work walkthrough remain
available, with separate reuse/import permissions.
These are offline synthetic proofs, not live Agent trials.

The Artwork SDK remains separate from the reading component and does not qualify
general Agent-client support or production operation. The
[platform downloads, installation and qualification links](CREATE.md#choose-your-platform)
identify exact versions and limits: macOS arm64, or Ubuntu 24.04.5 LTS arm64 with
a non-root writer on private guest-local ext4. See the
[earlier alpha.3 releases](CREATE.md#earlier-releases) for the previous packages.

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

Updated from the artwork-macos-alpha.4 and artwork-linux-alpha.4 prereleases
published and verified by AAP Core on 2026-12-20 and their tagged qualification records.
The reading SDK remains 0.1.5-alpha.2. The wider Protocol remains a candidate.
This overview does not constitute a new client qualification or publish private implementation and trial records.
