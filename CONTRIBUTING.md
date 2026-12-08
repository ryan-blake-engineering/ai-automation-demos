# Contributing

## Set up

```bash
uv sync                      # install the project and development tools
uv run pre-commit install    # run the checks automatically before each commit
```

## Workflow

`main` is always releasable. All work happens on short-lived branches and reaches `main` through a pull request.

1. **Branch from `main`**, named for the change: `feat/approval-limit-rule`, `fix/duplicate-status`, `docs/extending-guide`.
2. **Make the change with its tests.** New behaviour needs a unit test; a changed prompt, schema or model needs a live test run (`make live`).
3. **Run the checks locally:** `make check`, or let the pre-commit hooks do it.
4. **Open a pull request** and fill in the template. CI must pass before merging.
5. **Squash and merge**, so `main` has one commit per change, then delete the branch.

## Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <summary in the imperative, under 72 characters>

<optional body: what changed and why, not how>
```

| Type | Use for |
|---|---|
| `feat` | A new capability |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `test` | Adding or correcting tests |
| `refactor` | A code change that neither fixes a bug nor adds a capability |
| `ci` | Workflow and tooling changes |
| `chore` | Dependency updates and housekeeping |

Examples:

```
feat(invoices): flag totals over the approval limit
fix(kb): label answers from the model's declared coverage, not citation count
ci: publish coverage badge from the main branch run
```

## Recommended repository settings

These are set in GitHub under Settings → Rules, not in files:

- Require a pull request before merging to `main`.
- Require these status checks to pass: `Lint and format`, `Type check`, `Tests (Python 3.12)`, `Tests (Python 3.13)`, `Build and smoke-test the package`.
- Require branches to be up to date before merging, and require linear history.
- Block force pushes to `main`.

## Releasing

1. Update `version` in `pyproject.toml` and run `uv lock`.
2. Move the entries under "Unreleased" in `CHANGELOG.md` to a new version heading.
3. Merge that change, then tag it: `git tag v0.2.0 && git push origin v0.2.0`.

The release workflow checks that the tag matches the package version, runs the tests, builds the package and publishes a GitHub release with generated notes.

Versions follow [Semantic Versioning](https://semver.org/): breaking changes raise the major number, new capabilities the minor, fixes the patch.
