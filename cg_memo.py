"""
Solana Rug Radar - Due-Diligence Memo (new in Long Tail hackathon, built from 1 Dec 2026)

Pulls CoinGecko API onchain data for a Solana token and writes a short
due-diligence memo where every number links to the CoinGecko data behind it.
Combines it with the original Rug Radar score (RugCheck + DexScreener).

Data by CoinGecko API.

Usage:
    export COINGECKO_API_KEY=...   # Analyst/Pro key (x-cg-pro-api-key)
    python cg_memo.py <TOKEN_MINT_ADDRESS> [--md out.md]

Without a key it falls back to CoinGecko's public GeckoTerminal API
(fewer fields, no top-holder list) so judges can still run it.
"""
import os
import sys
import time
import requests

NETWORK = "solana"
KEY = os.getenv("COINGECKO_API_KEY", "").strip()
if KEY:
    BASE = "https://pro-api.coingecko.com/api/v3/onchain"
    HEADERS = {"x-cg-pro-api-key": KEY, "accept": "application/json"}
else:
    BASE = "https://api.geckoterminal.com/api/v2"
    HEADERS = {"accept": "application/json"}

GT_PAGE = "https://www.geckoterminal.com/solana/pools/{}"
CG_COIN = "https://www.coingecko.com/en/coins/{}"
ATTRIBUTION = "Data by CoinGecko API (https://www.coingecko.com/en/api)"


FAILED = set()  # endpoints that errored (as opposed to "no data yet")


def cg(path, params=None):
    """GET a CoinGecko onchain endpoint. Returns (json or None, public source url)."""
    url = f"{BASE}/networks/{NETWORK}{path}"
    err = None
    for attempt in range(4):
        try:
            r = requests.get(url, headers=HEADERS, params=params, timeout=20)
            if r.status_code == 429:  # rate limited: back off and retry
                err = "rate limited (429)"
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 404:
                return None, url
            r.raise_for_status()
            return r.json(), url
        except Exception as e:
            err = e
    print(f"  ! CoinGecko request failed ({path}): {err}", file=sys.stderr)
    FAILED.add(path)
    return None, url


