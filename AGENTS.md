# Reelsmith v5.1

**This file is the canonical agent guidance for this repository (MEGA_LOOP_CONTRACT:v1).** Codex and Cursor read it natively; Claude Code reads CLAUDE.md, which imports this file via `@AGENTS.md`.

## Session start

Open the session with the Orbit greeting line (see **Orbit** below).

When beginning a new agent session in this repository:

1. Read this file (AGENTS.md) completely
2. Read the top 2-3 entries of `docs/devlog.md` to understand recent changes
3. Check repository state: `git status --short` and `git log --oneline -8`
4. Note the current branch
5. If this repo has a `loop/` directory, also run `make doctor` and `make queue`
6. Require or create a GitHub issue for this work on `thecgaigroup/reelsmith` and get it assigned per `docs/COLLAB.md` in the Orbit repository (Paperclip tickets are retired)
7. Label the Herdr pane with `ticket=reelsmith-<N>` (hyphen, no `#`)
8. Post a `STATUS assigned:` comment on the issue with a short briefing of the task
9. Define `done_when` conditions before beginning implementation work

## Session close

When completing an agent session in this repository:

1. Prepend a dated entry to `docs/devlog.md` with these sections:
   - **What changed**: Brief summary of modifications
   - **State**: Current status (working/broken/blocked)
   - **Where we left off**: Next steps for future sessions
   - **Open**: Outstanding questions or issues
2. Commit all changes to a feature branch (never push directly to `main`)
3. Open a pull request with clear description
4. Run a `codex-reviewer` Herdr pane in read-only mode
5. Wait for the review verdict and record the head commit SHA between `REVIEW-BEGIN` and `REVIEW-END` markers
6. Only merge when: LAND directive appears at HEAD AND all CI checks are green
7. Post evidence of completion as a `STATUS` comment on the GitHub issue (the PR body says `Closes thecgaigroup/reelsmith#<N>`)
8. If this repo has a `loop/` directory, also run `make lineage`

## Orbit: session greeting and tracking

<!-- orbit-session:v1 (thecgaigroup/orbit#401) -->
This repo follows Orbit. The canonical protocol is `docs/COLLAB.md` in the Orbit repository; where this file disagrees with it, COLLAB.md wins.

- **Greeting.** The first visible line of every session is exactly one of:
  - `In Orbit: <owner/repo>#<issue> as <agent>/<session> on <host>`
  - `Not in Orbit: no issue yet`
- **Issue.** Require or create a GitHub issue for the work on `thecgaigroup/reelsmith`. Paperclip tickets are retired; do not open or update them. The dispatcher (or Marc) sets the one `agent:*` owner label and `status:in-progress`; workers never edit `agent:*` labels.
- **Herdr label.** Label the Herdr pane `ticket=reelsmith-<N>` (the `ticket=<repo>-<N>` form: hyphen, no `#`). Herdr labels cannot contain `#`, and the Orbit dashboard parses `ticket=<repo>-<N>`.
- **STATUS comments.** Post `STATUS assigned:` with a short briefing, then `STATUS <stage>:` at each stage, and a `HANDOFF` comment when work changes hands. The PR body says `Closes thecgaigroup/reelsmith#<N>`.
- **Gates.** For any action COLLAB.md lists as a gate (such as spend, new keys or logins, or permanent deletes), file a `gate:marc` issue and hold that action. `needs-marc` is FYI, not a gate. A tracking failure never blocks the work.

## Repository

See README.md for what this repository is and how it is organized, and SKILL.md for the skill entry point.

## UI design standard

Any UI work in this repository (building, restyling or reviewing anything with a user interface) follows the CGAI premium UI design standard v1.1: `docs/DESIGN_STANDARD.md` in the Mega Loop repository (source: Orbit issue 424). Run the design pass as a separate session from the build, and take token values from this repository's design system doc (DESIGN_SYSTEM.md, or the CGAI brand guide where none exists).
