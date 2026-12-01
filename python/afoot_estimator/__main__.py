#!/usr/bin/env python3
"""`afoot_estimator` sidecar: wraps `ecologits` (pinned in
`python/manifest.toml`) to estimate the environmental impact of remote LLM
calls, and to expose electricity-mix factors used elsewhere in the join
pipeline.

Newline-delimited JSON over stdin/stdout, one request per line, one
response per line (`afoot-sidecar::Sidecar` framing). Three ops:

  {"op":"estimate","provider":P,"model_name":M,"output_token_count":N,
   "electricity_mix_zone":Z,"request_latency":L}
    -> {"status":"ok","impacts":{...},"warnings":[...],
        "methodology":{"ecologits_version":V,"source":"bundled"}}
    -> {"status":"unknown_model"}   (ecologits.ModelNotRegisteredError)
    -> {"status":"unknown_model","detail":D}  (registry miss, Hub lookup failed)
  A registry miss for a Hugging Face repo id (`org/name`) served by a
  provider ecologits has datacenter figures for is retried from the
  parameter count the repo publishes on huggingface.co (see
  `_hub_parameters`); that estimate adds `methodology.parameters_source:
  "huggingface_hub_params"`, `hf_repo` and `parameters`.
  The lookup is off unless `AFOOT_HF_LOOKUP` is `1` or `true`. A failed
  lookup's `unknown_model` carries a `methodology.ecologits_version` the
  `version` op never reports, so the control plane asks again on its next
  start instead of keeping the failure as final.
    -> {"status":"missing_zone"}    (ecologits.ZoneNotRegisteredError)
  `request_latency` (seconds) is optional; when omitted, `None` is passed
  straight through to `ecologits.tracers.utils.llm_impacts`, which maps it
  to `math.inf` internally (its own token-driven generation-latency
  estimate, the methodology's native path) — and the response carries
  `"latency_missing": true`.

  {"op":"version"}
    -> {"status":"ok","methodology":{"ecologits_version":V,"source":"bundled"}}
  The control plane asks once per estimator process, to re-ask
  `unknown_model`/`missing_zone` verdicts given under another version.

  {"op":"zone_factors","zone":Z}
    -> {"status":"ok","zone":Z,"gwp_kg_per_kwh":{min,max},"adpe":{...},
        "pe":{...},"wue":{...}}
    -> {"status":"missing_zone"}

Every response echoes the request's `"id"` (an unparseable line has none to
echo, so it's omitted). A per-request exception is caught and turned into
`{"status":"error","message":...}` rather than crashing the read loop —
the estimator must survive one bad request without taking the whole batch
down with it.
"""
import json
import os
import re
import sys
import time
import urllib.request

from ecologits import __version__ as ECOLOGITS_VERSION
from ecologits.electricity_mix_repository import electricity_mixes
from ecologits.impacts.llm import compute_llm_impacts
from ecologits.tracers.utils import PROVIDER_CONFIG_MAP, ImpactsOutput, llm_impacts
from ecologits.utils.range_value import RangeValue

# The repo-id rule of mlco2/agentic-footprint#6; anything else (router
# suffixes like `:free`, bare names) triggers no request.
_HF_REPO_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/(?!\.)[A-Za-z0-9._-]+")
# Config keys for the number of experts, and of experts routed per token.
_EXPERT_KEYS = ("num_experts", "num_local_experts", "n_routed_experts")
_ROUTED_KEYS = ("num_experts_per_tok", "experts_per_token")
# repo id -> (active, total) in billions, or the reason there is none.
_hub_cache: dict = {}
# A stored verdict under another methodology is re-asked on the next start.
_HUB_UNRESOLVED_VERSION = f"{ECOLOGITS_VERSION}+hf-unresolved"
_HUB_MAX_BYTES = 1_000_000
_HUB_DEADLINE_S = 20.0
# 10 trillion: above any published model, below a corrupt or hostile value.
_MAX_PARAMETERS = 10**13
# Packed GPTQ/AWQ/bitsandbytes tensors: `safetensors.total` undercounts them.
_PACKED_DTYPES = {"I32", "U8", "I8"}


class _Unresolved(str):
    """A lookup that failed in transport, not in what the Hub answered."""


def _range(lo: float, hi: float) -> dict:
    return {"min": lo, "max": hi}


def _value_range(value) -> dict:
    """`value` is either a plain float/int or an ecologits `RangeValue`
    (has `.min`/`.max`); either way, normalize to `{"min", "max"}`."""
    if hasattr(value, "min") and hasattr(value, "max"):
        return _range(value.min, value.max)
    return _range(value, value)


