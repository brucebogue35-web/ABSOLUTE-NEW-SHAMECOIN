# Changelog — SHAME COIN

All versions by Bruce Bogue. Newest first.

## 4.1.0 — New developer wallet from block 24,000 (same v4 chain; every node must update before block 24,000)
- **New developer wallet `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9`.** From block 24,000 every hourly developer fee + network fee
  payout goes to this wallet. Blocks before 24,000 still pay the genesis address `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`, so the
  genesis block, the whole chain, wallets and pool balances are unchanged.
- This is a consensus change: a node still on 4.0.x rejects the first payout to the new wallet (block 24,000) and
  stops following the chain. Update every node before then.
- Official releases are now signed with the new developer wallet.
- Node info (`/info`) and the treasury box show the address the next payout goes to, the new wallet, the genesis
  address and the switch height.

## 4.0.1 — Pool payouts, pool earnings, a new dashboard look, bounty tracker and referrals (same v4 network, no consensus change)
Update to 4.0.1 on the same v4 network: the genesis block, developer address, transaction signatures and all
coin rules are unchanged, so nodes keep their chain, wallets and pool balances, and 4.0.0 and 4.0.1 work together.

- **Your wallet box (permanent):** the top-right box on the dashboard shows the live SHAME balance of your payout address (or the developer address if no wallet is loaded), plus any newly mined rewards still unlocking. It updates every 10 seconds and replaces the old Mempool box; the pending-transaction count is in its small print.
- **Dashboard makeover:** every cell is now clear glass over **swirling spiral stripes** in red, orange, green,
  blue, purple, teal green, dark purple, lawn green, fluorescent yellow and red-orange: one big spiral turning
  clockwise, a second one twisted the other way turning anticlockwise, and a third off to the side. Stronger
  text shadows keep every number readable. The stripes are drawn once and only rotate (no blur, no blend
  modes), so they stay light on the GPU; **Eco mode** stops them.
- Full lot: `36_LAUNCH_EVERYTHING.bat` now runs the **numbered launchers one after another, each in its own
  window** (05 node, 31 pool, 06 website, 29/08/07 tunnel, 33 GPU mining on the pool, 10 dashboard; solo: 04, 06,
  tunnel, 10). Each step must finish before the next window opens; a step's window closes by itself when it went
  OK and stays open when it didn't, and the launcher lists anything that didn't finish.
- Full lot: **start at Windows login.** `37_AUTOSTART_AT_LOGIN_ON.bat` puts a small file in your Windows Startup
  folder that runs `36_LAUNCH_EVERYTHING.bat` at login, after `STARTUP_DELAY_SECONDS` (30) and once the internet
  is up; `38_AUTOSTART_AT_LOGIN_OFF.bat` removes it. The status report shows whether it is on.
- Dashboard: the hashrate graph is replaced by **Miners on the pool**, a list of everyone mining on the pool
  (address, hashrate, share, workers, unpaid SHAME, YOU marked) that scrolls by itself when it is long. The pool's
  stats now list every miner (`miner_list`, up to 500), and the node passes them on at `/poolminers`.
- Dashboard, POOL mode: instead of "paid by the pool", the earnings box shows **your pool balance**: unpaid
  SHAME, how much is still confirming (your share of pool blocks waiting for 12 confirmations) and how much the
  pool has paid you so far. The node asks the pool for your payout address at `/poolme?address=`, from a pool on
  this PC first, otherwise (mainnet) the official pool through the website.
- Pool payouts: the first payout round now runs as soon as the pool starts (it used to wait 10 minutes after
  every restart), and a round that has to wait (the last payout still getting its 3 confirmations, the node
  away, coins not yet spendable) is retried every accounting pass until it goes, instead of waiting another
  full 10 minutes. Unpaid balances no longer pile up for 20-40 blocks between payouts.
- The pool tells miners when the next payout is due and why a payout is waiting (`next_payout_in`,
  `payout_note` in `/miner/<address>`); the dashboard's label counts down to it ("Unpaid · next payout 6:11")
  or shows "payout waiting" with the reason on hover.
- The node, the pool's stats server and the website no longer print a traceback when a browser closes a page
  while it is still loading (Windows WinError 10053/10054). It was harmless, just noisy.
