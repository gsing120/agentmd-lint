# agentmd-lint

`agentmd-lint` is a small, dependency-free Python CLI for checking agent
instruction files such as `AGENTS.md`, `CLAUDE.md`, and `.cursorrules`.

It looks for stale references and common instruction-file hygiene problems:

- Estimated token count and a configurable token-budget warning
- Broken relative paths referenced in backticks, such as `` `src/app.py` ``
- Broken relative Markdown links and same-file heading anchors
- Missing npm and Yarn scripts in a neighbouring `package.json`
- Duplicate instruction lines
- Simple conflicting-directive heuristics, such as tabs versus spaces
- Missing recognisable commands, testing, or boundaries content
- Lines longer than a configurable limit

The token count is an estimate based on roughly four characters per token.
It is not a model-specific tokenizer. Conflict detection is also heuristic:
review warnings rather than treating them as proof that instructions conflict.

## Install

From a local checkout:

```sh
python -m pip install .
```

For development without installing:

```sh
python -m agentmd_lint.cli AGENTS.md
```

Python 3.10 or newer is required. The package has no runtime dependencies.

## Usage

Lint the conventional instruction files in the current directory:

```sh
agentmd-lint
```

Lint specific files or directories:

```sh
agentmd-lint AGENTS.md CLAUDE.md
agentmd-lint path/to/project
```

Set budgets and fail on warnings too:

```sh
agentmd-lint --max-tokens 2500 --max-line-length 160 --strict
```

Emit JSON for scripts and CI:

```sh
agentmd-lint --json AGENTS.md
```

### Exit codes

- `0`: no errors; warnings are allowed unless `--strict` is used
- `1`: one or more errors, or warnings with `--strict`
- `2`: no instruction files were found, or invalid CLI usage

Errors currently include broken links, broken referenced paths, broken
anchors, and files estimated at more than twice the token budget. Other
checks are warnings.

### Package scripts

`MISSING_SCRIPT` warns when a command such as `npm run build`, `npm run-script lint`
or `yarn run test:unit` names a script missing from the `package.json` beside
the instruction file. Update the command or add the script to `scripts`.
Review the warning if Yarn resolves the name to a binary or another workspace.

The check reads inline code and commands at the start of a line or list item,
including in shell fences. It skips unreadable manifests, workspace overrides
and optional npm runs. Yarn passes `--if-present` to the script instead.
It skips `run env` because npm and Yarn Classic provide it, even though newer
Yarn versions may require an explicit script. It does not execute commands,
interpret shell expressions or guess whether `yarn build` is a script.

## GitHub Action example

This repository includes an `action.yml` composite action. After publishing
the repository, a workflow can use it like this:

```yaml
name: Lint agent instructions

on:
  pull_request:
  push:
    branches: [main]

jobs:
  agentmd-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: gsing120/agentmd-lint@v1
        with:
          path: .
          max-tokens: "4000"
          max-line-length: "200"
          strict: "false"
```

action. Until then, the same check can run directly in a workflow:

```yaml
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install .
      - run: agentmd-lint --json
```

## Development

Run the tests with:

```sh
python -m unittest discover -s tests -v
```

The fixtures under `tests/fixtures/` include a clean instruction file and a
file that intentionally demonstrates several findings.

## Licence

MIT. See [LICENSE](LICENSE).

## Sibling tools

- [skill-scan](https://github.com/gsing120/skill-scan): safety scanner for agent skills
- [agentmd-lint](https://github.com/gsing120/agentmd-lint): lint AGENTS.md and CLAUDE.md
- [context-budget](https://github.com/gsing120/context-budget): pack a repo into an agent context under a token budget
- [env-doctor](https://github.com/gsing120/env-doctor): check .env against .env.example, values never printed