def _criterion(total_impact, usage_impact=None, embodied_impact=None) -> dict:
    crit = {"unit": total_impact.unit, "total": _value_range(total_impact.value)}
    if usage_impact is not None:
        crit["usage"] = _value_range(usage_impact.value)
    if embodied_impact is not None:
        crit["embodied"] = _value_range(embodied_impact.value)
    return crit


# The criteria of a response's `impacts` object, in wire order:
#
#   (name on the wire, ecologits attribute, does it have an embodied part?)
#
# The names differ in exactly one place: ecologits calls the water criterion
# `wcf`, while the schema (and Task 12's join) calls it `water`. `energy`
# and `water` are usage-only in ecologits' methodology — asking for an
# embodied part of either would raise, not return zero.
_CRITERIA = (
    ("energy", "energy", False),
    ("gwp", "gwp", True),
    ("adpe", "adpe", True),
    ("pe", "pe", True),
    ("water", "wcf", False),
)


def _impacts_to_json(impacts) -> dict:
    usage = impacts.usage
    embodied = impacts.embodied
    return {
        name: _criterion(
            getattr(impacts, attr),
            getattr(usage, attr) if usage else None,
            getattr(embodied, attr) if embodied and has_embodied else None,
        )
        for name, attr, has_embodied in _CRITERIA
    }


