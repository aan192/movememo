# MoveMemo — "why did it move?" explainer agent for Solana tokens

**Track:** Long Tail Hackathon (CoinGecko × Superteam) — AI Agents.
**Status:** initial build (started 8 Dec 2026, inside the 1–15 Dec build window).

MoveMemo answers one question for any Solana token — *why did it move?* —
and grounds every number in CoinGecko data. Give it a mint address or a
symbol; it pulls market + onchain data, measures the move (24h / 7d /
within-window momentum / volume-vs-cap / pool depth), and writes a short
markdown memo where each figure links back to the endpoint it came from.
It never invents a cause: external causes are not claimed without a source.

This is an original build for this hackathon — not a reskin of the
Long Tail Builder Kit recipe.

## Setup

```bash
python3 agent.py SOL                 # by symbol/name
python3 agent.py <solana-mint>       # by mint → adds onchain pool context
# optional Analyst key (from the hackathon claim form):
cp .env.example .env   # then put your key in .env / export it — NEVER commit it
export COINGECKO_API_KEY=...         # optional; public REST works without it
```

Python 3 standard library only — no `pip install`, no API key required for
the public path. Output: `output/memo-<symbol>.md`.
If the network/API fails, the agent falls back to a clearly labelled
built-in SAMPLE dataset so the demo still runs offline.

## How CoinGecko API is used

- `GET /api/v3/search` — resolve a symbol/name query to a coin id.
- `GET /api/v3/coins/{id}` (market_data + sparkline) — price, 24h/7d change,
  market cap, volume, 7-day sparkline used for momentum halves.
- `GET /api/v3/onchain/networks/solana/tokens/{mint}/info` and `.../pools` —
  Solana onchain context: top pool, reserves, 24h pool volume, tx count.
- Data is attributed to CoinGecko wherever shown, per the CoinGecko
  attribution guide. The complimentary Analyst key (hackathon claim form,
  deadline 13 Dec 2026 06:59 WIB) only raises limits/depth — the code path
  is identical, via the `COINGECKO_API_KEY` env var.

## How Solana is used

- The subject of every memo is a Solana token (SPL mint).
- Solana onchain data is consumed through CoinGecko's onchain endpoints
  (network id `solana`): pool reserves, pool volume and transaction counts
  are used to judge whether a move happened on deep or thin liquidity.
- Read-only: no wallet connection, no signing, no transactions in this build.

## Demo

- Video (49 s): [demo.mp4](demo.mp4)
- Screenshot of a LIVE memo: [demo-screenshot.png](demo-screenshot.png)
- Example outputs: [output/memo-sol.md](output/memo-sol.md) (by symbol) and
  [output/memo-wsol.md](output/memo-wsol.md) (by SPL mint), both generated
  LIVE on 13 Dec 2026.

## Roadmap

- Multi-pool + new-pool context, holder/liquidity deltas, scheduled daily
  memos for a watchlist.