- **Pool tracker feed:** the website now serves the pool's figures at `/api/pool/miningboard` in miningboard.com's
  format (`miningboard-pool-v1`: hashrate in H/s, miners, workers, blocks in the last 24 hours, last block, fee,
  PPLNS, minimum payout, network height, difficulty, hashrate, block reward, block time and the stratum
  address), so the pool can be listed and tracked live on miningboard.com. It answers 503 while the pool is off.
  The pool's stats add `blocks_24h`, `last_block_at` and the raw `min_payout` for it.
- **Bounty tracker:** while a bounty is set up, the node records every 5 minutes which other nodes are connected
  and who is mining on the pool on this PC (with what the pool paid them), in `bounty_records.json`. It checks
  the bounty rules: connected from start to finish, breaks of up to a day allowed, one node per IP, the
  developer's own address and nodes left out. `python shame.py bounty setup | add-node | exclude | report | pick`,
  the node's `/bounty` (this PC only, as it lists node IPs), and the full lot's `39_BOUNTY_SETUP.bat`,
  `40_BOUNTY_REPORT.bat`, `41_BOUNTY_ADD_NODE_RUNNER.bat` and `42_BOUNTY_PICK_WINNER.bat`. One winner is picked
  by the developer from everyone who qualified: a random draw (Python `secrets`), or the address he chooses.
  The dates are `BOUNTY_START` and `BOUNTY_END` in `EVERYTHING_SETTINGS.txt` (end day included).
- **Referrals and the Miners page:** a new miner can say who told them about SHAME COIN: the **Referred by**
  box on the dashboard (POOL mode), `POOL_REFERRED_BY` for `33_MINE_ON_POOL.bat`, `pool-mine --ref S...`, or the
  stratum password `ref=S...` in any miner. The pool records every miner's first accepted share and their
  referrer once (it can't be changed, and nobody can refer themselves), serves the list at `/miners` on its
  stats port, and the website shows it on a new **Miners** page (`/miners`, fed by `/api/pool/miners`): every
  miner, newest first, when they joined, who referred them, and the top referrers. Miners from before 4.0.1
  are listed as joined "before this list began".
- Dashboard: the Miner control panel scrolls when its controls don't fit, so the GPU line and error messages
  are no longer cut off on smaller screens.
- 17 new tests: 101 in total (91 for the coin and pool, 10 for the website and block explorer).
- **Glory dashboard** (every new number is a real reading from the chain, this node's miner, the pool, GitHub or
  the website; nothing is estimated):
  - **Block Found blast:** when a block paid to your address lands on the chain, a gold burst, rings and rays fill the
    screen with the height and reward, plus confetti and a **gong** (a sound made in the browser; no sound file).
    A pool share that solves a block gets its own "POOL BLOCK!" blast. The 🔔 button in the header turns the gong off/on
    (remembered). Browsers only play sound after you have clicked the page once.
  - **Ascension ranks:** Mortal → Hero (1 block) → Demigod (100) → God of SHAME (1,000), with an emblem for each rank and
    a progress bar to the next. Blocks counted = blocks on the chain paid to your address, plus blocks your shares
    solved on the pool (recorded by this PC). Ranking up plays an "ASCENDED!" blast.
  - **Trophy shelf:** 1st block, 100 blocks, 24 h run (24 hours of mining without stopping) and Cool day (a 24-hour run
    with every nvidia-smi reading under 90°C). Runs and pool-solved blocks are saved in `glory.json` in the node's data
    folder. Locked trophies show your progress.
  - **The Forge:** the GPU heat panel now has flames that rise with the real GPU temperature, topping out at the 93°C
    emergency pause, above the existing 87 / 90 / 93°C bar.
  - **Heartbeat:** under the power core, your measured hashrate drawn as a pulse (one beat per real reading).
    Flat when you are not mining.
  - **Block river:** a strip under the KPIs with the latest blocks flowing past; yours glow gold and say YOU, hourly fee
    blocks are marked FEE, and each one links to the explorer. Hover to stop it.
  - **Fortune meter:** the real time since the last block, against the 30-second target (the white mark).
  - **Hall of Heroes:** the pool miner list, renamed, with 🥇🥈🥉 for the top three. A miner that joins the pool while the
    page is open gets a welcome message.
  - **First-block welcome:** when any address mines its very first block, the dashboard welcomes it. `/recent` now
    says `miner_first` for each block.
  - **Open treasury:** the supply panel now shows the developer address (with a copy button), the total collected so far
    (developer fees + network fees, split on hover) and how many hourly payouts there have been, read from the chain.
  - **Your kingdom:** the nodes panel now opens with connected nodes, miners on the pool, website views and GitHub
    downloads. Views come from the website's own counter (`/api/stats`, the website on this PC first, then the
    official one); downloads from the website's GitHub figures, or straight from the GitHub releases API for
    `brucebogue35-web/MAIN-ShameCoin-v3.0.0`. Refreshed every 10 minutes.
  - Halving countdown now shows days, hours and minutes.
  - New node endpoints: `/glory?address=`, `/treasury`, `/kingdom`.
  - Eco mode freezes all the new movement as well. The header fits on one line on a 1366-pixel laptop (the fortune
    meter replaces the "Last block" pill there).
