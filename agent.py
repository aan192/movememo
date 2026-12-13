#!/usr/bin/env python3
"""MoveMemo — a "why did it move?" explainer agent for Solana tokens.

Input: a Solana token mint address or a symbol/name query.
Data:  CoinGecko public REST (no key required; optional COINGECKO_API_KEY
       upgrades to Analyst access) + CoinGecko onchain endpoints
       (network `solana`) for pool / onchain context.
Output: a markdown memo where EVERY number carries its source URL.
Fallback: if the network/API fails, a clearly-labelled built-in SAMPLE
dataset is used — sample numbers are never presented as live.

Python standard library only. No wallet, no signing, no trading.
Usage: python3 agent.py [query]   (default query: SOL)
"""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone

KEY = os.environ.get("COINGECKO_API_KEY", "").strip()
# Analyst keys go to the pro host with the pro header; no key = public host.
CG = "https://pro-api.coingecko.com/api/v3" if KEY else "https://api.coingecko.com/api/v3"
UA = {"User-Agent": "MoveMemo/0.1 (Long Tail hackathon)", "Accept": "application/json"}
if KEY:
    UA["x-cg-pro-api-key"] = KEY

# Built-in sample (labelled SAMPLE everywhere it is used).
SAMPLE = {
    "id": "solana", "symbol": "SOL", "name": "Solana",
    "mint": "So11111111111111111111111111111111111111112",
    "price_usd": 132.40, "change_24h_pct": 6.82, "change_7d_pct": 11.35,
    "market_cap_usd": 68_400_000_000, "volume_24h_usd": 3_150_000_000,
    "spark_7d": [118.2, 121.5, 119.8, 124.1, 127.3, 129.0, 132.4],
    "pool": {"name": "SOL/USDC (sample pool)", "reserve_usd": 48_200_000,
             "volume_24h_usd": 512_000_000, "txns_24h": 184_320},
}

def get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def fmt(n, dec=2):
    if n is None: return "n/a"
    return f"{n:,.{dec}f}"

def fetch_live(query):
    """Return (data_dict, sources_dict). Raises on any failure."""
    src = {}
    is_mint = len(query) >= 32 and query.isalnum()
    token_attrs, pool, pool_change_24h = {}, None, None
    if is_mint:
        # A mint is not in /search; resolve it via the onchain token endpoint
        # (the /info variant needs a key, the plain token endpoint does not).
        tok = get(f"{CG}/onchain/networks/solana/tokens/{query}")
        token_attrs = (tok.get("data") or {}).get("attributes") or {}
        src["onchain_token"] = f"{CG}/onchain/networks/solana/tokens/{query}"
        cid = token_attrs.get("coingecko_coin_id")
        try:
            pools = get(f"{CG}/onchain/networks/solana/tokens/{query}/pools?page=1")
            top = (pools.get("data") or [{}])[0].get("attributes") or {}
            if top:
                pool = {
                    "name": top.get("name"),
                    "reserve_usd": float(top.get("reserve_in_usd") or 0),
                    "volume_24h_usd": float(((top.get("volume_usd") or {}).get("h24")) or 0),
                    "txns_24h": sum(((top.get("transactions") or {}).get("h24") or {}).values()),
                }
                pool_change_24h = (top.get("price_change_percentage") or {}).get("h24")
            src["onchain"] = f"{CG}/onchain/networks/solana/tokens/{query}/pools"
        except Exception as e:  # pool context is enrichment, not fatal
            src["onchain_error"] = str(e)
    else:
        q = urllib.parse.quote(query)
        hits = get(f"{CG}/search?query={q}")["coins"]
        if not hits:
            raise RuntimeError(f"no CoinGecko match for {query!r}")
        src["search"] = f"{CG}/search?query={q}"
        cid = hits[0]["id"]
    if cid:
        detail = get(f"{CG}/coins/{cid}?localization=false&tickers=false&market_data=true"
                     f"&community_data=false&developer_data=false&sparkline=true")
        src["coin"] = f"https://www.coingecko.com/en/coins/{cid}"
        md = detail["market_data"]
        data = {
            "id": cid, "symbol": detail["symbol"].upper(), "name": detail["name"],
            "mint": query if is_mint else None,
            "price_usd": md["current_price"]["usd"],
            "change_24h_pct": md["price_change_percentage_24h"],
            "change_7d_pct": md["price_change_percentage_7d"],
            "market_cap_usd": md["market_cap"]["usd"],
            "volume_24h_usd": md["total_volume"]["usd"],
            "spark_7d": (md.get("sparkline_7d") or {}).get("price") or [],
            "pool": pool,
        }
    else:
        # Long-tail mint with no CoinGecko coin page: memo from onchain data.
        if not token_attrs.get("price_usd"):
            raise RuntimeError(f"no CoinGecko data for mint {query!r}")
        data = {
            "id": None, "symbol": (token_attrs.get("symbol") or "?").upper(),
            "name": token_attrs.get("name") or "Unknown token",
            "mint": query,
            "price_usd": float(token_attrs["price_usd"]),
            "change_24h_pct": float(pool_change_24h) if pool_change_24h is not None else None,
            "change_7d_pct": None,
            "market_cap_usd": float(token_attrs.get("market_cap_usd") or 0) or None,
            "volume_24h_usd": float(((token_attrs.get("volume_usd") or {}).get("h24")) or 0),
            "spark_7d": [],
            "pool": pool,
        }
    return data, src

