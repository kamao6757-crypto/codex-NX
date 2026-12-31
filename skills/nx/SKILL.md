---
name: nx
metadata:
  version: "1.1.1"
description: Drive Siemens NX / Designcenter through NXOpen to model parts from requirements, images or drawings, run CAE simulations, program CNC turning, 3-axis, indexed and simultaneous 4/5-axis milling, verify toolpaths and export NC for review, look up NXOpen APIs, run journals or discover local NX installations.
---

# Siemens NX

NX is a CAD/CAM/CAE system whose automation surface is **NXOpen**, exposed as a
Python API (also .NET and C++). This skill drives it in three modes. Choosing the
wrong one is the most common way to waste a user's time.

| Mode | Tools | Touches the user's screen? | Use for |
|---|---|---|---|
| **Batch** | `nx_run_journal`, `nx_create_part`, `nx_open_part`, `nx_cam_*` | No — a private, headless NX process | File work, CAM toolpaths, exports, generating parts on disk, CI |
| **Live** | `nx_live_*` | Yes — driven **by the agent** | Fast, reversible, low-risk edits in the session the user has open |
| **Review** | `nx_review_*` | Yes — driven **by the person**, one step at a time | Anything they must watch, approve or undo; **all CAE solves** |

`run_journal` **does not attach to an already-open NX window**. A batch command
can write a `.prt` file and leave the visible session completely untouched. If
the user says "in the window I have open", that is not a batch task.

## 1. Establish the environment before anything else

Use `nx_status` when the installation, workspace, or required live connection
needs discovery or troubleshooting. It reports the release, workspace, running
NX processes and live bridge status. For batch CAM, reuse a known installation
and workspace and proceed to the CAM workflow below.

Do not assume a release. This skill discovers *any* NX or Designcenter
installation rather than expecting a particular one, because the installed
release differs per machine. If the user names one, pass `nx_root` on the call
or set `NX_SKILL_NX_ROOT`.

## 2. Answer API questions from the installation, not from memory

This is the single most important habit in this skill.

`@
nx_docs_search   query="ExtrudeBuilder"            # find members
nx_docs_member   name="NXOpen.Session.GetSession"  # one member, full text
nx_docs_type     type_name="NXOpen.Features.ExtrudeBuilder"
nx_docs_samples  query="Python"                    # vendor sample applications
`@

These read the reference that **ships inside the installed NX release**:
`NXBIN/managed/*.xml` (tens of megabytes of per-member documentation) and the
`UGOPEN/pythonStubs` type stubs. This beats the public web documentation three
ways: it is exact for the release actually installed, it works offline, and each
member reports the release that introduced it (`Created in NX2206.0.0`), so you
can tell whether an API exists here.

It also catches deprecations that matter. `BlockDialog.Show` is deprecated as of
NX 2206 in favour of `Launch` — a detail you only get by reading the installed
documentation, and one that changes the code you write.

The historical public reference host
`docs.plm.automation.siemens.com/data_services/resources/nx/<release>/...` still
appears in search results but every path now redirects to an authenticated
customer centre. See [official-docs.md](../../nx-skill/docs/official-docs.md) for what is
genuinely reachable, and [similar-projects.md](../../nx-skill/docs/similar-projects.md) for other
open-source NX projects worth borrowing from.

**Never guess an NXOpen class, method or argument name.** Look it up. A wrong name
fails late inside NX with an unhelpful error.

## 3. Plan before modelling

For modelling, call `nx_prepare_session` once with the user's original wording.
It resolves the workspace, routes the request, and returns the plan schema.

`nx_route_intent` selects modelling (`NXOpen.Features`, application
`UG_APP_MODELING`), CAE (`NXOpen.CAE`) or machining (`NXOpen.CAM`). The returned
`matchedKeywords` identify the terms that triggered the selected route.

For an image, blueprint or three-view request, `nx_visual_spec` returns the
orthographic rules: first-angle vs third-angle, which view drives the silhouette,
what counts as design evidence (centrelines, hidden lines, section hatching), and
when a missing dimension should become an editable expression instead of an
invented number.

`nx_modeling_plan` returns the required shape of an ordered plan. Split work into
stages: reference geometry, base body, primary cuts and additions, patterns,
finishing, validation.

### CNC turning and milling

Use `nx_cam_inventory` for installed templates, machine libraries and post names.
Use `nx_cam_inspect` on a workspace `.prt` to read groups, operations in Program
Order, units, load failures, tool templates and `availablePosts`. Set `faces` to
true when you need local face IDs. Reuse these results while the part is unchanged.

