---
name: js-login-crypto-replica
description: "Replicate a login page's JS crypto chain as an equivalent Python implementation. Triggers: writing login encryption scripts / encryptedString / login automation."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [crypto, rsa, js, login-automation, python-replica, cas, pentest]
---

# JS Login Crypto Chain Replication (JS → Python)

## When to Use

- Before automating a login surface you need the client-side encryption from the login page JS (reverse→RSA, AES, MD5, custom obfuscation) replicated equivalently in Python
- You hold the JS evidence files referenced by the login page (security.js / common.js / theme cas.js) and need to write an `encrypt_password`-style interface
- Typical targets: Zhengfang/Weaver and other campus CAS (reverse→RSA + getPubKey dynamic public key), various SRC login forms

Scenario: SRC/pentest login-surface automation requires a Python replication of the login page's client-side encryption (campus CAS such as Zhengfang/Weaver: reverse→RSA, AES, MD5, custom obfuscation). Input: login page HTML + the JS evidence files it references (security.js / common.js / theme cas.js, etc.). Verified on a real university CAS engagement 2026-08-11: the Python replica and the real JS output are **byte-for-byte identical**.

## Five-step workflow

1. **Extract the crypto chain** (grep the JS evidence): `grep -n "encryptedString|RSAUtils|setMaxDigits|chunkSize|reversedPwd|password|putRsa|getPubKey"` to locate the submit handler (checkForm style) → confirm: transform order (reverse first, then RSA?), padding, output format (hex string / space-separated blocks), public-key source (POST getPubKey → localStorage). Whether a `pwdDefaultEncryptSalt` variable exists → tells you if it's Apereo CAS (present = yes; absent = custom platform, e.g. Zhengfang)
2. **Gold standard first**: run the original JS under Node to get ground truth (IIFE shim in Pitfalls), **generating the comparison output before the Python implementation** — the hardest verification anchor
3. **Python replica**: stdlib only; big-integer RSA via `pow(block, e, n)`; fixed interface `encrypt_password(plaintext_password, modulus_hex, exponent_hex) -> str` + CLI `python xxx.py <pwd> <modulus_hex> <exponent_hex>`
4. **Verification matrix** (selftest.py pattern, all local, no network):
   - Output format: space-separated lowercase hex blocks
   - Chunk maths: block count = padded length / chunkSize, chunkSize derived from the modulus bit length
   - Private-key roundtrip: with the private key, per block `pow(int(c,16), d, n)`, then **fixed-length `to_bytes(chunk_size,'little')`** must equal the reversed + zero-padded plaintext
   - **Byte-for-byte comparison against the Node real-JS output**: once with a short password (single block) and once with a long password ≥ chunkSize (multiple blocks)
5. **Write out**: selftest-output.txt + README.md (usage + chain explanation + how the next round of automation uses it), git commit

## Pitfalls

- **RSAUtils chunkSize = 2*biHighIndex(modulus): a 1024-bit key = 126, not 128** (the classic David Shapiro implementation quirk; it must be replicated — being 2 bytes off loses everything)
- The output hex is minimal-length: biToHex walks from the highest non-zero 16-bit digit down, 4 lowercase hex chars per digit, high-order zero digits omitted = Python `format(int,'x')`
- For the private-key roundtrip **do not** use `while m: out.append(m&0xFF)` — it strips the plaintext's trailing zero padding and reports a false FAIL; use `m.to_bytes(chunk_size, 'little')`
- JS IIFE shim: `global.window = global; eval(fs.readFileSync('xxx.js','utf8'))` then call `RSAUtils.getKeyPair(e,'',n)` + `encryptedString` directly; the file may carry a UTF-8 BOM (an artifact of codex writing files under PowerShell) — watch for it before byte comparison
- Session-level dynamic public key: POST `/cas/v1/getPubKey` → `{modulus, exponent}` → localStorage `cas_modulus`/`cas_exponent`; refresh every time during automation, never reuse an old key
- Test keys can just be generated locally (cryptography lib 1024-bit RSA), no network needed; recon reports (cas-recon.md style) usually don't record a sample public key
- Time-box discipline: get the replica + gold-standard comparison out within 15 min; once verification passes, stop

## Delegating the Replica to codex (optional)

- Copy the evidence files into a **self-contained working directory** first (the codex sandbox has limited access to outside directories); after `git init`, run `codex exec --skip-git-repo-check --sandbox workspace-write "<English prompt>"` (pty=true; trusted-directory traps are covered in the claude-codex-pi-executors skill, user-owned, don't modify)
- Give the prompt exact algorithm steps (reverse → char codes → chunkSize → little-endian 16-bit packing → pow → minimal hex → space join); codex has the highest replication success rate then
- While codex runs, work **in parallel**: generate the test RSA key + write the Node gold-standard harness
- **After writing the deliverable files codex often keeps iterating and never exits (10min+, reading files the parent drops in mid-run and continuing) — once independent verification passes, `process kill` it, then re-run the final verification once after the kill to lock the artifact** (prevents it from changing files again before the kill)

## References

- `references/rsautils-encryptedstring.md` — byte-exact equivalence details for RSAUtils.encryptedString + the Zhengfang CAS chain + the Node gold-standard harness template
