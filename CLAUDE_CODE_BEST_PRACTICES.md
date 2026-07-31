# Claude Code Best Practices for a Complex, Multi-Component Build

> **Purpose.** A research-backed operating manual for using Claude Code to *plan and build* a world-class, AI-powered policy-papers database and discovery platform (WIT / LUMS; subscription SaaS for external institutions). It is written to be reused as a living reference in the repository.
>
> **How to use it.** Sections 1–12 are the general best-practice reference. Section 13 is a concrete, phased application to *this* project. Every claim is tied to a primary Anthropic source in [Sources](#sources).
>
> **Last researched:** 2026-07-21. Claude Code evolves quickly — treat version-specific details as "verify before relying," and re-check the linked docs each quarter.

---

## Table of contents

1. [The one mental model that drives everything](#1-the-one-mental-model)
2. [Repository & project structure](#2-repository--project-structure)
3. [CLAUDE.md configuration & memory](#3-claudemd-configuration--memory)
4. [Planning workflows](#4-planning-workflows)
5. [Subagents & parallel work](#5-subagents--parallel-work)
6. [MCP integrations](#6-mcp-integrations)
7. [Test-driven & iterative workflows](#7-test-driven--iterative-workflows)
8. [Managing long / complex builds](#8-managing-long--complex-builds)
9. [Guardrails & safety](#9-guardrails--safety)
10. [Documentation discipline](#10-documentation-discipline)
11. [Common failure patterns](#11-common-failure-patterns)
12. [Quick-start checklist](#12-quick-start-checklist)
13. [Applying this to the policy-papers platform](#13-applying-this-to-the-policy-papers-platform)
14. [Sources](#sources)

---

## 1. The one mental model

Claude Code is an **agentic** coding environment, not a chatbot: it reads files, runs commands, makes edits, and works through problems autonomously while you supervise. You describe *what* you want; Claude explores, plans, and implements. ([Best practices][bp])

**Almost every best practice derives from a single constraint: the context window fills up fast, and model performance degrades as it fills.** The context window holds the entire conversation — every message, every file read, every command output — and a single debugging session can consume tens of thousands of tokens. When it gets full, Claude starts "forgetting" earlier instructions and making more mistakes. **Context is the resource you manage above all others.** ([Best practices][bp])

Three corollaries follow, and they recur throughout this document:

- **Keep the main conversation clean.** Push verbose work (searches, logs, file dumps) into subagents that report back only summaries (§5).
- **Give Claude a way to check its own work.** A test, build, linter, or screenshot lets the agent close the loop itself instead of waiting for you to notice mistakes (§7).
- **Separate research/planning from implementation.** Jumping straight to code produces code that solves the wrong problem (§4).

> Treat Claude like a capable senior engineer who is new to *your* codebase: brilliant at general engineering, but needs your conventions, constraints, and verification signals written down.

---

## 2. Repository & project structure

### 2.1 The `.claude/` directory is your configuration surface

Claude Code reads a predictable set of files from your repo. A well-organized project looks like this:

```text
policy-platform/                 # repo root
├── CLAUDE.md                    # project instructions (committed, team-shared)
├── CLAUDE.local.md              # personal notes (gitignored)
├── .mcp.json                    # project-scoped MCP servers (committed)
├── .claude/
│   ├── settings.json            # shared settings: permissions, hooks (committed)
│   ├── settings.local.json      # personal settings/permissions (gitignored)
│   ├── rules/                   # modular, path-scoped instructions
│   │   ├── api-design.md
│   │   ├── testing.md
│   │   └── security.md
│   ├── agents/                  # custom subagents (committed)
│   │   ├── security-reviewer.md
│   │   └── search-relevance.md
│   └── skills/                  # on-demand workflows & domain knowledge
│       └── ingest-paper/SKILL.md
├── apps/                        # (see monorepo note below)
│   ├── web/                     # Next.js frontend  → apps/web/CLAUDE.md
│   ├── api/                     # backend API        → apps/api/CLAUDE.md
│   └── ingest/                  # ingestion/embedding pipeline
├── packages/                    # shared libraries
└── docs/
    ├── SPEC.md                  # feature specs (per feature or per phase)
    └── adr/                     # architecture decision records
```

Key idea: **configuration is code.** Commit `CLAUDE.md`, `.mcp.json`, `.claude/settings.json`, `.claude/agents/`, `.claude/rules/`, and `.claude/skills/` so the whole team (and every Claude session) shares the same context; keep personal/secret variants in the `*.local.*` files that you `.gitignore`. ([Best practices][bp], [Memory][mem])

### 2.2 Monorepo vs. polyrepo for a multi-component platform

Claude Code fully supports monorepos: it **walks up the directory tree** from wherever you launch it and concatenates every `CLAUDE.md` it finds, so a root `CLAUDE.md` (global conventions) plus per-app `apps/web/CLAUDE.md`, `apps/api/CLAUDE.md`, etc. compose automatically — nested files closer to your working directory are read *last* and take contextual priority. ([Memory][mem])

**Recommendation for this project: start with a monorepo.** A discovery platform has tightly-coupled components (web app, API, ingestion pipeline, shared types, search/vector layer). A monorepo lets one Claude session reason across the boundary (e.g., change an API contract and its TypeScript client together), and per-directory `CLAUDE.md`/rules keep each component's conventions local. If a component later needs independent release cadence or a different org owns it, split it out then. In large monorepos use `claudeMdExcludes` (in `.claude/settings.local.json`) to skip other teams' `CLAUDE.md` files that aren't relevant to you. ([Memory][mem])

### 2.3 Match each "extension" to its job

Claude Code offers several extension mechanisms. Choosing the right one keeps context lean:

| Mechanism | Lives in | Loaded | Use for |
|---|---|---|---|
| **CLAUDE.md** | repo/user/managed | **every session, in full** | Always-relevant conventions, commands, architecture |
| **`.claude/rules/`** | `.claude/rules/*.md` | every session, or only when matching files are touched (path-scoped) | Modular or file-type-specific standards |
| **Skills** | `.claude/skills/<n>/SKILL.md` | **on demand** (model- or user-invoked) | Repeatable workflows & domain knowledge that's only *sometimes* relevant |
| **Subagents** | `.claude/agents/*.md` | when delegated to | Isolated, context-heavy or specialized tasks (§5) |
| **Hooks** | `.claude/settings.json` | deterministic, at lifecycle events | Things that must happen *every time* (§9) |
| **MCP servers** | `.mcp.json` | tools available on demand | Connecting external systems (§6) |

Rule of thumb: **if it applies broadly and always, put it in CLAUDE.md; if it's occasional, make it a skill; if it must be enforced, make it a hook.** ([Best practices][bp], [Memory][mem])

---

## 3. CLAUDE.md configuration & memory

### 3.1 Two complementary memory systems

| | **CLAUDE.md files** | **Auto memory** |
|---|---|---|
| Who writes it | You | Claude |
| Contains | Instructions & rules | Learnings & patterns Claude discovers |
| Scope | Project / user / org | Per repository (shared across worktrees) |
| Loaded | Every session, in full | Every session (first 200 lines / 25 KB of `MEMORY.md`) |

Both are *context*, not enforced configuration — Claude tries to follow them but there's no guarantee of strict compliance. **To *guarantee* an action, use a hook, not a memory file** (§9). ([Memory][mem])

### 3.2 Start with `/init`, then refine

Run **`/init`** in the repo: Claude analyzes the codebase, detects build systems, test frameworks and patterns, and generates a starter `CLAUDE.md`. If one already exists, `/init` *suggests* improvements rather than overwriting. Setting `CLAUDE_CODE_NEW_INIT=1` enables an interactive multi-phase flow that explores with a subagent and proposes CLAUDE.md files, skills, and hooks for review before writing. ([Memory][mem])

### 3.3 Where CLAUDE.md files go (load order: broad → specific)

| Scope | Location | Shared with |
|---|---|---|
| Managed policy | OS-specific (e.g. Windows `C:\Program Files\ClaudeCode\CLAUDE.md`) | Whole org (can't be overridden) |
| User | `~/.claude/CLAUDE.md` | Just you, all projects |
| Project | `./CLAUDE.md` **or** `./.claude/CLAUDE.md` | Team, via version control |
| Local | `./CLAUDE.local.md` (gitignore it) | Just you, this project |

All discovered files are **concatenated** (additive), ordered filesystem-root → working directory, so more-specific instructions are read last. ([Memory][mem])

### 3.4 What to include — and what to cut

For **every line**, ask: *"Would removing this cause Claude to make a mistake?"* If not, cut it. **Bloated CLAUDE.md files cause Claude to ignore your actual instructions.** ([Best practices][bp])

| ✅ Include | ❌ Exclude |
|---|---|
| Bash commands Claude can't guess | Anything Claude can learn by reading the code |
| Code-style rules that differ from defaults | Standard language conventions Claude already knows |
| Testing instructions & preferred runners | Detailed API docs (link instead) |
| Repo etiquette (branch naming, PR conventions) | Information that changes frequently |
| Architecture decisions specific to your project | File-by-file descriptions of the codebase |
| Env quirks / required env vars | Long tutorials or self-evident advice ("write clean code") |

Example:

```markdown
# Commands
- Dev: `pnpm dev` (all apps) · `pnpm --filter web dev` (single app)
- Test: `pnpm test` · prefer single tests: `pnpm test path/to/file.test.ts`
- Typecheck before finishing a change set: `pnpm typecheck`

# Code style
- TypeScript strict; ES modules (import/export), never CommonJS
- API handlers live in `apps/api/src/handlers/`; one handler per file

# Workflow
- Search/relevance changes MUST include an eval run (see @docs/search-eval.md)
- Never commit secrets; env vars documented in `.env.example`
```

**Discipline rules:**

- **Size:** target **under 200 lines** per file — longer files consume context and reduce adherence. `MEMORY.md` is hard-limited (only the first 200 lines / 25 KB load). Regular `CLAUDE.md` loads in full at any length, but shorter is still better. ([Memory][mem])
- **Be specific & verifiable:** "Use 2-space indentation," not "format code properly." ([Memory][mem])
- **Emphasis works:** add "IMPORTANT" / "YOU MUST" for rules Claude keeps missing. ([Best practices][bp])
- **Treat it like code:** review when things go wrong, prune regularly, and *test* changes by watching whether behavior actually shifts. If Claude repeatedly ignores a rule, the file is probably too long. ([Best practices][bp])
- **Prune with `/doctor`:** its checkup proposes trims — cutting things Claude can derive from the codebase while keeping pitfalls, rationale, and non-default conventions. ([Memory][mem])
- **Verify what loaded:** run **`/context`** to confirm files loaded; **`/memory`** to browse/edit them. ([Memory][mem])

### 3.5 Modular instructions with `.claude/rules/`

For a large platform, split standards into topic files under `.claude/rules/`. Add **`paths:` frontmatter** to scope a rule so it only enters context when Claude touches matching files — this is the primary tool for keeping a big project's context lean:

```markdown
---
paths:
  - "apps/api/**/*.ts"
---
# API rules
- Every endpoint validates input with zod and returns the standard error shape
- Version APIs in the path (/v1/, /v2/); include OpenAPI comments
```

Rules without `paths` load unconditionally (same priority as `.claude/CLAUDE.md`). You can share rules across repos via symlinks, and keep personal rules in `~/.claude/rules/`. ([Memory][mem])

### 3.6 Imports and AGENTS.md interop

- **Imports:** `@path/to/file` pulls another file into context at launch (max depth 4). Note imports don't *reduce* context — imported files still load fully. Wrap a path in backticks to mention it without importing. ([Memory][mem])
- **AGENTS.md:** Claude reads `CLAUDE.md`, not `AGENTS.md`. If you already use `AGENTS.md` for other tools, create a `CLAUDE.md` that does `@AGENTS.md` and add Claude-specific notes below. `/init` also incorporates an existing `AGENTS.md`, `.cursorrules`, etc. ([Memory][mem])

### 3.7 Auto memory (let Claude take notes)

On by default, auto memory lets Claude accumulate build commands, debugging insights, and preferences across sessions without you writing anything. It's stored per-repository at `~/.claude/projects/<project>/memory/` with a `MEMORY.md` index (loaded each session) plus topic files (loaded on demand). Say "remember that the API tests need a local Redis instance" and Claude saves it. Audit/edit anytime via `/memory`; toggle with `autoMemoryEnabled`. Because it's machine-local and not shared across the team, put *team* knowledge in committed `CLAUDE.md`, and let auto memory capture your personal, machine-specific learnings. ([Memory][mem])

---

## 4. Planning workflows

### 4.1 Explore → Plan → Code → Commit

The recommended default for anything non-trivial, in four phases: ([Best practices][bp])

1. **Explore (plan mode):** Claude reads files and answers questions *without editing.*
   > `read apps/api/src/search and explain how we build the vector query and rank results.`
2. **Plan (plan mode):** ask for a detailed implementation plan. Press **`Ctrl+G`** to open the plan in your editor and refine it before proceeding.
   > `I want to add hybrid (keyword + vector) search. What files change? What's the query flow? Create a plan.`
3. **Implement:** switch out of plan mode; Claude codes against the plan and verifies (tests/build).
4. **Commit:** `commit with a descriptive message and open a PR.`

**Plan mode** is a permission mode that separates analysis from edits — use it whenever the approach is uncertain, the change spans multiple files, or you're unfamiliar with the code. **Skip it** when you could describe the diff in one sentence (typo, log line, rename); planning adds overhead. ([Best practices][bp])

### 4.2 For larger features: interview → SPEC.md → fresh session

For a big feature, have Claude interview *you* first, then execute from a written spec in a clean context: ([Best practices][bp])

```text
I want to build [semantic search over policy papers with citation-aware
snippets]. Interview me in detail using the AskUserQuestion tool. Ask about
technical implementation, UI/UX, edge cases, concerns, and tradeoffs. Don't ask
obvious questions — dig into the hard parts I might not have considered. Keep
interviewing until we've covered everything, then write a complete spec to SPEC.md.
```

Then **start a fresh session** to implement — clean context focused entirely on the build, with `SPEC.md` as the reference. The best specs are self-contained: they name the files and interfaces involved, state what's out of scope, and end with an end-to-end verification step. Time spent making the spec precise pays off more than time spent watching the implementation. ([Best practices][bp])

### 4.3 Provide specific context in prompts

Precision reduces corrections. Reference files with `@`, point to example patterns, describe symptoms + likely location + what "fixed" looks like, paste screenshots, give doc URLs (allowlist domains via `/permissions`), or pipe data (`cat error.log | claude`). ([Best practices][bp])

| Vague | Effective |
|---|---|
| "add tests for `ranker.py`" | "write a test for `ranker.py` covering the case where the query has zero vector matches. avoid mocks." |
| "add a facet filter" | "look at how existing filters are implemented in `apps/web/src/search/Filters.tsx`; follow that pattern to add a date-range facet. use only libraries already in the codebase." |

---

## 5. Subagents & parallel work

**Subagents are the single most powerful lever for the context constraint.** A subagent is a named Claude instance running inside your session with its own context window, system prompt, tool access, and model. When it researches or runs verbose commands, the noise stays in *its* context and only a summary returns to your main conversation. ([Sub-agents][sub], [Best practices][bp])

### 5.1 Built-in subagents

Claude Code ships with **Explore** (fast, read-only codebase search), **Plan** (read-only research during plan mode), and **general-purpose** (complex multi-step work, all tools). Explore/Plan deliberately skip your `CLAUDE.md` and git status to stay cheap and fast. Just delegate naturally: *"use subagents to investigate how token refresh works and whether we have OAuth utilities to reuse."* ([Sub-agents][sub], [Best practices][bp])

### 5.2 Custom subagents

Define reusable specialists as Markdown + YAML frontmatter in `.claude/agents/` (project) or `~/.claude/agents/` (personal). Only `name` and `description` are required — Claude uses the description to decide when to delegate, so **write it precisely.** ([Sub-agents][sub])

```markdown
---
name: search-relevance
description: Evaluates and tunes search ranking. Use after changes to query building or ranking.
tools: Read, Grep, Glob, Bash
model: sonnet
---
You are a search-quality engineer. When invoked:
1. Run the relevance eval suite (`pnpm eval:search`) and read the metrics.
2. Compare nDCG/MRR against the baseline in `docs/search-eval.md`.
3. Report regressions with the specific queries that got worse; propose fixes.
Report evidence (metric deltas, example queries), not assertions.
```

**Frequently used frontmatter fields** (`name` + `description` required): ([Sub-agents][sub])

- `tools` / `disallowedTools` — allowlist / denylist to constrain capability (e.g., read-only reviewers).
- `model` — `sonnet` · `opus` · `haiku` · `fable` · a full ID · `inherit` (default). **Route cheap/parallel work to Haiku to control cost.**
- `memory` — `user` / `project` / `local` to give the subagent its own cross-session memory.
- `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `effort`, `background`, `isolation: worktree`, `color`.

Tell Claude to use one explicitly when needed: *"Use the security-reviewer subagent on this diff."*

### 5.3 Choosing a parallelization approach

Match the tool to how much coordination you want: ([Run agents in parallel][par])

| Approach | What it gives you | Use when |
|---|---|---|
| **Subagents** | Delegated workers inside one session that return a summary | A side task would flood your main context with logs/searches |
| **Agent view** (`claude agents`) | Dispatch & monitor background sessions from one screen | Several independent tasks you hand off and check later |
| **Agent teams** | Coordinated sessions with a shared task list + messaging, run by a lead (experimental, off by default) | Claude should split a project into pieces and keep workers in sync |
| **Dynamic workflows** (`/workflows`) | A script that runs many subagents and cross-checks results | Work too big for a handful of subagents: 500-file migrations, codebase-wide audits |
| **Worktrees** | Separate git checkout per session, so edits don't collide | Any time parallel workers touch the same files |
| **`/batch`** | Splits one big change into 5–30 worktree-isolated subagents that each open a PR | Large mechanical changes across many files |

**Two cautions:** (1) Parallelism only helps for **genuinely independent** tasks — if B needs A's output, they can't run in parallel. (2) **Parallel agents multiply token usage** (three parallel Sonnet subagents ≈ 3× cost). ([Run agents in parallel][par], subagent guidance)

### 5.4 Fan-out for large migrations

For a repetitive change across many files, script it with non-interactive mode and scoped tools: ([Best practices][bp])

```bash
for file in $(cat files.txt); do
  claude -p "Migrate $file to the new citation schema. Return OK or FAIL." \
    --allowedTools "Edit,Bash(git commit *)"
done
```

Test the prompt on 2–3 files first, then run at scale.

---

## 6. MCP integrations

The **Model Context Protocol** connects Claude Code to external tools, databases, and APIs so it can act on them directly instead of you copy-pasting. Connect a server whenever you find yourself pasting data from another system (issue tracker, monitoring dashboard, database). ([MCP][mcp])

### 6.1 Adding servers & scopes

```bash
# Remote HTTP server (recommended transport)
claude mcp add --transport http notion https://mcp.notion.com/mcp

# Local stdio server (note the `--` before the command)
claude mcp add --transport stdio db -- npx -y @bytebase/dbhub \
  --dsn "postgresql://readonly:pass@host:5432/analytics"

# Manage
claude mcp list   ·   claude mcp get <name>   ·   /mcp   (status & OAuth login)
```

| Scope | Loads in | Shared with team | Stored in |
|---|---|---|---|
| **Local** (default) | Current project only | No | `~/.claude.json` |
| **Project** | Current project only | **Yes, via version control** | `.mcp.json` at repo root |
| **User** | All your projects | No | `~/.claude.json` |

Use **project scope** (`.mcp.json`, committed) for servers the whole team needs; Claude Code prompts each user to approve project servers before first use. Transports: **HTTP (recommended)**, SSE (deprecated), stdio (local), WebSocket. Remote servers authenticate via OAuth (`/mcp` or `claude mcp login <name>`); `.mcp.json` supports `${VAR}` / `${VAR:-default}` expansion so you can commit config while keeping secrets in env vars. ([MCP][mcp])

### 6.2 Recommended servers for this platform

- **GitHub** — issues → PRs workflow (or just install the `gh` CLI, which is the most context-efficient path). ([Best practices][bp], [MCP][mcp])
- **PostgreSQL** (read-only DSN) — let Claude query the papers/metadata DB during development.
- **Sentry** — triage production errors ("most common errors in the last 24h; which deploy introduced them?").
- **Figma** — pull UI designs directly into implementation for the "best-in-class UX" goal.
- **Notion / issue tracker** — implement features straight from specs and tickets.

Prefer **CLI tools** (`gh`, `aws`, `gcloud`) where they exist — they're the most context-efficient way to reach external services; tell Claude to use them. ([Best practices][bp])

### 6.3 MCP security & context hygiene

- **Trust before connecting.** Servers that fetch external content can expose you to **prompt-injection** risk. Prefer official/trusted servers; review source for community ones. ([MCP][mcp], [Best practices][bp])
- **Least privilege.** Use read-only DB credentials; pin OAuth scopes with `oauth.scopes` in `.mcp.json`; restrict network access. ([MCP][mcp])
- **Guard context.** Claude warns when a tool's output exceeds 10,000 tokens and caps output at 25,000 by default (`MAX_MCP_OUTPUT_TOKENS` to change). **Tool search** defers tool definitions until needed, so adding many servers costs little context up front. ([MCP][mcp])

---

## 7. Test-driven & iterative workflows

### 7.1 Always give Claude a way to verify its work

This is the difference between a session you *watch* and one you can *walk away from*. Without a check, "looks done" is the only signal and **you** become the verification loop. Give Claude something that returns pass/fail — a test suite, build exit code, linter, a script diffing output against a fixture, or a browser screenshot compared to a design — and it iterates until the check passes. **Have Claude show the evidence** (test output, the command and its result, a screenshot) rather than asserting success. ([Best practices][bp])

How hard the check gates the "stop":

- **In one prompt:** "…run the tests after implementing and fix failures."
- **Across a session:** set a **`/goal`** condition; a separate evaluator re-checks after every turn.
- **As a deterministic gate:** a **Stop hook** blocks the turn from ending until your check script passes (§9).
- **Second opinion:** a **verification subagent** with a fresh model tries to refute the result. ([Best practices][bp])

### 7.2 Test-driven development loop

TDD works especially well with agents because tests are exactly the pass/fail signal Claude needs:

1. "Write failing tests for [behavior]. Example cases: …. Don't implement yet."
2. Confirm the tests fail for the right reason.
3. "Now implement until the tests pass; don't modify the tests."
4. Have a **fresh subagent** (or second session) review the diff for edge cases.

Scope tests explicitly and state preferences ("avoid mocks"), and describe symptoms with a failing test that reproduces the bug before fixing. ([Best practices][bp])

### 7.3 Visual iteration for UX

For the "best-in-class UX" objective, give Claude a visual target and let it close the loop: paste a screenshot or Figma design, have Claude implement, **take a screenshot of the result, compare, list differences, and fix.** Iterating 2–3 times against a visual reference markedly improves results. ([Best practices][bp])

### 7.4 Writer / Reviewer separation

A **fresh context reviews better** because it isn't biased toward code it just wrote. Two patterns: ([Best practices][bp])

- **Writer/Reviewer:** Session A implements; Session B reviews `@path` for edge cases, race conditions, and consistency with existing patterns; feed B's findings back to A.
- **Adversarial review before "done":** run the bundled **`/code-review`** skill (reviews the current diff for bugs in a fresh subagent), or point a subagent at your plan: *"review the diff against SPEC.md; flag only gaps affecting correctness or stated requirements — not style."* Note a reviewer *asked* to find gaps usually will; tell it to flag only correctness/requirement gaps so you don't over-engineer. ([Best practices][bp])

---

## 8. Managing long / complex builds

### 8.1 Context hygiene is the core skill

- **`/clear` between unrelated tasks** — the "kitchen sink session" (unrelated topics piling up) degrades performance. ([Best practices][bp])
- **After two failed corrections, `/clear` and restart** with a better prompt incorporating what you learned. A clean session with a sharp prompt beats a long one full of failed approaches. ([Best practices][bp])
- **`/compact <instructions>`** for controlled summarization (`/compact Focus on the API changes`). Auto-compaction triggers near the limit and preserves code/decisions; you can tell it in CLAUDE.md what to always keep. ([Best practices][bp])
- **`/rewind` or `Esc Esc`** — every prompt is a checkpoint; restore conversation, code, or both, or summarize from a point. (Checkpoints track Claude's file edits only, **not** Bash/external changes — not a git replacement.) ([Best practices][bp])
- **`/btw`** for quick side questions that never enter conversation history. ([Best practices][bp])

### 8.2 Delegate investigation to keep the main thread clean

Codebase exploration reads many files, all of which consume *your* context — so **delegate it**: *"use subagents to investigate X."* Scope investigations narrowly; unscoped "investigate this" can read hundreds of files and blow up context. ([Best practices][bp])

### 8.3 Sessions as branches

Long work spans multiple sittings. **`claude --continue`** resumes the latest session; **`claude --resume`** picks from a list; **`/rename`** gives a session a descriptive name (`ingest-pipeline`, `billing-integration`) so each workstream keeps its own persistent context. ([Best practices][bp])

### 8.4 Phase the build

Break a platform-scale build into phases with a written spec per phase (§4.2), a fresh session per phase, and a verification gate closing each one. Let **auto memory** and committed `CLAUDE.md` carry forward the durable learnings so later phases don't re-derive them. For big independent chunks, fan out (§5.4) or use agent teams / dynamic workflows. ([Best practices][bp], [Run agents in parallel][par])

### 8.5 Automate & scale

Non-interactive mode integrates Claude into CI, pre-commit hooks, and pipelines:

```bash
claude -p "List all API endpoints" --output-format json
claude --permission-mode auto -p "fix all lint errors"     # background safety checks
```

Output formats: plain text, `json` (single object with a `result` field), `stream-json` (one object per line). Use `--allowedTools` to scope permissions for unattended runs. ([Best practices][bp])

---

## 9. Guardrails & safety

For a subscription platform handling institutional data, guardrails matter as much as speed.

### 9.1 Permissions: reduce prompts without losing control

By default Claude asks before system-modifying actions. Three ways to cut the noise while staying in control: ([Best practices][bp])

- **Auto mode** — a classifier model reviews commands and blocks only risky ones (scope escalation, unknown infrastructure, hostile-content-driven actions). Best when you trust the direction but don't want to click every step.
- **Permission allowlists** (`/permissions`) — permit known-safe tools like `pnpm test` or `git commit`.
- **Sandboxing** (`/sandbox`) — OS-level filesystem/network isolation so Claude works freely within boundaries.

### 9.2 Hooks: deterministic enforcement

Unlike CLAUDE.md (advisory), **hooks are guaranteed** — shell scripts that run at lifecycle events, configured in `.claude/settings.json`. Use them for anything that must happen every time: ([Best practices][bp], [Memory][mem])

- **PreToolUse** hook to *block* writes to protected paths (e.g., DB migrations, `infra/`).
- **PostToolUse** hook to run ESLint/formatter after every edit.
- **Stop** hook to block the turn from ending until tests/typecheck pass.

Claude can write hooks for you: *"Write a hook that runs `pnpm typecheck` after edits to any `.ts` file."*

### 9.3 Managed settings & org policy

Enforce org-wide rules through **managed settings** (technical enforcement: `permissions.deny`, `sandbox.enabled`, env/provider routing) and a **managed policy CLAUDE.md** (behavioral guidance that can't be excluded). Settings are enforced by the client regardless of what Claude decides; CLAUDE.md only shapes behavior. ([Memory][mem])

### 9.4 Prompt-injection & third-party trust

Any server or web content Claude fetches can carry injected instructions. Connect only trusted MCP servers, keep credentials least-privilege, and be deliberate about what external content enters context (§6.3). ([MCP][mcp], [Best practices][bp])

### 9.5 Security review as a habit

Run the **`/security-review`** command on pending changes, and keep a dedicated **security-reviewer subagent** (read-only) for auth, injection, secret-handling, and data-exposure checks — especially around subscriptions, access control, and any PII. ([Best practices][bp])

---

## 10. Documentation discipline

Documentation is not an afterthought here — it's the substrate Claude works from, so keeping it accurate compounds in value. ([Best practices][bp])

- **CLAUDE.md is a living doc.** Add to it whenever Claude repeats a mistake, a review catches something it should have known, or you type the same correction twice. Prune with `/doctor`. Check it into git so the team improves it collaboratively. ([Memory][mem], [Best practices][bp])
- **SPEC.md per feature/phase.** Self-contained specs (files, interfaces, out-of-scope, end-to-end verification) are the highest-leverage documents you write (§4.2). ([Best practices][bp])
- **ADRs (`docs/adr/`).** Record architecture decisions and their rationale — Claude reads them to stay consistent and you avoid re-litigating choices.
- **Skills for repeatable workflows.** Encode "how we ingest a new paper source," "how we run a relevance eval," or "how we cut a release" as `.claude/skills/<n>/SKILL.md`. They load on demand (keeping context lean) and can be invoked as `/skill-name`; use `disable-model-invocation: true` for side-effectful workflows you want to trigger manually. ([Best practices][bp])
- **Keep docs honest.** Outdated or contradictory instructions actively mislead the agent; when two rules conflict, Claude may pick one arbitrarily. Review periodically. ([Memory][mem])

Example skill:

```markdown
---
name: ingest-paper
description: Ingest a new policy paper source into the pipeline
disable-model-invocation: true
---
1. Add the source adapter under `apps/ingest/src/sources/`.
2. Map fields to the canonical schema (`packages/schema`).
3. Run `pnpm ingest:dry-run <source>` and verify counts.
4. Generate embeddings; run `pnpm eval:search` to check for regressions.
5. Open a PR with the eval delta in the description.
```

---

## 11. Common failure patterns

Recognizing these early saves the most time: ([Best practices][bp])

| Pattern | Symptom | Fix |
|---|---|---|
| **Kitchen-sink session** | Context full of unrelated topics | `/clear` between unrelated tasks |
| **Correcting over and over** | Same bug re-corrected repeatedly | After 2 tries, `/clear` + a better initial prompt |
| **Over-specified CLAUDE.md** | Claude ignores half your rules | Ruthlessly prune; convert must-haves to hooks |
| **Trust-then-verify gap** | Plausible code that misses edge cases | Always provide verification; if you can't verify it, don't ship it |
| **Infinite exploration** | Unscoped "investigate X" reads hundreds of files | Scope narrowly or delegate to a subagent |

And **develop your own intuition:** these patterns are defaults, not laws. Sometimes you *should* let context accumulate (deep in one problem), skip planning (exploratory task), or use a vague prompt (to see how Claude frames it). Notice what produces great output and repeat it. ([Best practices][bp])

---

## 12. Quick-start checklist

**First hour on the repo**

- [ ] Run `/init` (consider `CLAUDE_CODE_NEW_INIT=1`); trim the result to < 200 lines.
- [ ] Add `.claude/settings.json` permission allowlist for your safe, frequent commands.
- [ ] Install `gh`; add project-scoped MCP servers you need (Postgres read-only, Sentry) to `.mcp.json`.
- [ ] Add a PostToolUse hook for lint/format and a Stop hook for typecheck+tests.
- [ ] `.gitignore` the `*.local.*` files.

**Per feature**

- [ ] Explore → Plan (plan mode, `Ctrl+G` to edit the plan) → Implement → Commit.
- [ ] Big feature? Interview → `SPEC.md` → fresh session to build.
- [ ] Give Claude a verification signal (tests / build / screenshot); make it show evidence.
- [ ] Delegate research to subagents; `/clear` between unrelated tasks.
- [ ] Adversarial review (`/code-review` or a reviewer subagent) before "done."

**Hygiene**

- [ ] `/context` to confirm what loaded; `/memory` to audit auto memory; `/doctor` to prune.
- [ ] Name long sessions with `/rename`; resume with `--continue` / `--resume`.

---

## 13. Applying this to the policy-papers platform

A concrete way to bring the above together for *this* build.

### 13.1 Suggested structure

Monorepo (§2.2) with `apps/web` (Next.js UX), `apps/api` (search + subscription API), `apps/ingest` (source adapters → normalize → embed), `packages/schema` (canonical paper model + shared types), and a vector/search layer. Root `CLAUDE.md` for global conventions; per-app `CLAUDE.md`; `.claude/rules/` scoped to `apps/api/**`, `apps/web/**`, and `apps/ingest/**`.

### 13.2 Subagents worth defining (`.claude/agents/`)

- **`search-relevance`** (Sonnet, read-only + Bash) — runs the relevance eval, reports nDCG/MRR regressions with the specific queries that got worse (§5.2). Search quality *is* the product; gate ranking changes on it.
- **`security-reviewer`** (Opus, read-only) — auth, access control, injection, PII/secret handling. Critical for a paid, multi-institution platform (§9.5).
- **`api-contract-reviewer`** (Sonnet) — checks that API changes stay backward-compatible and update the OpenAPI spec + TS client together.
- Consider routing bulk/parallel research to **Haiku** to control cost.

### 13.3 MCP & integrations

Project-scoped `.mcp.json` with read-only **Postgres**, **Sentry**, and **Figma**; `gh` CLI for the issue→PR loop; Notion or your tracker for spec-driven work (§6.2). Keep all credentials least-privilege and injection-aware (§6.3).

### 13.4 Verification signals to build early

Because AI search/summarization is hard to eyeball, invest up front in checks Claude can run autonomously (§7.1): a **relevance eval suite** (labeled query→results, nDCG/MRR), **golden-file tests** for summarization/citation extraction, contract tests for the API, and **visual regression** for the UX. These become the pass/fail gates that let long, unattended runs finish correctly.

### 13.5 Phased plan

1. **Phase 0 — Foundations:** repo scaffold, `CLAUDE.md`/rules, canonical schema, CI with the verification gates above.
2. **Phase 1 — Ingestion:** source adapters → normalize → store → embed (fan-out per source, §5.4).
3. **Phase 2 — Search & discovery:** hybrid keyword+vector search, ranking, faceting — gated by `search-relevance`.
4. **Phase 3 — AI reading/synthesis:** summaries, citation-aware snippets, cross-paper synthesis — gated by golden-file evals.
5. **Phase 4 — SaaS layer:** auth, org/subscription management, billing, rate limits — gated by `security-reviewer`.
6. **Phase 5 — Polish:** UX visual iteration (§7.3), performance, observability.

Each phase: `SPEC.md` → fresh session → build with TDD → adversarial review → verify → commit. Carry learnings forward in `CLAUDE.md` + auto memory.

> On AI features specifically: default to the latest, most capable Claude models (Opus 4.8 / the Claude 5 family) when building the platform's own AI, and mirror the same practices — clear tool definitions, verification/evals, least-privilege — in your product's agent design.

---

## Sources

All primary sources are Anthropic's official Claude Code documentation (`code.claude.com/docs`). Anthropic's engineering post *"Claude Code: Best practices for agentic coding"* now redirects into the consolidated **Best practices** page below.

- [Best practices for Claude Code][bp] — `code.claude.com/docs/en/best-practices`
- [How Claude remembers your project (CLAUDE.md & memory)][mem] — `code.claude.com/docs/en/memory`
- [Create custom subagents][sub] — `code.claude.com/docs/en/sub-agents`
- [Run agents in parallel][par] — `code.claude.com/docs/en/agents`
- [Connect Claude Code to tools via MCP][mcp] — `code.claude.com/docs/en/mcp`
- Related official docs referenced above: [Permission modes](https://code.claude.com/docs/en/permission-modes) · [Permissions](https://code.claude.com/docs/en/permissions) · [Sandboxing](https://code.claude.com/docs/en/sandboxing) · [Hooks](https://code.claude.com/docs/en/hooks-guide) · [Skills](https://code.claude.com/docs/en/skills) · [Dynamic workflows](https://code.claude.com/docs/en/workflows) · [Agent teams](https://code.claude.com/docs/en/agent-teams) · [Worktrees](https://code.claude.com/docs/en/worktrees) · [Non-interactive mode](https://code.claude.com/docs/en/headless) · [Checkpointing](https://code.claude.com/docs/en/checkpointing)

[bp]: https://code.claude.com/docs/en/best-practices
[mem]: https://code.claude.com/docs/en/memory
[sub]: https://code.claude.com/docs/en/sub-agents
[par]: https://code.claude.com/docs/en/agents
[mcp]: https://code.claude.com/docs/en/mcp

---

*Generated 2026-07-21 from Anthropic's official Claude Code documentation. Re-verify version-specific details against the linked pages before relying on them, as Claude Code changes frequently.*