Send a known recipe directly to `nx_cam_program`. Supply a new output name.
For a plain part with distinct target and blank solids, provide `setup` with the
body names or IDs, MCS origin and orthogonal X/Z directions, program, method,
geometry and tools. A turning setup uses the Z spindle and NX insert templates.
Milling supports end and ball mills. Specify the actual tool `number` separately
from its name when known. For a prepared setup omit `setup`, reference
existing operations by exact name or create operations from active templates.
Check load errors, machining units and tool/holder suitability first.

| Operation mode | Programming input |
| --- | --- |
| `turning` | Turning or centerline operations. Check insert hand, spindle, region, RPM and feed unit. |
| `3-axis` | Fixed tool direction, planar, contour or hole-making geometry. |
| `3+1`, `3+2` | Oriented MCS or `parameters.fixedToolAxis` per index. |
| `4-axis-simultaneous` | Rotary geometry and physical rotation axis. |
| `5-axis-simultaneous` | Variable-axis strategy with its drive geometry and axis control. |

Use `units` (`mm` or `in`) with setup or parameter overrides. Choose one of
`feedPerMinute` and `feedPerRevolution`. Set `spindleRpm` only for fixed RPM.
Keep the source settings when the task provides no replacement. Use the
operation-specific cutting lengths, event counts and parameter readback.

Honor the requested machining mode. In indexed four-axis (3+1) machining, retract
to clearance before indexing and hold the rotary angle during cutting. When
simultaneous machining is allowed, evaluate rotary cutting for continuous
wraparound surfaces and fixed-angle operations for planes, slots and holes.
Check that the selected tool directions are reachable with the actual rotary axes.

Rough each machining region first and leave the planned finish allowance.
Use rest roughing or semi-finishing where needed, then finish to the target
geometry. List these operations in cutting order in the recipe.

For a new clamping, set the prior setup's final 3D in-process workpiece (IPW)
as the next setup's blank and align it using the same part datum in the new
pose. For routine generation, use the `nx_cam_program` result for the saved path,
operation status and cutting lengths. When delivery requires a saved-part check,
combine Program Order, fixed rotary angles and any final stock comparison in
one NX session. For gouge and remaining-stock acceptance, compare the final IPW
with the target surfaces against the machining tolerance and report the scope
and resolution. Use the matching posted NC and machine model when validating
machine motion and collisions.

For four-axis simultaneous milling, compare `inferredRotaryDirection` with
the setup axis. When editing feeds, check that the saved direction remains
consistent. Do not infer a physical axis count from the number of stored vectors.

Use `nx_cam_verify` to reopen selected saved operations and optionally request
`gougeCheck`. Report `allPathsReady` and any gouge findings separately.
A five-component path label alone cannot establish simultaneous motion. Inspect
`cuttingMotion` for axis changes between adjacent translating cuts. Motion at
the controller still depends on kinematics, the post and machine simulation.

For requested NC export, use `nx_cam_post` with the chosen `postprocessor` from
`availablePosts`, explicit output `units` and operation names in Program Order.
Keep NC for review. These commands never start a machine.

See the [CNC guide](../../nx-skill/docs/cam-multi-axis.md) and the [recipes](../../nx-skill/examples/cam/)
for setup, inspection, parameter limits, indexing, IPW and verification examples.

## 4. Choose review mode when a person must be in the loop

**If the user needs to watch it, do not run it yourself.** Reach for
`nx_review_submit` instead of the live tools when any of these is true:

- it is a **CAE solve, meshing or post-processing** — the process is the
  deliverable, and it must be visible;
- it is expensive (minutes), destructive, or overwrites/saves a real file;
- the user said they want to inspect, approve, or check the result;
- you are unsure enough that a human seeing it would change the outcome.

`nx_review_submit` writes a plan the user runs from the NX menu (**NX Skill →
Review Plan**). They press *Run Next Step* per step, *Run All Automatic* for the
safe ones, and *Undo Last Step* to revert exactly one step.

`@json
{
  "prompt": "build a flange plate from the three-view drawing",
  "steps": [
    {"id": "01", "name": "01_Base_Sketch", "operation": "journal", "gate": "auto",
     "params": {"path": "01_base_sketch.py"}},
    {"id": "02", "name": "02_Base_Extrude", "operation": "create_block", "gate": "auto",
     "params": {"length": 120, "width": 80, "height": 12}},
    {"id": "03", "name": "03_Mounting_Holes", "operation": "journal", "gate": "manual",
     "params": {"path": "03_holes.py"}, "note": "destructive: cuts material"}
  ]
}
`@

Rules that matter:

