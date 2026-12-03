# 🚨 Solana Rug Radar

An AI agent that scans newly launched Solana tokens and scores each one **0 to 100 for rug risk**, then explains why in plain words. High-risk tokens are posted live to Telegram.

Built in public for the **Trends Build in Public Hackathon**.

📡 Live alerts: [t.me/SolanaRugRadar](https://t.me/SolanaRugRadar)

## 🆕 Long Tail hackathon feature: CoinGecko due-diligence memo (built from 1 Dec 2026)

Built for the **Superteam x CoinGecko "Long Tail" hackathon, AI Agents track**. This is a new, separate module (`cg_memo.py`); the original scanner is unchanged.

For any Solana token mint, the agent pulls CoinGecko onchain data and writes a plain-English **due-diligence memo** where every figure links to the CoinGecko endpoint it came from. It then merges that with the original Rug Radar score, and never reports a softer score than the original scan.

```bash
cp .env.example .env          # add your COINGECKO_API_KEY
export COINGECKO_API_KEY=...  # or set it in your shell
python cg_memo.py <TOKEN_MINT_ADDRESS> --md memo.md
```

No key? It still runs on CoinGecko's public GeckoTerminal API, with fewer fields and no top-holder list.

Sample output: [sample_memo_bonk.md](sample_memo_bonk.md)

### How CoinGecko API is used

CoinGecko is the core data source for the memo (Onchain DEX API, `pro-api.coingecko.com/api/v3/onchain`):

| Endpoint | Used for |
|---|---|
| `/networks/solana/tokens/{mint}` | Price, FDV, 24h volume, total liquidity |
| `/networks/solana/tokens/{mint}/info` | Holder count, top-10 share, mint and freeze authority, developer holdings, onchain trust score, socials |
| `/networks/solana/tokens/{mint}/top_holders` | Largest wallets and their % of supply |
| `/networks/solana/tokens/{mint}/pools` | Deepest pool, pool age, 1h/24h change, buys vs sells, unique buyers/sellers |

New red flags from CoinGecko data: whale concentration, active mint/freeze authority, large developer wallet, possible honeypot, FDV far above liquidity, heavy sell pressure, sharp 1h price drop, low onchain trust score, no socials.

### How Solana is used

Rug Radar only analyses Solana SPL tokens: it takes a Solana mint address, reads Solana DEX pools (Raydium, Orca, Meteora, pump.fun) through CoinGecko's `solana` network, and checks Solana-specific controls such as mint and freeze authority. RugCheck (Solana) supplies the new-launch feed and the original score.

### What was built from 1 Dec 2026

- `cg_memo.py`: CoinGecko data gathering, new CoinGecko-based risk flags, sourced memo writer, merge with the original score
- `.env.example`, sample memo, this section

## What it checks

| Check | Why it matters | Points |
|---|---|---|
| Mint authority still active | Dev can print unlimited new tokens | +25 |
| Freeze authority still active | Dev can freeze your tokens so you can't sell | +25 |
| Top 10 wallets hold >50% (>30%) | A few whales can dump on everyone | +20 (+10) |
| Insider wallets flagged | Coordinated insiders | +10 |
| Liquidity < $10k (< $50k) | Easy to drain, hard to sell | +15 (+7) |
| Token < 24 hours old | Brand-new launches are riskiest | +10 |
| Already marked rugged | — | +100 |

Pools, lockers and pump.fun bonding curves are excluded from holder concentration, so they don't trigger false whale alerts.

**Score:** 0–29 lower risk · 30–59 caution · 60+ high risk

## Quick start

```bash
pip install -r requirements.txt

# Check one token
python rug_radar.py <TOKEN_MINT_ADDRESS>

# Auto-scan new launches (logs to scan_log.csv)
python auto_scan.py

# Telegram alerts
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="@SolanaRugRadar"
python telegram_alerts.py --test
python telegram_alerts.py
```

## Files

- `rug_radar.py` – scores a single token
- `auto_scan.py` – watches new launches and logs scores
- `telegram_alerts.py` – sends high-risk alerts to Telegram
- `cg_memo.py` – CoinGecko due-diligence memo (new)

## Data sources

- [CoinGecko API](https://www.coingecko.com/en/api) – onchain token, holder and pool data for the memo
- [RugCheck](https://rugcheck.xyz) API – token report and new-token feed
- [DexScreener](https://dexscreener.com) API – liquidity and pair age

Read-only: no wallet connection, no private keys.

## Disclaimer

Not financial advice. A low score is not a guarantee. Always DYOR.

Data by CoinGecko API.
