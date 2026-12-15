//! A Hugging Face lookup that failed on the network is stored under
//! `ecologits-<V>+hf-unresolved` (`python/afoot_estimator/__main__.py`), so the
//! estimator's backlog asks about it again on its next start; a verdict under
//! the current version stays final.

use afoot_events::{fixtures, Payload};
use afoot_store::{ImpactEstimate, Store};
use std::path::Path;

#[test]
fn a_network_failed_hub_lookup_is_requeued_and_a_current_verdict_is_not() {
    let mut store = Store::open(Path::new(":memory:")).expect("open in-memory store");
    let events: Vec<_> = ["evt-hf-unresolved", "evt-unknown-current"]
        .iter()
        .map(|id| {
            fixtures::envelope(
                id,
                "session-1",
                "2026-07-25T12:00:00Z",
                Payload::LlmCall(fixtures::llm_call()),
            )
        })
        .collect();
    store.insert_events(&events).expect("insert events");
    for (id, version) in [
        ("evt-hf-unresolved", "ecologits-0.12.0+hf-unresolved"),
        ("evt-unknown-current", "ecologits-0.12.0"),
    ] {
        store
            .upsert_estimate(&ImpactEstimate {
                event_id: id.to_string(),
                methodology_version: version.to_string(),
                json: serde_json::json!({"status": "unknown_model"}),
            })
            .expect("upsert estimate");
    }

    assert_eq!(
        store
            .llm_call_ids_to_estimate(Some("ecologits-0.12.0"))
            .expect("backlog"),
        ["evt-hf-unresolved"]
    );
}
