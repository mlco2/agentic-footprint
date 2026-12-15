# Agentic Footprint

Agentic Footprint (`afoot`) is a free, open-source command-line tool that
measures the energy use and carbon footprint of AI coding agents (Claude Code,
Codex, OpenCode and Pi), for developers who want to see what their agent
sessions cost. We built it because a coding agent shows you the diff, but
not the energy behind it.

[![CI](https://github.com/mlco2/agentic-footprint/actions/workflows/ci.yml/badge.svg)](https://github.com/mlco2/agentic-footprint/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mlco2/agentic-footprint)](https://github.com/mlco2/agentic-footprint/releases/latest)
[![License: MIT](https://img.shields.io/github/license/mlco2/agentic-footprint)](LICENSE)
[![Docs](https://github.com/mlco2/agentic-footprint/actions/workflows/docs.yml/badge.svg)](https://mlco2.github.io/agentic-footprint/)

> **Beta software.** Interfaces, schemas and results may still change between
> releases.

## What afoot measures

- Local energy: a CodeCarbon sampler measures your machine's energy and
  attributes it to the agent's processes.
- Agent actions: tool calls and shell commands are recorded as spans, so you
  can break energy down by session, task and tool.
- Remote inference: EcoLogits turns the token counts of each model call into
  energy and emission estimates.

We keep measured local numbers and modeled remote estimates in separate
fields, so you can tell them apart. A call we cannot estimate still
counts toward the token totals and shows up under `models_not_estimated`. See
[how afoot attributes energy](docs/contributing/architecture/energy-attribution.md) and
the [known limitations of afoot](docs/reference/known-limitations.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/flow-dark.svg">
  <img src="docs/assets/flow-light.svg" alt="Coding agents report to the local afoot receiver, which feeds a measured CodeCarbon branch and a modelled EcoLogits branch into separate output fields.">
</picture>

## Supported coding agents

| Agent | How `afoot` collects | Guide |
|---|---|---|
| Claude Code | Native OpenTelemetry logs, plus hooks for actions | [Claude Code](docs/agents/claude-code.md) |
| Codex | Native OpenTelemetry logs | [Codex](docs/agents/codex.md) |
| OpenCode | A plugin `afoot setup` installs | [OpenCode](docs/agents/opencode.md) |
| Pi | An extension `afoot setup` installs | [Pi](docs/agents/pi.md) |

You don't have to pick: `afoot setup` finds the ones you have installed and
configures them.

## Install

Platforms: macOS (Apple silicon and Intel), Linux (x86-64), Windows 11
(x86-64).

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) first.
Without it, `afoot` 0.1.1 can fail to build its Python runtime. Rust 1.97 and
Node.js 22 are only needed if you build from source.

### macOS and Linux

1. Install uv.
2. Copy and run this block. It picks the binary for your machine, reads its
   SHA-256 from the latest release's `SHA256SUMS`, and runs the installer. The
   installer stops if the download does not match the checksum:

   ```sh
   case "$(uname -sm)" in
     "Darwin arm64")  TARGET=aarch64-apple-darwin ;;
     "Darwin x86_64") TARGET=x86_64-apple-darwin ;;
     *)               TARGET=x86_64-unknown-linux-gnu ;;
   esac
   BASE=https://github.com/mlco2/agentic-footprint/releases/latest/download
   SHA=$(curl -LsSf "$BASE/SHA256SUMS" | awk -v f="afoot-$TARGET" '$2 == f {print $1}')
   curl -LsSf https://raw.githubusercontent.com/mlco2/agentic-footprint/main/install.sh | \
     AFOOT_BINARY_URL="$BASE/afoot-$TARGET" AFOOT_BINARY_SHA256="$SHA" \
     sh -s -- --yes
   ```

   `--yes` also runs `afoot setup --global --yes`. That installs and
   starts a background receiver (a launchd agent on macOS, a systemd user unit
   on Linux) and edits `~/.claude/settings.json` and `~/.codex/config.toml`. If
   you only want the binary, pass `--no-setup` instead of `--yes`.

3. If the installer says `~/.local/bin` is not on your `PATH`, add it and open
   a new terminal.

### Windows 11

1. Install uv.
2. Open the [latest release](https://github.com/mlco2/agentic-footprint/releases/latest)
   and copy the SHA-256 of `afoot-x86_64-pc-windows-msvc.exe` from `SHA256SUMS`.
3. Clone this repository to get the installer, then run it in PowerShell:

   ```powershell
   git clone https://github.com/mlco2/agentic-footprint.git
   cd agentic-footprint
   $env:AFOOT_BINARY_URL = 'https://github.com/mlco2/agentic-footprint/releases/latest/download/afoot-x86_64-pc-windows-msvc.exe'
   $env:AFOOT_BINARY_SHA256 = '<sha256>'
   .\install.ps1 -Yes
   ```

4. Open a new terminal so it picks up the updated `PATH`.

The checksum protects against a broken download. To check the
release signatures, see [Verify a release](docs/guides/verify-release.md). Building
from source is covered in the [quickstart](docs/get-started/quickstart.md),
and [Uninstall](docs/get-started/uninstall.md) shows how to remove `afoot`.

## Quickstart

```sh
afoot setup          # start the receiver and configure the agents you have
afoot doctor         # check that data can arrive
# run Claude Code, Codex, OpenCode or Pi as usual
afoot report         # per-session results, printed as JSON
afoot summary --period 7d   # token and remote-estimate totals as JSON
```

`afoot setup` needs a running receiver. Without one, it stops with "Agent
configuration is not inspected until the receiver is healthy". If setup cannot
install a service (in a container, or on Linux without a systemd user
session), start `afoot watch` in another terminal first. It runs the receiver
in the foreground.

Here is what `afoot summary --period 7d` prints, trimmed. The data comes from
a replayed Codex fixture, not from a real working session:

```json
{
  "period": { "name": "7d" },
  "totals": {
    "calls": 3,
    "estimated_calls": 3,
    "sessions": 1,
    "tokens": { "input": 41147, "output": 48, "total": 67435 },
    "remote": {
      "energy": { "total": { "min": 0.0011359441592407944, "max": 0.0018706247328983932 }, "unit": "kWh" },
      "gwp": { "total": { "min": 0.0005765890000295527, "max": 0.0008590002125435337 }, "unit": "kgCO2eq" },
      ...
    }
  },
  ...
}
```

To watch sessions and events live, open the debug console with
`afoot console`:

![The afoot debug console timeline for one Claude Code session, with model calls, shell commands and energy samples](docs/assets/console.png)

The screenshot shows one Claude Code session: its model calls, shell
commands and CodeCarbon energy samples on one timeline, with one model call
open on the right.

For more, see the [quickstart](docs/get-started/quickstart.md) and the
[CLI reference](docs/reference/cli.md).

## Related

- [CodeCarbon desktop app](https://github.com/mlco2/codecarbon-gui): if you
  would rather not use a terminal, it can install and run `afoot` for you from
  its Agents tab.
- [CodeCarbon](https://github.com/mlco2/codecarbon) and its
  [documentation](https://docs.codecarbon.io/): the library behind the local
  energy measurement.
- [EcoLogits](https://ecologits.ai/latest/): the library behind the remote
  energy and emission estimates.
- [CodeCarbon blog](https://codecarbon.io/blog/): posts from the CodeCarbon
  team.

## Documentation

Read the [Agentic Footprint documentation](https://mlco2.github.io/agentic-footprint/). Build them
locally with `scripts/docs.sh build` or `scripts/docs.sh serve`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). `make help` lists the maintenance
targets; `make check` runs the standard local validation (lint, tests,
repository hygiene).

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
