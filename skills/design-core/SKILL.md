---
name: design-core
description: Design Core 1 UI development and reusable component system. Use for Design Core requests to design or revise screens, build an interactive React prototype, add simulation scenarios or mock data, create or correct reusable components, port them to Android/iOS/PHP or another target, approve or restore prototype versions, build an approved interface in its real platform, connect real functionality, and manage app versions. Also use for Hebrew requests about Design Core, אב טיפוס, רכיב, תיקון רכיב, סימולציה, ממשק יעד or גרסה when the project uses Design Core.
---

# Design Core 1

Skill workflow version **1.0.1**. Execute requested work, not merely a plan or a tutorial. Use the project's existing tools and the Design Core tools for deterministic gates. Respond in the user's language; keep updates brief. Do not ask for routine implementation choices. Ask only when a consequential design decision, target, selected approval, or authorization is missing.

## Non-negotiable boundaries

- **Design Core Source 1** (`neti8754/design-core-sources`) is read-only, pinned to source v1.0.0, commit `e097b8b0b90ee882c86e51b5239434ce112008dc`. Never write, change a tag, unlock, or run an installer there. Read original code and its source-specific specification at that exact commit. Do not copy proprietary interfaces or invent upstream attribution; preserve licenses and original provenance.
- **Design Core 1** (`neti8754/design-core`) is the evolving private work library. Read its `system.json`, work index, actual component contract, relevant correction journals and existing implementation. Save only reusable components/corrections and verified implementations; do not store project UI, project-specific mocks, or business logic there.
- **Project** is a separate Git repo. Keep prototype, project-specific simulations, connections, production code and versions there. Never write to a repository merely because its name resembles the requested project.
- Preserve approved versions, exact commits and independent release identities. Never force-push, move/delete approved tags, discard user changes, or silently use a newer source/architecture. Do not fabricate approvals, tests, evidence, dependencies, or actual connections.
- Acknowledge approval only if the user explicitly approves the particular version. A request to refine a screen, run tests, or approve a prototype does **not** authorize implementing the real app. A request to build a target requires a selected approved prototype and explicit user request to proceed. Actual external destructive actions, deployment, and permission grants have their own authorization requirements.

## Start and route

1. Read [bootstrap](references/bootstrap.md) to locate the compatible work and source repositories and run the read-only context tool. Use a separate Git checkout per repository, not a mutable source branch. Do not install or release the skill merely by using it.
2. If the request involves a project, run `python3 <work>/tools/skill_context.py status --project <project>`. Respect existing draft, approved snapshots and independent application state. Use the request to choose a route; available actions do not imply user authorization.
3. Load only the reference for the requested work. If the user requests a complete new UI or redesign, start with React prototype unless they explicitly request production implementation from an already approved prototype. For every UI build or redesign, resolve visible reusable components against the pinned source before writing project UI. The prototype route requires locked-source usage, verified React implementations and the component audit. An empty work-library search does not resolve a source lookup.

| Request | Route |
|---|---|
| Find, create, correct, rebuild or port a reusable component | [Components](references/components.md) |
| Build, change, review, approve, restore, or add simulation to a prototype | [Prototype](references/prototype.md) |
| Build real target UI, integrate real operations, verify or manage app version | [Target](references/target.md) |

For an app change, distinguish a UI/interaction design change requiring prototype review from a technical repair to an existing target. Preserve the approved design for technical repairs. If a new design is needed, iterate the prototype, seek approval, then implement on explicit request. Don't force the user through a redesign for a pure target bug.

## Core rules shared by routes

- Project code owns composition, copy and business behavior. Visual primitives come from the pinned source when suitable, with approved active corrections. Use the component route for missing implementations. Get explicit approval for departures from the pinned design and record the exact exception before presenting the UI as Design Core.
- Classify corrections: general design/behavior applies across relevant targets; platform-specific technical/functional fixes are local and justified; project-only changes stay in that project. Create a custom reusable component under `design-core/<slug>` only when no suitable pinned source exists. Do not conflate same-name source components.
- Plan from the pinned original and all active applicable corrections, not from accumulated patches to old code. For an independent component, use its own contract. Port native target primitives without copying React-specific technical fixes. Preserve every supported state, variant and relevant interaction.
- Verify actual commands, all explicit coverage cases, code and evidence before recording validated metadata. If a gate fails, diagnose and iterate; don't bypass it, claim success, or hide limitations. Tests are not evidence of unrelated behavior.
- Prefer one concise interactive prototype per working version, not multiple speculative screens. Integrate the small draggable simulation launcher and flexible project controls. Keep production-ready UI pure, mock data/actions declared and separate; simulation off shows clean state.
- Use scripts and Git for version transitions. Working edits do not increment version. After explicit approval, follow MAJOR/MINOR/PATCH for new work. Record actual pins and push changes to the correct repo when authorized; verify remote commit/tag; no auto-release/deploy.
- If an essential checkout, tool, dependency, test environment or permission is unavailable, finish independent work and state the concrete blocker. Do not replace an unavailable pin with a different version, use a static mock as actual functionality, or instruct the user to perform steps you can safely do.

## Finish

Report what changed and where (work library or project), version/status, tests actually run, unresolved limitations, and whether user approval or another explicitly requested phase is pending. Do not count a prototype as approved until the approved Git snapshot is verified. Do not call the application finished until the target verification and production exclusions pass.
