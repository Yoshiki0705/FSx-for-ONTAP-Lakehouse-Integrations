# Verifying a change before calling it done

> Read this before reporting a change as finished. `AGENTS.md` remains authoritative on any disagreement.

A passing gate shows that the gate ran on the input it was given. It does not show that the change works for a reader or in an account. This page maps each kind of change to the check that exercises it, and to what that check does not show.

## Check by change type

| Change | Run | What it does not show |
|---|---|---|
| Markdown, JA/EN pair, naming, tables | `make docs-gates` | EN/JA pair completeness, internal links, section-count parity, YAML syntax, and support-case and name scans. The Makefile comment above `docs-gates` lists the same gaps; `docs-quality.yml` covers them in CI |
| CloudFormation template | `npm run lint:cfn`, and compare the findings with those on `origin/main` | That the stack deploys. No workflow runs this command, and on `origin/main` with cfn-lint 1.56.2 (2026-12-24) it already exits 6 with 4 `E3003` errors, so a non-zero exit is not by itself caused by your change. A claim about deployed behavior stays unmeasured until the template is deployed in a disposable account |
| Python | `python3 -m py_compile <file>` for syntax (what `python-lint.yml` runs). For the manufacturing PoC generator: `ruff check .`, `ruff format --check .` and `pytest tests/` in `integrations/manufacturing-data-platform/poc/synthetic-data-generator`. `npm test` and `npm run lint:python` are not usable as they stand (see below) | Behavior against a real FSx for ONTAP file system. All of these run offline. CI pins `ruff==0.16.1`; a different local version can report different findings |
| Terraform under `integrations/databricks/terraform` | `terraform init`, then `terraform validate` (`npm run validate:terraform` stops with a request to run `terraform init` first) | That an apply succeeds. No workflow runs it |
| Parameter files | the `json.load` loop in `AGENTS.md` | That the values are valid for the template that reads them |
| A detector or gate script | its `--selftest`, then `python3 scripts/check-detector-mutations.py` | A gate that has only ever passed. Make it fail on an input it must reject |
| Workflow files | `zizmor .github/workflows/` | That the workflow runs on GitHub |
| Staged changes | `gitleaks detect --config .gitleaks.toml --no-git --source .` | Secrets in history |

## Commands that do not work as written

Observed on `origin/main` on 2026-12-24. A failure from one of these is not caused by your change.

| Command | Observation |
|---|---|
| `npm test` (`pytest integrations/*/tests/`) | 10 failed, 2 passed, 20 errors. A config file under `integrations/opensharing-server/` is missing, and some test functions request fixtures (`cursor`, `url_info`) that do not exist. No workflow runs it |
| `npm run lint:python` | Calls `python`, which is not on `PATH` on macOS, and `flake8` is not installed in the default interpreter. No workflow runs it |
| `npm run lint:cfn` | See the CloudFormation row. Exit 6 on `origin/main` |

Fixing these is separate work. Until then, report which check you ran instead of reporting that `npm test` passed.

## Rules for running

- Write the output to a file and read the exit status first. `make docs-gates | tail` returns the status of `tail`.
- When a check fails, fix the cause and rerun the same check. Do not loosen the check or add to a shrink-only list.
- Rerun after the final edit, not before it.
- A check that needs billing or an irreversible operation is outside this page. Get approval first.

## Reporting

State three things separately:

1. The checks that ran, with their exit status or counts.
2. The checks that did not run, and why (no account, needs approval, tool not installed).
3. If no check exists for the change, what would be needed to test it.

"The gates passed" is not "it works". A template or script that has not been run in an account is untested, whatever the linters say.
