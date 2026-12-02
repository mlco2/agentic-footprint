# Quickstart

This tutorial installs Agentic Footprint, connects a supported coding agent,
and opens the local debug console.

## Before you start

This tutorial builds `afoot` from a source checkout. To install the signed release
binary instead, which needs no Rust or Node.js, use the copy-paste command in
[Install and configure](installation.md#curl-ready-inputs), then continue at step 2.

!!! info "Prerequisites for building from source"
    - `git`
    - Rust, via [rustup](https://rustup.rs) (the repository pins its own toolchain, downloaded automatically on first build)
    - Node.js 22 with `npm`, to build the debug console (`install.sh` runs this automatically on macOS and Linux; on Windows source builds, run `npm --prefix console ci && npm --prefix console run build` before `.\install.ps1` if you want the debug UI instead of the placeholder page)
    - `jq` on macOS and Linux, if you use Claude Code: its hook collector needs it (Windows uses the built-in `afoot hook` and needs no `jq`)
    - [uv](https://docs.astral.sh/uv/getting-started/installation/), which creates the managed Python runtime and fetches Python automatically. Install it: without `uv`, `afoot` 0.1.1 can pick a Python older than 3.12 and fail to build the runtime (see [Known limitations](../reference/known-limitations.md#without-uv-the-python-runtime-can-fail-to-build))

## 1. Install from a checkout

=== "macOS / Linux"

    ```sh
    git clone https://github.com/mlco2/agentic-footprint.git
    cd agentic-footprint
    ./install.sh --yes
    ```

    `afoot` is installed to `~/.local/bin`. If the installer says that directory
    is not on your `PATH`, add it, then open a new terminal:

    ```sh
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc   # or ~/.bashrc
    ```

    The installer builds `afoot`, provisions the managed CodeCarbon and EcoLogits
    runtime, starts the per-user receiver, and configures detected Claude Code,
    Codex, OpenCode, and Pi installations. `--yes` also installs a background
    service (launchd on macOS, a systemd user unit on Linux) and edits
    `~/.claude/settings.json` and `~/.codex/config.toml`. If you only want the
    binary, run `./install.sh --no-setup`.

    In a container, or on Linux without a systemd user session, `afoot setup`
    cannot install the service. In that case, start `afoot watch` in another
    terminal first. It runs the receiver in the foreground.

=== "Windows 11"

    ```powershell
    git clone https://github.com/mlco2/agentic-footprint.git
    cd agentic-footprint
    .\install.ps1 -Yes
    ```

    The installer adds `afoot` to your user `PATH` (open a new terminal) and
    registers a scheduled task that starts the receiver when you log on. If
    the task cannot be registered, run `afoot watch` in a PowerShell window you
    keep open, then `afoot setup --yes` in another.

## 2. Verify the receiver

```sh
afoot setup --check
afoot doctor
```

`afoot doctor` checks the receiver, the managed CodeCarbon/EcoLogits runtime, and
whether running agents predate their telemetry configuration, and prints the
fix for each issue. `afoot service status` checks the installed per-user service.

!!! tip "Removing `afoot` later"
    See [Uninstall](uninstall.md) for per-platform removal steps and how to keep or delete recorded history.

## 3. Run an agent session

Start a new Claude Code, Codex, OpenCode, or Pi session after setup. An agent
that was already running keeps its old configuration, so restart it. Agentic
Footprint records usage facts and action spans while the receiver is running.

Give the agent a small task, such as explaining a file. Then wait about a
minute: `afoot` writes to its store once a minute, so results trail a live
session.

## 4. Inspect the result

```sh
afoot report
```

`afoot report` prints one JSON document with a top-level `sessions` array.
It also prints three summary lines on stderr. For a readable table, run
`afoot report --format text`.

!!! tip "Nothing shows up?"
    - Run `afoot doctor`. It names the agent whose data is missing and prints the fix.
    - Restart the agent if it was running before `afoot setup`.
    - Run `afoot service status` to check that the receiver is running.
    - If `afoot` is not found, add `~/.local/bin` to your `PATH` and open a new terminal.

For a live diagnostic view:

- with a macOS/Linux background receiver, run `afoot console`: it attaches to
  the receiver that is already running and stops when you press Ctrl-C;
- with a foreground receiver, start it as `afoot watch --debug` instead.

Open `http://127.0.0.1:9414/` in a browser. See
[Open the debug console](../guides/debug-console.md).

For totals over a day, a week or a month as JSON, run `afoot summary`.

## Use it from the desktop app

If you would rather not use a terminal, the [CodeCarbon desktop app](https://github.com/mlco2/codecarbon-gui) can install and run `afoot` for you from its Agents tab.

## Next steps

- [Install and configure](installation.md)
- [Claude Code](../agents/claude-code.md) · [Codex](../agents/codex.md) · [OpenCode](../agents/opencode.md) · [Pi](../agents/pi.md)
- [Known limitations](../reference/known-limitations.md)
- [Energy attribution](../contributing/architecture/energy-attribution.md)
