# Agentic Footprint

<div class="afoot-hero" markdown>
**Agentic Footprint (`afoot`)** measures local machine energy and estimates remote inference impacts for coding-agent sessions. Everything runs on your machine, and your telemetry stays in a local SQLite store.

```sh
afoot setup                  # start the receiver and configure your agents
afoot report --format text   # per-session results, after you work with an agent
afoot summary --period 7d    # totals for the last 7 days as JSON
```

To install `afoot` first, follow the [Quickstart](get-started/quickstart.md) or [Install and configure](get-started/installation.md).
</div>

!!! info "Beta software"
    Signed release binaries are available on the [GitHub releases page](https://github.com/mlco2/agentic-footprint/releases), or you can build from source. Interfaces and stored schemas may change between releases.

## Explore the documentation

<div class="grid cards" markdown>

-   **Get Started**

    ---

    Install `afoot`, start the per-user background receiver, and record your first measured agent session.

    - [Quickstart](get-started/quickstart.md)
    - [Install and configure](get-started/installation.md)
    - [Uninstall](get-started/uninstall.md)

-   **Supported Agents**

    ---

    `afoot setup` detects installed agents and configures collection automatically.

    - [Claude Code](agents/claude-code.md) <span class="afoot-badge">OTLP</span><span class="afoot-badge">Hooks</span>
    - [Codex](agents/codex.md) <span class="afoot-badge">OTLP</span>
    - [OpenCode](agents/opencode.md) <span class="afoot-badge">Plugin</span>
    - [Pi](agents/pi.md) <span class="afoot-badge">Extension</span>

-   **Guides & Integration**

    ---

    Inspect live sessions in the local web UI, consume JSON outputs from other apps, or verify signed downloads.

    - [Debug console](guides/debug-console.md)
    - [Programmatic integration](guides/integrate.md)
    - [Verify releases](guides/verify-release.md)

-   **Reference**

    ---

    Command options, versioned JSON schemas, debug HTTP/SSE routes, and current constraints.

    - [CLI reference](reference/cli.md)
    - [Machine-readable output](reference/machine-readable-output.md)
    - [Known limitations](reference/known-limitations.md)

</div>

## What `afoot` reports

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/flow-dark.svg">
  <img src="assets/flow-light.svg" alt="Coding agents report to the local afoot receiver, which feeds a measured CodeCarbon branch and a modelled EcoLogits branch into separate output fields.">
</picture>

| Layer | Source | Output |
|---|---|---|
| **Token usage** | Native agent OTLP logs, plugins, or extensions | Exact counts (`input`, `output`, `thought`, `cache_read`, `cache_write`) |
| **Remote inference impact** | EcoLogits model over token counts | Min–max ranges (`energy`, `gwp`, `water`, `adpe`, `pe`); unestimated models are listed under `models_not_estimated` |
| **Local machine energy** | Shared CodeCarbon sampler + `psutil` | Measured joules attributed to sessions and tool spans (`afoot report`, `afoot console`) |

!!! tip "Integrating with another app?"
    Use `afoot status` and `afoot summary` rather than reading `state.db` directly. Both are read-only and emit versioned single-line JSON. See [Programmatic integration](guides/integrate.md).