- 4 more tests for the glory dashboard: 90 in total (83 for the coin and pool, 7 for the explorer).

## 4.0.0 — New developer address; SHAME COIN restarts as a new network
- **New public IP:** the official node and pool are now at `118.82.234.81` (node `118.82.234.81:19420`,
  pool `stratum+tcp://118.82.234.81:3333`); the official website address is unchanged.
- **Developer address is now `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`**, chosen by the owner, Bruce Bogue.
  It receives the hourly 19,050 SHAME developer fee and all network fees, and only its wallet can sign releases.
- **New genesis block** (the address is locked into it): `007e4f776a3c5d1d04b802d98a16f34ac4398b6e24a6960b2ede313b86c71851`,
  dated 2026-12-08 00:00 NZDT. This is a new network: the chain starts again from block 0, and v3 nodes and
  v4 nodes don't connect to each other. Supply, halving, fees, block time and all other rules are unchanged.
- **No replays from the old network:** transaction signatures now cover the label `SHAMECOIN-tx-v4`, so a
  transaction signed on v3 (or earlier) is rejected on v4.
- **Old data is kept, not mixed in:** a node that finds a v3 `blocks.jsonl` moves it aside to
  `blocks_OLD_NETWORK_<date>.jsonl` and says so; the pool does the same with v3 balances
  (`pool_state_OLD_NETWORK_<date>.json`) and starts fresh. Nothing is deleted.
- **Pool miner on the pool's own PC:** with no `--pool`, the miner now first looks for a pool running on the
  same PC and connects to it directly (`127.0.0.1:3333`). Before, it went to the PC's own public address, which most home routers can't connect back to from inside, so the miner showed
  "cannot connect" forever. The miner window now says at the top which pool it is mining on, and after two
  failed tries explains what to check.
- **Dashboard controls all mining:** a **SOLO / POOL** switch beside START/STOP (dashboard and car-screen view).
  START mines in the chosen mode, inside the node; STOP stops it. In pool mode the dashboard shows the pool,
  shares accepted and any rejected, and a share that solves a block says the pool shares the reward. The
  choice is remembered. `33_MINE_ON_POOL.bat`, `34_STOP_POOL_MINER.bat` and `36_LAUNCH_EVERYTHING.bat` now use
  the same control (no separate pool miner window), and `13_STATUS.bat` shows whether mining is solo or pool.
- 7 new tests: 84 in total (77 for the coin and pool, 7 for the explorer).

## 3.2.0 — Block explorer (same network, no consensus change)
- **SHAME COIN block explorer** at https://bdude.tail08d105.ts.net/explorer, built into the website:
  search by block number, block hash, transaction ID or address; home page with height, hashrate (estimate),
  difficulty, reward, halving, coins mined, next hourly fee payout, latest blocks and transfers; block,
  transaction and address pages (balance, still-locked rewards, totals and full history, 50 per page);
  waiting transactions. Works on phones.
- The explorer reads your node (never changes it), keeps an index in memory, checks for new blocks every
  5 seconds and follows chain reorganisations, so it always matches the node. Visitors never reach the node.
