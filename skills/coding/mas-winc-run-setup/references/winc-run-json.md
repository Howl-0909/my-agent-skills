# Winc `.winc/run.json` — official semantics

Winc has no published JSON Schema document. The authoritative definition is the parser and the
execution code in the public repository, plus the template Winc itself writes. Everything below is
taken from `DEEIX-AI/Winc`, branch `dev`, inspected on 2026-12-01.

## Sources

- Parser and validation: https://github.com/DEEIX-AI/Winc/blob/dev/crates/winc-config/src/run.rs
- Parser tests: https://github.com/DEEIX-AI/Winc/blob/dev/crates/winc-config/src/run/tests.rs
- Execution and stop/restart: https://github.com/DEEIX-AI/Winc/blob/dev/crates/winc-app/src/app/terminal/run.rs
- Winc's own config: https://github.com/DEEIX-AI/Winc/blob/dev/.winc/run.json
- README (one-line mention): https://github.com/DEEIX-AI/Winc/blob/dev/README.md

## File shape

```rust
pub struct RunConfig {
    pub name: String,                 // non-empty, unique in the file
    pub command: String,              // non-empty shell command line
    pub args: Vec<String>,            // appended after command, shell-quoted
    pub cwd: Option<String>,          // relative to the opened folder
    pub env: Vec<(String, String)>,   // string values only
}
```

- The file is parsed as JSONC (`Json::parse_jsonc`), so `//` comments are accepted.
- The top level must be an object. Only `configurations` is recognized; any other key produces an
  "unsupported field" problem.
- `configurations` must be an array. Invalid entries are skipped and reported; the rest still load.
- An entry is invalid when `name` or `command` is missing, not a string, or blank; when `args` is not
  an array of strings; when `cwd` is not a string; or when `env` is not an object of strings.
- `env` keys must be non-empty and must not contain `=` or NUL. Values must be strings.
- Duplicate names: the later entry is ignored and reported.
- Unknown per-entry keys are reported and ignored.
- There is no compound/`dependsOn`/`preLaunchTask` support. Each configuration is independent.

## Execution semantics

From `run_launch` and `command_line` in `crates/winc-app/src/app/terminal/run.rs`:

- `command` is a complete command line, not just an executable name. It is passed to the user's
  shell as `shell -i -c "<command> <quoted args>"` on POSIX. Pipes, `&&`, aliases, and shell-rc
  `PATH` entries therefore work.
- `args` are appended with shell quoting: plain characters pass through, everything else is wrapped
  in single quotes (POSIX) with embedded quotes escaped.
- `cwd` is resolved as `root.join(cwd)`. Omitting it or using `"."` runs in the opened folder.
- `env` is added to the launched process environment as literal key/value pairs. Winc does not
  expand `$VAR` inside values.
- On Windows the same model is used with PowerShell or `cmd` quoting rules. A POSIX `dev-all`
  process-group trick is not portable; prefer one entry per service on Windows.
- Each configuration owns at most one terminal tab. Running it again stops/restarts that tab;
  running a different configuration creates or reuses its own tab, so several services can run at
  once.
- The first run of a configuration asks the user to trust the command. Saving `.winc/run.json`
  inside Winc marks every configuration in the file as trusted. Editing `command`, `args`, `cwd`, or
  `env` invalidates that approval; renaming does not.

## Template Winc writes

When no file exists and the user asks Winc to create one, Winc writes entries with all fields
spelled out, for example:

```jsonc
{
  // Each entry requires name and command; args, cwd, and env are optional.
  "configurations": [
    {
      "name": "example",
      "command": "echo \"Hello from Winc\"",
      "args": [],
      "cwd": ".",
      "env": {}
    }
  ]
}
```

The template's commands come from project-file detection (package.json scripts, `go.mod`, etc.),
not from a fixed list.
