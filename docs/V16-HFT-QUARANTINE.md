# HftBacktest quarantine — V16

## Confirmed diagnosis, not a financial release

V13 native diagnostic run 47829703067: order 1.0, response PARTIALLY_FILLED exec_qty .4 leaves .6, then FILLED exec_qty .6 leaves 0, local position .6. Official issue https://github.com/nkaz001/hftbacktest/issues/316 (opened 2026-06-10) describes the same defect. Upstream PR https://github.com/nkaz001/hftbacktest/pull/323 was open/unmerged when checked on 2026-12-07. It also addresses exact-quantity queue completion (#312). Official tag py-v2.4.4 resolves to a244a14250b42d97fc305569c93c4117cd5e1dff. Source local.rs blob adc48e25edc9d453f714956fbe119a36f1760657 applies state only for Status::Filled; state.rs blob cdfa2dd30e6755f7513e1524f13d6d0f12c9d3aa consumes per-response exec_qty. The missing .4 therefore matches the published defect. No change to expected order quantity, no repair by inventing a position.

V16 keeps native HFT out of terminal, worker and paper service dependencies. Native V10/V13 probes remain experimental; V13 regression workflow remains red until the original native probe actually passes. Do not mark the failure as success or suppress the check. The Python V13 model is the synthetic pilot's only execution model; it is not an independently validated financial simulator.

## Experimental candidate, not deployed

scripts/patch_hft_v16.py prepares a local source checkout at the exact 2.4.4 revision. It checks upstream file Git blob hashes and exact match counts before changing local and L3 local response accounting to include PartiallyFilled and the two exact-fill comparisons to >=. These are the narrow changes proposed in upstream #323, NOT an assertion that the PR is accepted or all lifecycle behavior is correct. MIT upstream license remains in that source checkout/wheel. No fork pushed, no upstream write. Separate build workflow tests the candidate wheel with original native V13 probe plus V16 assertions on position, fees, balance, partial/cancel and exact completion. Source and resulting wheel are research-only and may not be promoted automatically, even if the limited fixtures pass. Rust/transitive dependency resolution is recorded, not fully pinned. Review duplicate responses/cancel reject, L3, exact-fill, venue metadata and independent reference fills before adoption. If candidate build/test fails retain artifacts/logs; do not weaken assertions. No native package in operational images.

## Re-entry gate

A reviewed official release or independently reviewed patched source, pinned provenance and complete reproducible regression across order states, duplicate responses, accounting, fees, cancellations, queue and source semantics; licensed representative data; independent reviewer approval. Until then: quarantined. No live execution.
