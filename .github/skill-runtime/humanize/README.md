# humanize skill runtime

Internal runtime shared by `humanize-issue` and `humanize-pr`. It is not a
user-invoked skill and has no `SKILL.md`.

## Rules

- Standard library only. No third-party imports, ever.
- Read-only. No module here creates, updates, comments on, or publishes anything.
- **No object-type knowledge.** Nothing here contains issue-specific or PR-specific
  prose, profile choice, or heading list. Where a package-level check needs a heading
  list, the public skill supplies it as an argument — see `validation.validate_package`,
  whose `body_headings` and `forbidden_headings` are parameters, not constants.
- Importable modules live in the `humanize_common` package and are always imported
  package-qualified. No generic top-level module name is ever put on `sys.path`.
- Every external command goes through `humanize_runtime.run_command`: argv arrays, no
  shell, a timeout, and a byte cap. Raw command output never reaches an error.
- Every string that will be stored passes `humanize_runtime.scan_and_redact` first,
  inside `make_source`. Scanning is an acquisition property, not an output property.

## Modules

| Module | Responsibility |
|---|---|
| `humanize_common/humanize_runtime.py` | Limits, command execution, file safety, strict JSON, schema validation, pre-storage scanning, hashing, source identity, preflight, routing |
| `tools/humanize_cli.py` | The only supported entry point: eight subcommands, JSON on stdout, exit `0`/`1`/`2` |
| `humanize_common/acquisition.py` | Local Git and GitHub evidence collectors |
| `humanize_common/conventions.py` | Checked-in repository conventions and precedence |
| `humanize_common/bundle.py` | Evidence bundle assembly, schema validation, claim ledger, gaps |
| `humanize_common/rendering.py` | Human body, context dossier, draft package, artifact action state |
| `humanize_common/validation.py` | Package-level checks used by the CLI validator |

## Location and portability

This directory sits at `.github/skill-runtime/humanize/`, deliberately **beside**
`.github/skills/` rather than inside it: a directory under `.github/skills/` with no
`SKILL.md` has no defined behaviour in the host's skill scanner, and there is no
reason to depend on an assumption nobody has tested. Installation, including the
user-scoped layout, is in `INSTALL.md`.
