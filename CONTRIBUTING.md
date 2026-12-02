# Contributing to dooservice core

## Before you start

- **Bugs**: open an [issue](https://github.com/dooservice/core/issues/new) with the version,
  what you did, what you expected and what happened, and the relevant logs.
- **Changes**: for anything beyond a small fix, open an issue first so we can agree on the
  approach.
- **Vulnerabilities**: never in an issue. See [SECURITY.md](SECURITY.md).

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md). Report unacceptable
behaviour to <support@dooservice.sh>.

## Setup

You need Python 3.13+, [uv](https://docs.astral.sh/uv/), Git, and Docker for the tests
that start real containers.

```bash
git clone https://github.com/dooservice/core.git dooservice-core
cd dooservice-core
make install
```

## Checks

```bash
make lint          # ruff check
make lint-fix      # ruff check --fix
make format        # ruff format
make typecheck     # basedpyright
make test          # pytest, in parallel
make check         # everything CI runs: lint, format check, types and tests
uv run pytest -m docker    # the tests that need a Docker daemon
```

## Making a change

1. Create a branch from `main`.
2. Keep each pull request to one change, with its tests.
3. Run `make check`.
4. Open the pull request and say what the change does and why.

A change to a type in `dooservice-models`, `dooservice-protocol` or `dooservice-transport`
reaches the agent, the orchestrator and the relay: say in the pull request what it breaks,
if anything.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/), in English, one line that says
what the change does:

```
fix(backup): a restore that runs out of disk leaves the database it had
```

Types: `feat`, `fix`, `perf`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`. The scope
is the package or the area: `sdk`, `models`, `transport`, `backup`, `environments`, `deps`.

## Code

The rules every file follows are in [CLAUDE.md](CLAUDE.md): classes over loose functions,
descriptive names with no leading underscores, one `constants.py` and one `errors.py` per
package, msgspec structs for domain models, imports at the top, and English everywhere.

## Packages

| Package | Responsibility |
|---|---|
| `dooservice-sdk` | Everything the agent does on a server |
| `dooservice-models` | Domain models, enumerations, constants and errors |
| `dooservice-db-agent` | The agent's local database |
| `dooservice-docker` | Async Docker client |
| `dooservice-git` | Repository identity, `.gitmodules`, clones and pulls |
| `dooservice-dns` | DNS records and custom domain checks |
| `dooservice-s3` | S3-compatible storage client |
| `dooservice-transport` | NATS JetStream transport |
| `dooservice-protocol` | Job and console messages |

## License

By contributing, you agree that your contributions are licensed under the
[GNU Affero General Public License v3.0 or later](LICENSE), like the rest of the repository.
