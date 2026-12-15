# Known limitations

Agentic Footprint is in beta. Commands and stored data can still change
between versions; the JSON documents for other programs follow the
[versioning rule](machine-readable-output.md#versioning). This page lists
what `afoot` does not do yet.

## Impacts are modelled, not measured

The impact figures for model calls (energy, greenhouse gas emissions, water,
abiotic resource depletion, primary energy) are estimates of remote
inference from EcoLogits. Each is a range with a minimum and a maximum. `afoot`
does not measure them.

Local machine energy is measured by sampling, then attributed to sessions
and actions; see [energy attribution](../contributing/architecture/energy-attribution.md).
`afoot summary` carries the remote estimates only.

## Unknown models have no impact figure

A model the estimator does not know gets no impact estimate. Its calls are
stored with the status `unknown_model`:

- their tokens are counted in every total;
- their impacts are in no sum, so a total that includes such calls is a lower
  bound;
- `afoot summary` reports how many under `unestimated_by_reason` and names the
  models under `models_not_estimated`.

A call can also be `pending` for a short time, until the estimator has
processed it. When no estimator is available (`afoot watch --no-sidecars`, or no
managed Python runtime), calls stay `pending`.

## Models outside the EcoLogits registry

When the EcoLogits registry does not know a model, the estimator can try
one more source before it reports `unknown_model`. This lookup is off by
default. It runs only when `AFOOT_HF_LOOKUP` is `1` or `true`, and only when
both of these are true:

- the model id has the form of a Hugging Face repo id, `org/name`. Ids with
  a router suffix, such as `org/name:free`, are not looked up;
- the provider is one that EcoLogits has data-centre figures for. Calls
  through other routes, such as `ollama` or `openrouter`, are not looked up,
  because `afoot` cannot tell which data centre ran them.

The estimator then makes two requests to `huggingface.co`:
`/api/models/<id>` for the parameter count the Hub publishes
(`safetensors.total`), and `<id>/resolve/main/config.json`, which Hugging
Face can redirect to its CDN. It gives those numbers to the EcoLogits impact
model.

- **Turning it on makes outbound requests.** Every `org/name` model id that
  your agents call and that EcoLogits does not know is sent to
  `huggingface.co`. This can include the names of private or internal
  fine-tunes. The requests carry a `User-Agent: agentic-footprint` header and
  no token, so they are anonymous apart from your IP address. The estimator
  makes them once per model each time it starts. One lookup stops after
  20 seconds, and a response larger than 1 MB is refused.
- **How to turn it on.** Set the variable in the environment of the process
  that runs the estimator, for example `AFOOT_HF_LOOKUP=1 afoot watch`.
  `afoot` has no command yet to set it for the background service. The
  launchd and systemd files that `afoot service` writes set only
  `AFOOT_STATE_DIR`, and these docs do not yet describe how to add a variable
  to them. Until they do, run `afoot watch` in the foreground with the
  variable set.
- **Earlier calls need a replay.** Calls stored as `unknown_model` while the
  lookup was off are not asked again when you turn it on. To estimate them,
  run `AFOOT_HF_LOOKUP=1 afoot replay`, which deletes the stored estimates
  and computes them again from the raw events.
- **The figures are marked.** The stored estimate has
  `methodology.parameters_source: "huggingface_hub_params"`, `hf_repo` and the
  `parameters` used. `afoot summary` counts these calls under
  `estimated_by_parameters_source`.
- **Latency is modelled.** EcoLogits has no deployment data (tokens per
  second) for these models, so the generation latency comes from its
  regression on the active parameter count. A request latency that the agent
  reports only caps that value.
- **Mixture-of-experts models get a wide range.** The Hub gives the total
  parameter count, not the active one. When `config.json` declares experts,
  the active count is a range: at least the routed share of all weights
  (experts per token divided by experts, times the total) and at most the
  total. When it declares experts but not how many are routed per token,
  the model stays `unknown_model`.
- **Quantized repos are not supported.** GPTQ, AWQ and similar repos store
  packed weights, so their published parameter count is too low. A repo with
  packed tensor types (`I32`, `U8`, `I8`) stays `unknown_model`.
- **Some failures are tried again on the next start.** A network error, a
  timeout or a gated repo (which needs a token) leaves the call
  `unknown_model`, and the next start of the estimator asks again. An answer
  that will not change (no or implausible parameter count, quantized
  weights, an unreadable `config.json`) is kept until the EcoLogits version
  changes. The estimator does not ask about a model twice while it runs.
- The repo id is used as written. `afoot` does not check that the repo is the
  model that the provider served.

## Without `uv`, the Python runtime can fail to build

The managed Python runtime needs Python 3.12. With [uv](https://docs.astral.sh/uv/getting-started/installation/)
on `PATH`, `afoot python setup` gets the right Python itself. Without it,
`afoot` 0.1.1 falls back to `python3.12` and then to any `python3`, without
checking the version. On a Mac with only the Python 3.9 that Apple's
developer tools provide, the setup then fails with:

```text
ERROR: No matching distribution found for ecologits==0.12.0
```

`afoot status` still reports that Python as able to build the runtime, so the
CodeCarbon app offers *Set up estimates* instead of its link to uv.

To fix it, install uv, then build the runtime and restart the receiver, which
looks for the estimator only when it starts:

```sh
afoot python setup
afoot service start
```

Without the restart, calls stay `pending`. The same restart is needed whenever
`afoot python setup` runs after the service was installed.

## The background service differs per platform

`afoot service` uses launchd on macOS, a systemd user session on Linux and a
Task Scheduler logon task on Windows. On Linux without a systemd user
session the service is unavailable, and `afoot watch` runs in the foreground.

The Windows task is new and has not yet been verified on a standard
(non-administrator) account. A console window may appear briefly at logon
before `afoot watch` gives it up. Task Scheduler stops the task by terminating
the process, without the orderly shutdown the other platforms get. The
service writes to `logs\watch.log` in the state directory, which is not
rotated.

## `afoot console` is macOS and Linux only

`afoot console` needs a Unix socket, so it does not exist on Windows; stop the
task and run `afoot watch --debug` there for the debug console.

A state directory whose path is too long for a Unix socket (about 100 bytes)
gets no console socket. The collector works; `afoot console` cannot attach to
it.

## History is kept without limit

`afoot` keeps every recorded event, and the spool files they came from. There is
no retention, archive or compaction yet. `afoot status` reports what they take
under `storage`; [Uninstall](../get-started/uninstall.md#4-keep-or-remove-the-data)
says which files hold the history.

## `receiving` in `afoot status` covers the last 24 hours

`afoot status` reads the store, not the running collector: an agent is
`receiving` when it has a stored event in the last 24 hours. An agent that
stopped sending within that time is still reported as `receiving`. The
running collector reports what it has received since it started, in the
debug console and on `GET /debug/status`.

## Results lag by up to a minute

`afoot watch` writes to the store once a minute. `afoot summary`, `afoot report`, the
status line and the debug console can be that far behind a live session; see
[why writes are batched](../contributing/architecture/rebuild-architecture.md#why-writes-are-batched).

## Supported agents

The default build configures Claude Code, Codex,
[OpenCode](../agents/opencode.md) and [Pi](../agents/pi.md).

- **Local process-tree attribution (L2):** only Claude Code currently emits
  session root PIDs for CPU-weighted local attribution. Codex, OpenCode, and Pi
  record remote inference and action spans, and fall back to wall-clock/baseline
  local attribution.
- **Pi compaction:** Pi's context compaction and branch summaries call the model
  directly, without the `message_end` event the collector listens to, so their
  tokens are not collected. Pi sessions that compact are undercounted.