def _hub_json(url: str, deadline: float):
    """GET `url` as JSON, anonymously (no token is ever sent), by `deadline`
    (a `time.monotonic()` instant) and at most `_HUB_MAX_BYTES` long."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("huggingface.co lookup deadline passed")
    request = urllib.request.Request(url, headers={"User-Agent": "agentic-footprint"})
    with urllib.request.urlopen(request, timeout=remaining) as response:
        body = response.read(_HUB_MAX_BYTES + 1)
    if len(body) > _HUB_MAX_BYTES:
        raise ValueError(f"response larger than {_HUB_MAX_BYTES} bytes")
    return json.loads(body)


def _count(value) -> bool:
    return type(value) is int and 0 < value <= _MAX_PARAMETERS


def _hub_parameters(repo: str):
    """`(active, total)` in billions for `repo`, or the reason why not: a
    `_Unresolved` reason for a network failure (worth asking again next
    start), a plain string for an answer that will not change.

    Total is the safetensors parameter count the Hub publishes. A config that
    declares experts makes active a range: at least the routed share of all
    weights (k/E of total; shared weights are always active, though a
    multimodal repo whose vision tower is idle for text can fall below it),
    at most the total."""
    deadline = time.monotonic() + _HUB_DEADLINE_S
    try:
        info = _hub_json(f"https://huggingface.co/api/models/{repo}", deadline)
    except Exception as exc:  # noqa: BLE001 - any transport failure leaves the model unestimated
        return _Unresolved(f"huggingface.co lookup for {repo} failed: {exc}")
    safetensors = info.get("safetensors") if isinstance(info, dict) else None
    safetensors = safetensors if isinstance(safetensors, dict) else {}
    count = safetensors.get("total")
    if not _count(count):
        return f"no plausible safetensors parameter count for {repo} on huggingface.co: {count!r}"
    dtypes = safetensors.get("parameters")
    if isinstance(dtypes, dict) and set(dtypes) & _PACKED_DTYPES:
        return f"{repo} stores quantized (packed) weights, so its parameter count is too low"
    total = count / 1e9
    try:
        config = _hub_json(f"https://huggingface.co/{repo}/resolve/main/config.json", deadline)
    except Exception as exc:  # noqa: BLE001 - any transport failure leaves the model unestimated
        return _Unresolved(f"huggingface.co lookup for {repo} failed: {exc}")
    if isinstance(config, dict) and "text_config" in config:
        config = config["text_config"]
    if not isinstance(config, dict):
        return f"{repo} has an unreadable config.json"
    experts = next((config[k] for k in _EXPERT_KEYS if config.get(k) is not None), None)
    if experts is None or (type(experts) is int and experts <= 1):
        return total, total
    routed = next((config[k] for k in _ROUTED_KEYS if config.get(k) is not None), None)
    if routed is None:
        return f"{repo} declares {experts!r} experts but not how many are routed per token"
    if not (type(experts) is int and type(routed) is int and 1 <= routed <= experts):
        return f"{repo} declares {experts!r} experts with {routed!r} routed per token"
    return RangeValue(min=total * routed / experts, max=total), total


def _estimate_from_hub(req: dict):
    """The estimate response from Hub parameters, an `unknown_model` one
    with the reason, or `None` when no lookup applies."""
    repo = req.get("model_name") or ""
    provider = req.get("provider")
    if (
        os.environ.get("AFOOT_HF_LOOKUP", "").lower() not in ("1", "true")
        or provider not in PROVIDER_CONFIG_MAP
        or not _HF_REPO_ID.fullmatch(repo)
    ):
        return None
    if repo not in _hub_cache:
        _hub_cache[repo] = _hub_parameters(repo)
    found = _hub_cache[repo]
    if isinstance(found, str):
        return {
            "status": "unknown_model",
            "detail": found,
            "methodology": {
                "ecologits_version": _HUB_UNRESOLVED_VERSION
                if isinstance(found, _Unresolved)
                else ECOLOGITS_VERSION,
                "source": "bundled",
            },
        }
    active, total = found

    config = PROVIDER_CONFIG_MAP[provider]
    mix = electricity_mixes.find_electricity_mix(
        zone=req.get("electricity_mix_zone") or config.datacenter_location
    )
    if mix is None:
        return {"status": "missing_zone"}
    impacts = compute_llm_impacts(
        model_active_parameter_count=active,
        model_total_parameter_count=total,
        output_token_count=req.get("output_token_count"),
        request_latency=req.get("request_latency"),
        if_electricity_mix_adpe=mix.adpe,
        if_electricity_mix_pe=mix.pe,
        if_electricity_mix_gwp=mix.gwp,
        if_electricity_mix_wue=mix.wue,
        datacenter_pue=config.datacenter_pue,
        datacenter_wue=config.datacenter_wue,
    )
    impacts = ImpactsOutput.model_validate(impacts.model_dump())
    for warning in mix.warnings:
        impacts.add_warning(warning)
    return {
        "status": "ok",
        "impacts": _impacts_to_json(impacts),
        "warnings": [str(w) for w in (impacts.warnings or [])],
        "methodology": {
            "ecologits_version": ECOLOGITS_VERSION,
            "source": "bundled",
            "parameters_source": "huggingface_hub_params",
            "hf_repo": repo,
            "parameters": {"active": _value_range(active), "total": _value_range(total)},
        },
    }


def handle_estimate(req: dict) -> dict:
    latency = req.get("request_latency")
    latency_missing = latency is None

    impacts = llm_impacts(
        provider=req.get("provider"),
        model_name=req.get("model_name"),
        output_token_count=req.get("output_token_count"),
        request_latency=latency,
        electricity_mix_zone=req.get("electricity_mix_zone"),
    )

    if impacts.has_errors:
        codes = {e.code for e in impacts.errors}
        if "model-not-registered" in codes:
            resp = _estimate_from_hub(req) or {"status": "unknown_model"}
            if resp["status"] != "ok":
                return resp
        elif "zone-not-registered" in codes:
            return {"status": "missing_zone"}
        else:
            return {"status": "error", "message": "; ".join(str(e) for e in impacts.errors)}
    else:
        resp = {
            "status": "ok",
            "impacts": _impacts_to_json(impacts),
            "warnings": [str(w) for w in (impacts.warnings or [])],
            "methodology": {"ecologits_version": ECOLOGITS_VERSION, "source": "bundled"},
        }
    if latency_missing:
        resp["latency_missing"] = True
    return resp


def handle_zone_factors(req: dict) -> dict:
    zone = req.get("zone")
    mix = electricity_mixes.find_electricity_mix(zone)
    if mix is None:
        return {"status": "missing_zone"}
    return {
        "status": "ok",
        "zone": mix.zone,
        "gwp_kg_per_kwh": _range(mix.gwp, mix.gwp),
        "adpe": _range(mix.adpe, mix.adpe),
        "pe": _range(mix.pe, mix.pe),
        "wue": _range(mix.wue, mix.wue),
    }


def handle_version(_req: dict) -> dict:
    return {
        "status": "ok",
        "methodology": {"ecologits_version": ECOLOGITS_VERSION, "source": "bundled"},
    }


def handle_request(req: dict) -> dict:
    op = req.get("op")
    if op == "version":
        return handle_version(req)
    if op == "estimate":
        return handle_estimate(req)
    if op == "zone_factors":
        return handle_zone_factors(req)
    return {"status": "error", "message": f"unknown op: {op!r}"}


def main() -> None:
    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line:
            continue

        try:
            req = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            print(json.dumps({"status": "error", "message": f"invalid json: {exc}"}), flush=True)
            continue

        req_id = req.get("id") if isinstance(req, dict) else None
        try:
            if not isinstance(req, dict):
                resp = {"status": "error", "message": "request must be a JSON object"}
            else:
                resp = handle_request(req)
        except Exception as exc:  # noqa: BLE001 - a bad request must never crash the loop
            resp = {"status": "error", "message": str(exc)}

        resp["id"] = req_id
        print(json.dumps(resp), flush=True)


if __name__ == "__main__":
    main()
