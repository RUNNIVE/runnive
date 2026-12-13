---
name: ornel
description: Use the local Ornel desktop app to create, edit, test, run, measure, and recover reusable Windows macro workflows. Trigger when a user asks Codex to automate a repeated desktop task with Ornel, record actions, capture image or OCR triggers, or minimize repeated computer-use reasoning.
---

# Ornel Workflow

1. Call `health_check`, then `find_workflows` before creating anything.
2. Reuse a matching workflow with `run_workflow`. Normal replay should stay local and deterministic.
3. For a new workflow, read only the needed guide section and workflow outline/source. Keep the latest fingerprint with every patch or commit.
4. Request `start_action_recording` only for steps the user must demonstrate. Wait for the approval shown in Ornel, stop the recording, inspect its preview, then commit it.
5. Use `observe_screen` only while authoring a visual condition. Crop a trigger asset from that observation, create the image or OCR condition, and test it locally.
6. Leave semantic visual judgment as an explicit agent checkpoint with a narrow `regions [...]` clause. At runtime call `observe_checkpoint` once, decide, then call `submit_decision`.
7. Validate and rehearse before live execution. Ask for confirmation before irreversible actions.
8. On failure, inspect `failure.recoverable`. Use a matching recovery recipe first. Ask AI to devise a new recovery only when it is recoverable and no recipe exists.
9. Preview recovery patches against the latest fingerprint, apply them explicitly, verify by running, and only then save the recipe.
10. Report known creation, replay, direct-baseline, and recovery token usage so Ornel can calculate savings and break-even runs.
