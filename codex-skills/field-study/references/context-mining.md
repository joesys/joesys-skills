# Context Mining: Git History & Chat History

Mine real evidence before writing a script so the video reflects what actually happened — real pivots, dead ends, trade-offs, exact numbers, and the developer's own priorities — instead of a generic summary.

---

## 1. Scope & Timeframe

- **No `--since`:** Inspect the current conversation, recent topic-relevant commits in `git log`, and recent project sessions whose messages mention the topic (plus relevant docs, ADRs, plans, and `docs/devlog/.scraps/`).
- **`--since <range>`:** Limit git history (`git log --since="<range>"`) and session logs (filtered by session start time) to that window. `--since beginning` scans the full project history.
- **Small vs. wide scope:** For a narrow topic or short range, read git and session logs directly. For a broad milestone or multi-day history, dispatch parallel read-only subagents (Git Miner + Chat History Miner) and combine their outputs into one chronological context brief.

---

## 2. Git History Sources

Mine git history for the story behind the work:
- **Commit log & structured bodies:** Run `git log --stat` and inspect commit messages — especially intent paragraphs, change summaries, and AI review notes if present.
- **Pivots, reverts, and churn:** Look for reverts, repeated edits to the same files, or branch/merge transitions (`git log --merges`, `git log --grep=...`) that show where an earlier attempt failed and why the team changed course.
- **Concrete proof & diffs:** Pull exact numbers, commit hashes, before/after snippets, shader/config parameters, or benchmark results from `git show <ref>` so on-screen `metrics` and `split` comparisons cite real facts.
- **Project written record:** Check ADRs (`docs/adr/`), design plans (`docs/plan/`, `docs/plans/`), and devlog scraps (`docs/devlog/.scraps/`) related to the topic.

---

## 3. Chat / Session History Sources

Read the session logs of the host you are running in (Claude Code, Codex, or Antigravity). If the user asks to include multiple hosts, read them all and label each finding with its source.

### Claude Code
- **Location:** `~/.claude/projects/<project-dir>/<sessionId>.jsonl`, where `<project-dir>` is the working directory with every non-alphanumeric character (`:`, `/`, `\`) replaced by `-` (list `~/.claude/projects/` if unsure).
- **Session start time:** First line with a top-level `timestamp`.
- **Current session:** Match `cwd` in `~/.claude/sessions/*.json` (newest modified if several match); never use shell `$$`.
- **What to read:** Lines with `type` `"user"` or `"assistant"`, reading string `message.content` or `text` blocks. Skip `user` lines that contain only `tool_result`, skip `isSidechain: true` subagent lines unless relevant, and skip `file-history-snapshot`, `progress`, `attachment`, and `system` lines.

### Codex
- **Location:** `~/.codex/sessions/YYYY/MM/DD/rollout-<start-time>-<session-id>.jsonl` (and `~/.codex/archived_sessions/*.jsonl.zst` via `zstd -dc` only when `--since` reaches older dates).
- **Filter by project:** First line has `type: "session_meta"` with `payload.cwd`, `payload.id`, and `payload.timestamp`. Keep only files matching the current working directory, and skip subagent sessions (`payload.source` holding a `subagent` key) unless relevant.
- **Quick index:** `~/.codex/history.jsonl` lists prompts (`session_id`, `ts`, `text`); match `session_id` back to this project's rollout files.
- **What to read:** Lines with `type: "response_item"` and `payload.type: "message"` where `payload.role` is `"user"` or `"assistant"` (`payload.content[].text`). Skip `developer` messages, injected `# AGENTS.md instructions` / `<environment_context>` blocks, tool call/output items, reasoning, and bookkeeping events.

### Antigravity
- **Location:** `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl` (compact) alongside `transcript_full.jsonl`. On standalone installs, `<appDataDir>` is `~/.gemini/antigravity-cli` (CLI) or `~/.gemini/antigravity` (App/IDE); in embedded hosts, use the session's App Data Directory.
- **Session start time:** `created_at` on the first line.
- **Filter by project:** Keep conversations whose `USER_INPUT` or tool-call paths reference the current working directory; skip subagent conversations spawned via `invoke_subagent` unless relevant.
- **What to read:** Start with `transcript.jsonl` (compact). If a line has `truncated_fields` and you need the full text, read only that line's `step_index` in `transcript_full.jsonl`. Read `type: "USER_INPUT"` (ignoring injected wrappers like `<t3_code_instructions>` and `<ADDITIONAL_METADATA>`) and `type: "PLANNER_RESPONSE"`. Skip `thinking`, `tool_calls`, `type: "GENERIC"`, `type: "SYSTEM_MESSAGE"`, and `type: "CHECKPOINT"`.

---

## 4. What to Extract by Video Intent

| Intent | What to mine from git & chat history |
|---|---|
| **`teach`** | Confusions the developer hit while learning or debugging, concrete examples that finally made the concept click, pitfalls caught in commits/reviews, and exact before/after code or renders. |
| **`explain`** | Chronological milestones, dead ends and reverts, why an approach was abandoned, surprises from live tests, and exact measurements or visual passes that proved the final direction. |
| **`review`** | The decision criteria the user already cared about, candidate options discussed or prototyped, objections/trade-offs raised in chat, and open questions that still need human eyes. |

---

## 5. Subagent Prompt Templates (Wide Scope Only)

When dispatching parallel read-only subagents, let every subagent inherit the parent model and reasoning effort unless the user explicitly asks for an override. Include these rules in every prompt:

> Evidence over guesswork: cite specific commit hashes, timestamps, file paths, or quoted user words. Label any inferred reasoning as an inference. Never copy secrets or tokens. Write in plain English for an ESL reader.

### Git Miner Brief
- **Inputs:** topic, intent (`teach` / `explain` / `review`), timeframe (`--since` or recent relevant commits), repo path.
- **Task:** Trace relevant commits, diffs, reverts, churn, ADRs, plans, and devlog scraps. Return a chronological timeline of key beats, exact before/after numbers or visual/code changes, and candidate moments worth showing on screen.

### Chat History Miner Brief
- **Inputs:** topic, intent, host (`Claude Code`, `Codex`, or `Antigravity`), resolved session file paths.
- **Task:** Read only the human and assistant messages matching the host format above. Return key user corrections, pivots, dead ends, criteria/preferences the user stated, and short verbatim quotes that sharpen the narration or review questions.

---

## 6. Fallbacks

- **Not a git repository:** Skip git mining cleanly, note it once, and mine chat history + workspace files.
- **No matching session logs found:** Skip chat mining cleanly, note it once, and rely on current conversation + git history + workspace files.
- **Nothing found in either history:** Tell the user plainly and ask for the key story beats or source notes directly.