- Pool page links blocks, payments and miners to the explorer; the home page, node dashboard and node list
  (`seeds.json`, new `"explorer"` entry) point to it.
- Full lot: `35_OPEN_EXPLORER.bat`; `25_RUN_TESTS.bat` now runs the explorer tests too.
- 7 explorer tests, including a live chain reorganisation and a check that every address's history adds up
  exactly to the node's balance.
- Windows fix: building the public package (`27_MAKE_PUBLIC_PACKAGE_BRUCE_ONLY.bat`) no longer stops with
  "Access is denied" when the old `dist\public` folder or ZIP is in use (a File Explorer window open in it,
  or OneDrive syncing it). It retries, clears read-only files, and if Windows still won't let go, builds next
  to the old folder and says where. 1 new test.
- Windows fix (found by running the tests on Windows 11): Windows' clock only moves every ~15 ms, so a node
  seen both ways in the same tick could show its older block height on the Connected nodes table. A tie now
  keeps the higher height. The GPU miners also time each batch with the high-precision timer, so intensity and
  the heat guard can never be skipped by a batch that seems to take no time. 1 new test.
- *My stats* on the pool page fills itself in: the pool miner launchers open `/pool?address=<your address>`
  (setting `OPEN_POOL_STATS`), the page remembers the address and refreshes your stats every 15 seconds.
- Full lot: `36_LAUNCH_EVERYTHING.bat` starts everything in one click, in order (node, pool, website and
  explorer, tunnel, GPU mining on the pool, dashboard), each step waiting for the one before;
  `LAUNCH_MODE=solo` mines solo instead.
- 77 tests in total: 70 for the coin and pool, 7 for the explorer. On Windows 7 of them are skipped unless a
  C compiler is installed (they compile the GPU kernel as C to check it).

## 3.1.1 — Pool hardened: crash-proof payouts, no false bans, tested to destruction
- **Payouts can never be paid twice or lost.** Each payout is saved with its signed transaction *before* it is
  sent, then followed until it has 3 confirmations. If the pool or the PC stops mid-payout, or the node restarts
  and forgets pending transactions, the same signed transaction is re-sent (same number, so it can only ever
  confirm once). If the pool wallet's number was used by another transaction, the amount goes back on the
  miner's balance and is paid again.
- **Fast GPUs are never banned.** Before, a miner sending more than 30 shares a second could get its whole IP
  blocked for 10 minutes. Now extra shares are simply not counted, a share that solves a block is *always*
  accepted, the miner asks for harder shares by itself (`mining.suggest_difficulty`), and an IP is only blocked
  after 5 misbehaving connections in 10 minutes (one bad rig no longer takes down a whole farm).
- Miners finding no shares get easier work automatically (before, a slow GPU could wait forever).
- The pool miner notices a dead or frozen pool (no message for 2 minutes, or shares unanswered for 1 minute) and
  reconnects by itself; messages split across network packets are never lost.
- One slow or stuck miner can no longer hold up new work for everyone else (each connection has its own sender).
- A pool block is only called orphaned when the node shows a different block, never just because the node was
  unreachable. A block the node took but whose answer was lost is still credited.
- On payout blocks only the miner reward is shared, never the hourly developer + network fee payment.
- `pool_state.json` keeps a backup copy; a damaged file loads the backup, and the pool refuses to start rather
  than start everyone at zero. Windows: a second pool can't silently take the same port.
- Clear messages: node not running, port already in use, wrong address, `--file pool` finds `wallets\pool.json`.
- 13 new tests (68 in total), plus a crash test with real processes (pool killed twice, node killed once,
  79 blocks): every payout matched the blockchain to the last blush, none twice, no rejected shares, no bans.

## 3.1.0 — Official mining pool (same network, no consensus change)
- **Mining pool built in.** `python shame.py pool` runs a stratum pool beside your node (port 3333):
  PPLNS payouts, 1% fee, 10,000 SHAME minimum payout every 10 minutes, balances after 12 confirmations,
  per-connection share difficulty, flood/ban limits, and all balances saved across restarts.
