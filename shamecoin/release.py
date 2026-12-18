"""Official-release fingerprints and the developer's signature.

* CHECKSUMS.txt          - SHA-256 fingerprint of every file in the release.
* RELEASE_SIGNATURE.json - Ed25519 signature over CHECKSUMS.txt, made with the private key of
                           the developer address (params.DEVELOPER_ADDRESS). Only the holder of
                           that wallet - Bruce Bogue - can produce a signature that verifies.

`python shame.py release verify` checks every file against the fingerprints and checks the
signature belongs to the locked developer address. Any edited, added or missing file is reported.
"""

import hashlib
import json
import os

from . import crypto, ed25519, params

CHECKSUMS = "CHECKSUMS.txt"
SIGNATURE = "RELEASE_SIGNATURE.json"
SKIP_DIRS = {"data", "wallets", "pool_data", "__pycache__", ".git", "dist", ".venv"}
SKIP_FILES = {CHECKSUMS, SIGNATURE, "settings.json"}
DOMAIN = b"SHAMECOIN-release-v1|"


def release_files(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("pool_data"))
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            if rel in SKIP_FILES or f.endswith(".pyc"):
                continue
            out.append(rel)
    return sorted(out)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def make_checksums(root):
    lines = [f"{sha256_file(os.path.join(root, r))}  {r}" for r in release_files(root)]
    text = (f"# {params.COIN_NAME} v{params.VERSION} official file fingerprints (SHA-256)\n"
            f"# developer address: {params.DEVELOPER_ADDRESS}\n"
            f"# mainnet genesis  : {params.MAINNET_GENESIS_HASH}\n" + "\n".join(lines) + "\n")
    with open(os.path.join(root, CHECKSUMS), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text


def check_files(root):
    """Return (problems, checked_count, extras). problems = MODIFIED / MISSING release files
    (these mean it is not the official release). extras = files you added yourself, such as
    logs or notes; they are listed but do not count as tampering."""
    path = os.path.join(root, CHECKSUMS)
    if not os.path.isfile(path):
        return [f"{CHECKSUMS} is missing"], 0, []
    expected = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            digest, rel = line.rstrip("\n").split("  ", 1)
            expected[rel] = digest
    problems = []
    present = set(release_files(root))
    for rel, digest in sorted(expected.items()):
        if rel not in present:
            problems.append(f"MISSING  {rel}")
        elif sha256_file(os.path.join(root, rel)) != digest:
            problems.append(f"MODIFIED {rel}")
    extras = [f"EXTRA    {rel}" for rel in sorted(present - set(expected))]
    return problems, len(expected), extras


def sign(root, wallet):
    """Bruce only: sign the release with the wallet whose address is DEVELOPER_ADDRESS."""
    if wallet.address != params.DEVELOPER_ADDRESS:
        raise PermissionError(f"Only the developer wallet {params.DEVELOPER_ADDRESS} can sign a release "
                              f"(this wallet is {wallet.address}).")
    text = make_checksums(root).encode("utf-8")
    sig = ed25519.sign(wallet.private_key, DOMAIN + text)
    data = {"coin": params.COIN_NAME, "version": params.VERSION,
            "developer_address": params.DEVELOPER_ADDRESS,
            "public_key": wallet.public_key.hex(), "signature": sig.hex(),
            "checksums_sha256": hashlib.sha256(text).hexdigest()}
    with open(os.path.join(root, SIGNATURE), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return data


def verify(root):
    """Returns dict: files_ok, problems, signed, signature_ok, message."""
    problems, n, extras = check_files(root)
    res = {"files_ok": not problems, "files_checked": n, "problems": problems, "extras": extras,
           "signed": False, "signature_ok": False}
    sp = os.path.join(root, SIGNATURE)
    if os.path.isfile(sp):
        res["signed"] = True
        try:
            with open(sp, "r", encoding="utf-8") as f:
                data = json.load(f)
            pub = bytes.fromhex(data["public_key"])
            with open(os.path.join(root, CHECKSUMS), "rb") as f:
                text = f.read()
            res["signature_ok"] = (crypto.pubkey_to_address(pub) == params.DEVELOPER_ADDRESS
                                   and ed25519.verify(pub, DOMAIN + text,
                                                      bytes.fromhex(data["signature"])))
        except Exception:
            res["signature_ok"] = False
    if res["files_ok"] and res["signature_ok"]:
        res["message"] = (f"OFFICIAL RELEASE: all {n} files match and are signed by the developer "
                          f"{params.DEVELOPER_ADDRESS}")
    elif res["files_ok"] and not res["signed"]:
        res["message"] = f"All {n} files match their fingerprints, but this release is not signed yet."
    elif res["signed"] and not res["signature_ok"]:
        res["message"] = "SIGNATURE INVALID: this release was not signed by the developer, or was altered."
    else:
        res["message"] = (f"NOT AN UNMODIFIED RELEASE: {len(problems)} release file(s) modified or "
                          "missing.")
    if extras and res["files_ok"]:
        res["message"] += f" ({len(extras)} extra file(s) you added are not part of the release.)"
    return res


# ----------------------------------------------------------------------------- the seal
CODE_EXT = (".py", ".bat", ".html", ".cl", ".ps1", ".cmd", ".vbs", ".js")


def seal_check(root):
    """The node and the pool only start when this returns ok.

    ok means: every program file matches the fingerprints, the fingerprints are signed by the developer
    wallet (params.DEVELOPER_ADDRESS), and no program file has been added. Only Bruce can make that
    true again after a change, by signing with his developer wallet password."""
    r = verify(root)
    added = [e for e in r["extras"] if e.lower().endswith(CODE_EXT)]
    ok = r["files_ok"] and r["signature_ok"] and not added
    lines = list(r["problems"]) + [a.replace("EXTRA   ", "ADDED   ") for a in added]
    if ok:
        return True, r["message"], []
    if not r["signed"]:
        why = "This copy has not been signed by the developer yet."
    elif not r["signature_ok"]:
        why = "The developer signature is missing or not valid."
    else:
        why = f"{len(lines)} program file(s) were changed, removed or added since the developer signed."
    return False, why, lines


# ----------------------------------------------------------------------------- public package
# Developer-only material left out of the public package (it stays on GitHub / in the full release).
PUBLIC_EXCLUDE_DIRS = {"tests", ".github", "packaging"}
PUBLIC_EXCLUDE_FILES = {"SIGN_RELEASE_BRUCE_ONLY.bat", "MAKE_PUBLIC_PACKAGE_BRUCE_ONLY.bat", "RUN_TESTS.bat", "requirements-dev.txt",
                        "CONTRIBUTING.md", ".gitignore", ".gitattributes"}


def public_files(root):
    out = []
    for rel in release_files(root):
        top = rel.split("/", 1)[0]
        if top in PUBLIC_EXCLUDE_DIRS or rel in PUBLIC_EXCLUDE_FILES:
            continue
        out.append(rel)
    return out


def public_readme(text):
    """Remove <!-- DEV-ONLY --> ... <!-- /DEV-ONLY --> blocks and reveal <!-- PUBLIC-ONLY ... PUBLIC-ONLY --> blocks."""
    out, skipping = [], False
    for line in text.split("\n"):
        tag = line.strip()
        if tag == "<!-- DEV-ONLY -->":
            skipping = True
            continue
        if tag == "<!-- /DEV-ONLY -->":
            skipping = False
            continue
        if tag in ("<!-- PUBLIC-ONLY", "PUBLIC-ONLY -->"):
            continue
        if not skipping:
            out.append(line)
    text = "\n".join(out)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text


def _clear_folder(path, log=print):
    """Delete an old build folder, coping with Windows: read-only files, a File Explorer window
    open inside it, OneDrive or antivirus holding a file for a moment.
    Returns True if the folder is gone (or never existed)."""
    import shutil
    import stat
    import sys
    import time

    def make_writable_and_retry(func, p, *_):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            func(p)
        except OSError:
            pass                                 # tried again below

    for _ in range(10):
        if not os.path.exists(path):
            return True
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=make_writable_and_retry)
            else:
                shutil.rmtree(path, onerror=make_writable_and_retry)
        except OSError:
            pass
        if not os.path.exists(path):
            return True
        time.sleep(0.5)
    # still locked: move it out of the way instead (it can be deleted later)
    try:
        os.rename(path, f"{path}_old_{time.strftime('%Y%m%d_%H%M%S')}")
        log(f"Note: the old folder {path} was in use, so it was renamed (delete the _old_ copy later).")
        return True
    except OSError:
        return False


def build_public_package(root, out_dir, wallet=None, github=False, log=print):
    """Copy the public files to out_dir/<name>/SHAMECOIN, use the public README, fingerprint them,
    sign them if the developer wallet is given, and zip the result.
    github=True adds .gitignore, .gitattributes and the verify-only GitHub check.
    Returns (folder, zip_path, verify_result)."""
    import shutil
    import zipfile
    edition = "github_public" if github else "public"
    folder = os.path.join(out_dir, edition, "SHAMECOIN")
    if not _clear_folder(folder, log):
        import time
        # Windows won't let go of the old folder (usually a File Explorer window open inside it,
        # or OneDrive syncing it): build next to it instead, so the package is still made.
        folder = os.path.join(out_dir, f"{edition}_{time.strftime('%Y%m%d_%H%M%S')}", "SHAMECOIN")
        log(f"Note: {os.path.join(out_dir, edition)} is in use (close any File Explorer window showing it, "
            f"or pause OneDrive). This package was built in {os.path.dirname(folder)} instead.")
    files = public_files(root)
    if github:
        files += [f for f in (".gitignore", ".gitattributes") if os.path.isfile(os.path.join(root, f))]
    for rel in files:
        dst = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(root, *rel.split("/")), dst)
    with open(os.path.join(root, "README.md"), "r", encoding="utf-8") as f:
        readme = public_readme(f.read())
    with open(os.path.join(folder, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(readme)
    if github:
        wf = os.path.join(folder, ".github", "workflows")
        os.makedirs(wf, exist_ok=True)
        shutil.copy2(os.path.join(root, "packaging", "public_verify.yml"), os.path.join(wf, "verify.yml"))
    if wallet is not None:
        sign(folder, wallet)                     # also writes CHECKSUMS.txt
    else:
        make_checksums(folder)
    result = verify(folder)
    tag = "signed" if result["signature_ok"] else "unsigned"
    zip_path = os.path.join(out_dir, f"SHAMECOIN_v{params.VERSION}_{edition}_{tag}.zip")
    tmp_zip = zip_path + ".part"
    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in release_files(folder) + [CHECKSUMS] + ([SIGNATURE] if result["signed"] else []):
            z.write(os.path.join(folder, *rel.split("/")), "SHAMECOIN/" + rel)
    import time
    for _ in range(10):                          # the old ZIP may be open or being synced
        try:
            os.replace(tmp_zip, zip_path)
            break
        except PermissionError:
            time.sleep(0.5)
    else:
        zip_path = zip_path[:-4] + f"_{time.strftime('%Y%m%d_%H%M%S')}.zip"
        os.replace(tmp_zip, zip_path)
        log(f"Note: the old ZIP was in use, so the new one is {os.path.basename(zip_path)}.")
    return folder, zip_path, result
