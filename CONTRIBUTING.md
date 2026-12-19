# Contributing to SHAME COIN

SHAME COIN is created and maintained by Bruce Bogue.

* **Consensus rules are fixed.** Pull requests that change the reward, supply, block time, developer fees or
  the developer address (`shamecoin/params.py`) won't be accepted. Changing them creates a different network.
* **Run the tests before sending a change:**
  ```
  python -m unittest discover -s tests -v
  ```
  With a C compiler installed (gcc or clang), the tests also check that the GPU kernel matches the Python
  SHAMEHASH bit for bit.
* **Keep the core dependency-free.** Only GPU mining may use extra packages (`requirements.txt`).
* **Only report numbers that were measured,** in code, docs and the dashboard, and say how they were measured.
* After any change to the files, the release fingerprints must be regenerated and re-signed by the developer
  (`python shame.py release sign`).
