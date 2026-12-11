# Proposal: balance and fee reconciliation baseline (I-03)

Status: proposal for owner decision (third pass S14). No code change in
this pass. This document defines the baseline the reconciliation checks
would compare against, and lists the open questions that block
implementation.

## Proposed baseline definition

For each enabled venue, the reconciliation baseline is the venue's own
reported state at the moment of the check, never a locally invented
figure:

1. **Balance baseline**: `fetch_balance` free+used per currency from the
   venue, compared with the ledger's open orders for that venue. A
   mismatch is: a ledger order in a non-terminal state whose venue order
   cannot be fetched, or a venue balance change with no corresponding
   ledger order. The baseline snapshot time is the fetch time; local
   totals are never substituted for missing venue data.
2. **Fee baseline**: the venue-reported fee on each fetched order
   (`fee`/`feeCost` in the ccxt unified shape) compared with the fee
   recorded by the gateway at submission. Differences beyond the
   venue's own rounding (to be confirmed per venue) are reported, not
   auto-corrected.
3. **Unknown orders**: an order that the venue cannot find by exchange
   id or client id after the existing unknown-age window stays
   `UNKNOWN` and blocks further submissions for that venue, as today.
   Reconciliation never invents a fill.

## Open questions for the owner

- Starting-balance vs change-report: should the baseline be an absolute
  venue snapshot (proposed above) or a delta since the last successful
  reconciliation? A delta needs a durable checkpoint and a policy for
  missed windows.
- Fee tolerance: which per-venue rounding/error bound separates
  "expected" from "mismatch"?
- Manual-review SLA: who clears an `UNKNOWN` order, and does clearing
  require a venue-side screenshot/export reference?
- Sandbox parity: is reconciliation required to pass in sandbox before
  any live enablement, per venue?

## Verification gate for a future implementation

Offline tests with fake gateways for: balance mismatch listed, fee
mismatch beyond tolerance listed, unknown order blocking, and clean
reconciliation when venue and ledger agree. No live venue calls from
tests.
