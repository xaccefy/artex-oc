---
name: web-login-crypto-replica
description: "Use when login automation needs a JS crypto chain replicated (RSAUtils/CAS): run the real JS under node to byte-verify the Python replica."
version: 1.0.0
author: hermes-curator
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [login-automation, crypto, rsa, cas, sso, node-oracle, python-replica]
---

# Python Replica of a Web Login Crypto Chain (verified against real JS under node)

Before automating a login surface (CAS, Zhengfang Smart Campus and similar SSO), you must first replicate the client-side encryption chain that runs before the password is submitted, in Python.
This skill is the **general workflow**; the specific RSAUtils chain of one university's CAS is documented in `references/rsa-utils-david-shapiro.md`.

## When to Use

- Login automation / brute force / credential enumeration needs a crafted encrypted `password=` value
- The target login page JS shows traces of legacy RSA: RSAUtils / encryptedString / setMaxDigits / getPubKey
- Any task that ports browser-side JS crypto into Python

## Workflow (7 steps)

1. **Gather evidence**: save the login page HTML + related JS (usually `js_security.js`/`js_common.js`/`js_cas.js`, possibly inline) into `raw/`. Identify the transform applied to password before submit (reverse? md5? RSA? AES?) and where the public key comes from (e.g. `POST /cas/v1/getPubKey` → localStorage `cas_modulus`/`cas_exponent`).
2. **Build a self-contained directory**: `mkdir -p <workdir> && git init -q`, copy the evidence into `<workdir>/evidence/` — sub-agent sandboxes (codex workspace-write / opencode) have limited access to outside directories, so the evidence must enter the directory first.
3. **Write the Python replica** (stdlib only): for big-integer RSA just use `pow(m, e, n)`; setMaxDigits/BigInt are unnecessary. Mirror the JS source function by function (biFromHex, biHighIndex, biToHex, digitToHex, encryptedString must each be replicated faithfully — don't replicate only the "mathematical equivalent": all the output-format quirks live in those functions).
4. **Gold-standard verification (critical, cannot be skipped)**: write `oracle.js` and have node eval the production JS directly (`global.window = {}; eval(code)` — legacy files are mostly `})(window)` IIFEs, so a `window` shim is enough; the file's own `setMaxDigits(130)` needs no attention). Encrypt the same input with the real JS and compare **byte for byte** against Python's output. Oracle template in references/.
5. **Local self-test** (no network): generate a fixed 1024-bit test RSA key locally (private key included, test only — never use a real session public key) → structural checks (hex string / block count / per-block length) + private-key decryption roundtrip (recovering the plaintext backwards) + oracle comparison → write output to `selftest-output.txt`.
6. **README.md**: usage + crypto chain explanation + how the next round of login automation plugs in (fetch public key → encrypt → POST /cas/login fields: execution token, _eventId, kaptcha, etc.).
7. **Adopt the result**: if codex/a sub-agent wrote it, the artifact must pass the step-4 oracle before adoption; write `.gitignore` (`__pycache__/`, `*.pyc`) before `git add -A` — the self-test recreates pycache.

## General Pitfalls

- **Legacy JS RSA output-format quirks**: chunkSize = 2*biHighIndex(modulus) (1024-bit is **126, not 128**); 16-bit digits inside a block are assembled little-endian (`digit = a[k] + (a[k+1]<<8)`); each digit is emitted as **4 lowercase hex chars** (zero-padded by digitToHex); multiple blocks are joined with a **single space**. Details in references/.
- **Non-ASCII passwords are inherently broken under legacy RSAUtils**: charCodeAt > 255 overflows the 16-bit digit maths, m ≥ n, and **even the server cannot decrypt it**. The replica only guarantees byte-identical output for ASCII (the realistic password charset); non-ASCII can't be replicated exactly even with the real JS because of float64 rounding — don't burn time on it, just note it in the README.
- **The public key is fetched fresh every session**: `POST /cas/v1/getPubKey` → `{modulus, exponent}`; refresh before every login during automation, never reuse the stale value cached in localStorage (a static key means dictionary-enumeration risk).
- Build the char-code array with `[ord(c) for c in s]` (equivalent to JS charCodeAt / UTF-16 code unit), **not** `s.encode('utf-8')` bytes (differs for non-ASCII).
- Windows Git Bash: when calling the native python.exe pass a native `C:/...` path; an MSYS `/c/...` path turns into `C:\c\...`.

## Related Skills

- `claude-codex-pi-executors` (user-owned): how to invoke codex to write replica code, and its traps (pty/export/sandbox/trusted dir/not exiting after writing)
- `edu-higher-ed-platform-recon`: education-sector platform fingerprinting/recon (this skill is the downstream login-surface exploitation for it)