- **Pool mining for the GPU miner.** `python shame.py pool-mine` (and `8_MINE_ON_POOL.bat`) mines on a pool with
  the same self-test, heat guard and intensity as solo mining, re-checks every share on the CPU, and reconnects
  by itself. With no `--pool` it uses the official pool from the official node list.
- **Official pool:** `stratum+tcp://180.189.212.232:3333`, listed in `seeds.json` (`"pools"`).
- **Pool page on the official website** (`/pool`): stratum address, terms, live pool figures, blocks, payments,
  top miners, and a *My stats* lookup by address. The website reads the pool's local stats port (19421).
- Full lot: `31_START_POOL.bat`, `32_STOP_POOL.bat`, `33_MINE_ON_POOL.bat`, `34_STOP_POOL_MINER.bat`, and pool
  settings in `EVERYTHING_SETTINGS.txt`. SHAMECOIN folder: `8_MINE_ON_POOL.bat`, `9_START_POOL.bat`.
- 6 new tests (55 in total), including an end-to-end pool run that pays two miners on chain.
- Same genesis and rules as 3.0.0: v3.0.0 and v3.1.0 nodes are one network.

## 3.0.0 — 19,050 SHAME developer fee; all fees paid once an hour (new network)
- Developer fee is now **19,050 SHAME** every 120 blocks (about once an hour), taken from that block's reward,
  while the reward is at least 19,050 SHAME (the first 14 halving periods, about 28 years).
- **Network (transaction) fees are now saved up and paid once an hour**, together with the developer fee, in one
  payment to `Sk5qGYc9L6zm8r4Nud2aDHXUNYouCNNjp1` every 120th block. Miners still never receive transaction fees.
  Every node keeps the running total and rejects blocks that pay early, short, or to anyone else (3 new tests).
- `/info` shows the network fees saved so far; the dashboard shows them beside the hourly payout countdown.
- **New genesis block** `04778182…2075ae`. v2.x nodes are a different network and won't sync with v3.

## 2.1.2 — Dashboard makeover: everything on one screen
- Complete dashboard redesign. Every panel fits one screen with no scrolling, from 1280×720 up to large monitors,
  in a planned grid: a top strip of 8 live numbers, then miner control, hashrate, halving and nodes, then the
  raw power core, block times, GPU heat, supply and dev fee, and latest blocks.
- See-through glass cells over a full-colour moving background (soft colour clouds, a slow rainbow swirl and
  stars). Still GPU-friendly: no blur or backdrop filters, motion is transform-only, everything pauses when
  hidden or in Eco mode.
- Charts redraw whenever their panel changes size. Long values (earned, rewards, supply) get full-width rows so
  nothing important is cut off. Narrow screens stack the same panels and scroll.
- The cockpit view now fills the screen exactly as well, including 800×480 car screens.

## 2.1.1 — Every action as its own .bat file
- New full-lot bundle: 27 numbered .bat files, one per action, listed in `00_LIST_OF_BAT_FILES.txt` and in a
  numbered menu (`00_MENU.bat`). Start the node and GPU miner, the website and the Cloudflare tunnel one at a
  time yourself (04, 06, 07), open the dashboard, cockpit or website, check status (13), stop each part
  (17 to 21), or do it all at once (22).
- Settings in `EVERYTHING_SETTINGS.txt` (public IP, peer, mining, intensity, tunnel mode, dashboard view).
- Official website: **https://bdude.tail08d105.ts.net/** (Tailscale Funnel). Named in the README, the website and its config.
- **Official node list:** mainnet nodes read `https://bdude.tail08d105.ts.net/seeds.json` at start and every 10
  minutes and connect to the nodes it lists, so new miners join the network with nothing to type. Only nodes with
  the same genesis block are used. `--no-seeds` switches it off. The full lot writes the list from `PUBLIC_IP` (2 new tests).
- **Tailscale Funnel** option for a free, FIXED website address (`https://your-pc.tailXXXX.ts.net`): `28` installs
  Tailscale and logs in, `29` turns Funnel on for the website, `30` turns it off. `TUNNEL=tailscale` for 22.
- Only the website port goes through the tunnel; the .bat files refuse to tunnel the node port 19420.
- Block file: if the node is closed half-way through saving a block, the next block now starts on a fresh line,
  so no later blocks are lost (new test).

