# Business Logic Vulnerability Testing Methodology

> Companion to [SKILL.md](./SKILL.md) and [CHECKLIST.md](./CHECKLIST.md). Distilled from real-world payment / captcha / authentication / data-exposure logic flaw cases and live Java code-audit walkthroughs.

The biggest difference between business logic flaws and classic injection/overflow flaws is that **they have no fixed signature, are almost impossible for automated tooling to find, and depend on the tester's deep understanding of the target business and on experience**. This methodology provides a repeatable, searchable engineering process that compresses "hunting by feel" into "following a map".

---

## 0. Why This Methodology (Instead of Applying a Checklist Directly)

Business logic flaws usually have the following four characteristics:

- **Hard to find black-box**: weak regularity, strict preconditions (depends on session cookies, a specific login state, a specific business flow); scanners are nearly useless.
- **Must be manual**: every class is tightly coupled to a concrete business (payment, refund, registration, lottery); moving to another system means understanding it almost from scratch.
- **Code audit is painful but effective**: black-box testing does not cover every API; reading code alone loses the business context; both are required.
- **Seeing a symptom is only the start**: a single 200/302/`success:true` proves nothing; go back to the business and reason about "should it have behaved this way in the first place".

So the core of this methodology is **5 phases + 1 index table**, and each phase states "what to do / what not to do / what counts as anomalous".

---

## 1. Five-Phase Workflow

