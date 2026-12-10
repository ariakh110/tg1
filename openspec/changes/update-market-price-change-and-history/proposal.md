# Change: show latest domestic price movement and clearer exchange-board values

## Why
Visitors need to read exchange volumes and statuses without converting source units mentally, and the domestic price movement should represent the latest distinct recorded change rather than repeat a prior-day comparison.

## What Changes
- Calculate domestic movement from the newest distinct historical normalized price.
- Add an in-row action that opens a centered 7/30/90-day price-history dialog.
- Display official steel-board offer and demand volume in tonnes and translate known board statuses into Persian.

## Impact
- Affected OpenSpec capabilities: domestic catalog market and official steel live board.
- Affected code: products/market.py; app/market/MarketDashboard.js; new market history dialog; app/lib/steelBoard.mjs; app/commodity-exchange/SteelLiveBoard.js.
- No database migration, external provider call, new dependency, deployment or change to persisted official values.
