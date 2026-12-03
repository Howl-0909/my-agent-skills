# Project recipes for Winc run configurations

Read only the sections matching what the scanner detected. The project's README, `AGENTS.md`,
`Makefile`, and package scripts override every default below.

## Node.js / TypeScript

Evidence: `package.json`, lockfiles (`pnpm-lock.yaml`, `yarn.lock`, `package-lock.json`,
`bun.lockb`).

- Pick the package manager from the lockfile in the same directory, then from the repository root.
  Do not mix managers.
- Prefer a script named `dev`, `develop`, `start:dev`, `serve`, or `start`, in that order.
- Commands: `pnpm run dev`, `yarn dev`, `npm run dev`, `bun run dev`.
- In a monorepo, each app gets its own entry with `cwd` pointing at its directory; names like
  `dev-web`, `dev-admin`, `dev-api`.
- `vite --host` is already part of many setups; do not add flags the project does not document.
- Node-run backends often use `npm run start:dev`. Do not use `npm start` for a production server
  when a dev script exists.

## Java — Maven / Gradle

Evidence: `pom.xml`, `build.gradle`, `build.gradle.kts`, wrappers `mvnw` / `gradlew`.

- Spring Boot with the Maven wrapper: `./mvnw spring-boot:run`; without it: `mvn spring-boot:run`.
- Gradle: `./gradlew bootRun` or `gradle bootRun`.
- A multi-module build usually needs the module directory as `cwd`, or a `-pl <module>` argument
  documented by the project. Do not guess module coordinates.
- Plain Java applications without Spring Boot rarely have a dev server; ask before adding an entry.

## Go

Evidence: `go.mod`, `main.go`, `cmd/**/main.go`, `Makefile`.

- Prefer a documented `make run` / `make dev` target.
- Otherwise `go run .` when the root has `main.go`, or `go run ./cmd/<name>` per command directory.
- Include `-tags` / `-ldflags` only when the README or Makefile uses them.
- Air/hot-reload tools (`air`) are only used when the repository configures them.

## Python

Evidence: `manage.py`, `pyproject.toml`, `requirements.txt`, `uv.lock`, `poetry.lock`.

- Django: `python manage.py runserver` (use `python3` on macOS if `python` is absent).
- FastAPI/Flask/uvicorn: only add a command when the app object is discoverable from the layout
  (`main.py`, `app/main.py`) and the README documents the module. Otherwise report the missing
  information instead of guessing `module:app`.
- Use the project's environment manager when present: `uv run ...`, `poetry run ...`,
  `source .venv/bin/activate && ...`, or the documented command.
- A virtualenv is loaded automatically by Winc's terminal when the project has `.venv` or `venv`,
  but only if the user allowed it. Still write the command the same way it is documented.

## Rust

Evidence: `Cargo.toml`, `Cargo.lock`.

- Single binary: `cargo run`.
- Workspace: use the package the README names (`cargo run -p <package>`); inspect
  `[workspace.members]` and each `[[bin]]` rather than inventing one.
- Long-running servers are the run unit; one-shot CLI commands are not.

## Ruby / PHP / .NET / other

- Ruby: `bundle exec rails server`, `bundle exec puma`, or the documented command.
- PHP: `php artisan serve` (Laravel) or the documented web-server command.
- .NET: `dotnet run --project <project>`.
- Use only commands the repository actually documents or its tool manifests imply.

## Make / Just / Task

Evidence: `Makefile`, `justfile`, `Taskfile.yml`.

- Prefer the project's own wrapper targets: `make dev`, `make run`, `make serve`.
- Make targets are shell commands, so they are a good single entry point when the repository
  already hides several services behind one target.
- A target that daemonizes and exits is not a good run unit; note it and find the foreground
  command instead.

## Docker Compose and infrastructure

Evidence: `docker-compose.yml`, `docker-compose.*.yml`, `compose.yml`.

- The app itself is usually run on the host during development; compose often provides MySQL,
  Redis, MinIO, RabbitMQ, or a gateway.
- Do not add those services as app run entries. Report them and give the start command:
  `docker compose up -d mysql redis`.
- Add an `infra` entry only when the user asks for it. Keep it separate so stopping it does not
  stop the app.
- If the project's documented workflow is "everything in compose", then a `compose-up` entry can be
  the dev unit, but confirm it is the intended day-to-day command.

## Multi-service pattern

Separate entries:

```jsonc
[
  { "name": "dev-backend", "command": "go run ./cmd/api", "args": [], "cwd": ".", "env": {} },
  { "name": "dev-frontend", "command": "npm run dev", "args": [], "cwd": "web", "env": {} }
]
```

Optional parallel entry on POSIX:

```jsonc
{
  "name": "dev-all",
  "command": "set -m; trap 'kill -- -$backend_pid -$frontend_pid 2>/dev/null' EXIT INT TERM; ( cd backend && exec mvn spring-boot:run ) & backend_pid=$!; ( cd frontend && exec npm run dev ) & frontend_pid=$!; wait",
  "args": [],
  "cwd": ".",
  "env": {}
}
```

Why this works: Winc runs the command in an interactive shell, `set -m` gives each background job
its own process group, `exec` replaces the subshell so the group leader is the real tool, and the
EXIT/INT/TERM trap kills both groups. Without this, stopping `dev-all` can leave `java` or `node`
children running. Windows uses different job semantics; use separate entries there.

## Platform notes

- `cwd` uses forward slashes in the JSON on every platform.
- On Windows, Winc runs commands through PowerShell (or `cmd`); POSIX-only syntax such as
  `set -m`, `$!`, and `kill -- -PID` will not work.
- Commands are executed by an interactive shell, so shell-rc aliases and tool version managers
  (nvm, jenv, pyenv, asdf) resolve normally. Do not hard-code absolute tool paths unless the user
  asks for them; they make the file machine-specific.
