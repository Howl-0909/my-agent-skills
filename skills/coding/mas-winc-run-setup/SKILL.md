---
name: mas-winc-run-setup
description: Generate or update `.winc/run.json` for the Winc editor by inspecting a project's actual dev workflow. Use whenever the user mentions Winc, `.winc/run.json`, Winc 运行配置, or wants one-click dev/start buttons for a repository in Winc — including vague asks like "set up the run buttons", "the Run menu is empty", "add a run config for the frontend", or "make Winc start this project". Do not use for VS Code launch.json, Winc settings.json/keybindings, or non-Winc task runners.
metadata:
  short-description: Generate .winc/run.json from project inspection
---

# Winc Run Setup

Winc reads `.winc/run.json` from the folder it has open. Each entry becomes one terminal tab. Winc has no compound or `dependsOn` field, so when a project needs several processes you model them as several entries and, when useful, one parallel entry.

The file is shared with the repository and its commands run with the user's permissions. Treat every command as user-facing: use the project's real commands, never invent one that merely looks plausible.

## Workflow

### 1. Establish the root and inspect what already exists

Use the current working directory unless the user names a project. Resolve it with `pwd -P`.

Read `.winc/run.json` if present. **If it exists, stop and ask before changing it**: show the existing entries and the entries you propose to add or change, then wait for approval. Keep this as a blocking question even when the user gave a broad instruction like "set up run configs"; they may have hand-written commands. If no interactive user is available, report the proposed diff instead of writing.

Once the user approves, preserve every unrelated entry and its comments; edit only what they approved. Winc accepts JSONC comments, so leave the user's annotations in place rather than reformatting the whole file.

Check whether `.winc/` is in `.gitignore`. Mention it in the summary (shared vs local), but do not edit `.gitignore` unless asked.

### 2. Inventory the project

Run the scanner, then read the files it points at:

```bash
python3 <skill-dir>/scripts/scan_project.py <root>
```

The scanner is read-only and never executes project code. It reports detected stacks, candidate commands, package managers, compose services, existing configuration names, and tool availability.

Then read the project's own documentation and orchestration files before choosing commands: `README*`, `AGENTS.md`/`CLAUDE.md`, `Makefile`, `justfile`, `docker-compose*.yml`, and the package scripts it found. The project's documented command wins over a generic recipe.

Treat the scanner as evidence, not as a decision. A candidate with `"needs_review": true` is an inference (for example a guessed ASGI module path); confirm it with the user or the documentation before writing it. A candidate with `"conflicts_with_existing": true` matches a name already in `.winc/run.json`; compare it with that entry and follow the "ask before changing" rule instead of adding a duplicate-looking entry.

### 3. Decide the run units

One configuration should be one long-running foreground process. Good units are a frontend dev server, an API/backend, a worker, or a gateway. Do not turn build/test/lint into run entries unless the user asked for them or the project is normally used that way.

Prefer, in order:

1. A documented command from the README/AGENTS/Makefile.
2. A package script (`npm run dev`, `pnpm dev`, `yarn dev`, `bun run dev`).
3. A framework-native command with the repository's wrapper (`./mvnw spring-boot:run`, `./gradlew bootRun`, `go run ./cmd/api`, `cargo run`).

Use the repository's wrapper and package manager when present; they encode the pinned toolchain.

When several services must run together:

- Add one entry per service. Winc can run different entries at the same time, each in its own tab with its own stop button.
- Optionally add a `dev-all` entry that starts them in parallel. On POSIX shells use job control and process-group cleanup so stopping the config does not leave orphan `java`/`node` processes. Do not use this pattern on Windows; list separate entries instead.

Infrastructure the app expects (MySQL, Redis, MinIO, RabbitMQ, etc.) is not a run entry for the app. Note it in the summary with the command to start it (`docker compose up -d mysql redis`), and only add an explicit `infra` entry if the user wants one.

### 4. Write the file

Use this shape, and keep every field explicit so the file is easy to edit:

```jsonc
{
  // JSONC comments are allowed.
  "configurations": [
    {
      "name": "dev-frontend",
      "command": "npm run dev",
      "args": [],
      "cwd": "frontend",
      "env": {}
    }
  ]
}
```

Rules enforced by the parser:

- Top level is an object with a `configurations` array. Any other top-level key is reported as unsupported.
- `name` and `command` are non-empty strings; `name` must be unique within the file.
- `args` is an array of strings, appended to the command with shell quoting.
- `cwd` is a string relative to the opened folder; omit it or use `"."` for the root.
- `env` is an object of string values; keys must be non-empty and must not contain `=` or NUL.
- Unknown per-entry keys are reported.
- There is no `dependsOn`, `preLaunchTask`, `type`, or `problemMatcher`.

Execution semantics that affect how you write commands:

- `command` is a complete shell command line, executed as `<user shell> -i -c "<command> <quoted args>"`. It can use pipes, `&&`, aliases, and the PATH from the user's shell rc.
- `cwd` is resolved as `root.join(cwd)`.
- `env` values are placed in the process environment as-is; Winc does not expand `$VAR`.
- Each configuration maps to one terminal tab. Re-running restarts that tab; different configurations can run together.
- The first run prompts the user to trust the command. Saving `run.json` inside Winc marks the file trusted.

Writing guidance:

- Put the executable and its arguments in `command` for readability (`"command": "npm run dev"`); use `args` only for values you deliberately append.
- Keep `env` for non-secret configuration only. Never put credentials or tokens there; point to the project's env file or the user's shell environment.
- Use forward slashes in `cwd`; it is a path, not a shell line.
- Prefer short, stable names: `dev-backend`, `dev-frontend`, `dev-worker`, `dev-all`.

### 5. Validate statically

```bash
python3 <skill-dir>/scripts/validate_run_json.py <root>
```

Fix every error. The validator checks JSONC, the parser's schema rules, duplicate names, and that each `cwd` exists. It does not start services. If the user explicitly asks for a runtime smoke test, start one configuration at a time with a timeout and stop it; never start databases or other infrastructure without permission.

When a command is not a path, confirm it resolves in the user's interactive shell, for example `zsh -lic 'command -v npm'` on macOS. Winc uses an interactive shell, so tools such as `mvn` or `pnpm` coming from shell rc are fine even when a non-interactive check misses them.

### 6. Report

Summarize:

- the path written or changed
- a table of entries (name, command, cwd)
- existing entries preserved, or the exact diff the user approved
- infrastructure/dependencies not started and the command to start them
- the first-run trust prompt
- any platform caveat, such as `dev-all` being POSIX-only

## References

- `references/winc-run-json.md` — official parser and execution semantics with source links. Read it when a schema edge case or Winc behavior is unclear.
- `references/project-recipes.md` — per-stack evidence and command patterns. Read only the sections matching the detected stacks.

## Scripts

- `scripts/scan_project.py` — read-only inventory of stacks, candidate commands, compose services, and tools.
- `scripts/validate_run_json.py` — JSONC, schema, and cwd validator.