def f(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def usd(x):
    x = f(x)
    if x is None:
        return "n/a"
    if x >= 1e9:
        return f"${x/1e9:.2f}B"
    if x >= 1e6:
        return f"${x/1e6:.2f}M"
    if x >= 1e3:
        return f"${x/1e3:.1f}k"
    if x >= 1:
        return f"${x:,.2f}"
    return "$" + f"{x:.12f}".rstrip("0").rstrip(".")


def gather(mint):
    """Collect every CoinGecko fact the memo uses, each with its source."""
    facts = {"mint": mint, "sources": {}}

    tok, src = cg(f"/tokens/{mint}", {"include": "top_pools"})
    if tok and tok.get("data"):
        a = tok["data"]["attributes"]
        facts.update(
            name=a.get("name"), symbol=a.get("symbol"),
            price=f(a.get("price_usd")), fdv=f(a.get("fdv_usd")),
            mcap=f(a.get("market_cap_usd")),
            liquidity=f(a.get("total_reserve_in_usd")),
            vol24=f((a.get("volume_usd") or {}).get("h24")),
        )
        facts["sources"]["market"] = src
        pools = [p["attributes"] | {"_addr": p["attributes"].get("address")}
                 for p in tok.get("included") or [] if p.get("type") == "pool"]
        facts["pools"] = pools
        if pools:
            top = max(pools, key=lambda p: f(p.get("reserve_in_usd"), 0))
            pc = top.get("price_change_percentage") or {}
            tx = (top.get("transactions") or {}).get("h24") or {}
            facts.update(
                top_pool=top.get("name"), top_pool_addr=top.get("_addr"),
                top_pool_liq=f(top.get("reserve_in_usd")),
                pool_created=top.get("pool_created_at"),
                chg1h=f(pc.get("h1")), chg24=f(pc.get("h24")),
                buys24=tx.get("buys"), sells24=tx.get("sells"),
                buyers24=tx.get("buyers"), sellers24=tx.get("sellers"),
            )
            # the token-level reserve can lag a new pool; never report less
            # liquidity than the deepest pool actually holds
            if facts["top_pool_liq"] is not None and (
                    facts.get("liquidity") is None
                    or facts["top_pool_liq"] > facts["liquidity"]):
                facts["liquidity"] = facts["top_pool_liq"]

    info, src = cg(f"/tokens/{mint}/info")
    if info and info.get("data"):
        a = info["data"]["attributes"]
        h = a.get("holders") or {}
        dist = h.get("distribution_percentage") or {}
        facts.update(
            name=facts.get("name") or a.get("name"),
            symbol=facts.get("symbol") or a.get("symbol"),
            cg_id=a.get("coingecko_coin_id"),
            gt_score=f(a.get("gt_score")),
            gt_verified=a.get("gt_verified"),
            holders=h.get("count"),
            top10_pct=f(dist.get("top_10")),
            mint_auth=a.get("mint_authority"),
            freeze_auth=a.get("freeze_authority"),
            honeypot=a.get("is_honeypot"),
            dev_pct=f(a.get("developer_holding_percentage")),
            socials=bool(a.get("websites") or a.get("twitter_handle")
                         or a.get("telegram_handle")),
            categories=a.get("categories") or [],
        )
        facts["sources"]["info"] = src

    if KEY:  # top holders is an Analyst-plan endpoint
        th, src = cg(f"/tokens/{mint}/top_holders")
        if th and th.get("data"):
            hl = (th["data"].get("attributes") or {}).get("holders") or []
            facts["top_holders"] = [
                {"addr": x.get("address"), "pct": f(x.get("percentage"), 0)}
                for x in hl[:5]
            ]
            facts["sources"]["holders"] = src
    return facts


def cg_flags(fx):
    """Rule-based red flags from CoinGecko data. Each: (points, text, source key)."""
    out = []
    if fx.get("mint_auth") == "yes":
        out.append((25, "Mint authority is still active", "info"))
    if fx.get("freeze_auth") == "yes":
        out.append((25, "Freeze authority is still active", "info"))
    if fx.get("honeypot") == "yes":
        out.append((40, "Flagged as a possible honeypot", "info"))
    t10 = fx.get("top10_pct")
    if t10 is not None:
        if t10 > 50:
            out.append((20, f"Top 10 holders own {t10:.1f}% of supply", "info"))
        elif t10 > 30:
            out.append((10, f"Top 10 holders own {t10:.1f}% of supply", "info"))
    dev = fx.get("dev_pct")
    if dev is not None and dev > 5:
        out.append((10, f"Developer wallet still holds {dev:.1f}%", "info"))
    missing = [k for k in ("liquidity", "holders") if fx.get(k) is None]
    if missing:
        # unknown is not safe: brand-new tokens often have no data yet
        why = ("CoinGecko request failed, could not verify" if FAILED
               else "data yet, too new to verify")
        what = " or ".join("liquidity" if m == "liquidity" else "holder"
                           for m in missing)
        text = (f"No {what} data: {why}" if FAILED
                else f"CoinGecko has no {what} {why}")
        out.append((15 * len(missing), text,
                    "info" if "holders" in missing else "market"))
    liq = fx.get("liquidity")
    if liq is not None:
        if liq < 10_000:
            out.append((15, f"Very low liquidity ({usd(liq)})", "market"))
        elif liq < 50_000:
            out.append((7, f"Low liquidity ({usd(liq)})", "market"))
    fdv = fx.get("fdv")
    if liq and fdv and fdv / liq > 50:
        out.append((8, f"FDV is {fdv/liq:.0f}x its liquidity (thin exit)", "market"))
    s, b = fx.get("sells24"), fx.get("buys24")
    if s and b and s > 2 * b:
        out.append((8, f"Sells outnumber buys {s}:{b} in 24h", "market"))
    c1 = fx.get("chg1h")
    if c1 is not None and c1 < -30:
        out.append((10, f"Price down {c1:.0f}% in the last hour", "market"))
    gts = fx.get("gt_score")
    if gts is not None and gts < 30:
        out.append((5, f"Low CoinGecko onchain trust score ({gts:.0f}/100)", "info"))
    if fx.get("socials") is False:
        out.append((5, "No website or socials listed", "info"))
    return out


def write_memo(fx, flags, base=None):
    """Plain-English memo; every figure is followed by its CoinGecko source."""
    src = fx["sources"]
    link = lambda k: f" [src]({src[k]})" if k in src else ""
    name = f"{fx.get('name') or 'Unknown'} ({fx.get('symbol') or '?'})"
    score = min(100, sum(p for p, _, _ in flags))
    if base is not None:
        score = max(score, base)  # never softer than the original scan
    verdict = ("HIGH RISK - avoid" if score >= 60 else
               "CAUTION - do your research" if score >= 30 else
               "LOWER RISK - no major red flags")
    L = [f"# Rug Radar memo: {name}", "",
         f"Mint: `{fx['mint']}`",
         f"**Risk score: {score}/100, {verdict}**", ""]
    L.append("## Market")
    L.append(f"- Price {usd(fx.get('price'))}, FDV {usd(fx.get('fdv'))}, "
             f"24h volume {usd(fx.get('vol24'))}{link('market')}")
    L.append(f"- Liquidity across pools {usd(fx.get('liquidity'))}{link('market')}")
    if fx.get("top_pool"):
        pool_url = GT_PAGE.format(fx["top_pool_addr"])
        L.append(f"- Deepest pool [{fx['top_pool']}]({pool_url}) "
                 f"{usd(fx.get('top_pool_liq'))}, created {(fx.get('pool_created') or 'n/a').replace('T', ' ')[:16]} UTC")
        L.append(f"- 1h {fx.get('chg1h')}%, 24h {fx.get('chg24')}%; 24h trades "
                 f"{fx.get('buys24')} buys / {fx.get('sells24')} sells "
                 f"({fx.get('buyers24')} buyers, {fx.get('sellers24')} sellers){link('market')}")
    L += ["", "## Holders and control"]
    if fx.get("holders") is not None:
        L.append(f"- {fx['holders']:,} holders, top 10 own "
                 f"{fx.get('top10_pct') or 0:.1f}%{link('info')}")
    L.append(f"- Mint authority: {fx.get('mint_auth', 'n/a')}, freeze authority: "
             f"{fx.get('freeze_auth', 'n/a')}, honeypot: {fx.get('honeypot', 'n/a')}{link('info')}")
    if fx.get("dev_pct") is not None:
        L.append(f"- Developer wallet holds {fx['dev_pct']:.1f}%{link('info')}")
    for h in fx.get("top_holders", []):
        L.append(f"- Holder `{h['addr'][:6]}…{h['addr'][-4:]}` {h['pct']:.2f}%{link('holders')}")
    if fx.get("gt_score") is not None:
        L.append(f"- CoinGecko onchain trust score {fx['gt_score']:.0f}/100"
                 f"{' (verified)' if fx.get('gt_verified') else ''}{link('info')}")
    L += ["", "## Red flags"]
    if base is not None:
        L.append(f"- Original Rug Radar scan (RugCheck + DexScreener): {base}/100"
                 + (" - final score keeps the higher of the two" if base > sum(p for p, _, _ in flags) else ""))
    if flags:
        for p, t, k in sorted(flags, reverse=True):
            L.append(f"- +{p} {t}{link(k)}")
    else:
        L.append("- None found in CoinGecko data.")
    if fx.get("cg_id"):
        L += ["", f"CoinGecko page: {CG_COIN.format(fx['cg_id'])}"]
    L += ["", "Not financial advice. A low score is not a guarantee.",
          "", f"_{ATTRIBUTION}_"]
    return score, "\n".join(L)


def memo_for(mint, base_score=None):
    fx = gather(mint)
    flags = cg_flags(fx)
    return (*write_memo(fx, flags, base_score), fx)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    mint = sys.argv[1].strip()
    b58 = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")
    if not (32 <= len(mint) <= 44 and set(mint) <= b58):
        print(f"Not a valid Solana mint address: {mint}", file=sys.stderr)
        sys.exit(2)
    base = None
    try:
        from rug_radar import score_token
        _, base, _, _, _ = score_token(mint)
    except Exception:
        pass
    score, memo, _ = memo_for(mint, base)
    print(memo)
    if "--md" in sys.argv:
        out = sys.argv[sys.argv.index("--md") + 1]
        with open(out, "w") as fh:
            fh.write(memo + "\n")
        print(f"\nSaved {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
