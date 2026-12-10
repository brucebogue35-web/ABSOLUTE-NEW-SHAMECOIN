# Security policy — SHAME COIN

## Reporting a problem
If you find a security problem (for example a way to forge a transaction, mint extra coins, skip the developer
fee or crash a node), please **don't open a public issue**. Report it privately to Bruce Bogue through
GitHub's **"Report a vulnerability"** button on this repository's Security tab.

## Status
SHAME COIN has **not had an independent security audit**. It's intended for private networks and testing.
Don't put money into it that you can't afford to lose.

Known limitations:
- The node's HTTP API has no rate limiting.
- Peer-to-peer sync is simple HTTP polling and isn't hardened against hostile peers.
- Only run a public node (`--public`) on a network you trust.

## Never share
- Wallet files (`*.json` from the Wallet Manager) and their passwords.
- `settings.json` and the `data/` folder.

`.gitignore` keeps these out of git, but check before you upload anything.

## Checking a copy is official
Run `python shame.py release verify` (or `VERIFY_RELEASE.bat`). An official release has every file matching
`CHECKSUMS.txt` and a signature from the developer address `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`.