## 2.1.0 — Psychedelic dashboard and car cockpit
- New **PSYCHEDELIC** dashboard: a rotating rainbow background, a live **Raw power core** energy storm driven by
  your real hashrate, intensity and GPU temperature, and colour-coded charts and tiles.
- More information: your share of the network and expected blocks per hour (estimates), GPU power draw in watts,
  GPU utilisation, a halving clock with the exact next reward, block-time average, fastest and slowest, hashrate
  peak, average and total hashes, and a GPU heat-and-power panel with the heat-guard limits and temperature line.
- New **COCKPIT** view for car and tablet screens: hashrate speedometer, temperature, intensity and power
  gauges, centre console with START/STOP, a supply fuel bar and warning lights. Full screen and keep-awake.
  Open it with `/#cockpit`.
- The miner status now reports the heat-guard limits, so the dashboard shows the real values.
- Built to stay light on the GPU: no blur filters, effects capped at 30 frames a second, paused when hidden or
  in Eco mode. Consensus rules are unchanged from 2.0.0 (same network and genesis).

## 2.0.0 — 900 trillion supply, halving every 2 years (new network)
- Maximum supply is now **900,000,000,000,000 SHAME**.
- The block reward **halves every 2 years** (every 2,103,840 blocks at 30 seconds). Each 2-year period mints half
  of what is left: 450 trillion, then 225 trillion, then 112.5 trillion, and so on.
- Starting reward: **213,894,592.74469541 SHAME** per block. Rewards end after 55 halvings (about 110 years).
- Owner and sole developer: **Bruce Bogue**. The developer fee (500 SHAME every 120 blocks) and every network
  (transaction) fee go to the same address, `Sk5qGYc9L6zm8r4Nud2aDHXUNYouCNNjp1`.
- **New genesis block** `0a431dab…eeaf0`. v1.x nodes are a different network and won't sync with v2.
- Dashboard and `/info` show the current reward and the next halving block.

## 1.7.5 — Connected nodes
- Each node now tracks which other nodes are connected (contact in the last 60 seconds, inbound or outbound) and
  how many, using a random node ID per node so nothing is counted twice.
- Saved every 5 seconds to `connected_nodes.txt` and `connected_nodes.json` in the node's data folder.
- Dashboard: **Connected nodes** tile and a table of connected nodes. `/info` has `connected_nodes` and `/peers`
  has the full list. Inbound IP addresses are hidden from remote viewers.
- Website live stats show the connected-node count when self-hosted.

## 1.7.4 — Website included, free hosting
- The SHAME COIN website is now in `docs/index.html`, ready for free GitHub Pages hosting. On
  `USERNAME.github.io/SHAMECOIN` it finds the repository by itself and shows live GitHub release downloads
  and stars. An optional free GoatCounter visitor count is supported.

## 1.7.3 — GPU intensity 100% by default
- Default GPU intensity is now **100%** (was 85%): the dashboard slider, `3_START_NODE_AND_GPU_MINE.bat`,
  `7_GPU_MINER_CONSOLE.bat`, `node --mine` and `mine` all start at 100%. You can still choose 25 to 100%.
- The heat guard is unchanged: it reduces from 90°C, pauses at 93°C and resumes at 87°C.

## 1.7.2 — Resume at 87°C
- After the 93°C emergency pause, mining resumes at **87°C** (was 85°C). Intensity also climbs back up at 87°C
  or below. Reduce point (90°C) and emergency pause (93°C) unchanged.

## 1.7.1 — Heat guard at 90°C
- GPU intensity now starts reducing at **90°C** (was 85°C), and climbs back up at 85°C or below (was 80°C).
  The emergency pause at 93°C is unchanged; mining resumes from it at 85°C.

## 1.7.0 — GPU-only mining
- SHAME COIN is now mined **on the GPU only**. The CPU miner, `3_START_MINER.bat` and
  `7_START_NODE_AND_MINE.bat` were removed.
- `python shame.py mine` and `node --mine` now run the GPU miner. The node refuses CPU mining requests.
- Dashboard: GPU controls only (intensity slider and GPU status). It checks for a GPU on load and refuses START
  without one.
