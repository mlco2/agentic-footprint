# Agentic Footprint

`afoot` measures the energy and carbon footprint of coding-agent sessions.

[![CI](https://github.com/mlco2/agentic-footprint/actions/workflows/ci.yml/badge.svg)](https://github.com/mlco2/agentic-footprint/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mlco2/agentic-footprint)](https://github.com/mlco2/agentic-footprint/releases/latest)
[![License: MIT](https://img.shields.io/github/license/mlco2/agentic-footprint)](LICENSE)
[![Docs](https://github.com/mlco2/agentic-footprint/actions/workflows/docs.yml/badge.svg)](https://mlco2.github.io/agentic-footprint/)

> **Beta software.** Interfaces, schemas and results may change between
> releases.

## What it measures

- **Local energy, measured.** A CodeCarbon sampler measures the machine's
  energy and attributes it to the agent's processes.
- **Agent actions, attributed.** Tool calls and shell commands are recorded
  as spans, so energy can be broken down by session, task and tool.
- **Remote inference, modeled.** Token counts per model call are turned into
  energy and emission estimates with EcoLogits.

Local measurements and remote estimates are reported in separate fields. Calls
without an estimate remain counted in token totals and are listed under
`models_not_estimated`. See
[energy attribution](docs/contributing/architecture/energy-attribution.md) and
the [known limitations](docs/reference/known-limitations.md).

## Supported agents

| Agent | How `afoot` collects | Guide |
|---|---|---|
| Claude Code | Native OpenTelemetry logs, plus hooks for actions | [Claude Code](docs/agents/claude-code.md) |
| Codex | Native OpenTelemetry logs | [Codex](docs/agents/codex.md) |
| OpenCode | A plugin `afoot setup` installs | [OpenCode](docs/agents/opencode.md) |
| Pi | An extension `afoot setup` installs | [Pi](docs/agents/pi.md) |

`afoot setup` detects which of these are installed and configures them.

## Install

Platforms: macOS (Apple silicon and Intel), Linux (x86-64), Windows 11
(x86-64).

Prerequisite: [uv](https://docs.astral.sh/uv/getting-started/installation/).
Install it first. Without it, `afoot` 0.1.1 can fail to build its Python
runtime. Rust 1.97 and Node.js 22 are needed only to build from source.

### macOS and Linux

1. Install uv.
2. Open the [latest release](https://github.com/mlco2/agentic-footprint/releases/latest).
   Pick the binary for your machine: `afoot-aarch64-apple-darwin`,
   `afoot-x86_64-apple-darwin` or `afoot-x86_64-unknown-linux-gnu`.
3. Copy its SHA-256 from the release's `SHA256SUMS` file.
4. Run the installer with that URL and checksum:

   ```sh
   curl -LsSf https://raw.githubusercontent.com/mlco2/agentic-footprint/main/install.sh | \
     AFOOT_BINARY_URL=https://github.com/mlco2/agentic-footprint/releases/download/vX.Y.Z/afoot-<target> \
     AFOOT_BINARY_SHA256=<sha256> \
     sh -s -- --yes
   ```

5. If the installer says `~/.local/bin` is not on your `PATH`, add it and open
   a new terminal.

### Windows 11

1. Install uv.
2. Open the [latest release](https://github.com/mlco2/agentic-footprint/releases/latest)
   and copy the SHA-256 of `afoot-x86_64-pc-windows-msvc.exe` from `SHA256SUMS`.
3. Clone this repository to get the installer, then run it in PowerShell:

   ```powershell
   git clone https://github.com/mlco2/agentic-footprint.git
   cd agentic-footprint
   $env:AFOOT_BINARY_URL = 'https://github.com/mlco2/agentic-footprint/releases/download/vX.Y.Z/afoot-x86_64-pc-windows-msvc.exe'
   $env:AFOOT_BINARY_SHA256 = '<sha256>'
   .\install.ps1 -Yes
   ```

4. Open a new terminal so the updated `PATH` applies.

Replace `vX.Y.Z` with the release tag. To check signatures, see
[Verify a release](docs/guides/verify-release.md). To build from source, see
the [quickstart](docs/get-started/quickstart.md). To remove `afoot`, see
[Uninstall](docs/get-started/uninstall.md).

## Quickstart

```sh
afoot setup          # start the receiver and configure the agents you have
afoot doctor         # check that data can arrive
# run Claude Code, Codex, OpenCode or Pi as usual
afoot report         # per-session results
afoot summary --period 7d   # totals as JSON
```

See the [quickstart](docs/get-started/quickstart.md) and the
[CLI reference](docs/reference/cli.md).

## Desktop app

The [CodeCarbon desktop app](https://github.com/mlco2/codecarbon-gui) installs and runs `afoot` from its Agents tab.

## Documentation

Read the docs at <https://mlco2.github.io/agentic-footprint/>. Build them
locally with `scripts/docs.sh build` or `scripts/docs.sh serve`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). `make help` lists the maintenance
targets; `make check` runs the standard local validation (lint, tests,
repository hygiene).

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
