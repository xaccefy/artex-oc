# David Shapiro RSAUtils Login Crypto Chain — Replication Details (real engagement: a university CAS, 2026-08-11)

Source: `C:\Users\user\agent-pentest\example-edu\cas-crypto\` (evidence: evidence/js_security.js, js_common.js, js_cas.js + cas-recon.md).
This implementation (1998-era, no OAEP, zero-byte padding, **deterministic output**) is very common in Chinese university CAS / Zhengfang Smart Campus stacks; if you hit the same function names, apply this file directly.

## Crypto chain

```
password -> reverse -> RSAUtils.encryptedString(key, reversed)
key = {modulus, exponent} hex, fetched per session via POST /cas/v1/getPubKey
      -> localStorage['cas_modulus'] / ['cas_exponent'] (js_common.js putRsa/generateRsaKey)
```

## Byte-exact replication notes for encryptedString (Python)

```python
def encrypt_password(pwd, modulus_hex, exponent_hex):
    a = [ord(c) for c in pwd[::-1]]          # charCodeAt = ord (UTF-16 code unit), NOT utf-8 bytes!
    chunk_size = 2 * bi_high_index(modulus_hex)   # 1024-bit key -> 126 (not 128!)
    while len(a) % chunk_size: a.append(0)   # zero-byte pad up to a multiple of chunkSize
    n, e = int(modulus_hex, 16), int(exponent_hex, 16)
    blocks = []
    for i in range(0, len(a), chunk_size):
        m = 0
        for j in range(chunk_size // 2):     # little-endian 16-bit digit assembly
            digit = a[i+2*j] + (a[i+2*j+1] << 8)   # block.digits[j] = a[k] + (a[k+1]<<8)
            m |= digit << (16 * j)
        blocks.append(bi_to_hex(pow(m, e, n)))
    return " ".join(blocks)                  # single space between blocks (JS uses join(" "))
```

- `bi_high_index`: parses the modulus hex from the tail in groups of 4 hex chars into 16-bit little-endian digits (biFromHex) and returns the index of the highest non-zero digit; a full 1024-bit modulus → 64 digits → high index 63 → chunkSize 126.
- `bi_to_hex` (= biToHex): from the highest non-zero digit down, emit each digit via digitToHex as **4 lowercase hex chars** (zero-padded), i.e. the integer's "minimal lowercase hex but fixed-width per digit"; a zero value returns "0000".
- digitToHex implementation (this file's version is the fixed-4-digit one — don't use the older variable 1–4 digit version):
  `''.join(hexchars[n>>(4*(3-i)) & 0xf] for i in range(4))` or format(d, '04x').
- Private-key roundtrip verification: `m = pow(c, d, n)`; split m into bytes as 16-bit little-endian `(m & 0xFFFF).to_bytes(2,'little')`, concatenate then rstrip(b'\x00') == reversed plaintext.

## Non-ASCII passwords: the platform itself is broken (measured; don't fix)

When charCodeAt > 255, `a[k] + (a[k+1]<<8)` overflows the 16-bit digit and m can be ≥ n, so the private-key roundtrip won't match —
**even the real JS cannot decrypt it** (same on the server), and JS float64 rounding means Python can't line up byte-for-byte with the real JS either.
Conclusion: byte-identical output for ASCII (the realistic password charset) is sufficient; state "platform does not support it" for non-ASCII in the README and don't invest further.

## node gold-standard oracle (verifying the Python replica)

```js
// oracle.js — encrypt with the production JS, compare byte-for-byte with the Python output
const fs = require('fs');
global.window = {};                       // legacy files are (function($w){...})(window) IIFEs
eval(fs.readFileSync('evidence/js_security.js', 'utf8'));  // ships its own setMaxDigits(130)
const RSAUtils = window.RSAUtils;
const [modulus, exponent, reversedPwd] = process.argv.slice(2);
const key = RSAUtils.getKeyPair(exponent, '', modulus);
console.log('chunkSize=' + key.chunkSize);
console.log('cipher=' + RSAUtils.encryptedString(key, reversedPwd));
// usage: node oracle.js <modulus_hex> <exponent_hex> <reversed_password>; compare the output with the python version
```

Note: this JS file carries a UTF-8 BOM + CRLF — after a git commit the diff shows BOM line changes (harmless, just be aware).

## Self-test structure (selftest.py pattern)

- Generate a fixed 1024-bit test key locally (pure-Python Miller-Rabin is fine), with modulus/exponent/private key embedded as constants → fully offline and reproducible
- Cases: the task's sample password (e.g. "Test@123456"), 200 characters (triggers 2 blocks)
- Three assertions per case: ① block structure (each block 4*(high_index+1) lowercase hex digits) ② private-key roundtrip ③ byte-equality with the node oracle
- tee the output to selftest-output.txt

## A university CAS login surface (next round of automation)

- `POST /cas/v1/getPubKey` → `{"modulus": ..., "exponent": ...}` (contentType: application/json)
- `POST /cas/login` needs execution (UUID+HS512 JWT flow token), _eventId=submit, type=zhmm, kaptcha (appears conditionally per getKaptchaStatus)
- Platform: not Apereo — a Zhengfang Smart Campus customised CAS (no pwdDefaultEncryptSalt variable; Tengine reverse proxy; legacy iPlanetDirectoryProCAS cookie)
