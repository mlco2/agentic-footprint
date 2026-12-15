"""Hugging Face parameter fallback in `afoot_estimator`: a model the ecologits
registry does not know is estimated from the parameter count its Hub repo
publishes (mlco2/agentic-footprint#6).

The estimator module is imported in-process so the Hub can be stubbed: these
tests make no network request.
"""
import importlib.util
import os
import urllib.error
from pathlib import Path

import pytest

if os.environ.get("AFOOT_REQUIRE_ECOLOGITS") == "1":
    import ecologits  # noqa: F401
else:
    pytest.importorskip("ecologits")

MAIN = Path(__file__).resolve().parents[1] / "afoot_estimator" / "__main__.py"


@pytest.fixture
def estimator(monkeypatch):
    spec = importlib.util.spec_from_file_location("afoot_estimator_under_test", MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("AFOOT_HF_LOOKUP", "1")
    return module


def stub_hub(monkeypatch, module, responses):
    """Serve `responses[url]` (a dict, or an exception to raise) and record
    every requested URL."""
    requested = []

    def fake_get_json(url, deadline=None):
        requested.append(url)
        answer = responses[url]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(module, "_hub_json", fake_get_json)
    return requested


API = "https://huggingface.co/api/models/{}"
CONFIG = "https://huggingface.co/{}/resolve/main/config.json"


def estimate(module, model_name, provider="huggingface_hub"):
    return module.handle_request(
        {
            "op": "estimate",
            "provider": provider,
            "model_name": model_name,
            "output_token_count": 500,
            "electricity_mix_zone": "WOR",
            "request_latency": 2.0,
        }
    )


def test_unknown_dense_model_is_estimated_from_hub_parameters(estimator, monkeypatch):
    repo = "acme/dense-27b"
    stub_hub(
        monkeypatch,
        estimator,
        {
            API.format(repo): {"id": repo, "safetensors": {"total": 27_000_000_000}},
            CONFIG.format(repo): {"model_type": "qwen3"},
        },
    )

    resp = estimate(estimator, repo)

    assert resp["status"] == "ok"
    assert resp["methodology"]["source"] == "bundled"
    assert resp["methodology"]["parameters_source"] == "huggingface_hub_params"
    assert resp["methodology"]["hf_repo"] == repo
    # Billions, not a raw count.
    assert resp["methodology"]["parameters"] == {
        "active": {"min": 27.0, "max": 27.0},
        "total": {"min": 27.0, "max": 27.0},
    }
    for key in ("energy", "gwp", "adpe", "pe", "water"):
        assert resp["impacts"][key]["total"]["min"] > 0


def test_network_failure_keeps_the_model_not_estimated(estimator, monkeypatch):
    repo = "acme/unreachable-7b"
    stub_hub(monkeypatch, estimator, {API.format(repo): urllib.error.URLError("offline")})

    resp = estimate(estimator, repo)

    assert resp["status"] == "unknown_model"
    assert "offline" in resp["detail"]
    # The control plane stores a verdict under `ecologits-<version>` and
    # re-asks one whose version differs from the `version` op's: a failed
    # lookup must not be kept as final.
    assert resp["methodology"]["ecologits_version"] != estimator.handle_version({})["methodology"]["ecologits_version"]


def test_moe_model_gets_an_active_range_from_its_expert_counts(estimator, monkeypatch):
    repo = "acme/moe-30b-a3b"
    stub_hub(
        monkeypatch,
        estimator,
        {
            API.format(repo): {"safetensors": {"total": 30_000_000_000}},
            CONFIG.format(repo): {"num_experts": 128, "num_experts_per_tok": 8},
        },
    )

    resp = estimate(estimator, repo)

    assert resp["status"] == "ok"
    # Active is at least the routed share of all weights (8/128 of 30B) and
    # at most the total; no single active count is invented.
    assert resp["methodology"]["parameters"] == {
        "active": {"min": 1.875, "max": 30.0},
        "total": {"min": 30.0, "max": 30.0},
    }
    energy = resp["impacts"]["energy"]["total"]
    assert energy["min"] < energy["max"]


def test_moe_model_without_a_routed_expert_count_is_not_estimated(estimator, monkeypatch):
    repo = "acme/moe-unclear"
    stub_hub(
        monkeypatch,
        estimator,
        {
            API.format(repo): {"safetensors": {"total": 30_000_000_000}},
            CONFIG.format(repo): {"num_local_experts": 8},
        },
    )

    resp = estimate(estimator, repo)

    assert resp["status"] == "unknown_model"
    assert "experts" in resp["detail"]


def test_a_second_request_for_the_same_model_uses_the_cache(estimator, monkeypatch):
    repo = "acme/dense-7b"
    requested = stub_hub(
        monkeypatch,
        estimator,
        {
            API.format(repo): {"safetensors": {"total": 7_000_000_000}},
            CONFIG.format(repo): {},
        },
    )

    first = estimate(estimator, repo)
    count = len(requested)
    second = estimate(estimator, repo)

    assert first["status"] == second["status"] == "ok"
    assert count > 0
    assert len(requested) == count


def test_a_failed_lookup_is_cached_too(estimator, monkeypatch):
    repo = "acme/missing"
    requested = stub_hub(monkeypatch, estimator, {API.format(repo): urllib.error.URLError("404")})

    estimate(estimator, repo)
    estimate(estimator, repo)

    assert requested == [API.format(repo)]


@pytest.mark.parametrize(
    "model_name, provider",
    [
        ("not-a-repo-id", "huggingface_hub"),
        ("z-ai/glm-4.5-air:free", "huggingface_hub"),
        ("acme/dense-7b", "ollama"),
    ],
)
def test_no_lookup_for_ids_or_providers_it_cannot_attribute(estimator, monkeypatch, model_name, provider):
    requested = stub_hub(monkeypatch, estimator, {})

    resp = estimate(estimator, model_name, provider=provider)

    assert resp == {"status": "unknown_model"}
    assert requested == []


def test_a_failed_lookup_is_retried_by_a_fresh_estimator(estimator, monkeypatch):
    repo = "acme/flaky-7b"
    stub_hub(monkeypatch, estimator, {API.format(repo): urllib.error.URLError("offline")})
    assert estimate(estimator, repo)["status"] == "unknown_model"

    estimator._hub_cache.clear()  # what a restarted estimator starts with
    requested = stub_hub(
        monkeypatch,
        estimator,
        {API.format(repo): {"safetensors": {"total": 7_000_000_000}}, CONFIG.format(repo): {}},
    )

    assert estimate(estimator, repo)["status"] == "ok"
    assert requested == [API.format(repo), CONFIG.format(repo)]


@pytest.mark.parametrize("value", [None, "", "0", "false", "yes"])
def test_lookup_is_off_unless_turned_on(estimator, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("AFOOT_HF_LOOKUP")
    else:
        monkeypatch.setenv("AFOOT_HF_LOOKUP", value)
    requested = stub_hub(monkeypatch, estimator, {})

    resp = estimate(estimator, "acme/dense-7b")

    assert resp == {"status": "unknown_model"}
    assert requested == []


@pytest.mark.parametrize("value", ["1", "true", "TRUE"])
def test_turning_lookup_on_performs_it(estimator, monkeypatch, value):
    monkeypatch.setenv("AFOOT_HF_LOOKUP", value)
    repo = "acme/dense-7b"
    requested = stub_hub(
        monkeypatch,
        estimator,
        {API.format(repo): {"safetensors": {"total": 7_000_000_000}}, CONFIG.format(repo): {}},
    )

    assert estimate(estimator, repo)["status"] == "ok"
    assert requested == [API.format(repo), CONFIG.format(repo)]


def plain_version(module):
    return module.handle_version({})["methodology"]["ecologits_version"]


@pytest.mark.parametrize(
    "total", [True, 0, -7_000_000_000, 7e9, float("nan"), float("inf"), 10**13 + 1, "7000000000"]
)
def test_an_implausible_parameter_count_is_refused_and_cached(estimator, monkeypatch, total):
    repo = "acme/odd-count"
    requested = stub_hub(monkeypatch, estimator, {API.format(repo): {"safetensors": {"total": total}}, CONFIG.format(repo): {}})

    first = estimate(estimator, repo)
    count = len(requested)
    estimate(estimator, repo)

    assert first["status"] == "unknown_model"
    assert first["methodology"]["ecologits_version"] == plain_version(estimator)
    assert len(requested) == count


def test_a_quantized_repo_is_refused(estimator, monkeypatch):
    repo = "acme/model-gptq-4bit"
    stub_hub(
        monkeypatch,
        estimator,
        {
            API.format(repo): {"safetensors": {"total": 1_500_000_000, "parameters": {"I32": 1_000_000_000, "F16": 500_000_000}}},
            CONFIG.format(repo): {},
        },
    )

    resp = estimate(estimator, repo)

    assert resp["status"] == "unknown_model"
    assert "quantized" in resp["detail"]
    assert resp["methodology"]["ecologits_version"] == plain_version(estimator)


@pytest.mark.parametrize(
    "config",
    [
        ["not", "a", "dict"],
        {"num_experts": "128", "num_experts_per_tok": 8},
        {"num_experts": 128, "num_experts_per_tok": "8"},
        {"num_experts": 8, "num_experts_per_tok": 16},
        {"num_experts": 8.0, "num_experts_per_tok": 2},
        {"num_experts": True, "num_experts_per_tok": 1},
        {"text_config": "oops"},
    ],
)
def test_a_malformed_config_is_a_cached_reason_not_an_error(estimator, monkeypatch, config):
    repo = "acme/odd-config"
    requested = stub_hub(
        monkeypatch,
        estimator,
        {API.format(repo): {"safetensors": {"total": 30_000_000_000}}, CONFIG.format(repo): config},
    )

    first = estimate(estimator, repo)
    estimate(estimator, repo)

    assert first["status"] == "unknown_model"
    assert first["methodology"]["ecologits_version"] == plain_version(estimator)
    assert requested == [API.format(repo), CONFIG.format(repo)]


def test_a_moe_without_routed_count_is_not_re_asked_every_start(estimator, monkeypatch):
    repo = "acme/moe-unclear"
    stub_hub(monkeypatch, estimator, {API.format(repo): {"safetensors": {"total": 30_000_000_000}}, CONFIG.format(repo): {"num_local_experts": 8}})

    assert estimate(estimator, repo)["methodology"]["ecologits_version"] == plain_version(estimator)


@pytest.mark.parametrize("model_name", ["acme/..", "acme/.", "acme/.hidden", "acme/name\n", "acme/name/extra"])
def test_no_lookup_for_path_like_ids(estimator, monkeypatch, model_name):
    requested = stub_hub(monkeypatch, estimator, {})

    assert estimate(estimator, model_name) == {"status": "unknown_model"}
    assert requested == []


def test_a_registered_model_makes_no_hub_request(estimator, monkeypatch):
    requested = stub_hub(monkeypatch, estimator, {})

    resp = estimate(estimator, "databricks/dolly-v2-7b")

    assert resp["status"] == "ok"
    assert "parameters_source" not in resp["methodology"]
    assert requested == []


def test_hub_path_with_an_unknown_zone_is_missing_zone(estimator, monkeypatch):
    repo = "acme/dense-7b"
    stub_hub(monkeypatch, estimator, {API.format(repo): {"safetensors": {"total": 7_000_000_000}}, CONFIG.format(repo): {}})

    resp = estimator.handle_request(
        {"op": "estimate", "provider": "huggingface_hub", "model_name": repo,
         "output_token_count": 10, "electricity_mix_zone": "NOT-A-ZONE"}
    )

    assert resp == {"status": "missing_zone"}


def test_hub_path_flags_missing_latency(estimator, monkeypatch):
    repo = "acme/dense-7b"
    stub_hub(monkeypatch, estimator, {API.format(repo): {"safetensors": {"total": 7_000_000_000}}, CONFIG.format(repo): {}})

    resp = estimator.handle_request(
        {"op": "estimate", "provider": "huggingface_hub", "model_name": repo,
         "output_token_count": 10, "electricity_mix_zone": "WOR"}
    )

    assert resp["status"] == "ok"
    assert resp["latency_missing"] is True


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self, n=-1):
        return self.body if n < 0 else self.body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_an_oversized_hub_response_is_rejected(estimator, monkeypatch):
    monkeypatch.setattr(estimator.urllib.request, "urlopen", lambda *a, **k: FakeResponse(b" " * 1_000_001))

    with pytest.raises(ValueError, match="larger"):
        estimator._hub_json("https://huggingface.co/api/models/acme/x", estimator.time.monotonic() + 20)


def test_a_lookup_past_its_deadline_makes_no_request(estimator, monkeypatch):
    opened = []
    monkeypatch.setattr(estimator.urllib.request, "urlopen", lambda *a, **k: opened.append(k) or FakeResponse(b"{}"))

    with pytest.raises(TimeoutError):
        estimator._hub_json("https://huggingface.co/api/models/acme/x", estimator.time.monotonic() - 1)
    assert estimator._hub_json("https://huggingface.co/api/models/acme/x", estimator.time.monotonic() + 5) == {}
    assert opened and opened[0]["timeout"] <= 5
