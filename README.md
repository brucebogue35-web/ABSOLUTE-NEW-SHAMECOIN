# SHAME COIN (SHAME) — SHAMEHASH proof-of-work

<img src="docs/logo.png" width="160" alt="SHAME COIN logo">

**A new cryptocurrency created and developed by Bruce Bogue — Auckland, New Zealand, 2026.**
**Owner and sole developer: Bruce Bogue.**
**Official website: https://brucebogue35-web.github.io/**

**Easiest way to mine (Windows): download `SHAME_MINER.exe` from [Releases](https://github.com/brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN/releases/latest), double-click it and paste your SHAME address.** It mines on the official pool with your GPU. No Python needed. If Windows says "Windows protected your PC", click *More info*, then *Run anyway*. `SHAME_MINER.exe` from the official Releases page is the only official SHAME COIN .exe.

Version 4.0.1. Python 3.10 or newer. The node, wallets and dashboard need nothing else installed. Mining is
**GPU only** and needs `pyopencl` and `numpy` (`INSTALL_GPU_SUPPORT.bat`). Built for Windows 11 with Python 3.12.

---

## Requirements

| What | Needed |
|---|---|
| **Python** | 3.10 or newer. Built for Windows 11 with Python 3.12; tested on Ubuntu 24.04 with Python 3.11 to 3.13. Get it from python.org, and tick "Add python.exe to PATH" during install. |
| **Node, wallets, dashboard** | Nothing else. They use only Python's standard library. |
| **Wallet Manager window** | tkinter, which comes with the python.org Windows installer |
| **Mining (GPU only)** | SHAME COIN is mined **on the GPU only**. You need an OpenCL GPU with an up-to-date driver (NVIDIA drivers include OpenCL), plus `pyopencl` and `numpy`: `python -m pip install -r requirements.txt`, or double-click `INSTALL_GPU_SUPPORT.bat` |
| **GPU heat guard readings** | `nvidia-smi`, which comes with the NVIDIA driver (optional; without it mining continues with no temperature readings) |

<!-- DEV-ONLY -->
**Running the tests (developer edition):** nothing extra is needed: `python -m unittest discover -s tests -v`.
A C compiler (gcc or clang) is optional and adds the GPU-kernel-as-C checks.
<!-- /DEV-ONLY -->

## Get it from GitHub

```
git clone https://github.com/brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN.git SHAMECOIN
cd SHAMECOIN
python -m pip install -r requirements.txt      (only for GPU mining)
python shame.py release verify                 (checks this is the official, signed release)
```
On Windows you can also click **Code → Download ZIP** on the GitHub page, unzip it, and double-click the `.bat` files.

## Installing on Linux

### Which Linux to use
| Linux | Use it? | Why |
|---|---|---|
| **Ubuntu 24.04 LTS** (Desktop or Server) | **Recommended** | SHAME COIN was built and tested on Ubuntu 24.04.5 LTS: all automated tests, live nodes, mining and the dashboard. Its standard Python is 3.12, the same as on your Windows PC. "LTS" means it gets security updates for years. |
| Ubuntu 22.04 LTS | Works | Its standard Python is 3.10, the minimum SHAME COIN needs. |
| Debian 12 | Works | Its standard Python is 3.11. |
| Linux Mint 22, Pop!_OS 24.04 | Works | Both are built on Ubuntu 24.04, so follow the Ubuntu steps. |
| Older systems (Ubuntu 20.04, Debian 11 and earlier) | Not recommended | Their standard Python is older than 3.10. |

Only Ubuntu 24.04 has actually been tested. The others are expected to work because they meet the Python
3.10 requirement. On any Linux, check with `python3 --version`: it must say 3.10 or higher.

For a **GPU miner**, use Ubuntu 24.04 Desktop. NVIDIA's Linux drivers are easiest to install there.

### Step 1: install the basics (Ubuntu / Debian / Mint)
Open a terminal and run:
```
sudo apt update
sudo apt install -y python3 python3-venv python3-tk git
```
`python3-tk` is only needed for the Wallet Manager window. Without it, `python3 shame.py wallet-manager --text`
gives the same features as a text menu.

### Step 2: get SHAME COIN
```
git clone https://github.com/brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN.git SHAMECOIN
cd SHAMECOIN
python3 shame.py release verify
```
(Or download the ZIP from GitHub and `unzip` it.) `release verify` confirms the files are the official, signed
release.

### Step 3: create a wallet, start the node, mine
The `.bat` launchers are for Windows. On Linux, use the same commands with `python3`:
```
python3 shame.py wallet-manager              create or load a wallet (window, or add --text)
python3 shame.py node --open                 start the node; opens the dashboard in your browser
python3 shame.py node --open --mine          node + start GPU mining straight away (needs Step 4 first)
python3 shame.py wallet balance              your balance
python3 shame.py wallet send --to S... --amount 12.5
```
The dashboard is at http://127.0.0.1:19420/, with the same START / STOP buttons as on Windows.

### Step 4: GPU mining on Linux (needed to mine)
1. Install the NVIDIA driver, which includes OpenCL, and the OpenCL loader:
   ```
   sudo ubuntu-drivers install
   sudo apt install -y ocl-icd-libopencl1 clinfo
   sudo reboot
   ```
2. After the reboot, `nvidia-smi` should list your GPU and `clinfo -l` should show an NVIDIA platform.
3. Install the GPU packages inside a virtual environment. Ubuntu 24.04 and Debian 12 don't allow `pip` to
   install into the system Python:
   ```
   cd SHAMECOIN
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   python shame.py gpu-detect --selftest
   ```
   It must say `READY` and `GPU self-test passed` before GPU mining will start.
4. Mine with `python shame.py node --open --gpu --intensity 100`. Run `source .venv/bin/activate` again in each
   new terminal first.

GPU mining on Linux hasn't been tested on a real graphics card yet. Detection refuses to mine if anything is
missing, and says what.

### Keeping it running on Linux
* Minimising the terminal or browser doesn't stop mining. **Closing the terminal does.** To keep the node
  running after you close the terminal, use `tmux`:
  ```
  sudo apt install -y tmux
  tmux new -s shame
  source .venv/bin/activate
  python shame.py node --mine
  ```
  Press `Ctrl+B` then `D` to leave it running. `tmux attach -t shame` brings it back.
* Stop the computer sleeping while mining: on Ubuntu Desktop, set **Settings → Power → Automatic Suspend**
  to Off.
* Running a public node for other PCs: `python3 shame.py node --public --public-url http://THIS-PC-IP:19420`,
  and open the port if the firewall is on: `sudo ufw allow 19420/tcp`.

<!-- DEV-ONLY -->
### Running the tests on Linux
```
sudo apt install -y build-essential      (optional: adds the GPU-kernel-as-C checks)
python3 -m unittest discover -s tests -v
```
<!-- /DEV-ONLY -->

## 1. What SHAME COIN is

* **A new coin with its own blockchain.** It starts from its own genesis block, so it isn't a fork or copy of
  any other coin.
* **Its own algorithm, SHAMEHASH.** This is a new memory-hard proof-of-work hash. See `WHITEPAPER.md`.
* **900 trillion SHAME maximum supply, halving every 2 years.** Each 2-year period mints half of what is left.
* **Owned and developed by Bruce Bogue alone.** Every developer fee and network fee goes to his one address.
* **Full node** with a live, animated **web dashboard** that has **Start / Stop mining** buttons.
* **GPU-only mining:** an OpenCL GPU miner, 100% intensity by default, detected and self-tested before it
  mines. It keeps going when minimised. There is no CPU miner.
* A **Wallet Manager** window and command-line tools.

## 2. Coin rules (consensus)

| Rule | Value |
|---|---|
| Name / ticker | SHAME COIN / SHAME |
| Algorithm | SHAMEHASH v1 |
| Block time | **About 30 seconds.** Difficulty adjusts every block, looking back over the last 60 blocks (about 30 minutes). |
| Maximum supply | **900,000,000,000,000 SHAME** (900 trillion, hard cap) |
| Halving | **Every 2 years** (every 2,103,840 blocks). Each 2-year period mints **half of what is left**: 450 trillion in years 0–2, 225 trillion in years 2–4, 112.5 trillion in years 4–6, and so on. |
| Block reward | **213,894,592.74469541 SHAME per block** for the first 2 years, then halved every 2 years (106,947,296.37 in years 2–4, 53,473,648.18 in years 4–6, …). |
| Rewarded blocks | 115,711,200 (55 halving periods, about 110 years). After that, miners earn transaction fees only. |
| Total ever mined | 899,999,999,999,999.35 SHAME (0.65 SHAME under the cap, from rounding to the smallest unit) |
| Smallest unit | 1 blush = 0.00000001 SHAME |
| Premine | None. Every coin is mined. |
| Mined coins unlock after | 10 blocks |
| Addresses | Start with **S** |
| Network port | 19420 |

## 3. Owner and fees — everything paid to Bruce Bogue

SHAME COIN is owned and developed by **Bruce Bogue** alone. He holds the copyright, the only key that can
sign official releases, and the address every fee is paid to. Nobody else is an owner.

| Fee | Amount |
|---|---|
| Developer fee | **19,050 SHAME every 120 blocks (about once an hour at 30-second blocks)**, taken from that block's reward. The miner gets the rest of that block's reward. Paid while the block reward is at least 19,050 SHAME (the first 14 halving periods, about 28 years). |
| Network (transaction) fees | **Every transaction fee**, forever, goes to the developer, not the miner. Every node saves them up and they are paid out **once an hour**, in the same block as the developer fee. |
| When | **Once an hour**: every 120th block pays the developer fee and the saved-up network fees together, in one payment. |
| Paid to | The same address for both: the new developer wallet `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9` from block **24,000** (before that, `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`) |

* These are consensus rules. Every node checks every block and rejects any block that leaves out, shrinks or
  redirects the developer fees. Editing the miner won't remove them.
* The 19,050 SHAME comes out of the block reward, so the 900,000,000,000,000 SHAME cap still holds.
* The fee is paid **per network**. It's 19,050 SHAME an hour however many people are mining. The blockchain can't
  see how many miners are running, so it can't charge each one separately.
* The miner prints the fees when it starts, and the node dashboard shows them.

### Developer address (permanent)
From block **24,000** all developer fees go to Bruce Bogue's **new developer wallet `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9`**
(v4.1.0, 19 December 2026). Blocks 1 to 23,999 paid the genesis address `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`, which
stays locked into the genesis block, so the chain, its history and every balance are unchanged.
**Every node must run v4.1.0 before block 24,000**: an older node rejects the first payout to the new wallet
and drops off the network.

* **Hard-coded** in `shamecoin/params.py`. The tool that used to set it has been **removed**, so no launcher,
  command or dashboard setting can change it.
* **Locked into the genesis block.** Block 0 pays the genesis address, so the address is part of the genesis block's
  ID: `007e4f776a3c5d1d04b802d98a16f34ac4398b6e24a6960b2ede313b86c71851`.
* **Edited copies refuse to run on mainnet.** If anyone edits the address, the genesis block changes and no
  longer matches the built-in checkpoint. The node stops with "This copy of SHAME COIN has been modified".
  Even if someone edits the checkpoint too, their copy is a **different network**. Real SHAME COIN nodes check
  the genesis ID before syncing and never connect to it, so it can't touch this chain or its fees.
* **Every node checks every block.** A block that doesn't pay the developer fees to the right address for its
  height (the genesis address before block 24,000, the new wallet from then on) is rejected.

To be straight about it: no software can stop a person editing files on their own PC. What the points above do
is make an edited copy useless on the SHAME COIN network. To prove which copies are really yours, sign your
releases (next section).

### Official releases: signed by Bruce only
* `CHECKSUMS.txt` holds a SHA-256 fingerprint of every file.
* `VERIFY_RELEASE.bat` (`python shame.py release verify`) lets anyone check that every file matches and the
  signature belongs to the developer wallet `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9`. It names any MODIFIED or
  MISSING file. The node also shows this status when it starts. Only the holder of that address's private
  key (Bruce Bogue) can produce a valid signature, so "OFFICIAL RELEASE" means the files are exactly as he
  released them.

<!-- DEV-ONLY -->
* `SIGN_RELEASE_BRUCE_ONLY.bat` signs the fingerprints with the private key of `SNfy…crv9` (the new developer wallet). **Any other wallet
  is refused.** At the `Wallet:` prompt, enter **any one** of: the wallet **file path** (for example
  `C:\Users\bruce\OneDrive\Desktop\and\shame_wallet.json`), **or** the address
  `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9` (its wallet file is then searched for in your loaded and recent wallets
  and in Desktop, Documents and Downloads, including OneDrive), **or** just press Enter to pick the file in a
  window. Command line: `python shame.py release sign --file <path or address>`. It writes
  `RELEASE_SIGNATURE.json`. Sign as the very last step before sharing, and change nothing afterwards.
* **Public package:** `MAKE_PUBLIC_PACKAGE_BRUCE_ONLY.bat` (or `python shame.py release package --sign`) builds
  a clean, signed ZIP for the public in the `dist` folder. `python shame.py release package --github --sign`
  builds the **public GitHub edition**: the same public files plus `.gitignore`, `.gitattributes` and a
  verify-only GitHub check, with this README minus the developer-only sections.
* This ZIP comes with `CHECKSUMS.txt` but **not yet signed**, because signing needs your private key, which only
  you have.
<!-- /DEV-ONLY -->

## 4. Wallets and passwords

### Wallet Manager (`1_WALLET_MANAGER.bat`)
* **Create new address…** makes a brand-new SHAME address and saves its wallet file **in any folder you
  choose**, such as OneDrive Documents, a USB stick or another drive. The suggested folder is
  `Documents\SHAME COIN Wallets`.
* **Load wallet file…** opens an existing wallet file **from any location**. The file is checked first, and
  missing, damaged or tampered wallet files are refused.
* **Recent wallets** switches between wallets you've used before.
* **Copy address**, **Refresh balance**, **Send SHAME…** and **Open wallet folder** are also in the window.
* **The loaded wallet is the active wallet.** The miner, balance and send tools all use it automatically.
  The path to it is remembered in `settings.json`. The wallet file itself stays where you saved it.
* Wallet files are **never overwritten**. Creating a wallet over an existing file is refused.

If the window can't open on a PC, use the text version: `python shame.py wallet-manager --text`.

### Password rule
* **Every new wallet must have a password of at least 5 characters.**
* **Any letters, numbers or symbols are allowed**, for example `Q!7#z`, `%&*!z` or `ñé€£¥`. Longer is safer.
* You type the password twice. Passwords are case-sensitive.
* The password is needed to **send** SHAME. Mining and checking balances don't need it.
* The private key is encrypted with scrypt. **If you forget the password, the coins can't be recovered.**

### Back up your wallet files
Anyone with your wallet file and password can spend your SHAME. If you lose the file, the coins are gone.
Keep copies in at least two safe places.

## 5. Mining and the dashboard

### Start / Stop mining from the dashboard
Run `2_START_NODE.bat`. The dashboard opens in your browser at http://127.0.0.1:19420/.
* The big **START** button starts **GPU mining** to the payout address shown, which is your loaded wallet by
  default. Press it again (**STOP**) to stop. If no GPU is detected, START refuses and shows why.
* Choose the **GPU intensity** (25 to 100%, default 100%) with the slider before starting.
* **Mining runs inside the node, not inside the browser.** You can minimise or close the browser, or minimise
  the node window, and it keeps mining. Closing the node window stops it.
* `3_START_NODE_AND_GPU_MINE.bat` starts the node **and begins GPU mining straight away**.
* Start and Stop only work on the PC running the node. Other PCs on your network can view the dashboard but
  can't control your miner.

### Block timing (about 30 seconds)
The network aims for one block every 30 seconds. Every block, the difficulty is recalculated from the last 60
blocks. If blocks come too fast it gets harder, and if they come too slowly it gets easier.

Simulation results (10 runs × 1,200 blocks at a steady hashrate, using the real difficulty code):

| Measured | Result |
|---|---|
| Average block time, per run | 30.1 to 30.3 s |
| Median block | 20.5 s |
| 10% of blocks faster than | 3.1 s |
| 10% of blocks slower than | 70.0 s |

Individual blocks vary a lot because finding a block is luck. It's the average that holds at 30 seconds.
In a simulated sudden 50× jump in hashrate, the first 20 blocks afterwards averaged 0.6 to 1.5 s. It then
took 103 to 152 blocks (10 runs) before the 20-block average was back above 25 s.

### What the dashboard shows
Open **http://127.0.0.1:19420**. It has two views, switched with the **DASHBOARD** and **COCKPIT** buttons at the top right:

**DASHBOARD view (the main dashboard): everything on one screen**
* The whole dashboard fits one laptop or desktop screen with no scrolling (from 1280×720 up to large monitors).
  Panels sit in a planned grid, as see-through glass cells over a moving storm of colour.
* **Top strip, 8 live numbers:** block height, network hashrate (estimate), your share of the network
  (estimate, with expected blocks per hour), difficulty, block reward, GPU power draw (watts, from
  nvidia-smi), connected nodes, and mempool.
* **Look:** every panel is clear glass over swirling spiral stripes in red, orange, green, blue, purple, teal
  green, dark purple, lawn green, fluorescent yellow and red-orange, in three layers turning different ways. The
  stripes are drawn once and only rotate (light on the GPU); **Eco mode** stops all the motion.
* **Miner control:** a big rainbow-ringed START/STOP button with a **SOLO / POOL** switch (solo: blocks pay you
  directly; pool: mine on your pool, or the official one), your live hashrate, blocks found (shares accepted in
  pool mode), mining time,
  SHAME earned this session (in pool mode: **your pool balance**, which is what the pool holds for your payout
  address, plus how much is still confirming and how much it has paid you so far, updated every 10 seconds, even
  while stopped; the label counts down to the next payout, or says why a payout is waiting), the GPU intensity slider, payout address, and a GPU line with the card,
  temperature and current intensity.
* **Block river and Fortune meter:** a strip under the top numbers with the latest blocks flowing past (yours
  glow gold and say YOU, hourly fee blocks say FEE, each links to the explorer; hover to stop it), and the real
  time since the last block against the 30-second target.
* **Hall of Heroes:** every miner on the pool right now, busiest first, with 🥇🥈🥉 for the top three: address, hashrate, share of the
  pool, workers and unpaid SHAME, with a green dot for miners who sent a share in the last 90 seconds and your own
  row marked YOU. When the list is longer than the panel it scrolls by itself; hover over it to stop it, and click
  an address to open it in the block explorer. The node asks a pool running on this PC first, otherwise (on
  mainnet) the official pool through the official website. Eco mode stops the scrolling so you can scroll by hand.
* **Ascension:** your rank from the blocks you've really mined: Mortal → Hero (1 block) → Demigod (100) →
  God of SHAME (1,000), with an emblem and a progress bar to the next rank. Blocks counted are the blocks on the
  chain paid to your payout address plus blocks your pool shares solved (recorded by this PC).
  **Trophy shelf:** 1st block, 100 blocks, 24 h run (24 hours of mining without stopping) and Cool day (a 24-hour
  run with every temperature reading under 90°C). Runs and pool-solved blocks are kept in `glory.json` in the
  node's data folder. Locked trophies show your progress.
* **Halving:** which 2-year period it is, blocks to the next halving, progress bar, the next halving block, an
  estimated time to it in days, hours and minutes, and the exact reward now and after the halving.
* **Your kingdom:** connected nodes, miners on the pool, website views (from the website's own counter) and
  GitHub release downloads, then every connected node on port 19420: node ID, direction, height and when it was
  last seen.
* **Raw power core:** a live energy storm whose rings, sparks and lightning grow with your real hashrate and
  intensity, and turn from rainbow to orange and red as the real GPU temperature rises. Under it, the
  **heartbeat**: your measured hashrate drawn as a pulse, one beat per real reading, flat when you're not mining.
* **Block times:** the last 30 blocks, coloured cyan (faster than 30 s), green (close to it) or magenta
  (slower), with average, fastest and slowest.
* **The Forge (GPU heat):** flames that rise with the real GPU temperature (reaching the top at 93°C), a heat bar with the heat-guard limits (resume 87°C, reduce 90°C, pause 93°C), temperature,
  power, how busy the GPU is, current intensity, and a line of temperature readings taken while the page is open.
* **Open treasury:** SHAME mined so far towards 900 trillion, a countdown ring to the next hourly payout of the
  19,050 SHAME developer fee and the saved-up network fees, the developer address (with a copy button), the total
  collected so far and the number of payouts, all read from the chain.
* **Latest blocks:** a live feed with YOURS and DEV FEE badges.
* **Block Found blast:** when a block paid to your address lands, a gold burst fills the screen with the height and
  reward, with confetti and a **gong** (the 🔔 button in the header turns it off; the browser plays sound only
  after you've clicked the page once). A pool share that solves a block gets a "POOL BLOCK!" blast, and ranking up
  gets "ASCENDED!". Anyone mining their very first block, and new miners joining the pool, get a welcome message.
* On narrower screens or short windows the same panels stack in two columns, or one on a phone, and the page scrolls.

**COCKPIT view (car-style screen)**
* Built like a car instrument cluster for a landscape screen, including small 800×480 car and tablet screens:
  * a big **hashrate speedometer**, whose scale sets itself from your own session peak;
  * a **GPU temperature gauge** with the 87/90/93°C zones;
  * **intensity** and **power (watts)** gauges;
  * a centre console with START/STOP and the SOLO / POOL switch, block height, last block, blocks found, earned, next halving and the
    developer-fee countdown;
  * a **supply "fuel" bar**;
  * **warning lights**: NODE, GPU, MINING, PEERS, COOLING, OVERHEAT and DEV FEE (blinks in the last 5 blocks).
* **Full screen** button, and the screen is kept awake while the cockpit is open (where the browser allows).
* Go straight to it with **http://127.0.0.1:19420/#cockpit**. The dashboard remembers the last view you used.
* To show it on another screen (a tablet or a car screen on your Wi-Fi), start the node with `--public` and open
  `http://YOUR-PC-LAN-IP:19420/#cockpit` there. Mining controls only work on the PC running the node.

**Power use:** the miner shares your GPU with the browser, so the effects are built to cost very little. There are
no blur filters, the background only rotates, and the power core draws at most 30 frames a second and only when
it's on screen. Everything stops when the window is hidden or minimised. **Eco mode** freezes all the effects
so the GPU gets every last hash.
* It works on phone-width screens, and animations turn off if Windows' "reduce motion" setting is on.

### Every number on the dashboard is real
* Numbers change straight to their new value. There are no count-up effects showing in-between numbers that
  never happened. A short glow just marks that a value changed.
* "–" means no data yet. Right after START, your hashrate shows "measuring…" until the first real
  2-second measurement exists.
* Your hashrate is the miner's own count of hashes done in each 2-second window. Blocks found and SHAME earned
  count only blocks the node accepted.
* **Network hashrate is an estimate** and is labelled as one. It's calculated from the difficulty and
  timestamps of the last 30 blocks, because no node can count other people's hashes.
* Numbers are shown in full, for example `726.955` difficulty or `1,153.3 H/s`, not rounded to "1.2K".
* The supply bar is drawn at its true size, so early on it's too thin to see. The exact percentage is printed
  under it.
* GPU temperatures shown before mining include the time they were read.
* Checked in a browser: every figure on the page matched what the node reported, and in 120 rapid samples
  the hashrate never showed a value the miner hadn't measured.

### Why the miner stopped when minimised, and the fix
Three Windows behaviours were pausing or slowing mining:

| Cause | What happened | Fix in v1.4.0 |
|---|---|---|
| **Console QuickEdit mode** | Clicking in a console window, which is easy to do while minimising or restoring it, starts a text selection. Windows then **freezes any program that writes to that window**. The miner prints a status line every 10 seconds, so it froze. No new blocks were fetched or submitted until a key was pressed. | QuickEdit is switched off automatically for the node and miner windows. All log output also goes through a background writer (`shamecoin/log.py`), so even a frozen window can never hold up mining. |
| **Windows 11 power throttling / "efficiency mode"** | Windows runs minimised and background programs on slow efficiency settings, especially on a laptop on battery, so the hashrate collapses. | The node, the miner and every hashing worker process opt out of power throttling (`shamecoin/gpu.py              GPU detection, self-test, 100% intensity default, heat guard, GPU miner
shamecoin/shamehash.cl        SHAMEHASH OpenCL kernel
shamecoin/release.py          release fingerprints + developer signature
shamecoin/winkeep.py`). |
| **Idle sleep** | With no keyboard or mouse use, Windows sleeps the PC and mining stops. | While mining, the PC is kept awake. The screen can still switch off. Closing a laptop lid follows your Windows lid setting. |

The console GPU miner (`7_GPU_MINER_CONSOLE.bat`) has the same fixes, so either way of mining keeps going when
minimised.

## 6. GPU mining (OpenCL, 100% intensity)

### One-time setup
1. Double-click `INSTALL_GPU_SUPPORT.bat`. It installs `pyopencl` and `numpy`, then checks your GPU.
2. It should print `READY: Detected NVIDIA GeForce RTX 3050 ...` and
   `GPU self-test passed (8 hashes identical to CPU SHAMEHASH)`.
   `GPU_DETECT.bat` runs the same check again at any time.

### Mining on the GPU
* **Dashboard:** choose **SOLO** or **POOL** in Miner control, leave intensity at **100%** (or move the slider down),
  then press START. STOP stops whichever is running.
  The GPU line shows the card, its temperature and the current intensity.
* `3_START_NODE_AND_GPU_MINE.bat` starts the node and begins GPU mining at 100% straight away.
* `7_GPU_MINER_CONSOLE.bat` is a separate console GPU miner at 100%. It restarts itself after a crash, but not
  after a refusal.

### Checked before a single nonce is mined
1. **Detect:** an OpenCL GPU must be found. If it isn't, mining is **refused** with the reason and the fix,
   for example "GPU support is not installed, run INSTALL_GPU_SUPPORT.bat" or "No OpenCL GPU found, update
   the NVIDIA driver". There is no CPU miner to fall back to.
2. **Compile:** the SHAMEHASH kernel (`shamecoin/shamehash.cl`) must build on that GPU.
3. **Self-test:** the GPU must produce hashes **bit-identical** to the CPU SHAMEHASH for 8 random nonces.
   Any mismatch and mining is refused.
4. **While mining:** every block the GPU finds is re-checked on the CPU before it's submitted.

### Intensity and heat
* **Intensity 100% (default):** the GPU hashes all the time, with no rest between batches. You can choose 25 to
  100%. At 85%, for example, it hashes 85% of the time and rests 15%, which runs cooler and quieter.
* **Heat guard** (uses `nvidia-smi`, which comes with the NVIDIA driver):

  | GPU temperature | What happens |
  |---|---|
  | below 90°C | runs at your chosen intensity (100% by default) |
  | **90°C or more** | **reduces intensity** by 10% every 5 seconds, down to 25% at the lowest |
  | back to **87°C** or less | climbs back up by 5% every 5 seconds to your chosen intensity |
  | **93°C** or more | **emergency pause** until the GPU cools to **87°C**, then resumes gently |
  | no temperature reading | keeps mining at the chosen intensity and shows "temp n/a" |
* GPU memory: each nonce in a batch needs 256 KiB. The batch size is picked automatically and stays within
  half your VRAM (up to 8,192 nonces, about 2 GB).

## 7. Quick start (Windows)

<!-- DEV-ONLY -->
**Before sharing (Bruce only):**
1. Delete `settings.json`, `data` and any `wallets` folder from the copy you share.
2. Run `SIGN_RELEASE_BRUCE_ONLY.bat` with the wallet for `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9`.
3. Share the folder or ZIP. Friends can run `VERIFY_RELEASE.bat` to confirm it's your official copy.

**Everyone, then:**
<!-- /DEV-ONLY -->
0. `VERIFY_RELEASE.bat`: confirms this is the official release from Bruce Bogue.
1. `1_WALLET_MANAGER.bat`: create a new address or load your wallet file.
2. `INSTALL_GPU_SUPPORT.bat` (once): installs GPU support and checks that your GPU is **READY** and passes the
   SHAMEHASH self-test. SHAME COIN is mined on the GPU only.
3. `2_START_NODE.bat`: starts your node and opens the dashboard. Press **START** to mine on the GPU and
   **STOP** to stop. Or use `3_START_NODE_AND_GPU_MINE.bat` to start GPU mining immediately.
   *(Alternative)* `7_GPU_MINER_CONSOLE.bat` is a separate console GPU miner. Use either the dashboard miner
   or this one, not both at once.
4. `4_WALLET_BALANCE.bat`: shows your spendable and still-locked SHAME.
5. `5_SEND_SHAME.bat`: sends SHAME. It asks for your wallet password.

<!-- DEV-ONLY -->
`RUN_TESTS.bat` runs the automated test suite.
<!-- /DEV-ONLY -->

## 8. Running a network across several PCs

### Finding the network automatically
* On mainnet, every node reads the **official node list** from the official website,
  **https://bdude.tail08d105.ts.net/seeds.json**, when it starts and every 10 minutes, and connects to those
  nodes. Nobody needs to type an IP address.
* The list is only a starting point. Nodes it names must have the same genesis block, and every block is still
  fully checked. Only plain `http(s)://host:port` addresses are used, at most 16.
* `--no-seeds` switches this off. `--peer URL` still adds a node by hand.
<!-- DEV-ONLY -->
* Bruce: the list is `SHAMECOIN_WEBSITE\site\seeds.json`. In the full lot, `06_START_WEBSITE.bat` writes it from
  `PUBLIC_IP` in `EVERYTHING_SETTINGS.txt`, so if your home IP changes, change it there and restart the website.
  To add other people's public nodes, edit `seeds.json` by hand.
<!-- /DEV-ONLY -->

### Port and connected nodes
* Nodes connect to each other on **TCP port 19420**. To let miners on the internet connect to your node, run it
  with `--public --public-url http://YOUR-PUBLIC-IP:19420`, allow port 19420 in Windows Firewall, and forward
  TCP 19420 on your router to this PC.
* Miners can also connect to it by hand with `python shame.py node --peer http://YOUR-PUBLIC-IP:19420`, or with
  `6_START_PUBLIC_NODE_WITH_PEER.bat`.
* **Connected nodes:** a node counts as connected after successful contact in the last 60 seconds, in either
  direction. Each node has its own random **node ID**, so a node that connects both ways is counted once.
  * The dashboard shows the **Connected nodes** count and a table of every connected node: node ID, direction
    (inbound, outbound or both), block height, last seen, address and version.
  * The same list is saved every 5 seconds to **`data\mainnet\connected_nodes.txt`** (easy to read) and
    **`connected_nodes.json`** (for programs).
  * `http://127.0.0.1:19420/peers` gives the list as JSON. People viewing a public node from elsewhere don't see
    other nodes' IP addresses.


1. On the first PC, run `6_START_PUBLIC_NODE_WITH_PEER.bat`, enter its LAN IP and leave the peer blank.
2. On each other PC, run the same file and enter the first PC's URL as the peer, for example
   `http://192.168.1.10:19420`.
3. Allow TCP port 19420 through Windows Firewall when Windows asks.

Nodes then share blocks and transactions automatically and follow the chain with the most work.

## 8a. Mining pool (stratum)

Mining alone, you are paid only when your GPU finds a whole block. On a **pool**, everyone's GPUs work
together and the pool shares out each block it finds, so you get smaller, steadier payouts.

### Mine on the official pool
* **Pool address:** `stratum+tcp://shamecoin-web.ddns.net:3333` (also listed in the official node list,
  https://bdude.tail08d105.ts.net/seeds.json, so the miner finds it by itself).
* **Live pool page:** https://brucebogue35-web.github.io/pool.html : pool hashrate, miners, blocks, payments,
  and *My stats*. The pool miner (`8_MINE_ON_POOL.bat` / `33_MINE_ON_POOL.bat`) opens it with your address
  filled in (`pool.html?address=S...`); the page remembers it and refreshes every 15 seconds. No password is ever needed.
* **Start:** press **START** on the dashboard with **POOL** selected (or `33_MINE_ON_POOL.bat` in the full lot),
  or `8_MINE_ON_POOL.bat`, or
  `python shame.py pool-mine --address S... --worker rig1 [--intensity 100] [--pool stratum+tcp://HOST:3333]`.
  With no `--address`, it uses your active wallet's address. With no `--pool`, it mines on a pool running on
  the same PC if there is one (directly, at `127.0.0.1:3333`), otherwise on the official pool. You never send
  the pool a wallet file or password.

| | Official pool |
|---|---|
| Fee | 1% of each block the pool finds |
| Scheme | PPLNS: a block is shared by each miner's part of the last 2 × network difficulty of work |
| Minimum payout | 10,000 SHAME, paid automatically every 10 minutes |
| When balances appear | after the pool block has 12 confirmations (10 to unlock + 2 for safety) |
| Network fees | as on every block, saved and paid hourly to the developer address (unchanged by pools) |

### Run your own pool
`9_START_POOL.bat`, or `python shame.py pool --public-host YOUR-IP [--port 3333] [--fee 1] [--min-payout 10000]
[--payout-minutes 10] [--file pool-wallet.json]`. It needs a node on the same PC. Pool blocks pay the pool
wallet, which then pays miners with normal signed transactions (each costs the 0.00001 SHAME minimum fee, paid
by the pool). Use a **separate wallet** for the pool. Forward TCP port 3333 on your router: tunnels can't carry
stratum. The stats port 19421 only listens on the pool PC; the website reads it and shows it on `/pool`.
Balances, shares and payments are saved in `pool_data/pool_state.json` (with a `.bak` copy) and survive
restarts and crashes.

### Why pool payouts are safe
* Every payout is saved, with its signed transaction, **before** it is sent, then followed until it has
  3 confirmations. After any crash or restart (pool, node or PC) the very same transaction is re-sent, so it
  can only ever confirm once: no double payments, no lost payments.
* Pool block rewards become balances only after 12 confirmations. A block is only treated as orphaned when the
  node shows a different block at that height.
* Fast GPUs are never banned: the miner asks for harder shares when it finds too many, and a share that solves
  a block is always accepted. An IP is blocked only after 5 misbehaving connections in 10 minutes.

### The protocol: shamehash-stratum/1
JSON lines over TCP, like Bitcoin stratum but made for SHAMEHASH's 116-byte header prefix and 8-byte nonce.
1. `mining.subscribe` → `{"extranonce": "a1b2", "protocol": "shamehash-stratum/1"}`. Every nonce you try must
   start with these 16 bits (`nonce = extranonce << 48 | counter`), so miners never repeat each other's work.
2. `mining.authorize ["S...address.worker", "x"]` → `true`.
3. The pool sends `mining.set_target [hex]` and `mining.notify [job_id, prefix_hex, height, block_target_hex, clean]`.
4. `mining.submit ["S...address.worker", job_id, nonce_hex]` → `true`, or an error:
   20 bad request or nonce, 21 stale job, 22 duplicate, 23 above target, 24 not authorised, 25 not subscribed, 26 too fast.

Share difficulty adjusts per connection to about one share every 10 seconds, and is never harder than the
network. A share that also meets the block target is submitted to the node as a block straight away.

## 8b. Block explorer
Look up any block, transaction or address at **https://brucebogue35-web.github.io/explorer.html**: search by block
number, block hash, transaction ID or address; see the latest blocks and transfers, waiting transactions,
each address's balance and full history, and every block's details. The explorer is part of the website
(`SHAMECOIN_WEBSITE`, started with `06_START_WEBSITE.bat`) and reads the node on the same PC; anyone running
the website with their own node gets their own explorer. `35_OPEN_EXPLORER.bat` opens it.

## 9. Command line

```
python shame.py wallet-manager [--text]                 Wallet Manager window (or text menu)
python shame.py wallet create --file "D:\Wallets\bruce.json"   new address saved where you choose
python shame.py wallet load   --file "D:\Wallets\bruce.json"   load a wallet from anywhere
python shame.py wallet show                             which wallet is loaded
python shame.py wallet address | balance                address / balance of the loaded wallet
python shame.py wallet send --to S... --amount 12.5 [--fee 0.0001] [--memo "hi"]
python shame.py node  [--open] [--mine [--intensity 100]] [--port 19420] [--public --public-url http://IP:19420] [--peer URL ...] [--no-seeds]
python shame.py mine  [--intensity 100] [--wallet FILE | --address S...] [--node URL]   console GPU miner
python shame.py gpu-detect [--selftest]                 is the GPU detected and correct?
python shame.py gpu-mine [--intensity 100] [--device N] [--batch N]   same as "mine"
python shame.py pool-mine [--pool stratum+tcp://HOST:3333] [--address S...] [--worker NAME]   mine on a pool
python shame.py pool [--public-host IP] [--port 3333] [--fee 1] [--min-payout 10000] [--file WALLET]   run a pool
python shame.py release verify                          is this the official, unmodified release?
python shame.py info                                    network status
```
<!-- DEV-ONLY -->
Developer only:
```
python shame.py release sign --file <path or address>  sign a release (developer wallet only)
python shame.py release package [--github] [--sign | --file <path or address>]   build the public ZIP in dist/
```
<!-- /DEV-ONLY -->

`--network regtest` runs a private test network with very easy difficulty.

## 10. Node API (JSON over HTTP, port 19420)

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | live dashboard |
| GET | `/miner` | built-in miner status: running, hashrate, history, blocks found, earned |
| GET | `/gpu` | GPU detection report (devices, nvidia-smi readings, ready / reason) |
| POST | `/miner/start` | `{"intensity": 100, "address": "S..."}` start GPU mining (this PC only). Refused if no GPU is detected. Asking for CPU mining is refused: "SHAME COIN mines on the GPU only". |
| POST | `/miner/stop` | stop mining (this PC only) |
| GET | `/info` | height, difficulty, hashrate, supply, max supply, developer fees, peers |
| GET | `/block/<height or hash>` | one block |
| GET | `/blocks?from=H&count=N` | a range of blocks |
| GET | `/recent?count=N` | latest blocks (`miner_first` = that address's first-ever block) |
| GET | `/glory?address=S...` | rank, blocks mined and trophies for an address |
| GET | `/treasury` | developer address, total fees collected, payouts, fees waiting |
| GET | `/kingdom` | website views and GitHub release downloads (refreshed every 10 minutes) |
| GET | `/balance/<address>` | balance, still-locked balance, next nonce |
| GET | `/tx/<txid>` | pending or confirmed transaction |
| GET | `/mempool` | pending transactions |
| GET | `/peers` | connected nodes (count and list), known peers, this node's ID |
| GET | `/template?address=S...` | block template for miners |
| POST | `/submit` | submit a solved block |
| POST | `/tx` | submit a signed transaction |
| POST | `/peers` | `{"url": "http://..."}` add a peer |

## 11. Files

```
VERIFY_RELEASE.bat            check every file + Bruce's signature
CHECKSUMS.txt                 SHA-256 fingerprints of all files
1_WALLET_MANAGER.bat          create / load wallets anywhere
2_START_NODE.bat              start the node and open the dashboard (Start / Stop mining there)
3_START_NODE_AND_GPU_MINE.bat node + dashboard, GPU mining at 100% starts immediately
4_WALLET_BALANCE.bat          balance
5_SEND_SHAME.bat              send SHAME
6_START_PUBLIC_NODE_WITH_PEER.bat   multi-PC network
7_GPU_MINER_CONSOLE.bat       separate console GPU miner at 100%
INSTALL_GPU_SUPPORT.bat       install pyopencl + numpy and test the GPU (once)
GPU_DETECT.bat                check the GPU is detected + self-test
requirements.txt              packages for GPU mining (the core needs none)
.gitignore / .gitattributes   keep private files out of git; keep files byte-identical
CHANGELOG.md                  version history
SECURITY.md                   how to report security problems
shame.py                      command-line entry point
shamecoin/params.py           consensus rules (reward, supply, fees, developer address)
shamecoin/shamehash.py        SHAMEHASH algorithm
shamecoin/core.py             transactions, blocks, difficulty, fee and reward rules
shamecoin/chain.py            blockchain storage, fork choice, mempool, block templates
shamecoin/node.py             node API, peer sync, miner start/stop control
shamecoin/peers.py            connected-node tracking, node ID, connected_nodes.txt / .json
shamecoin/dashboard.html      the dashboard web page
shamecoin/miner.py            in-node GPU miner controller (Start / Stop)
shamecoin/gpu.py              GPU detection, self-test, 100% intensity default, heat guard, GPU miner
shamecoin/shamehash.cl        SHAMEHASH OpenCL kernel
shamecoin/release.py          release fingerprints + developer signature
shamecoin/winkeep.py          Windows: QuickEdit off, no power throttling, stay awake
shamecoin/log.py              non-blocking console log (a frozen window can't stall mining)
shamecoin/wallet.py           wallet file format and encryption
shamecoin/walletstore.py      create / load / remember wallets, password rule
shamecoin/wallet_gui.py       Wallet Manager window
shamecoin/ed25519.py          signatures
shamecoin/crypto.py           addresses
WHITEPAPER.md                 technical specification
docs/index.html               the SHAME COIN website (free hosting with GitHub Pages)
```
<!-- DEV-ONLY -->
Developer edition only (not in the public release):
```
SIGN_RELEASE_BRUCE_ONLY.bat   sign the release (developer wallet only)
MAKE_PUBLIC_PACKAGE_BRUCE_ONLY.bat  build + sign the public packages in dist\ (developer wallet only)
RUN_TESTS.bat                 automated tests
requirements-dev.txt          developer extras
.github/workflows/tests.yml   automatic tests on GitHub (Windows + Linux)
packaging/public_verify.yml   GitHub check used by the public GitHub edition
CONTRIBUTING.md               rules for changes
tests/test_shamecoin.py       automated tests
tests/cl_host_shim.c          lets the tests run the GPU kernel as plain C on any PC
```
<!-- /DEV-ONLY -->

Blockchain data is stored in `data\mainnet\`. Delete it to resync from your peers.

## 11a. Backups and checkpoints

**Backups.** The node copies the blocks, and the pool copies its balances, to `SHAMECOIN_BACKUPS` in
your Windows user folder every 10 minutes (one copy a day is kept for 14 days). If `blocks.jsonl` is
deleted, cut short or edited, the node takes the good blocks back from the backup when it starts,
checking every one again. Pool balances are copied but never restored by themselves (an old copy could
pay someone twice).

**Checkpoints every 1200 blocks.** Once a 1200th block is 10 blocks deep, the node notes it, with a
fingerprint of every block header up to it, in `data\mainnet\auto_checkpoints.json`. A restart then
takes the SHAMEHASH of those older blocks from the file instead of working it out again, so restarts
stay fast as the chain grows; the hashes are re-checked quietly in the background. If anything was
changed the node warns, and the next restart checks every block. These checkpoints are local: they
never decide which chain wins (the official checkpoints in `params.py` do that).

## 12. Testing status

<!-- PUBLIC-ONLY
Tested by the developer on **Ubuntu 24.04.5 LTS** with Python 3.11, 3.12 and 3.13:

* **Passed:** the full automated test suite (kept in the developer edition), covering signatures, SHAMEHASH,
  rewards and halving every 2 years, the 900 trillion SHAME cap, developer fees, transactions, block validation, chain switching,
  difficulty (30-second blocks, simulated), wallets and passwords, the locked developer address, release
  verification, and the GPU kernel being bit-identical to the CPU SHAMEHASH.
* **Passed:** live runs. Nodes synced, blocks were mined, coins were sent and confirmed, and the dashboard
  showed Start/Stop with real numbers only. These live mining runs used the CPU miner of earlier versions,
  which was removed in v1.7.0 because SHAME COIN is now GPU-only. The GPU miner has mined real blocks on a
  node in the test suite, with its GPU kernel run on the CPU as a test engine.
* **Not yet confirmed:** GPU mining on a real graphics card (since v1.7.0, the only way to mine); the Windows-only fixes that keep mining going when
  minimised; the Wallet Manager window on Windows. Please report results through GitHub Issues.
PUBLIC-ONLY -->
<!-- DEV-ONLY -->
| What | Result |
|---|---|
| v4.0.1: 91 coin and pool tests pass (new: the bounty tracker over a simulated bounty: who stays in the draw (a 2-hour break is fine, more than a day or joining late is out), one node per IP, unregistered nodes listed, the developer and this node left out, the one winner drawn only from the draw or chosen by the developer, nothing recorded outside the dates, the `bounty` command and the node's `/bounty`; referrals: every form of `ref=` password, the first referrer sticks, nobody refers themselves, miners from older pool files kept, and a real referred miner showing on the pool's `/miners`; the glory dashboard's ranks, blocks mined, first and 100th blocks and treasury counted from the chain (also after a reorganisation), trophies recorded from the real miner (a hot run never earns Cool day), and the `/glory`, `/treasury`, `/kingdom` and `miner_first` endpoints; payout rounds that have to wait say why and retry; the dashboard's Miners on the pool list, from a running pool and with no pool; the dashboard's START/STOP runs pool mining inside the node and stops it, then solo mining finds a block; the miner control rejects a bad mode or pool; the new developer address and genesis block, v3-signed transactions rejected, an old v3 block file moved aside, old v3 pool balances set aside, a pool miner on the pool's own PC connects to it directly) |  **Pass** (Linux) |
| v3.2.0: the coin and pool tests are 70 (new: the public package is still built when Windows locks the old `dist` folder or ZIP; a node seen twice in the same Windows clock tick keeps its newer height). Run by Bruce on Windows 11 (before that fix): 61 passed, 7 skipped (they need a C compiler) and 1 failed, the clock-tick issue, which is fixed in this build. Block explorer: 7 tests pass (`SHAMECOIN_WEBSITE/test_explorer.py`): the address rule matches the wallet, the index matches the node block for block, every address's history adds up exactly to its node balance, waiting transactions show as pending, search finds blocks, hashes, transactions and addresses, a chain reorganisation is followed (replaced blocks removed), the website serves the page and API, and a stopped node gives a clear message instead of an error. Pages checked on desktop and phone width | **Pass** (Linux) |
| v3.1.1 pool hardening: 68 automated tests pass, including payouts after a crash before sending (paid exactly once after restart), a node that lost its pending transactions (re-sent once), a pool-wallet nonce used by another transaction (put back and paid again), an unreachable node (no false orphans), a damaged state file (backup used; never restarts at zero), garbage input and a client that never reads (pool keeps serving), a flooding miner (never banned; its block-solving share accepted), and miners reconnecting after a pool restart and a frozen pool. **Crash test with real processes:** node + pool + 2 miners, pool killed with `kill -9` twice and the node once while mining; 79 blocks found; every miner's on-chain payouts equalled the pool's records exactly, no duplicate payments, 0 rejected shares, 0 bans | **Pass** (Linux) |
| v3.1.0 pool: 55 automated tests pass, including the PPLNS split (fee taken, nothing lost to rounding, old shares outside the window get nothing), credits held until maturity and dropped for orphaned blocks, the ledger surviving a restart, every stratum error (unsubscribed, bad address, wrong nonce range, unknown job, above target, unauthorised worker, duplicate, over-long line), vardiff, and an end-to-end run: node + pool + two pool miners (kernel run as C) found blocks, waited for maturity and **both miners were paid on chain** | **Pass** (Linux) |
| Pool with real GPUs on Windows, over the internet | **Not tested** (no GPU or Windows here). Start `31_START_POOL.bat`, forward port 3333, and mine on it from another PC with `33_MINE_ON_POOL.bat`. |
| v2.0.0 halving: 45 automated tests pass, including the 2-year halving schedule (213,894,592.74469541 SHAME at launch, halved every 2,103,840 blocks, within 1 SHAME of 900 trillion in total) and nodes rejecting a block that claims the un-halved reward; a live node reports the new reward, next halving block and the new genesis `007e4f77…2075ae` | **Pass** (Linux) |
| Earlier v1 rules — 36 automated tests: signatures (RFC 8032), SHAMEHASH, flat 10,000 reward with no halving, exact 588B cap, unlocking after 10 blocks, transfers, forged/replayed/overspent/cross-network transactions rejected, bad blocks rejected, longest-chain switching, saving and reloading the chain, difficulty, 500 SHAME developer fee every 120 blocks (once an hour), transaction fees to the developer, blocks that skip/shrink/redirect fees rejected, developer address tool, wallets created and loaded in any folder, tampered wallets rejected, 5+ character password rule, log never blocks mining when the console is frozen, Windows keep-alive helpers safe, 30-second block timing (simulated), GPU kernel bit-identical to Python, GPU target check exact, a bad GPU refused by the self-test, no GPU = no mining, nvidia-smi parsing, heat guard, 85% / 50% intensity duty cycle, GPU miner mining real blocks on a node (kernel run as C on the CPU) | **Pass** (Linux) |
| v1.6.3 public package: contains the program, launchers and docs, and no tests, workflow, developer launchers, wallets, settings or data; `release verify` passes on it unsigned, and signed with a stand-in key it reports OFFICIAL RELEASE; unzipped, it creates a wallet and mines blocks | **Pass** (Linux) |
| v1.6.2 signing: entering the address finds its wallet in a `OneDrive\Desktop\and` subfolder, signs, and `release verify` then reports OFFICIAL RELEASE; a quoted path works; a wrong path or another person's address gives a clear message; wrong password refused (tested with a stand-in key, because the real one is yours) | **Pass** (Linux) |
| v1.6.1 GitHub-ready: full test suite passes on Python 3.11, 3.12 and 3.13; all code parses as Python 3.10; workflow file is valid YAML; a real `git init` → commit → `git clone` round trip produced byte-identical files and `release verify` passed on the clone; `.gitignore` checked to exclude wallets, settings and data while keeping all source files | **Pass** (Linux). The GitHub Actions run on Windows and on Python 3.10 happens after you upload. Check the Actions tab. |
| v1.6.0 lock: address hard-coded and paid by the genesis block; genesis matches the checkpoint; editing the address makes a mainnet node refuse to start and produces a different genesis; setter tool removed; release signing refuses any wallet but the developer's; verify catches modified, added and missing files and a wrong signer | **Pass** (39 automated tests + live node start, Linux) |
| Signing with Bruce's real wallet | **Not done here.** It needs your private key, which only you have. Run `SIGN_RELEASE_BRUCE_ONLY.bat`. |
| v1.5.1 dashboard shows only real numbers: every figure matched the node's own values; no in-between values in 120 rapid samples; "–" and "measuring…" until real data exists | **Pass** (Linux, Chrome) |
| GPU kernel compiled with a real OpenCL compiler (clang, OpenCL 1.2 and 3.0) | **Pass**, no warnings |
| Dashboard (v1.5.0): GPU selected on a PC with no GPU support shows "GPU not ready" with the fix and refuses to start; CPU mining (since removed) then worked; 30-second target line; no page errors | **Pass** (Linux, Chrome) |
| v1.7.0 GPU-only: CPU miner removed; the node refuses a CPU mining request ("GPU only"); CPU launchers gone; the dashboard has GPU controls only, checks the GPU on load and refuses START without one; the GPU miner mines real blocks through the node controller (kernel run as C) | **Pass** (42 automated tests + dashboard check, Linux) |
| **GPU mining on a real graphics card** (pyopencl, your RTX 3050, real hashrate, temperatures) | **Not tested.** The test machine has no GPU and can't install pyopencl. Run `INSTALL_GPU_SUPPORT.bat` on your PC: it detects the GPU and self-tests the kernel on it. Then mine with `3_START_NODE_AND_GPU_MINE.bat` and watch the dashboard. GPU hashrate is unknown until it runs on your card. |
| v1.4.0 live (CPU miner, since removed): dashboard START/STOP through the node (start, double-start ignored, stop, restart, all worker processes cleaned up); remote PCs blocked from controlling the miner; `--mine` autostart; dashboard opened in Chrome with live charts, hover tooltips, block feed, confetti/pop-up on found blocks, no page errors, no overflow at phone width; console miner with the new logging | **Pass** (Linux) |
| v1.4.0 **minimised-window fixes** (QuickEdit off, power-throttling opt-out, stay-awake) | **Not tested on Windows.** These use Windows-only system calls, so they couldn't run on the Linux test machine. There they're confirmed to do nothing safely. On top of that, mining no longer waits on the console window at all. Please confirm on your PC: start mining, minimise everything for 10 minutes, then check that blocks kept coming on the dashboard. |
| Live mainnet run (v1.0.0 rules, 60-second blocks, with the CPU miner that was removed in v1.7.0): 2 nodes, real miner (~1,130 H/s on 2 CPU threads), blocks mined, nodes syncing, wallet send confirmed across nodes, balances correct to the blush | **Pass** (Linux) |
| Live checks of v1 versions: 10,000 SHAME blocks (v1 rules); node refuses to start without a developer address; wallets created and loaded in chosen folders; short and mismatched passwords refused; wrong password refused on send; correct password sends | **Pass** (Linux) |
| Live run up to block 120 on real mainnet difficulty (developer fee on the live network) | Not yet run. It takes about an hour. Covered by the automated tests. |
| Wallet Manager **window** | **Not tested.** The test machine has no window toolkit, so the window has only been checked to compile. Windows Python includes it. The text menu has been tested. |
| **Windows 11 / your own PCs** | **Not yet tested.** Run it on your own machines before sharing it. |

<!-- /DEV-ONLY -->

<!-- DEV-ONLY -->
## Free website and getting noticed (Bruce)

The project includes the SHAME COIN website in `docs/index.html`. **GitHub Pages hosts it for free: no money,
no card, no domain needed.**

1. Upload the GitHub public edition to the official repository (brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN) as usual. It includes the `docs` folder.
2. On the repository page: **Settings → Pages**. Under **Build and deployment → Branch**, choose **main** and
   the **/docs** folder, then click **Save**.
3. After a minute or two the site is live at **`https://YOUR-USERNAME.github.io/SHAMECOIN/`**. It finds your
   repository by itself, so the Download buttons and the live GitHub stats (release downloads and stars) work
   with no editing.
4. Optional free visitor counter: sign up at goatcounter.com (skip it if it asks for a card), choose a code
   such as `shamecoin`, and turn on the setting that allows a public visitor counter. Then put the code in
   `docs/index.html` at `const GOATCOUNTER = "";` and upload that file again.

Get noticed for free:
* **Repository:** add a description, the website address (gear next to **About**), and topics such as
  `cryptocurrency`, `proof-of-work`, `gpu-mining`, `opencl`, `blockchain`.
* **Release:** attach the signed ZIP to a GitHub Release so downloads are counted.
* **Search engines:** add the github.io address in Google Search Console and Bing Webmaster Tools (both
  free), using the "HTML tag" verification. They give you a `<meta>` line to paste into the `<head>` of
  `docs/index.html`.
* **Communities:** post an announcement on BitcoinTalk (*Altcoin Announcements* board), and share it in
  GPU-mining forums, subreddits and Discord or Telegram groups, following each one's rules on self-promotion.
* **Show it working:** a short screen recording of your RTX 3050 mining SHAME is the most convincing post.
* **Watch for scams:** new coin developers get offers of paid "listings", "promotion" or "investment".
  Never pay up front, and never share your wallet file, password or private key.
<!-- /DEV-ONLY -->

## 13. Before going public

This version is fine for a private network with friends. Before listing it on exchanges or asking strangers to
put money in, get an independent security review. The node API has no rate limiting, and peer sync is simple
rather than hardened against hostile peers. Tell miners about the developer fees up front. They're in this
README and on the dashboard.


<!-- DEV-ONLY -->
## 14. Uploading to GitHub (Bruce)

The project is ready to upload: `.gitignore` keeps wallets, `settings.json` and blockchain data out, and
`.gitattributes` keeps every file byte-for-byte identical so the fingerprints and your signature stay valid.

1. **Sign the release first:** run `SIGN_RELEASE_BRUCE_ONLY.bat` with the wallet for
   `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9`. This updates `CHECKSUMS.txt` and creates `RELEASE_SIGNATURE.json`.
2. **Check nothing private is in the folder:** there should be no `wallets` folder, `settings.json` or `data`
   folder, though `.gitignore` would skip them anyway.
3. **The repository:** the official one is **brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN**
   (https://github.com/brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN). If you ever make a new one, don't tick
   "Add a README", ".gitignore" or "license" (this project already has them).
4. **Upload** using one of these:
   * **Website:** on the new empty repository, click **uploading an existing file**, drag in everything inside
     the `SHAMECOIN` folder (including the `.github` folder), then **Commit changes**. Hidden files that start
     with a dot, like `.gitignore`, may not show in File Explorer. Turn on **View → Show → Hidden items** so
     they're included.
   * **Git (Git for Windows):**
     ```
     cd path\to\SHAMECOIN
     git init
     git add .
     git commit -m "SHAME COIN v4.0.1 by Bruce Bogue"
     git branch -M main
     git remote add origin https://github.com/brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN.git
     git push -u origin main
     ```
5. **Check the Actions tab:** the `tests` workflow runs the test suite on Windows and Linux and checks the
   release fingerprints. A green tick means everything passed.
6. **Optional:** on the repository's Security tab, turn on **Private vulnerability reporting** so people can
   report problems privately (see `SECURITY.md`).

After any later change: run the tests, sign again with `SIGN_RELEASE_BRUCE_ONLY.bat`, then commit. If you don't
re-sign, the "Check release fingerprints" step on GitHub fails, which flags that the files no longer match the
signed release.
<!-- /DEV-ONLY -->

---
SHAME COIN and SHAMEHASH © 2026 Bruce Bogue. MIT licence.
