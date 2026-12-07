# Real target UI, real functionality and app versions

Read `docs/target-workflow.md`, `docs/versioning.md` and, for required components, [components](components.md).

## Select phase

- If no approved prototype exists, build/review a React prototype first (see [prototype](prototype.md)). If prototype is approved but the user hasn't requested real implementation, stop at the approved prototype. Do not infer authorization from the tag.
- On explicit real implementation request, select the exact approved prototype version and target platform. If multiple versions/targets and selection materially matters, ask one focused question. Use target status and handoff to continue existing work, don't restart.
- A newly requested button, control or flow absent from the approved connection/screen contract is a design change: reopen a prototype draft, verify and request approval before implementing that change. Connect an existing documented realTarget directly only when its approved UI/behavior is preserved. A simulated role never grants privileges; implement real authentication/permission behavior only where explicitly required in the approved contract, otherwise omit the simulator-only role control.
- For an already approved app's technical bug or narrowly scoped fix, start an app patch/minor at explicit request, keep selected approved design and real integrations, and retest. If design changes substantially, iterate/approve a new prototype first.

```bash
python3 <work>/tools/target.py --project <project> init --prototype <approved-version> --platform <target> --production <all-production-paths> --tests <test-paths> --request "<actual implementation request>"
python3 <work>/tools/target.py --project <project> handoff
python3 <work>/tools/target.py --project <project> --source-checkout <source> plan
```

Use disjoint real code/test roots (include actual build configs, resources and required lockfiles). Never import prototype or simulation into production.

## 1. Actual interface

Use the pinned, verified approved prototype snapshot as visual/behavioral truth. Map each React component used in the approved component inventory to its verified target implementation. Preserve the original source identity. Confirm actual usage in each target screen through code refs and runtime evidence, including any approved exceptions. Rebuild or create through component workflow if plan says rebuild/build. After verified work commit, record:

```bash
python3 <work>/tools/target.py --project <project> --source-checkout <source> map-component <id>
```

If common contract has moved since approval, review compatibility; do not silently change approved design (pass justification only when supported and test visual/behavior parity). Preserve actual app architecture and native target primitives. Build UI, navigation, accessibility, states and variants first. Declare each target binding with uiRefs, explicit `@dc-target <id>`; pending real operations are genuinely unconnected (`@dc-unconnected`), not a mock success. Omitted simulator-only entries have no shipped code. Local interactions can work; initial real integration is a separate phase. For existing app versions preserve previously real connections.

```bash
python3 <work>/tools/target.py --project <project> checklist-ui
python3 <work>/tools/target.py --project <project> verify-ui --coverage <coverage> --test-command <actual-argv>
```

Use actual build/runtime evidence (test in target environment or emulator/browser as needed); verify all cases and visual/interaction parity. If unavailable, be honest and don't certify. Commit verified UI and evidence. Then run `target.py --project <project> begin-integration` to record the exact UI baseline.

## 2. Actual functionality

Read each realTarget from handoff/approved connection spec. Implement actual authorized data services, actions, storage, authentication and system permissions; no fake operations replacing real functionality. Wire real button callbacks and handle errors/loading/empty states; preserve local actions. Use safe, authorized test accounts/environments, never delete live user files or grant privileges merely to test. Label pending until the actual connection is implemented and tested; fill implementationRefs and connected/local-implemented after testing. Remove all unconnected markers; omit simulation and fake data/actions from production build and dependency graph (test fixtures may exist in tests only).

```bash
python3 <work>/tools/target.py --project <project> checklist-final
python3 <work>/tools/target.py --project <project> verify-final --coverage <coverage> --test-environment "<authorized actual integration environment>" --test-command <actual-argv>
```

Do not claim real operations are verified solely from markers or simulated tests. Inspect production build and dependencies, test target permissions and failure paths, retest UI including all original states. On blockers leave state honest and finish independent work. After successful final verification present the actual result and await explicit user approval when required; no deployment/store upload without its own authorization.

## 3. App version and recovery

On explicit app approval, commit verified files and ensure clean checkout; then:

```bash
python3 <work>/tools/target.py --project <project> approve --confirmation "<actual user approval>"
```

Verify annotated app/v tag and exact commit, save in authorized project repo (not work library). This is independent of prototype and system versions; no auto deployment.

After approval use `target.py --project <project> next minor|patch|major` for a new version (optionally `--prototype <new-approved-version>`). Continue same draft until approval; use `list` or `restore <version> --worktree <new-path>` to recover approved versions without destructive reset. Never overwrite an approved tag. Maintain reusable component fixes in Design Core only; business behavior stays in app.
