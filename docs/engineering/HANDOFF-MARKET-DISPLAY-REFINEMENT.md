# Handoff: market display refinement

Date: 2026-11-13
OpenSpec: openspec/changes/update-market-price-change-and-history/
Frontend BMAD contract: repository kavehmetal front, at docs/engineering/bmad-output/specs/spec-market-display-refinement/SPEC.md

## Delivered
- Domestic market rows now compare the current normalized price per kg with the latest snapshot from a prior Tehran-local date whose price differs from current. The backend also returns comparison_observed_on; rows show the comparison date. If no prior daily snapshot exists, the row stays «جدید». If prior snapshots exist but all equal current, it shows 0% / unchanged.
- Each domestic row has a chart button beside the movement badge. It opens a centered native dialog, uses the existing 7/30/90-day endpoint and SimpleMarketChart, shows current movement and baseline date, aborts stale requests, supports retry, and returns focus to the opening button.
- TTS live-board supply and demand volumes render in tonnes in desktop and mobile layouts. A source unit of 1000 kg retains its number as tonnes; direct kg values are divided by 1000. Seller-price formatting remains separate.
- Known Matched, Unmatched and Registered statuses render in Persian. Existing Persian strings remain; unrecognized Latin strings display «وضعیت نامشخص».
- No model, migration, public endpoint, provider synchronization or dependency changes were made.

## Changed code
Backend: products/market.py.
Frontend: app/lib/steelBoard.mjs, app/commodity-exchange/SteelLiveBoard.js, app/market/MarketDashboard.js, app/market/MarketPriceHistoryDialog.js.
Spec delta and tasks: openspec/changes/update-market-price-change-and-history/.

## Verification and limits
- A manual source review was performed after implementation.
- Automated tests, lint and Next.js build were not run in this implementation turn.
- OpenSpec CLI strict validation was not available in this checkout; the attempted npx openspec invocation returned “could not determine executable to run”.
- ProductPriceSnapshot still keeps one value per product, pricing basis and Tehran-local date. Multiple changes on the same day cannot be recovered; the percentage is the latest distinct daily-recorded move, not an intraday ticker.
- No release, deployment or production data change was performed.

## Next action
Review the market pages locally. Run the relevant backend/frontend verification before packaging or deployment.