- **`gate` is the contract.** `auto` may run back to back; `manual` makes the
  auto-runner *stop*. Omitted gates default to `manual` — the safe default.
  Mark solves, saves, exports, booleans and deletes `manual` **always**.
- Step names follow `NN_Short_Action_Object`; the number is what makes the Part
  Navigator read as an ordered history.
- Journal steps must point at a **relative** path inside `review/scripts/`, and
  the file **must exist at submit time** — pass its source in the same `scripts`
  argument. A missing script is rejected then, not when the user clicks the step.
- Every step gets its own visible undo mark, so a rejected step is reverted
  exactly rather than re-run.
- Each executed step exports a PNG of the work view to `review/screenshots/`,
  which is also your chance to verify the result visually.

After submitting, **do not assume the user ran anything**. Call
`nx_review_status` and read it: it reports the next step, whether that step is
waiting on a human gate (`awaitingHuman`), what is runnable automatically right
now, and whether the plan is finished. You may also see `undone` — the user
rolled a step back, which means they disagreed with it. Treat that as a signal to
change the approach, not to re-submit the same step.

Full details: [review-mode.md](../../nx-skill/docs/review-mode.md).

## 5. Build so the Part Navigator reads like a human made it

Name every committed object with the convention `NN_Short_Action_Object`:

`@text
01_Base_Profile_Sketch
02_Base_Extrude
03_Main_Bore
04_Mounting_Holes
05_Hole_Pattern
06_Chamfers
07_Edge_Fillets
`@

Rules that matter:

- Drive dimensions with **NXOpen expressions**, so a correction is cheap.
- Prefer **sketches + feature builders** over constructing a final body directly.
- Wrap each human-sized operation in `session.SetUndoMark(...)`.
- Use `SetName(...)` on every sketch, datum and feature.
- Do not delete construction geometry unless the user asked for a clean tree.

## 6. Prefer explicit steps over free-form code

`nx_live_run_steps` takes ordered, named operations and reports each step's
outcome. It rejects `code`, `python`, `source` and `script_path` inside a
step **by design** — an explicit step is reviewable and individually reportable,
while a code blob is neither. The same principle runs through review mode.

Use `nx_live_run_python_inline` only for a genuine one-off, and say so.

## 7. Verify, and do not overclaim

A tool returning successfully is **not** proof of the intended model.

- After important geometry changes, query the model again (`nx_live_status`).
- Compare the result against the request: dimensions, feature count, body count.
- For a three-view job, re-check the silhouette against each view — or read the
  screenshots review mode already produced.
- Report the part path, what you actually verified, and what remains uncertain.

## 8. Failure handling

Tools return an `execution_state`. Treat it as load-bearing:

- `not_started` — the operation did not reach NX. Safe to correct and retry.
- `succeeded` — done.
- `failed` — it ran and failed. Read the error before retrying.
- `unknown` — **the outcome is genuinely unknown** (timeout, disconnect). Do not
  replay the command. Reconnect, inspect the part, and reconcile what you see
  with what was asked. A timeout does not mean "it did not happen".

Other things worth knowing:

- If NX is open but the live bridge is silent, the listener can be started from
  the NX menu: **NX Skill → Start Live Bridge**. A modal dialog in NX will block
  it — which is a reason to prefer review mode when a person is available.
- If the live bridge cannot be built or started, batch journals still work, and
  so does review mode. Say which mode you fell back to instead of implying the
  live path succeeded.
- Never loop on a failing command. Two identical failures mean the approach is
  wrong, not that the third attempt will work.

## 9. Boundaries

- Every file path is **relative to the workspace**; absolute paths and `..`
  escapes are rejected. Parts land in the workspace, never next to the user's
  documents by accident.
- Confirm before overwriting an existing part, deleting features, or exporting
  into a production directory.
- The package works on a machine with no NX at all for planning, documentation
  and review preparation; do not treat a missing installation as a bug to work
  around.

## Reference

- [docs/review-mode.md](../../nx-skill/docs/review-mode.md) — human-paced execution in detail
- [docs/official-docs.md](../../nx-skill/docs/official-docs.md) — Siemens documentation: what is
  reachable, what is a dead end, and how to search it
- [docs/similar-projects.md](../../nx-skill/docs/similar-projects.md) — comparable open-source
  NX projects and what to borrow
- [docs/architecture.md](../../nx-skill/docs/architecture.md) — how discovery, batch, live and
  review execution fit together
- [docs/troubleshooting.md](../../nx-skill/docs/troubleshooting.md) — symptom-driven fixes
- `nx-skill doctor` — one command that reports the whole environment