def explain(d):
    """Rule-based explanation from the numbers themselves (no invented causes)."""
    lines = []
    c24, c7 = d["change_24h_pct"], d["change_7d_pct"]
    if c24 is None:
        lines.append("Perubahan 24 jam tidak tersedia dari sumber onchain untuk token ini.")
    elif c7 is None:
        direction = "naik" if c24 >= 0 else "turun"
        lines.append(f"Harga bergerak {direction} {abs(c24):.2f}% dalam 24 jam "
                     "(dari pool terbesar; perubahan 7 hari tidak tersedia).")
    else:
        direction = "naik" if c24 >= 0 else "turun"
        lines.append(f"Harga bergerak {direction} {abs(c24):.2f}% dalam 24 jam dan "
                     f"{c7:+.2f}% dalam 7 hari — jadi gerakan ini "
                     + ("kelanjutan tren mingguan, bukan lonjakan sesaat."
                        if c24 * c7 > 0 else
                        "berlawanan dengan tren mingguan — pembalikan jangka pendek."))
    spark = d.get("spark_7d") or []
    if len(spark) >= 8:
        half = len(spark) // 2
        first = (spark[half - 1] / spark[0] - 1) * 100
        second = (spark[-1] / spark[half] - 1) * 100
        lines.append(f"Paruh pertama jendela 7 hari: {first:+.2f}%; paruh kedua: {second:+.2f}% "
                     f"— momentum {'menguat' if abs(second) > abs(first) else 'melemah'} di paruh kedua.")
    if d["volume_24h_usd"] and d["market_cap_usd"]:
        ratio = d["volume_24h_usd"] / d["market_cap_usd"] * 100
        lines.append(f"Volume 24 jam setara {ratio:.1f}% dari kapitalisasi pasar — "
                     + ("aktivitas tinggi untuk ukuran aset ini." if ratio > 5 else
                        "aktivitas normal/rendah untuk ukuran aset ini."))
    if d.get("pool"):
        p = d["pool"]
        lines.append(f"Pool Solana terbesar ({p['name']}): cadangan ${fmt(p['reserve_usd'],0)} "
                     f"dengan {p['txns_24h']:,} transaksi 24 jam — likuiditas "
                     + ("dalam, slippage kecil untuk ukuran wajar." if p["reserve_usd"] > 1_000_000
                        else "tipis, harga mudah bergerak oleh order kecil."))
    lines.append("Catatan: memo ini menjelaskan APA yang bergerak dan seberapa besar, "
                 "dari data pasar saja. Sebab eksternal (berita, listing, dsb.) tidak "
                 "diklaim tanpa sumber — sesuai prinsip grounded: setiap angka tertaut sumbernya.")
    return lines

def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "SOL"
    kind, src = "live", {}
    try:
        d, src = fetch_live(query)
    except Exception as e:
        d, kind = dict(SAMPLE), "sample"
        src = {"fallback_reason": f"{type(e).__name__}: {e}",
               "sample_note": "Built-in SAMPLE dataset (labelled sample; captured for offline demo)"}
    now = datetime.now(timezone.utc)
    src_lines = "\n".join(f"- {k}: {v}" for k, v in src.items()) or "- (sample)"
    memo = f"""# MoveMemo — why did {d['name']} ({d['symbol']}) move?

**Generated:** {now.strftime('%Y-%m-%d %H:%M UTC')} · **Data kind:** {kind.upper()}
{f"**Solana mint:** `{d['mint']}`" if d.get('mint') else ""}

## Snapshot (every number sourced below)
- Price: **${fmt(d['price_usd'])}** [source: coin]
- 24h change: **{('%+.2f%%' % d['change_24h_pct']) if d['change_24h_pct'] is not None else 'n/a'}** · 7d change: **{('%+.2f%%' % d['change_7d_pct']) if d['change_7d_pct'] is not None else 'n/a'}** [source: coin/onchain]
- Market cap: **${fmt(d['market_cap_usd'],0)}** · 24h volume: **${fmt(d['volume_24h_usd'],0)}** [source: coin]
{f"- Top Solana pool: **{d['pool']['name']}**, reserve ${fmt(d['pool']['reserve_usd'],0)}, 24h volume ${fmt(d['pool']['volume_24h_usd'],0)}, {d['pool']['txns_24h']:,} txns [source: onchain]" if d.get('pool') else ("- Onchain pool: unavailable this run (see Sources)" if d.get('mint') else "- Onchain pool: not fetched (query was a symbol, not a mint address)")}

## Explanation
""" + "\n".join(f"- {l}" for l in explain(d)) + f"""

## Sources
{src_lines}
- Data: CoinGecko API (https://www.coingecko.com/en/api) — attribution per CoinGecko guide.
- Disclaimer: research output only, not financial advice, no orders placed.
"""
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, f"memo-{d['symbol'].lower()}.md")
    with open(path, "w") as f: f.write(memo)
    print(f"[movememo] query={query!r} kind={kind} symbol={d['symbol']} "
          f"price=${fmt(d['price_usd'])} 24h={d['change_24h_pct']}")
    print(f"[out] {path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
