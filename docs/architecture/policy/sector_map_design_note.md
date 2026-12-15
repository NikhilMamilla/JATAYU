# SEC design note: the `sector_map` for POL-SEC-001

Owner: Saket. Row W3-SK-01 (Week 3, row 1). Status: PROPOSAL for Nikhil's review (docs only, no code changed).
Decision it implements: D-W3-6 (the NIC-to-sector table lives inside the policy bundle, so the policy hash covers it).

## Decisions (Nikhil, 15 Dec 2026)

1. Coarse allowed sectors in the map: yes.
2. CRYPTO: option A (`sector_codes_without_nic`). The CAM and the demo script must say that NIC alone cannot detect a crypto business.
3. SPECULATIVE_TRADING: 6612 only, marked as an assumption. 3040 (military fighting vehicles) joins ARMS only after it is checked on the UN ISIC Rev. 4 page and linked in the PR. Checked: https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/27/3040 (class title confirmed; the 2520 page sends tanks to 3040).
4. NIC edition: NIC 2008, 5-digit codes in the generator and the map, as an explicit assumption. The lookup accepts 2 to 6 digits so a NIC 2025 map can come later.
5. Unmapped code: the existing UNKNOWN wording, no new code.
6. The division test uses the real ISIC Rev. 4 division list as a fixture (some numbers do not exist). Hash literals were searched in fixtures and golden files, not only tests: none found.
7. Checked against the MoSPI NIC-2008 publication (https://www.mospi.gov.in/sites/default/files/main_menu/national_industrial_classification/nic_2008_17apr09.pdf, read in full as text): the 88 divisions and their sections A to U match the list used in the tests exactly (missing numbers: 04, 34, 40, 44, 48, 54, 57, 67, 76, 83, 89). Class 2520 and 3040 are both titled "Manufacture of weapons and ammunition" in NIC 2008 (3040 includes tanks and other vehicles; 2520 excludes tanks and refers to 3040). 6612 is "Security and commodity contracts brokerage". Division 92 is "Gambling and betting activities" (class 9200, sub-classes 92001, 92002, 92009). Correction: the title "military fighting vehicles" for 3040 is the ISIC Rev. 4 title; the NIC title differs, the content is the same.

## 1. The problem

POL-SEC-001 is HARD, reads the fact `SECTOR_CODE`, operator `NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING]`, `on_unknown: FAIL`.
`case_facts.py` never sets `SECTOR_CODE`, so the rule is UNKNOWN on every case and a HARD UNKNOWN blocks approval (scenarios A and C included).
The only source is the Udyam record's `nic_code` (`contracts/parsed.py`, `UdyamRecord.nic_code`, `None` = not stated), with its evidence id in `field_ev_ids`.

## 2. Findings that change the brief (please read)

1. **The map must cover the allowed sectors too.** The rule is NOT_IN a blocked list, and "a miss stays UNKNOWN and blocks".
   A normal manufacturing code is not in any blocked class, so with a map holding only blocked classes it would miss and block.
   The definition of done (a manufacturing code passes) therefore needs every division the product serves mapped to an allowed code.
   Proposal: coarse allowed codes per NIC section (section 4), plus the four blocked codes on longer prefixes. Longest-prefix lookup makes the blocked entries win.
2. **CRYPTO has no NIC class.** See section 5. The validator wording in the brief ("every threshold code is a map value") cannot hold for CRYPTO without a bad mapping.
3. **Which NIC edition?** NIC 2008 (4-digit classes, 5-digit sub-classes, aligned to ISIC Rev. 4) was replaced by NIC 2025 (6-digit, aligned to ISIC Rev. 5, released by MoSPI on 18 Nov 2025). I could not confirm which edition the Udyam portal issues today. The map below is NIC 2008. A 6-digit NIC 2025 code needs its own map, and a wrong-edition code could land on the wrong class. See open questions.

## 3. Sources and what is verified

| Class | Code (NIC 2008 = ISIC Rev. 4 to 4 digits) | Source read | State |
|---|---|---|---|
| Weapons and ammunition | 2520 (division 25, group 252) | UN Statistics Division ISIC Rev. 4, code 2520 page: https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/27/2520 | [VERIFIED against ISIC Rev. 4 and the MoSPI NIC-2008 PDF, class 2520 and sub-class 25200] |
| Gambling and betting | division 92, class 9200, sub-classes 92001 (wholesale lottery tickets), 92002 (retail lottery tickets), 92009 (other gambling and betting) | NIC-2008 listings: https://www.incorpx.io/nic-2008/class-9200 and https://dge.gov.in/national-industrial-classification (DGE table, page 31); ISIC Rev. 4 division 92: https://unstats.un.org/unsd/classifications/Econ/Detail/EN/27/92 | [VERIFIED] division 92 contains only class 9200 |
| Security and commodity brokerage | 6612 | UNSD ISIC Rev. 4, code 6612 page: https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/27/6612 | [VERIFIED] code and title; the mapping to "speculative trading" is an ASSUMPTION (section 5) |
| Section ranges (section 4) | divisions per section | ISIC Rev. 4 structure (same publication family) | [VERIFIED] against the MoSPI NIC-2008 PDF: all 88 divisions match |

Primary source: the MoSPI NIC-2008 publication, now read (see Decisions item 7).
Military fighting vehicles (ISIC 3040) may also belong under ARMS. I did not verify it, so it is **not** in the proposal. Nikhil decides.

## 4. Shape of `sector_map`

New top-level key in `config/policy/lending_policy_v1.yaml`:

```yaml
sector_map:
  "01": AGRICULTURE # divisions 01-03
  "02": AGRICULTURE
  "03": AGRICULTURE
  "10": MANUFACTURING # divisions 10-33, one line each in the real file
  "25": MANUFACTURING
  "2520": ARMS # longer prefix wins over "25"
  "64": FINANCIAL
  "66": FINANCIAL
  "6612": SPECULATIVE_TRADING # ASSUMPTION, see section 5
  "90": ARTS_RECREATION
  "92": GAMBLING # whole division 92
```

Rules:
- Keys are quoted strings (an unquoted `25` would load as an int and is rejected). Each key is 2 to 5 digits, digits only.
- Values match `^[A-Z0-9_]{1,64}$` (the existing `ENUM_PATTERN`).
- Lookup: normalise the Udyam `nic_code` (strip spaces; digits only; length 2 to 6, else no fact), then take the **longest key that is a prefix** of it. No match: no `SECTOR_CODE` fact, the rule is UNKNOWN and blocks.
- Allowed-sector values are coarse (one per NIC section: AGRICULTURE, MINING, MANUFACTURING, UTILITIES, CONSTRUCTION, TRADE, TRANSPORT, HOSPITALITY, INFO_COMM, FINANCIAL, REAL_ESTATE, PROFESSIONAL, ADMIN_SUPPORT, EDUCATION, HEALTH, ARTS_RECREATION, OTHER_SERVICES). Divisions 84 (public administration) and 97 to 99 are left unmapped on purpose, so they block. Fine for an MSME product.
- Size: about 85 divisions plus a few long prefixes, far below `MAX_POLICY_BYTES` (256 KiB). Add `MAX_SECTOR_MAP_ENTRIES = 500`.

## 5. The two classes that do not map cleanly

**SPECULATIVE_TRADING.** No NIC class is called that. The nearest is 6612 (brokerage for others). The UNSD note says dealing on one's own account goes to 6499 (other financial service activities n.e.c.), which is much too broad to block.
Proposal: map only 6612 to SPECULATIVE_TRADING. This is conservative (a brokerage is not itself a speculator) and fails closed. It is a policy ASSUMPTION for the synthetic bundle, marked in the YAML comment, and it needs Nikhil's confirmation.

**CRYPTO.** NIC 2008 (ISIC Rev. 4, 2008) predates crypto assets, so no class means crypto. A crypto business registers under some general class (for example software or financial auxiliary), and a NIC prefix cannot tell it apart. I will not map an unrelated class to CRYPTO.
Options:
- (A, recommended) Add an optional top-level list `sector_codes_without_nic: [CRYPTO]`. The validator accepts a threshold code that is either a map value or in this list. CRYPTO stays in the rule, so a later source (loan purpose, officer declaration) can set `SECTOR_CODE = CRYPTO` and the same rule blocks it. Stated limit: **NIC alone cannot detect a crypto business**. The CAM and the demo script must not claim it can.
- (B) Map a broad class (such as 6619) to CRYPTO. Rejected: it would block many legitimate firms and still miss crypto firms elsewhere.
- (C) Remove CRYPTO from the rule. Rejected: this changes a HARD rule threshold, which is Nikhil's decision and a weaker policy.

## 6. Validator and schema

`validate.py`: new `_validate_sector_map(raw)`, called from `validate_policy`. All failures raise `PolicyInvalid` (fail closed, the worker refuses to start). Error codes: reuse `E_POL_BAD_SECTION` for shape faults and `E_POL_LIMIT_EXCEEDED` for size. No new code, so no catalogue change.
Checks:
1. Key is a `str` of 2 to 5 ASCII digits (not full-width digits, not an int).
2. Value matches `ENUM_PATTERN`.
3. Entry count at most 500.
4. Every code in the threshold of every rule whose fact is `SECTOR_CODE` appears as a map value or in `sector_codes_without_nic`.
5. A code listed in `sector_codes_without_nic` must **not** also be a map value (it would contradict itself).
6. The map must be non-empty when a rule reads `SECTOR_CODE` (an empty map would silently block everything; better to refuse at start).

`schema.py`: `RawPolicyFile` gets `sector_map: dict[StrictStr, StrictStr]` (required) and `sector_codes_without_nic: list[StrictStr] = []`. `PolicyBundle` gets `sector_map: dict[str, str]` and `sector_codes_without_nic: tuple[str, ...]`. Both are frozen like the rest.
The loader already rejects duplicate keys, floats and unquoted dates, so a duplicated prefix is already refused.

`kernel/policy/` exposes `sector_for_nic(sector_map, nic_code) -> str | None` (pure, no I/O) so the lookup is tested alone.

## 7. Effect on `policy_hash`

`policy_hash` is sha256 of the canonical JSON of the validated bundle with sorted keys, so the new fields are covered and the hash **changes** for the shipped file. Key order inside the YAML does not matter.
A one-prefix change in the map changes the hash. This is intended: a case that ran on map X can be told apart from one that ran on map Y.
No test pins a literal hash (checked by search before writing this note; I will re-check in Row 2). Cases store the hash per run, so old runs keep their old hash.
The contract `PolicyBundle` (`contracts/policy.py`) carries `policy_hash` but not the map. The adapter copies the hash, so the check "bundle hash is the pinned policy hash" still works. **No CCR is needed.**

## 8. Facts and evidence in `case_facts.py` (Row 2, for review now)

- `build_pre_structuring_facts(case, case_id, run_no, today, sector_map)`: new argument; `make_run` passes `bundle.sector_map`.
- Exactly one Udyam record with a non-empty `nic_code` and a longest-prefix hit gives `SECTOR_CODE`. Zero records, `nic_code is None`, several records with different codes, a code with a non-digit, or no hit gives **no fact**, so the HARD rule is UNKNOWN and blocks. This is the existing "ambiguous gives no fact" rule.
- Evidence: `ev["SECTOR_CODE"]` is the Udyam record's `field_ev_ids["nic_code"]` if present; if the key is missing, there is no fact. A fact without evidence would break "no decision without evidence".
- Dependency: Nikhil's generator batch (`nic_code` with an evidence id) must be merged before the end-to-end case. Unit tests can run on hand-built `UdyamRecord` objects before that.

## 9. Test plan for Row 2

| Test | Proves |
|---|---|
| `tests/policy/test_sector_map.py` (validator) | bad key (int, 1 or 6 digits, letters, full-width digits), bad value, empty map, too many entries, threshold code missing from the map, duplicate key, a code both mapped and in the without-NIC list: each refuses the bundle |
| same file (lookup) | longest prefix wins ("2520" beats "25"), 5-digit sub-class falls back to its division, unknown division gives None, non-digit input gives None |
| `tests/policy/test_shipped_policy.py` | manufacturing code (e.g. 10xxx) passes POL-SEC-001; 2520x, 92009 and 6612x fail it; missing or unmapped code is UNKNOWN and blocks; every NIC division 01 to 96 except the ones left out on purpose maps to an allowed code |
| `tests/policy/test_hash.py` | hash changes when one map entry changes; unchanged when key order or comments change; two loads give the same hash |
| `tests/policy/test_policy_agent.py` / a new `case_facts` test | facts and evidence ids from a hand-built Udyam record; ambiguity and missing evidence give no fact |
| property test | for any digit string of length 2 to 6, the lookup either returns a mapped value or None and never raises |

Files touched (all mine): `config/policy/lending_policy_v1.yaml`, `kernel/policy/{schema,validate}.py`, a new `kernel/policy/sector.py`, `agents/policy/{case_facts,agent}.py`, `tests/policy/*`. Estimate: 1.5 working days (the plan said 0.75; the full division list, the property test and the hash tests are why). Tier 1 for Nikhil.

## 10. Questions for Nikhil

1. Approve the coarse-allowed-sector map (finding 1)? Without it a manufacturing code cannot pass.
2. CRYPTO: option A (recommended), B or C?
3. SPECULATIVE_TRADING mapped to 6612 only. Is that the intended reading of the policy? Add 3040 (military fighting vehicles) to ARMS?
4. Which NIC edition and what code length will the generator's `nic_code` use, and what does the Udyam portal issue? If NIC 2025 (6 digits), I need the official table before writing the map.
5. Should a case with an unmapped code show the officer a short reason ("sector not recognised") through the existing UNKNOWN wording? No new code is needed.

## 11. What is not done

Nothing is implemented. Claims here: the problem and the proposal are WORKING as analysis only; the map, validator and lookup are PLANNED (Row 2).