```
┌─────────────────────────────────────────────────────────────────┐
│ PHASE 1: Business Modeling                                      │
│   Read the target product as a state machine                    │
│   ├── Roles (admin / user / vip / guest / API caller)           │
│   ├── Assets (order / balance / coupon / points / VIP)          │
│   ├── State fields (paid / refunded / shipped / received)       │
│   └── Money flows (who pays, who receives, who can void)        │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│ PHASE 2: State Machine & Data Flow Analysis                     │
│   Who decides the state at each step?                           │
│   ├── Walk the happy path end to end                            │
│   ├── Capture every redirect request + response                 │
│   ├── Flag fields client-sent vs server-written                 │
│   └── Find ids reused across steps (order, coupon, status)      │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│ PHASE 3: Attack Surface Classification                          │
│   Use a 5xN matrix instead of gut feeling                       │
│   ├── 5 operations: tamper / skip / replay / race / swap        │
│   └── N modules: register / login / reset / pay / order         │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│ PHASE 4: Checklist-Driven Testing                               │
│   Work through CHECKLIST.md item by item, each with             │
│   why it breaks + how to retest                                 │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│ PHASE 5: Human Judgement & Reporting                            │
│   Does the server really accept it? Is it a business win?       │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Phase 1: Business Modeling

> The essence of business logic flaws: **if you do not understand the business function, you will not find the weak point.**

### 2.1 Enumerate roles

List not only the roles switchable in the UI, but every role that appears in **audited code / captured responses / error output**:

```text
guest               how far can you get without logging in
user (normal)       what can you do after binding a phone
vip / paid          list of privileged endpoints for paying users
admin / super       admin functions and admin URL paths
internal / cron     paths like /api/internal/* that "should not be reachable from the internet"
third-party caller  endpoints invoked by webhooks, callbacks, signatory parties
```

**Practical point**: many Java Web projects rely only on `if (user.role == "admin")` to jump pages, with **no Filter and no global Spring Security interception**. That means every `/teacher/*`-style URL that "only a specific role should reach" can be GET by a guest and still return data. Assume every non-login page in such a system is unauthenticated.

### 2.2 Inventory resources and assets

List every field involving "money, points, stock, VIP duration, coupons, invitation codes, personal privacy":

```text
amount / total / price / discount_amount / shipping_fee
balance / points / coupon_balance / gift_card_balance
quantity / stock / max_per_user
vip_level / vip_expire_at / membership_status
real_name / id_card / phone / email / avatar
```

Any asset field that is **visible in the frontend but also mutable from the request body** is P0 attack priority.

### 2.3 Map money / privilege flows

```
Payment scenario:                 Refund scenario:
  user → pay → order             order → refund → user
                                  (can money flow back without returning the goods?)

VIP scenario:                     Referral scenario:
  user → pay → vip(time)          inviter ← reward ← invitee_register
                                  (can an invitee register themselves to farm rebates?)
```

Reference: the payment attack-surface diagram in 8. Logic Vulnerabilities.pdf page_00009:

- **Order**: price change / negative values / stock conflict / buying at zero stock / changing the order amount
- **Checkout**: coupon reuse / intercepting and changing the amount or payment method / forged orders
- **Payment**: forged third-party confirmation / stealing payment details
- **Return**: bypassing merchant or item-type restrictions
- **Receipt**: bypassing customer confirmation

---

## 3. Phase 2: State Machine and Data Flow

### 3.1 The three-step method (standard triage flow)

From Logic Vulnerability Checklist.pdf page_00003:

```
1. Map the flow                Walk the happy path end to end with a real account, capturing everything in Burp
2. Find controllable points    At each step ask: is this step's state sent by the client, or decided independently by the server
3. Change and replay compare   Change only one variable, and compare the response with the original packet
```

### 3.2 Server-side vs client-side fields

Classify every captured request:

| Field type | Example | Risk |
|---|---|---|
| Server must validate strictly | `price`, `amount`, `quantity`, `user_id`, `vip_level`, `payment_status` | P0: client-modifiable means vulnerable |
| Server recomputes | `total = sum(items.price * items.qty)` | Check whether the backend trusts the client-supplied total |
| Server uses only as a hint | `currency_display`, `ui_theme` | Generally not a vulnerability |
| Client-side fake state | `success:true`, `error_code:1`, `is_paid:1` | P0: rewriting the response affects later business logic |

**Real case** (8. Logic Vulnerabilities.pdf page_00022/page_00023): in a change-phone-number scenario the server returns `{"error_msg":"旧密码错误","error_code":99999,"success":false}` ("old password incorrect"); the attacker rewrites the response to `{"success": true,"error_code": 1}`, and because the frontend "sees success and lets it through", the password check is bypassed and the phone number is rebound directly. **The root cause is the client over-trusting status fields in the server response**; the server must independently persist "has this user passed password verification".

### 3.3 Cross-step data tracking

Identify every identifier that is **reused across steps**:

```
order_id      does one order use the same order_id from placement → payment → shipment → after-sales? Can it be swapped?
coupon_id     is the coupon re-validated at apply, order submit and payment?
auth token    is the reset / email-verify / invite token time-limited, single-use, session-bound?
session_id    is the session reissued on login? Is it revoked after an email / password change?
nonce         is there an anti-replay parameter? Does the server really reject a reused nonce?
```

Logic Vulnerability Checklist.pdf page_00011 gives a classic example: recovery URL `resetpassword.php?id=MD5`. If the auth value is generated as an md5 of PHP's old Windows `rand()` (max value 32768), the attacker can compute the md5 dictionary for the full 0~32768 range locally, and **the entire password recovery mechanism is effectively broken**.

```php
$a=0; for ($a=0;$a<=32768;$a++){ $b=md5($a); echo "\r\n"; echo $b; }
```

---

## 4. Phase 3: Attack Surface Matrix (5×N)

Break the attack surface into an "operation × business module" two-dimensional table; each cell has a fixed test recipe:

|   | Registration | Login | Password recovery | Payment/top-up | Coupon/points | Order | VIP/membership | Captcha | Privacy/profile | Third-party/callback |
|---|------|------|---------|----------|----------|------|---------|--------|-----------|-------------|
| **Parameter tampering** | change token | change user_id | change email/phone | change amount/quantity | change face value/reuse | change total price | change level | delete captcha field | change user_id | change callback url |
| **Step skipping** | skip captcha | skip 2FA | skip verification step straight to password change | skip payment to confirmation | skip campaign time window | skip receipt | skip payment and activate directly | skip human verification | skip all manual review | skip signature check |
| **Replay** | replay registration request | replay login | replay reset token | replay payment callback | replay coupon claim | replay order placement | replay top-up | replay SMS trigger | replay modification | replay callback |
| **Concurrency** | same-email concurrent registration | credential-stuffing brute force | race the token window | double-spend / concurrent payment | double coupon claim | oversell | multi-device concurrent upgrade | concurrent captcha trigger | concurrent profile update | concurrent callback trigger |
| **Identity swap** | change cookie to register as another | unauthorized login | change phone to receive another's code | swap payee | swap coupon recipient | swap order ownership | swap vip user | change phone to receive code | change user_id for escalation | swap merchant number |

**How to use**: run the whole matrix at least once per project; whenever you can think of a test case, tick the corresponding row in CHECKLIST.md.

### 4.1 Mapping real cases onto the matrix

| Case | Matrix position | Source |
|------|---------|------|
| Deleting the `prizeIdList` field to get a free purchase | Parameter tampering × Payment | 8. Logic Vulnerabilities.pdf page_00010 (Keep running activity) |
| `quantity:0.02` for half price | Parameter tampering × Order | 8. Logic Vulnerabilities.pdf page_00011 (mall) |
| `quantity=999999999` integer overflow to zero | Parameter tampering × Payment | 8. Logic Vulnerabilities.pdf page_00008 |
| Burp Turbo Intruder `concurrentConnections=30` bypasses the SMS rate limit | Concurrency × Captcha | 8. Logic Vulnerabilities.pdf page_00016 |
| Deleting `JSESSIONID` resets the captcha attempt count | Parameter tampering × Captcha | 8. Logic Vulnerabilities.pdf page_00017 |
| Changing the response `success:false → true` bypasses the phone-number change | Parameter tampering × Privacy | 8. Logic Vulnerabilities.pdf page_00022 |
| Deliberately failing ID verification to get rejected, then re-editing the real-name data | Step skipping × Privacy | 8. Logic Vulnerabilities.pdf page_00029 |
| Capture reveals `previewPullUrl: *.flv` direct links to VIP resources | Parameter tampering × VIP | 8. Logic Vulnerabilities.pdf page_00032 |
| Multi-device concurrent sign-up for the new-user discount | Concurrency × VIP | Logic Vulnerability Checklist.pdf page_00012 |
| Cookie replacement for horizontal/vertical escalation | Identity swap × Privacy | Classic Java Web authorization audit case |
| `..//` path truncation bypasses the Filter | Step skipping × Login | Java Filter path-normalisation flaw |
| `;` semicolon truncation of the Servlet path bypasses the Filter | Step skipping × Login | Servlet getRequestURI does not normalise |
| Duplicate rows in the database `sys_menu` table leave residual permissions | Identity swap × VIP | RBAC data-consistency audit |
| `host_scan.py` Host collision | Business modeling × Third-party | Internal asset discovery in practice |

---

## 5. Phase 4: Checklist-Driven Testing

In the actual execution phase open [CHECKLIST.md](./CHECKLIST.md) directly and **walk module by module from top to bottom**, asking for each item:

1. **Why it breaks**: the root cause of this checklist item (client-side validation, missing state machine, concurrency race, missing signature, ...)
2. **How to retest**: precise down to the Burp step / payload / expected response, so another person can reproduce it from the description

Every entry in CHECKLIST.md is already given with these two columns; this section does not repeat them.

### 5.1 Tooling best practice

| Task | Recommended tool | Notes |
|------|---------|------|
| Capture/replay | Burp Suite Repeater | Essential |
| Concurrency races | Burp Turbo Intruder / Repeater Group "Send in parallel" | Appears repeatedly in the course material |
| Credential-stuffing brute force | Burp Intruder + wordlists | A 4-digit numeric captcha can be enumerated in 5 minutes |
| Host collision | `python3 host_scan.py -d target.com -t 100` | github.com/AlphaSec/host_scan |
| Captcha OCR | tesseract | Weak captchas are recognisable |
| Java code audit | IntelliJ IDEA + Find in Path for `Filter`, `@PreAuthorize`, `request.getRequestURI` | Standard for Spring/Servlet authorization audits |
| Database consistency check | Navicat | Verify "deleted in the UI but still in the DB" |
| Automated signature brute force | local PHP/Python `for $i = 0..32768: md5($i)` | Full sweep for weak-random tokens |

---

## 6. Phase 5: Human Judgement

> Seeing a 200 does not mean you hit a vulnerability.

### 6.1 Three key follow-up questions

After triggering any suspected vulnerability, **ask yourself these three things before writing the report**:

1. **Did the business really gain anything?**
   - E.g. the response says `success:true` but no order appears in the profile page → not a finding
   - E.g. the coupon was claimed but the server re-validates and rejects it at order submit → not a finding
   - Only "the membership duration really increased / someone else's money really was debited / data really came back that should not have" counts as proof

2. **Is this a technical success or a business success?**
   - A 0.019 top-up actually debits only 0.01 but the wallet really gains 0.02 → business success (8. Logic Vulnerabilities.pdf page_00013)
   - The flv direct link was captured but a token/Referer check stops VLC from playing it → technical success only; keep testing to see whether the signature can be bypassed

3. **Is it reproducible?**
   - Concurrency flaws: 3 successes out of 5 retests is the minimum for "stable"
   - Integer overflow: may crash the server; **written authorization is mandatory** before firing (8. Logic Vulnerabilities.pdf page_00008)

### 6.2 Don't mistake a feature for a vulnerability

Business logic practice repeatedly stresses one criterion:

> "The criterion for a valid vulnerability is: the value of the entitlement finally obtained > the cost of buying it normally."

E.g. discovering you can "pay 1 for a trial, then pay 99 more to upgrade to VIP" → that is the membership upgrade path the product was designed with, not a vulnerability.
A real vulnerability is: "multi-device concurrent pay-the-difference → VIP duration credited multiple times" → N× the entitlement for a single payment.

### 6.3 Legal boundaries

8. Logic Vulnerabilities.pdf page_00001 / page_00002 spells out the legal red lines very concretely, and **every team should read them through during training**:

- Cybersecurity Law Art. 22: prohibits all forms of network intrusion, interference, data theft, and the provision of tools/methods
- Cybersecurity Law Art. 38: strictly prohibits illegally obtaining, selling or providing citizen personal information
- Criminal Law Art. 285 + Amendment 7: illegal control or data acquisition with serious circumstances is punishable by up to seven years; providing intrusion tools / knowingly supporting someone else's crime is treated as an accomplice

Operational bottom line:

- Written authorization is mandatory (with explicit target system scope, time window and data types that may be touched)
- Do not touch/store/transmit any real citizen personal information (real-name verification retests must never use a real person's ID card)
- Test tools must not be "designed specifically for intrusion" (also review script source, stated purpose, and whether they are classified as malware)
- Integer-overflow / resource-exhaustion flaws require a second confirmation before firing, to avoid service outages

See the compliance checklist in 8. Logic Vulnerabilities.pdf page_00001:

```
□ The test activity did not involve unauthorized system access or data extraction
  why: violating Cybersecurity Law Art. 22 and Criminal Law Art. 285 can constitute a crime
  verify: check the authorization letter scope / target system inventory / data-collection logs

□ The test tools used are not designed specifically for intrusion or illegal control
  why: the Criminal Law Art. 285 amendment prohibits providing tools dedicated to intrusion
  verify: review tool source / stated purpose / whether it is publicly listed as malware

□ No citizen personal information is touched, stored or transmitted
  why: Cybersecurity Law Art. 38 prohibits illegally obtaining or providing personal information
  verify: audit test data samples / database query records / exported file contents
```

---

## 7. Quick Reference: A One-Page Decision Tree

```text
Facing a new endpoint / new business flow, ask in this order:

Q1  Does any key state field of this step (amount, user identity, order status, permission) come from the client?
    └── Yes → change it and try, parameter tampering P0
        └── not successful → Q2
        └── successful → apply the three questions in 6.1, write the report

Q2  Can you skip this step and go straight to the next?
    └── Does the backend have a Filter / middleware doing global validation?
        └── No → hit the next URL directly (classic Java Web flaw: Servlet page jumps only, no Filter)
        └── Yes → try ../ truncation (Filter path-normalisation flaw) or ; semicolon truncation (getRequestURI not normalised)
        └── neither works → Q3

Q3  Can concurrency break the limit?
    └── rate-limited endpoint → Burp Turbo Intruder concurrentConnections=30
    └── one-per-user endpoint → double-spend, double coupon claim, double sign-up
        └── neither works → Q4

Q4  Can you change identity?
    └── Cookie replacement: low-privilege cookie fails, admin cookie works → escalation
    └── user_id replacement: change uid in the request to get another's data → horizontal escalation
    └── payee replacement: change username to debit someone else → user substitution attack (checklist.pdf page_00017)
        └── neither works → Q5

Q5  Can you replay?
    └── payment callback signature check? none → replay works → duplicate shipment
    └── reset token single-use? no → repeated password change
        └── neither works → go to Q6

Q6  Can you change the response?
    └── does the client only look at the success/error_code field?
    └── change success:false → success:true in Burp and see whether the frontend lets it through
        └── neither works → treat this endpoint as trustworthy for now, move to the next one

Q7  Still no idea → back to PHASE 1, re-read the code for the business you did not understand
    └── Find in Path: Filter / @PreAuthorize / request.getRequestURI / sessionAttribute
    └── look for database consistency issues (e.g. duplicate sys_menu rows leaving permissions unrevoked)
```

---

## 8. References

- [SKILL.md](./SKILL.md) — business logic vulnerability attack playbook (English)
- [SCENARIOS.md](./SCENARIOS.md) — detailed scenarios for payment precision/races/captcha/password recovery/enumeration (English)
- [CHECKLIST.md](./CHECKLIST.md) — tickable check items grouped by business module (English)
- Distilled source material (external, not in the repo):
  - Business logic vulnerability audit course recordings
  - Business logic vulnerability PDF course and checklist course
  - Distillation pipeline scripts: hosted in the `scripts/` directory of the yaklang-ai-training-materials repo, including `distill-vuln-videos-by-omni.yak` / `distill-vuln-pdfs-by-omni.yak` / `aggregate-vuln-dumps.yak` / `distill-business-logic-vuln-videos.yak` / `aggregate-distill-topics.yak` / `clean-distill-buckets-by-llm.yak`.