- Launchers renumbered: `3_START_NODE_AND_GPU_MINE.bat`, `7_GPU_MINER_CONSOLE.bat`.

## 1.6.4 — GitHub public edition
- `python shame.py release package` now builds two public editions: the public ZIP for sharing, and a
  **GitHub public edition** ready to upload as a public repository. The GitHub edition adds `.gitignore`,
  `.gitattributes` and a verify-only GitHub check (release fingerprints, SHAMEHASH known-answer, locked genesis
  and developer address, on Windows and Linux).
- Public editions get a public README, with the developer-only sections (signing, uploading, tests) removed.
- README fix: Python row no longer claims Windows testing that hasn't happened yet.

## 1.6.3 — Public package
- `python shame.py release package` (or `MAKE_PUBLIC_PACKAGE_BRUCE_ONLY.bat`) builds a clean public ZIP in `dist/`
  with only what users need to run SHAME COIN. It has its own `CHECKSUMS.txt` and is signed with the developer
  wallet when that wallet is given.
- The public package leaves out the tests, the GitHub workflow, developer launchers and git settings.

## 1.6.2 — Easier release signing
- Fixed: typing the developer address at the signing prompt crashed with "FileNotFoundError". The signer now
  accepts the wallet **file path** *or* the **address**. Given the address, it searches the loaded and recent
  wallets, then Desktop, Documents and Downloads (including OneDrive), a few folders deep, for that address's
  wallet file. Pressing Enter opens a file picker.
- Paths pasted with quotes now work.
- A missing file now gives a clear message instead of a Python traceback, anywhere in `shame.py`.

## 1.6.1 — GitHub-ready
- Added `requirements.txt` (GPU: pyopencl, numpy) and `requirements-dev.txt`. The core still needs only Python.
- Added `.gitattributes` so every file is byte-identical after a git clone on any OS. This keeps
  `CHECKSUMS.txt` and the release signature valid.
- Expanded `.gitignore`, so wallets, `settings.json` and blockchain data can never be uploaded.
- Added a GitHub Actions workflow that runs the tests on Windows and Linux (Python 3.10 and 3.12) and checks
  the release fingerprints.
- Added `CHANGELOG.md`, `SECURITY.md` and `CONTRIBUTING.md`, and GitHub upload steps in the README.

## 1.6.0 — Developer address permanently locked
- Developer address `Sk5qGYc9L6zm8r4Nud2aDHXUNYouCNNjp1` hard-coded and paid by the genesis block.
- Mainnet genesis checkpoint `08553a83…8c92ce`. Edited copies refuse to start.
- Address setter tool removed.
- Release fingerprints (`CHECKSUMS.txt`) and developer-only release signing / verification.

## 1.5.1 — Dashboard shows only real numbers
- Removed count-up animations, placeholder zeros, rounded abbreviations and the exaggerated supply bar.
- Network hashrate labelled as an estimate.

## 1.5.0 — GPU mining and 30-second blocks
- OpenCL SHAMEHASH kernel and GPU miner: detect, compile and self-test before mining, 85% intensity, and a heat
  guard (ease off at 85°C, pause at 93°C).
- Target block time 30 s, LWMA window 60 blocks, developer fee every 120 blocks (about once an hour).
- Lighter dashboard (no blur effects), Eco mode, pausing when hidden.

## 1.4.0 — Mining keeps going when minimised; Start/Stop; new dashboard
- Fixed the miner pausing when minimised: QuickEdit off, Windows power throttling opt-out, stay awake, and
  non-blocking logging.
- Start / Stop mining from the dashboard; redesigned live dashboard.

## 1.3.0 — Wallet Manager
- Create an address and save it in any folder; load a wallet from any folder.
- New wallets require a password of at least 5 characters.

## 1.2.0 — Developer fees
- 500 SHAME developer fee per hour plus all transaction fees, enforced by every node.

## 1.1.0 — Flat reward
- 10,000 SHAME per block, never halves. Maximum supply 588,000,000,000 SHAME.

## 1.0.0 — First release
- New blockchain, SHAMEHASH algorithm, node, CPU miner, wallets, dashboard and tests.
