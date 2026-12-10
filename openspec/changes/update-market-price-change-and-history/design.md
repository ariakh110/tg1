## Context
The domestic market has daily closing snapshots and a public history endpoint. The live steel board exposes persisted official TTS snapshots and the upstream unit string.

## Decisions
- Compare the current effective price after normalization to the newest snapshot from a prior Tehran-local date with a different normalized price. The current day's snapshot is the current quote, not prior history. If prior history exists but no distinct price does, report 0%; if there is no usable prior history, report new.
- Show the date of the comparison point where available so the row does not imply a daily percentage.
- Keep the official volume untouched in storage. For display, treat the source unit 1000 kg as tonnes at the same numeric quantity; convert direct kg values by dividing by 1000.
- Translate known English states; retain already-Persian text and replace unknown Latin status strings with a Persian unknown-state label.
- Reuse the existing market history API and SimpleMarketChart in a native HTML dialog. The dialog supports 7/30/90 days, real daily points, loading/error/empty/single-point states, Escape/backdrop close and focus return.
- Keep one snapshot per product, pricing basis and Tehran day. Same-day historical changes cannot be recovered, so UI copy says “latest recorded” rather than intraday.

## Alternatives considered
- Keep day-over-day percentage: rejected because user specifically asks for the latest recorded movement.
- Add intraday snapshot storage: rejected because it requires a new data-retention and migration design beyond the present source's daily history.
- Add another chart library: rejected because ECharts is already loaded for the current chart.

## Risks / trade-offs
- A last-distinct movement remains visible while the latest price is unchanged; clearly label it as the latest recorded change and expose the comparison date.
- Unknown upstream volume units cannot be safely converted; preserve their unit rather than inventing a tonne conversion.
