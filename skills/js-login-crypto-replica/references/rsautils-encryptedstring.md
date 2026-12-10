# RSAUtils.encryptedString Byte-Exact Equivalence (David Shapiro's classic JS RSA)

Source: a university CAS (cas.example.edu, Zhengfang Smart Campus) raw/js_security.js + raw/js_cas.js, replicated and verified 2026-08-11 (Node gold standard byte-identical, including multiple blocks).

## Original JS logic (checkForm → encryptedString)

```js
var reversedPwd = password.split("").reverse().join("");   // 1) reverse the password first
var encrypedPwd = RSAUtils.encryptedString(key, reversedPwd); // 2) then RSA
```

`encryptedString(key, s)`:
1. `a[i] = s.charCodeAt(i)` char-code array (UTF-16 code unit; for ASCII passwords this is the byte value)
2. `while (a.length % key.chunkSize != 0) a[i++] = 0;` zero-pad to the chunk boundary
3. `chunkSize = 2 * biHighIndex(modulus)`; the modulus is grouped from the tail into 16-bit digits by 4 hex chars (little-endian); biHighIndex = index of the highest non-zero digit
4. Per chunk: `block.digits[j] = a[k] + (a[k+1] << 8)` little-endian 16-bit packing → `crypt = barrett.powMod(block, e)`
5. Output `biToHex(crypt)`: from the highest non-zero digit down, 4 lowercase hex chars per digit (= minimal lowercase hex), with chunks joined by a **single space**

## Python equivalent (stdlib only)

```python
def encrypt_password(plaintext, modulus_hex, exponent_hex):
    n, e = int(modulus_hex, 16), int(exponent_hex, 16)
    digits = (len(modulus_hex) + 3) // 4          # number of 16-bit digits in the modulus
    hi = max(i for i in range(digits) if ((n >> (16 * i)) & 0xFFFF) != 0)
    chunk_size = 2 * hi                          # 1024-bit -> 126 (not 128!)
    a = [ord(c) for c in plaintext[::-1]]
    while len(a) % chunk_size:
        a.append(0)
    out = []
    for i in range(0, len(a), chunk_size):
        block = 0
        for j in range(0, chunk_size, 2):
            k = i + j
            block |= (a[k] + (a[k + 1] << 8)) << (16 * (j // 2))
        out.append(format(pow(block, e, n), 'x'))
    return " ".join(out)
```

## Zhengfang CAS chain notes

- Public key: `POST /cas/v1/getPubKey` → `{modulus, exponent}`, stored in `localStorage['cas_modulus']` / `cas_exponent`
- No OAEP, no random salt → **deterministic output** (same plaintext + same key = same ciphertext), weak padding
- OTP login (SMS/email/APP code) uses the same reverse+RSA pattern (checkSmsForm/checkEmailForm/checkAppForm)
- No `pwdDefaultEncryptSalt` → not Apereo, a custom platform
- Related endpoints: `GET /cas/kaptcha` (image captcha), `GET /cas/getKaptchaStatus` (captcha toggle)

## Node gold-standard harness (generate the comparison before Python)

```js
const fs = require('fs');
global.window = global;                 // js_security.js is an IIFE (function(window){...})(window)
eval(fs.readFileSync('raw/js_security.js', 'utf8'));
const key = RSAUtils.getKeyPair(exponent, '', modulus);   // pass an empty string for d
console.log(RSAUtils.encryptedString(key, pwd.split('').reverse().join('')));
```

- Test key: `cryptography` generates a 1024-bit RSA key; modulus/exponent/d/p/q stored in test_rsa_key.json (private key included, test only)
- Private-key roundtrip verification: `pow(int(c,16), d, n).to_bytes(chunk_size, 'little')` == reversed plaintext.encode() + b'\x00' * padding
  - ⚠️ Don't strip byte by byte with `while m:` — high zero bits of a big integer are the trailing zero padding of the byte string, and stripping them causes a false FAIL
- Multi-block test: password ≥126 chars (e.g. 'A'*200 → 2 chunks, chunk count = ceil(padded length/126))
