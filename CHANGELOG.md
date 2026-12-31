# Changelog

This project follows [semantic versioning](https://semver.org/). A corrected figure is a patch release and names the filing, schedule and line.

## 0.15.0 (December 2026)

Adds the drug lists that one Rhode Island filing carries behind its Schedule G, and what 14 other sheets in 11 of Ohio's 2025 workbooks hold, and gives twelve more laws the page where a complaint goes. No filing, entity, line item, measure or discrepancy that was already in the dataset changes.

### Added (Rhode Island 2025)

- `drug_lists.csv`: PDF pages 9 to 80 of `ri-2025-wellone`, "Tab G Supplemental Detail", one row for each printed line. 1,183 lines are for the Walgreens contract (pages 9 to 35) and 2,024 for the Wellpartner contract (pages 36 to 80), by drug and, under each drug, by NDC, with the drug cost and claim count of each. It is a file of its own, and not part of `line_items.csv` or `340b-state-filings.json`, because the two Schedule G rows already hold these costs and claims.
- The small-count rule leaves out 2,243 of its claim counts: 2,076 of 1 to 5, and the counts of 167 drugs that would help to work one out.
- `attachments.csv`: a last column, `transcribed_in`, names the file that holds a run of added pages. It is `drug_lists.csv` for `ri-2025-wellone` and blank for every other row.

### Added (Ohio 2025, other sheets)

- `other_sheets.csv`: one row for each of the 14 sheets, with what it is to the filed sheet and a note on what its figures show. Seven hold words, one sets out income and expenses, and six are further filled copies of the template.
- `other_sheet_cells.csv`: 1,027 rows, one for each filled cell except the template's own labels and the contact cells, with its address. They are kept apart from `line_items.csv` so that no figure is counted twice.
- Where a further copy differs from the filed sheet, both figures are given. In `oh-2025-ch052900` one part fills in the administered drugs table (total acquisition cost 6,345,098.30) and the filed sheet gives 0, and payments to contract pharmacies on the parts add to 401,479.71 against 411,151.37 filed. In `oh-2025-chc2268110` the two parts add up to the filed sheet except in four cells.
- 30 cells of five of the sheets are withheld under the small-count rule, 9 of them counts of 1 to 5.
- `340b-state-filings.json` holds both tables.

### Added (who can act)

- Twelve more laws in nine states give the office that takes a complaint, its page, and who may use it: `co-2022-hb22-1122`, `mi-2022-hb4348`, `mi-2022-hb4351`, `mn-2019-sf278`, `mo-2026-sb878`, `nh-2024-ch171`, `ri-2025-s114`, `tn-2021-hb1398`, `va-2022-hb1162`, `vt-2021-h439`, `vt-2022-h353` and `vt-2024-h233`. Each page was read on December 31, 2026. Of the 80 laws, 42 now have one.
- `laws/hosts.csv`: eight more official sites, for these pages.

### Corrected (Ohio 2025)

- One sheet of `CAH361309.xlsx` was named after a member of staff. `workbook-contents.csv` and `cells/CAH361309.csv` now print `[name withheld] Report`. No figure changes.

### Checks

- Rhode Island: every line was read twice, from the PDF's text and from pictures of the pages, and compared. The figures of 3,205 lines agree, and two lines are marked `adjudicated`. `filings340b textcheck` reads every line again from the saved page text.
- The claim counts of both lists add up to the counts Schedule G prints. The costs of the Wellpartner list add up to its printed total; those of the Walgreens list come to 0.06 away from its. `METHODS.md` section 2 lists each difference.
- Ohio: both programs read every one of the 1,027 rows. They agree on 992; the other 35 are one sheet's broken references (`#REF!`), marked `adjudicated`.
- `filings340b textcheck` checks the 14 sheets, and the build stops when a workbook has a filled sheet that `reference/oh-other-sheets.csv` does not list.

### Changed (documents)

- `README.md`, `DATA_DICTIONARY.md` and `METHODS.md` describe `drug_lists.csv` and say which added pages are transcribed.
- `METHODS.md` (sections 3, 6 and 9), `README.md` and `DATA_DICTIONARY.md` say where the other sheets are. Cell comments, page headers and footers, and words inside pictures are still not held.
- `dataset_version` in both JSON files is 0.15.0.

## 0.14.0 (December 2026)

Corrects Indiana's row on contracts with pharmacy benefit managers and adds two state laws, each read on 31 December 2026. No figure, filing, entity, line item or discrepancy changes.

### Corrected (state laws)

- `in-2021-hb1405`: the row said that Indiana's rule also applies to Medicaid managed care organizations. That was so until June 30, 2025. HB 1001 of 2025, section 298, took them out from July 1, 2025, so the rule no longer applies to Medicaid of either kind. `binds`, `summary`, `limits` and `kinds` now say so; the kind `medicaid` is taken off the row.

### Added (state laws)

- `in-2025-hb1001`: Indiana's budget act, sections 119 and 298, in effect July 1, 2025. The state's Medicaid office decides whether drugs prescribed to Medicaid patients by a 340B covered entity get the 340B price or carry the Medicaid drug rebate, and the 2021 rule on contracts leaves out Medicaid managed care. It was in `state-laws-not-listed.csv` as not read.
- `vt-2021-h439`: Vermont's Act 74 of 2021, section E.227.1, in effect July 1, 2021. Vermont's first payment rule, with an end date that the listed act of 2022 moved to April 1, 2024. It was in `state-laws-not-listed.csv`.
- The table now has 80 laws in 41 states.

### Changed (who can act)

- `wv-2019-sb489`, `wv-2021-hb2263` and `wv-2022-hb4112`: the Insurance Commissioner's page that takes complaints about pharmacy benefit managers is given.
- Six more laws give the page where their office takes complaints, each opened on December 31, 2026: one each in Connecticut, Delaware, Georgia and Maryland, and two in Utah.
- Two rows are added, one for each new law.
- `state-laws-not-listed.csv`: Alaska's HB 226 of 2024 has now been read, and it does not name 340B. New York's section 367-a was read again on December 31, 2026, and its reason adds that Medicaid pays administrative costs too where a pharmacy dispenses the drug, and that the wording runs until March 31, 2029.
- The `source_note` of `tx-2013-sb213` says the same in fewer words.
- `dataset_version` in both JSON files is 0.14.0.

## 0.13.0 (December 2026)

Adds three Ohio reports for calendar year 2025 that the Department of Health put on its list after the first 241 were read. No figure, filing, entity or law row that was already in the dataset changes.

### Added (Ohio 2025)

- `oh-2025-ch056820` (CH056820) and `oh-2025-chc33659` (CHC33659), which the Department posted on 17 November 2026, and `oh-2025-rwiid43215` (RWIID43215), which it posted on 15 December 2026. All three were read on 25 December 2026. Ohio now has 244 filings, 245 entities and 41,738 rows, 503 more than before.
- HRSA's list of 11 November 2026 names the three as Community Action Agency Of Columbiana County, Inc. (DBA LISBON COMMUNITY HEALTH CENTER), My Community Health Center (My Community Health Center - Canton), and Ohio Department of Health (OHDAP).
- `discrepancies.csv`: four differences in `oh-2025-chc33659`. In the administered drugs table the total payments cells for commercial insurance, Medicaid, the uninsured and all payers hold amounts, and the actual and estimated payments cells they should add up from hold 0.
- `oh-2025-ch056820`: six cells of the administered drugs table are withheld under the small-count rule: two prescription counts of 1 to 5, two counts beside them that would give them away, and the two percentages in the same columns.

### Checks

- All 244 workbooks were read again by both programs. The reads agree on 41,735 of the 41,738 rows, and the three `adjudicated` rows are the same as before. The files for the first 241 workbooks came out unchanged.

### Changed (documents)

- `README.md`, `DATA_DICTIONARY.md` and `METHODS.md`: the counts of Ohio workbooks, entities, rows, cells, withheld cells and differences. `METHODS.md` section 8 says that a release that adds reports to a year already held is a minor release. Section 6 says that `workbook-objects.csv` leaves out the preview picture six files carry.
- `dataset_version` in both JSON files is 0.13.0.

## 0.12.0 (tagged `v0.12.0`, December 2026)

Fills in the table of who can act when a state law is broken. In 0.11.0, 36 of its 78 rows named a section that was still to be opened; every one of those sections was read for this release, most of them where the state's page is open to an automated reader and 27 opened by hand. The general penalty sections of the insurance codes in Ohio and South Dakota were read too, and those of Montana and North Carolina, saved in 0.11.0, are now applied to one more law each. No figure, filing, entity, line item or discrepancy changes, and no law is added or taken out.

**Arizona's right to sue was missing from 0.11.0.** The table said `not said` for `az-2022-sb1176`. A.R.S. 20-3332(D) lets any person who is damaged by a pharmacy benefit manager's violation sue it for damages, so the answer is `yes` for a clinic and for its contract pharmacy. The suit does not reach a health insurer.

### Changed answers (state laws)

Each change is the same for the clinic and for its contract pharmacy.

- `az-2022-sb1176`: `not said` is now `yes`.
- `tn-2025-sb1414`: `not settled` is now `yes`. The act adds a breach of its rule to the practices listed in Tenn. Code Ann. 47-18-104(b), and 47-18-109 lets any person who loses money or property to a listed practice sue for damages, and anyone affected ask a court to stop it.
- `pa-2024-hb1993`: `not settled` is now `not said`. Sections 7 to 13 of the Unfair Insurance Practices Act, which the law sends a breach to, leave enforcement to the Insurance Commissioner and neither give nor bar a private suit.
- `co-2022-hb22-1122`: `no` is now `not said`. The sentence it rested on, C.R.S. 10-3-1114, says that part 11 of article 3 creates no private suit; it is about that part, not about the 340B rule's own part. `in-2021-hb1405`, which is built the same way, was already `not said`.
- `mn-2019-sf278`: `not said` is now `not settled`, for the reason the table already gave for `mn-2024-hf4757`: Minn. Stat. 8.31 gives a suit over a class of laws that it lists "specifically, but not exclusively".
- `ga-2020-sb313`, `ky-2020-sb50`, `wv-2019-sb489`, `wv-2021-hb2263` and `wv-2022-hb4112`: `not said` is now `not settled`. Each state has a general law that lets a person injured by the breach of a legal duty or of any statute recover damages (O.C.G.A. 51-1-6, KRS 446.070 and W. Va. Code 55-7-9), and none of them says whether it reaches the 340B rule. In Georgia, O.C.G.A. 9-2-8 also limits suits under acts passed after July 1, 2010. For Kentucky and West Virginia, `open_point` gives the test the courts use. Virginia has a law of this kind too, Va. Code 8.01-221, but its Supreme Court has said that it creates no new right to sue (Parker v. Carilion Clinic, 2018), so `va-2022-hb1162` stays `not said`.

A clinic can now sue under 12 of the 78 laws, and its contract pharmacy under 10. Four laws say that they give a clinic no private suit. For 51 the answer for a clinic is `not said`, and for 11 it is `not settled`. An agency is named for 73 laws and a penalty is given for 70.

### Changed (state laws)

- `open_point`: none of the 36 rows names an unopened section any more. For Ohio's `oh-2020-sb263` it now says that a contract term that breaks the limits on rates and fees is replaced by the rate or fee other providers get, and that the penalties and powers given come from the general sections of the insurance title. For `la-2023-hb548` and `md-2024-hb1056` it says that the sentence that gives no private suit names the consumer law's suit and does not speak of other claims, such as one on a contract. For `al-2021-sb227`, `ga-2020-sb313`, `ms-2024-hb728`, `nm-2023-sb51`, `oh-2020-sb263` and `wa-2026-sb5981` it gives the date of the older print of a section that the row rests on.
- `agency` was blank and is now filled for 22 laws: `az-2016-hb2704`, `ca-2009-wic-14105-46`, `ca-2023-sb786`, `id-2025-hb136`, `mi-2022-hb4352`, `mn-2024-hf4757`, `ms-2024-hb728`, `nd-2021-hb1492`, `nd-2025-hb1473`, `nm-2023-sb51`, `nm-2025-hb78`, `nv-2023-ab434`, `oh-2020-sb263`, `sd-2019-hb1137`, `sd-2024-ch203`, `tn-2021-hb1398`, `ut-2020-sb138`, `ut-2021-sb140`, `ut-2025-sb69`, `ut-2026-hb356`, `vt-2025-h266` and `vt-2026-h611`. `agency_can` says more for 19 others. `agency` is now blank for `ky-2020-sb50`: its department may write regulations that set fines, but need not, and 907 KAR 23:001, 23:010 and 23:020 set none for a breach of the 340B rule. For `mn-2024-hf4757` the section names no one, and the two agencies come from an opinion of the state's Court of Appeals, which `agency_can` names.
- `penalty` was blank and is now filled for 28 laws: `al-2021-sb227`, `ar-2021-hb1881`, `az-2016-hb2704`, `ca-2009-wic-14105-46`, `ca-2023-sb786`, `id-2025-hb136`, `il-2022-hb4595`, `la-2023-hb548`, `mi-2022-hb4352`, `mn-2024-hf4757`, `ms-2024-hb728`, `mt-2021-ch501`, `nc-2021-s257`, `nm-2023-sb51`, `nm-2025-hb78`, `oh-2020-sb263`, `sd-2019-hb1137`, `sd-2024-ch203`, `tn-2021-hb1398`, `ut-2020-sb138`, `ut-2021-sb140`, `ut-2025-sb69`, `ut-2026-hb356`, `vt-2025-h266`, `vt-2026-h611`, `wv-2019-sb489`, `wv-2021-hb2263` and `wv-2022-hb4112`. Amounts are added for 10 others: `az-2022-sb1176`, `ga-2020-sb313`, `il-2026-hb4327`, `md-2024-hb1056`, `mt-2019-ch215`, `nd-2021-hb1492`, `nd-2025-hb1473`, `nv-2023-ab434`, `pa-2024-hb1993` and `wa-2026-sb5981`.
- Court rulings are named in 17 rows, where a ruling says who enforces a law, what a breach costs or what a general law on suits means. METHODS.md section 10 lists the rulings with their addresses. The words are ours, and each cell names the court, the case, the docket and the date.
- `enforcement` in the laws table says the same in short for 44 laws. It was blank for `az-2016-hb2704`, `ca-2009-wic-14105-46`, `id-2025-hb136`, `mi-2022-hb4352`, `mn-2024-hf4757`, `nm-2023-sb51`, `nm-2025-hb78`, `oh-2025-hb96` and `tn-2021-hb1398`.
- `citation` now gives the place in the code for three laws: NMSA 1978, 59A-61-9 for `nm-2023-sb51` and 26-1-27 for `nm-2025-hb78`, and Tenn. Code Ann. 56-7-3119 for `tn-2021-hb1398`.
- `ri-2025-s114` now quotes section 5-19.3-8 as the state's code prints it. The code names two chapters of title 6 where the act printed one.
- `dataset_version` in both JSON files is 0.12.0.

### Added (state laws)

- `sources/laws/<state>/code/`: 89 more sections, 147 in all, listed in `laws/code-sections.csv`. Of them, 27, in Arkansas, New Mexico, Ohio and Tennessee, were opened by hand on 23 December 2026, and their files keep the section's history line. For the eleven in Arkansas and Tennessee the address is the state's own page that links to the free copy of its code. C.R.S. 6-1-112, which was saved in part, is now whole.
- `laws/hosts.csv`: 7 more official sites, in Arkansas, California, New Mexico, Ohio, Rhode Island, Tennessee and West Virginia.

### Changed (documents)

- `README.md`, `DATA_DICTIONARY.md` and `METHODS.md` (section 10) say what `not said` and `not settled` mean now that the sections are read, how the general laws were looked for, and which files are taken from an act, a bill or an earlier edition of a code.

## 0.11.0 (tagged `v0.11.0`, December 2026)

Adds a table of who can act when a state law is broken, and says more in the enforcement column of the laws table. No figure, filing, entity, line item or discrepancy changes, and no law is added or taken out.

### Added (state laws)

- `data/state-laws-who-can-act.csv`: one row for each of the 78 laws, with whether a clinic and its contract pharmacy can sue and what a court may give, which agency can act and how, the penalty and what it is counted by, and the office that takes a complaint. Each `yes`, each `no` and each amount carries its section, the section's own words and the saved file they stand in, and each power of an agency names its section or says that it was not read. In `340b-state-laws.json` the same row is the object `who_can_act` under each law.
- A clinic can sue under 10 of the laws (`co-2025-sb25-071`, `hi-2025-hb712`, `nc-2021-s257`, `nc-2025-s479`, `sd-2019-hb1137`, `sd-2024-ch203`, `sd-2025-sb154`, `vt-2025-h266`, `vt-2026-h611` and `wa-2026-sb5981`), and its contract pharmacy under 8 of them: Hawaii's law keeps the suit to the covered entity and the Attorney General, and Washington's names only the covered entity. Five laws bar a private suit (`co-2022-hb22-1122`, `la-2023-hb548`, `md-2024-hb1056`, `ms-2024-hb728` and `wv-2024-sb325`). For 56 the texts that were read give a clinic no such right and bar none (`not said`, which is not a "no"), and for 7 the answer is `not settled`; `open_point` says why.
- `sources/laws/<state>/code/`: 58 sections of state codes that the table quotes or names, listed with their addresses in `laws/code-sections.csv`. Each is kept whole but one: the saved page of C.R.S. 6-1-112 breaks off inside its subsection (3), so its file holds subsections (1) and (2) and says so.
- `laws/hosts.csv`: 17 more official sites, for the code sections and the complaint pages.

### Changed (state laws)

- `enforcement` was blank and now says what the text, or a section it names, gives: `az-2022-sb1176`, `ca-2023-sb786`, `ky-2020-sb50`, `md-2022-hb1274`, `me-2025-pl388-part-p`, `mi-2022-hb4348`, `mn-2019-sf278`, `mt-2021-ch501`, `nh-2024-ch171`, `nv-2023-ab434`, `or-2019-hb2185`, `or-2024-hb4149`, `or-2025-hb3409`, `pa-2024-hb1993`, `sd-2019-hb1137`, `ut-2020-sb138`, `ut-2021-sb140`, `ut-2025-sb69`, `ut-2026-hb356`, `va-2022-hb1162`, `va-2026-hb30`, `vt-2022-h353`, `vt-2026-h611`, `wv-2019-sb489` and `wv-2021-hb2263`.
- `hi-2025-hb712`, `nc-2021-s257` and `nc-2025-s479`, `enforcement`: the right to sue was not mentioned and now is.
- `ga-2020-sb313`, `enforcement`: "a monetary penalty for each transaction" now reads as section 33-64-7 does, with the fine of up to $1,000 for each violation that is paid to the pharmacy harmed.
- `sd-2024-ch203`, `enforcement`: named only the 340B entity, and now names all three who may sue. `mo-2024-sb751`: now names the Attorney General and the amount. `ri-2025-s114` and `wv-2024-sb325`: say who acts under which chapter.
- `mi-2022-hb4351`, `enforcement`: gave only the fine for breaking a cease and desist order, and now gives the penalty for a violation too.
- `ca-2024-prop34`, `co-2022-hb22-1122`, `co-2025-sb25-071`, `ct-2023-hb6669`, `de-2024-hb383`, `il-2022-hb4595`, `il-2026-hb2371`, `il-2026-hb4327`, `in-2021-hb1405`, `md-2024-hb1056`, `nd-2025-hb1473`, `ne-2022-lb767`, `ok-2025-hb2048`, `sd-2025-sb154`, `tn-2025-sb1414`, `vt-2024-h233`, `vt-2025-h266`, `wa-2026-sb5981` and `wv-2022-hb4112`, `enforcement`: add who acts, an amount, or a part that was left out.
- `dataset_version` in both JSON files is 0.11.0.

### Changed (documents)

- `METHODS.md` (section 5), `README.md` and `DATA_DICTIONARY.md` said that Minnesota's tables print no acquisition cost and no payments to pharmacies or vendors. That is so of the tables this dataset holds. The State's two reports do print those costs, as totals for the state and for each type of covered entity, and the documents now say so. Minnesota still has no measures.
- `METHODS.md` section 10 says how the new table was made and that its sections are reread by hand each year; section 8 names this release among those that added a table.

## 0.10.2 (tagged `v0.10.2`, December 2026)

Adds one law and fills in what two laws cover. No figure, filing, entity, line item or discrepancy changes.

### Added (state laws)

- `vt-2026-h611`: Vermont's Act 120 of 2026 (H.611), section 2, in effect June 8, 2026. A drug maker or its agent may not require data as a condition for a 340B drug to reach a covered entity itself, as well as its contract pharmacy; the 2025 law named only the contract pharmacy. The act also repeals the 2025 paragraph on rebates, which the row of the 2025 law already said. The table now has 78 laws in 41 states.

### Changed (state laws)

- `mo-2026-sb878`, `limits` (was blank): the law covers the entities in subparagraphs (A) to (K) of 42 U.S.C. 256b(a)(4), which are health centers and programs with certain federal funds, and their contract pharmacies. Hospitals are outside it.
- `nc-2021-s257`, `limits`: keeps the sentence on contract dates and adds which entities the law covers. Critical access hospitals, rural referral centers and sole community hospitals are among them. Disproportionate share, children's and cancer hospitals are outside it, and so are the entities in subparagraphs (B), (F), (G) and (H).
- `vt-2025-h266`, `limits`: names both changes the 2026 act made, not only the repeal. `effective_date` is filled: the saved page of the code prints June 11, 2025.
- `dataset_version` in both JSON files is 0.10.2.

## 0.10.1 (tagged `v0.10.1`, December 2026)

Changes words in the state laws table. No figure, filing, entity, line item or discrepancy changes, and no law is added or taken out.

### Changed (state laws)

- `or-2025-hb2385`, `summary`: "a pharmacy in Oregon under contract with a covered entity" now gives the act's own words, "a pharmacy 'that has contracted with a covered entity to receive and dispense 340B drugs on behalf of the covered entity in this state'". In the act, "in this state" can go with the pharmacy, the covered entity or the dispensing. "Utilization data" now reads "utilization review data", as in the act.
- `or-2025-hb2385`, `limits`: adds the act's second exception. Claim or utilization review data that the U.S. Department of Health and Human Services requires is allowed.
- `ca-2024-prop34` (`summary` and `enforcement`), `mi-2022-hb4351` and `wv-2022-hb4112` (`enforcement`): "licence" and "licences" are now spelled "license" and "licenses".
- `laws/kinds.csv` and `kinds` in `340b-state-laws.json`, the description of `reporting`: "report 340B figures to the state, or a state office to publish them" now reads "report 340B figures to the state or to a body the law names, or has such figures published". Hawaii's law has covered entities report to the hospital trade association in the state, which publishes the combined report.
- `laws/kinds.csv` and `kinds` in `340b-state-laws.json`, the label of `other`: "Other" now reads "Other 340B provisions". The kind's id does not change.
- `dataset_version` in both JSON files is 0.10.1.

## 0.10.0 (tagged `v0.10.0`, December 2026)

Adds Indiana: the first statewide 340B report of the Indiana Department of Health, dated November 15, 2026, for calendar year 2025. No other state's value, row or order changes, and no column is added. Every row was read against the page images by a second reader, and the two reads agreed on all of them.

### Added (Indiana)

- One record, `in-2025-statewide` (`record_kind` is `state_report_totals`): the "Annual 340B Report" under Indiana Code 16-40-6, fifteen pages, 70 hospital reports added together. It names no hospital. 314 rows: 269 from the 268 cells of its nine tables, 18 statewide figures given in sentences, and 27 `page_note` rows with the sentences that say how the figures were made. One cell prints two numbers and is two rows.
- A new form, `in-idoh-340b-report`, with keys assigned by this dataset (`DATA_DICTIONARY.md`, Indiana's keys).
- 183 tie-out rules (`src/filings340b/indiana.py`). Two do not hold, and each is listed in `discrepancies.csv` with a note. The last row of Table 1.5 counts 53 reports beside the amounts of all 70. A sentence of the report gives 68,273,604.90 dollars in payments to contract pharmacies, and the tables' four payer columns add up to 27,281,886.57.
- `sources/in/2025/` (the PDF, its address, time, size and SHA-256, and its text), `verification/in/2025/` (the second read) and `tools/compare_in_image_read.py`.
- The daily look at the states' pages now also keeps the size and SHA-256 of Indiana's report, so a report replaced in place is noticed.

### Changed (0.10.0)

- `METHODS.md`, `DATA_DICTIONARY.md` and `README.md` describe Indiana. `dataset_version` in both JSON files is 0.10.0.

## 0.9.5 (tagged `v0.9.5`, December 2026)

Adds the parts of one Ohio 2025 workbook that the dataset had left out, and a check that no filled cell of a workbook's template sheet is left out again. No published figure has a new value. No other state's rows change.

### Corrected (Ohio 2025, rows left out)

- `oh-2025-dsh360003` (University of Cincinnati Medical Center) uses an earlier layout of the template, and the dataset held only 75 of its rows. It now holds 432. Its contract pharmacy figures were in the workbook and in `sources/oh/2025/cells/DSH360003.csv`, and were missing from `line_items.csv`; the filing did not leave them blank. These rows were missing from 0.8.0 (16 November 2026) through 0.9.4. Added:
  - `contract_acquisition_cost`, `contract_payments_received`, `contract_rx_all`, `contract_rx_340b` and `contract_rx_pct`: 66 rows each, for ten named pharmacies and "All Other Contract Pharmacies", six cells each (lines `pharmacy_<n>_<payer>` and `pharmacy_<n>_total`, cells D24 to I78). The eleven totals add to 30,083,080.88 dollars of acquisition cost and 57,522,575.33 dollars of payments received.
  - `contract_pharmacies`: `count`, which is 134 (C108), and the eleven names (`pharmacy_<n>_name`).
  - `in_house_rx_pct` and `administered_rx_pct`: 6 rows each.
  - `uses`, `alternative_narrative` (B130).
  - `identity`: `id_prefix` (C7) and `id_number` (D7) in place of `hrsa_id`, which held only the letters. `opais_ids_as_filed` in `entities.csv` said `DSH` and is now empty, as it is for the five other workbooks that give the ID only in two parts.
  - `other_cells`, `cell_B98`: a label the filer changed.
- To add up Ohio's contract pharmacy totals, add the rows whose `row_kind` is `total`. A sum over the line named `total` leaves this filing out.
- `oh-2025-dsh360059-and-fqhcla415`: `identity` / `id_number` (D7), which was missing, is added.
- `oh-2025-fp43040`: `contract_pharmacy_notes` / `indeterminate_explanation` held the template's own label (I32). It now holds the filer's cell, a dash (J32).

### Corrected (Ohio 2025, HRSA's name for one entity)

- `oh-chc0823800` in `entities.csv`: `hrsa_match` said "not in HRSA's list", and HRSA's list of 11 November 2026 does hold the ID, with an address in Weirton, West Virginia. Only the list's Ohio addresses had been searched. `hrsa_match` now says "in HRSA's list, outside Ohio", `hrsa_name` is "CHANGE, INC (Family Medical Care Community Health Center - Hancock County)" and `hrsa_id_spelling` is `CHC08238-00`. The row was wrong from 0.8.0 (16 November 2026) through 0.9.4. The other three IDs without a name were looked for in the whole list and are not in it.

### Added (Ohio 2025, differences)

- `oh-2025-dsh360003`, `contract_payments_received.pharmacy_10_rows=total`: the five payer cells add to 468,205.15 and the Total cell holds 468,324.15, a difference of 119.00. Both are kept as filed.

### Changed (small counts)

- In a workbook that lists its contract pharmacies one by one, a prescription count above 0 and below 6 withholds every prescription count and percentage of that pharmacy. This applies to one pharmacy of `oh-2025-dsh360003`: 18 cells (2 `fewer_than_6`, 10 `beside_small`, 6 `reveals_small`). The same 18 cells were already withheld in the cells file; eight of them now give a more exact reason.

### Changed (0.9.5)

- `filings340b textcheck` now also asks whether every filled cell of an Ohio template sheet is carried by a row, and stops when one is not. A test asks it of all 241 cells files.
- All 241 workbooks were read again by both programs. Only the three filings above changed.
- `METHODS.md`: section 3 (the new check, the earlier layout), section 4, section 6 (the 14 other sheets, in 11 workbooks, that the dataset does not hold, by name) and section 9. `DATA_DICTIONARY.md`: `name_as_filed`, `hrsa_match` and Ohio's keys. `README.md`: the number of Ohio rows compared.
- `dataset_version` in both JSON files is 0.9.5.

## 0.9.4 (21 December 2026, not tagged on its own; its changes are part of `v0.9.5`)

Corrects the words of 27 Ohio 2025 differences, and withholds six cells of one Ohio 2025 filing under the small-count rule. No other filing, line item, entity, measure, note or law row changes, and no published figure has a new value.

### Corrected (Ohio 2025, differences)

- 25 notes on seven filings said "The Indeterminate cell is not part of the total." In those rows the five payer cells and the Indeterminate cell together equal the Total, so the Total includes it. Each note now gives that row's figure: "The Indeterminate cell holds 213,223.90, and this Total cell includes it." The rows are the contract pharmacy tables' `rows=total` rules:
  - `oh-2025-cah361302`, `oh-2025-ch0537630`, `oh-2025-ch058470`, `oh-2025-chc08753` and `oh-2025-chc12886`: `contract_acquisition_cost`, `contract_payments_received`, `contract_rx_all` and `contract_rx_340b`.
  - `oh-2025-chc11332`: `contract_acquisition_cost`, `contract_payments_received` and `contract_rx_all`.
  - `oh-2025-ch0516380`: `contract_acquisition_cost` and `contract_payments_received`.
- The same 25 rows, and two of `oh-2025-ch059880`, had "(the Indeterminate column is not part of the total)" in `description`. It now reads "(the template's Total leaves out the Indeterminate column)". The two notes of `oh-2025-ch059880` are unchanged: its Indeterminate cells hold 0.
- `expected`, `filed` and `difference` are the same in all 27 rows.
- The note's words now follow from the cells (`src/filings340b/ohio.py`), and a test compares every Ohio note with them.

### Corrected (small counts)

- The rule that a claim count of 1 to 5 is not republished tested whole numbers, and a workbook cell can store a fraction. It now covers any value above 0 and below 6. In the whole dataset this newly withholds cells of one filing, `oh-2025-ch053086`, in its administered drugs table:
  - `administered_rx_all` / `uninsured` (H39) and `administered_rx_340b` / `uninsured` (H40), as `fewer_than_6`;
  - `administered_rx_all` / `medicare` (E39) and `administered_rx_340b` / `medicare` (E40), as `beside_small`, so that the first two cannot be worked out from the printed totals;
  - `administered_rx_pct` / `medicare` (E41) and `administered_rx_pct` / `uninsured` (H41), as `reveals_small`.
- The same six cells are withheld in the filing's transcription, its second read and its cells file.

### Changed (0.9.4)

- `METHODS.md`, section 4 (Ohio's rules) and section 9 (the rule covers fractions; Ohio's counts of withheld cells). `DATA_DICTIONARY.md`, `claims_withheld` and Ohio's keys.
- `dataset_version` in both JSON files is 0.9.4.

## 0.9.3 (tagged `v0.9.3`, 17 December 2026)

Corrects six sentences in five state law rows whose dates have passed, moves one address, and adds a monthly check of every law's text. No law's text changed: every law was compared with its saved text on 17 December 2026 (65 by a program and found word for word the same, 3 whose page changed around the same law text, 1 at its new address, and 8 by a person in a browser). No filing, entity, line item or discrepancy changes.

### Corrected (state laws, dates now past)

- `md-2024-hb1056`, `summary`: "The Prescription Drug Affordability Board studies the 340B program in Maryland and reports by July 1, 2026." now reads "The act had the Prescription Drug Affordability Board study the 340B program in Maryland and report by July 1, 2026."
- `va-2026-ch887`, `summary`: "The Secretary of Health and Human Resources convenes a work group ... and reports ... by November 1, 2026." now reads "The act had the Secretary of Health and Human Resources convene a work group ... and report ... by November 1, 2026."
- `oh-2025-hb96`, `limits`: "The first report is due by July 1, 2026" now reads "The first report was due by July 1, 2026".
- `co-2025-sb25-071`, `limits`: "The final fiscal note says the act takes effect on August 6, 2025, assuming no referendum petition is filed." now reads "The final fiscal note gave August 6, 2025, as the effective date, if no referendum petition was filed." The act prints no calendar date; the date is the fiscal note's.
- `or-2025-hb2385` and `or-2025-hb3409`, `limits`: "Takes effect on the 91st day after the 2025 regular session adjourns." now reads "Took effect on the 91st day after the 2025 regular session adjourned."
- Whether Maryland's and Virginia's reports were delivered was not checked; the sentences say only what the acts required.

### Changed (state laws)

- `nm-2025-hb78`: the address `https://nmlegis.gov/...` now redirects to the same path on `www.nmlegis.gov`. `source_url` names the new address. The page was saved again from there with `tools/save_law_text.py` on 17 December 2026 and its text is byte for byte the saved text (same SHA-256); `retrieved` is 2026-12-17. `laws/hosts.csv` no longer lists `nmlegis.gov`, which no row links to now.
- New: `laws/checked.csv`, the day each law's text was last compared with its saved text and found the same, and whether a program or a person compared it. `laws/text-bounds.csv` gives, for four pages that carry a site's menus or dates (`id-2025-hb136`, `va-2026-ch887`, `va-2026-hb30`, `wv-2024-sb325`), where the law's words start and end. The build checks both files.
- New: `tools/check_laws.py`, run once a month by `.github/workflows/watch.yml`. METHODS.md, section 10, says what it does.
- `dataset_version` in both JSON files is 0.9.3.

## 0.9.2 (tagged `v0.9.2`, 13 December 2026)

Corrects three Ohio 2025 filings whose workbooks the Ohio Department of Health replaced after they were first read on 16 November 2026: `oh-2025-cah361323` (CAH361323), `oh-2025-chc2568200` (CHC2568200) and `oh-2025-rrc360084` (RRC360084). 151 figures change, and 37 text or ID cells. No other filing, entity, discrepancy or law row, value or order changes.

### Corrected (Ohio 2025)

- `oh-2025-cah361323` and `oh-2025-rrc360084` were blank templates when first read: every figure was 0 or `-`, and every percentage was `#DIV/0!`. Both are now filled in. In each, these schedules now hold the filer's figures and words, in their payer lines and total: `in_house_acquisition_cost`, `in_house_payments_received`, `in_house_rx_all`, `in_house_rx_340b` and `in_house_rx_pct` (workbook rows 17 to 21); `contract_acquisition_cost`, `contract_payments_received`, `contract_rx_all`, `contract_rx_340b` and `contract_rx_pct` (rows 26 to 30); `administered_acquisition_cost`, `administered_payments_total`, `administered_rx_all`, `administered_rx_340b` and `administered_rx_pct` (rows 35 and 38 to 41); `costs`, six lines (rows 46 to 50 and 53); `contract_pharmacies` / `count` (row 59); `identity`, the NPI lines (row 13); and `uses` / `alternative_narrative` (row 82). `oh-2025-cah361323`: 76 figures. `oh-2025-rrc360084`: 73 figures, including its Indeterminate column (H26, H28 to H30); its `contract_pharmacy_notes` / `indeterminate_explanation` (I32) and `contract_payments_received` / `indeterminate` (H27, the word "TBD") are new.
- `oh-2025-chc2568200`: `administered_acquisition_cost`, lines `commercial` (D35) and `total` (I35), held a placeholder of 999,999,999 and are now 0 (2 figures). `identity` / `npi_1` (C13) now holds a number in place of words.
- `oh-2025-cah361323`, `identity` (row 13): the thirteenth NPI cell held `-` and is now empty, so its row (`identity` / `npi_13`) is no longer published. `line_items.csv` has 40,877 Ohio rows, one fewer.
- `sources/oh/2025/manifest.csv` records each new file's address, retrieval time, size and SHA-256. The two reads agree on every row of the three: 40,874 Ohio rows are `two_file_reads` (40,875 before) and 3 are `adjudicated`.

### Notes for readers

- In the contract pharmacy table the template's TOTAL cells for acquisition cost, all prescriptions and 340B prescriptions (I26, I28 and I29) add columns C to G and leave out column H, "Indeterminate (Explain)". The published totals follow the workbook. `oh-2025-rrc360084` fills column H, so its totals on those lines are less than all six columns added.
- `oh-2025-cah361323` reports contract pharmacy payments received from the uninsured (G27) as -221.76. It is published as typed.
- In `oh-2025-cah361323` and `oh-2025-rrc360084`, `administered_payments_total` (row 38): the payer cells hold the words "drug specific pmts are not available", and the TOTAL cell (I38), a template sum of those cells, reads 0. Both are published as filed; the 0 is the template's sum of cells that hold words, not an amount the filer reported.

### Changed (0.9.2)

- `README.md`: the count of Ohio rows the two reads agreed on (40,874 of 40,877).
- `METHODS.md` is unchanged in this release. A later release will carry the three notes above into its section 4 and correct its two Ohio counts: the two reads compared 71,559 cells and 40,877 rows, where section 3 still says 71,560 and 40,878.
- `dataset_version` in both JSON files is 0.9.2.

## 0.9.1 (tagged `v0.9.1`, 4 December 2026)

Corrects five sentences in the methods and the data dictionary. No filing, line item, entity or law row, value or order changes.

### Changed (methods)

- `METHODS.md`, Maine attachments: the sentence said the report's tables give no figure for any single hospital. The tables name no hospital, but where a drug row's hospital count is 1 (62 of the 91 drug rows: 21 of the most costly, 41 of the most frequently dispensed), its acquisition cost and estimated savings are one hospital's figures for that drug. The sentence now says so.
- `METHODS.md`, Maine source: the paragraph said that what is public is MHDO's first report. The statute also has MHDO post each hospital's report; the paragraph now says this dataset holds the summary report and not the hospitals' own reports. It also adds two parts of Title 22, § 1728 it had left out: the second yearly hospital report beginning July 1, 2026, and the three bodies MHDO submits its summary report to.
- `METHODS.md`, section 10: the section said each row's `quote` gives the words of the saved text the row rests on. A quote is one passage that names the program; a row's words can also rest on other passages, the row's second saved page, or another law's saved text, and the section now says so.

### Changed (data dictionary)

- `DATA_DICTIONARY.md`, Maine: the record was described as statewide totals. Its drug-table figures are totals across the hospitals that named each drug, and a row's hospital count can be 1.

## 0.9.0 (tagged `v0.9.0`, 4 December 2026)

Adds Virginia's budget act and updates three state laws (below), and corrects how the methods describe Maine's law and its first report. No filing, line item or entity value, row or order changes.

### Added (state laws)

- Virginia's 2026 budget act, HB 30, Item 291, paragraph UUUUU (`va-2026-hb30`): covered entities report Medicaid 340B claim data quarterly to the Department of Medical Assistance Services, which reports the aggregate value of 340B discounts by December 1 each year. The table then has 77 laws in 41 states.

### Changed (methods)

- `METHODS.md`, section 10: the words of a law's row were written with Claude from the saved text, and each row's `quote` gives the words they rest on. The section had also said a second reader checked every row, with a quote for each fact; no record of that check is kept, so the sentence is removed.
- `METHODS.md`, Maine: Title 22, § 1728 has each hospital report to MHDO, has MHDO post each hospital's report, and has MHDO post a summary report as well; the section said only that MHDO publishes a report. The description of the 2024 report now says its tables name no hospital beside a dollar total, and that the hospitals' own descriptions (pages 10 to 25) state some figures about each hospital, dollar amounts among them; it said the report gives no figure for any single hospital. No row, value or file changes.

### Changed (state laws)

- Illinois HB 2371 (`il-2026-hb2371`): the summary and limits now describe Section 25, the one Medicaid report by January 1, 2028, and give the date set for the first yearly report of Section 20.
- Colorado SB 25-071 (`co-2025-sb25-071`): `effective_date` is 2025-08-06, from the final fiscal note, now saved as the row's second page.
- `state-laws-not-listed.csv`: New York's entry says the 340B wording is already in the earliest version the state service holds (2014) and the act that added it is not known.
- `laws/hosts.csv`: the Virginia budget site.
- Each law's second saved page (`<law_id>.more.txt`, 56 files) now opens with two lines marked `[ClinX]` that name the law it belongs to, the address it was read from and why it is kept. The words of the pages are unchanged; their `more_sha256` values change. `tools/save_law_text.py --more` writes the lines from the law's row, and the build stops if a second page lacks them. Prompted by a reader that found Texas's second page, the act of 2001 (SB 347), and could not tell why it sat under the act of 2013.

## 0.8.0 (tagged `v0.8.0`, 16 November 2026)

Adds Ohio, and three state laws. No Rhode Island, Vermont, Minnesota, Idaho or Maine value, row or order changes. Four columns are added to `entities.csv`, one to `filings.csv` and one to `line_items.csv`; they are blank for the other states.

### Added (Ohio, 0.8.0)

- 241 filings, one for each of the 241 covered entity workbooks the Ohio Department of Health posts for calendar year 2025 under ORC 3701.88, on the new form `oh-odh-340b-report`: 40,878 line items, 242 entities. The workbooks themselves are not committed (they name a staff member and give an e-mail address and a telephone number); `sources/oh/2025/manifest.csv` records each one's address, time, size and SHA-256, and `sources/oh/2025/cells/` holds a plain list of the template sheet's cells with contact details masked.
- `entities.csv`: `hrsa_name`, `hrsa_id_spelling`, `hrsa_list_date` and `hrsa_match`, filled for Ohio from HRSA's public list read on 11 November 2026 (`reference/hrsa-oh-extract.csv` and its source file). `name_as_filed` is blank for Ohio. Four IDs are not in HRSA's list and keep an empty name.
- `filings.csv`: `other_entity_ids`. A workbook that names more than one 340B ID is one filing for all of them.
- `line_items.csv`: `source_cell`, the workbook cell a row was read from.
- A new `verification` value, `two_file_reads`: a workbook cell read by two different programs (the Python standard library and LibreOffice) that agree. 40,875 rows are `two_file_reads` and 3 are `adjudicated`.
- A new `claims_withheld` value, `reveals_small`: an Ohio percentage that would give a withheld prescription count away. 375 Ohio cells are withheld in 59 workbooks, and the withheld counts of a sixtieth workbook are masked in its cells file.
- Ohio's rules (`src/filings340b/ohio.py`): each total equals its payer cells, total payments equal actual plus estimated, and each percentage equals 340B prescriptions over all prescriptions, compared at the decimal places the cell holds. 216 do not hold; each has a neutral note in `reference/discrepancy_notes.csv`, written by `tools/oh_discrepancy_notes.py`. A rule can now carry a tolerance (`Check.tolerance`), which is zero for every other form.
- Tools: `tools/oh_transcribe.py`, `tools/oh_second_read.py`, `tools/extract_hrsa_oh.py`, `tools/oh_discrepancy_notes.py`. Source files: `workbook.py`, `masking.py`, `ohio_template.py`, `ohio_transcribe.py`, `ohio.py`, `ohio_recovery.py`. Tests: `tests/test_ohio.py`, which includes a reader that tries to recover every withheld Ohio count from the published files.
- One cell outside the contact rows names a member of staff (workbook CH053086, cell D59). Its text is withheld in the same way as a contact cell's (`STAFF_NAME_CELLS` in `src/filings340b/ohio_transcribe.py`).
- `sources/oh/2025/workbook-contents.csv` and `workbook-objects.csv`: every sheet of every workbook by name and number of filled cells, and the 84 pictures, drawings and objects found inside.

### Changed (Ohio, 0.8.0)

- The small-number rule no longer stops when a total cell holds a count of 1 to 5 in a workbook form; it withholds that cell (`src/filings340b/smallcounts.py`, `sealing.py`).
- `filings340b seal` also masks the cells files of workbook filings; `filings340b textcheck` compares a workbook filing's rows with its cells file.
- `tests/test_small_counts.py` and `tests/test_repository.py` count Ohio's forms separately.

### Added (state laws, 0.8.0)

- Two laws, both rules for pharmacy benefits managers that refer to the 340B program only by its section of federal law, 42 U.S.C. 256b: Alabama's SB 227 of 2021 (`al-2021-sb227`, Ala. Code 27-45A-10) and Georgia's SB 313 and HB 946 of 2020 (`ga-2020-sb313`, O.C.G.A. 33-64-9.1, two acts with the same words in one row). The table then had 75 laws in 40 states. Georgia's entry leaves `state-laws-not-listed.csv`.
- A second search of the eleven jurisdictions with no law, on 16 November 2026, for the program's name and for its section of federal law. It added one law: Texas's SB 213 of 2013 (`tx-2013-sb213`, Tex. Gov't Code 501.147), which has the state's prison health care contract make the contracting entity take part in 340B purchasing; the act of 2001 that first wrote the rule is saved beside it. The table now has 76 laws in 41 states.
- `state-laws-not-listed.csv` gains what the same search read and left out: Florida's 499.026 and South Carolina's 40-43-60(I), which name 340B and set no rule about it, and Alaska's HB 226 of 2024, whose enrolled text could not be read. New York's entry now says what its Medicaid section holds and that the official page answers a program with a robot check, so no copy is saved.
- `laws/hosts.csv`: the Alabama Legislature, the Alabama Department of Insurance, the Office of the Governor of Georgia, Texas Legislature Online, and the four hosts the new not-listed entries point to.

### Changed (0.8.0)

- `340b-state-filings.json` is written with one table row on each line and no indentation. It holds the same tables and values as before; with Ohio's rows an indented copy would be 32 MB, more than some hosts serve as one file. `340b-state-laws.json` is unchanged.
- `dataset_version` in both JSON files is 0.8.0.
- `tools/save_law_text.py` gives its own name on every request, `ClinX Open Data Reader`, with the address of the page that explains how ClinX reads public files. Until now it sent a browser's name. A test stops any tool in `tools/` from naming a browser. No saved text changes.

## 0.7.0 (tagged `v0.7.0`, 16 November 2026)

Adds Maine and Minnesota's earlier year, and a daily look at each state's source page. No Rhode Island, Vermont, Idaho or Minnesota 2024-data value, row or order changes, and no column is added. Every row of both new sources was read against the page images by a second reader, and the two reads agreed on all of them.

### Added (Maine, 0.7.0)

- One record, `me-2024-statewide`: the Maine Health Data Organization's first 340B report (2 April 2026, 26 pages, fiscal year 2024, 27 hospitals added together). `record_kind` is `state_report_totals`. 284 rows: the summary's four totals (two dollar totals kept as printed text), the two share sentences, 37 most costly and 54 most frequently dispensed drugs with three figures each, and five `page_note` rows. The hospitals' descriptions of their programs (pages 10 to 25) are listed as an attachment, with the 27 hospital names in its note, and not transcribed.
- Form `me-mhdo-340b-report` (`src/filings340b/forms.py`) and its four comparison rules (`src/filings340b/maine.py`).
- `sources/me/2024/` (the PDF unchanged, its manifest and page text), `transcriptions/me/2024/`, `verification/me/2024/` (the second reader's file and the normalised copy), `tests/test_maine.py`.

### Added (Minnesota 2023 data, 0.7.0)

- 27 records for the Department of Health's report of 25 November 2024 (49 pages, Appendix Tables 5 and 6): 26 `state_report_row` records, one per entity, with four rows each, and `mn-2023-statewide` with Table 6's 30 amounts, five major types and six `page_note` rows. 145 rows. 15 entities are the same entities as in the 2024 records; the matching and its one judgement are in METHODS.md.
- Two new lines on the Minnesota form for the columns the 2024 report does not print (`table_5` / `scope`, `pct_mhcp`), and the Table 6 lines. Thirty-nine rules, six differences of one dollar, each with a note.
- `sources/mn/2023/`, `transcriptions/mn/2023/`, `verification/mn/2023/` (the second reader's file and a normalised copy for each record), `tests/test_minnesota_2023.py`.

### Added (the daily watch, 0.7.0)

- `watch/` and `tools/watch_sources.py`: once a day a small program looks at eight source pages (Rhode Island's, Vermont's and Minnesota's lists of reports, Ohio's collection of submitted reports, the part of Indiana's page set aside for its reports, Maine's hospitals page and report file, and Idaho's report file), saves what it saw in `watch/seen/` and opens an issue when a list changed. It changes nothing in `data/`. METHODS.md, section 1, says how it reads each page and what it leaves alone.
- `.github/workflows/watch.yml` runs it every day, and `tests/test_watch_sources.py` tests it without the network.

### Changed (0.7.0)

- `dataset_version` in both JSON files is 0.7.0.
- `entities.csv` takes an entity's name, type and city from its latest year when it has records in two years. No existing entity has records in two years before this release, so no published value changes.

## 0.6.0 (tagged `v0.6.0`, 15 November 2026)

Adds a table of state laws that name the 340B program. No filing, row, figure or column of the four states' filings changes.

### Added (state laws, 0.6.0)

- `data/state-laws.csv`: 73 enacted laws in 38 states, one row per act, each with its kinds, citation, bill, dates, who it binds, what it does, its limits, how it is enforced, a passage quoted from the law, and the link to the official page it was read on. Notes about the saved pages themselves (a page that prints no effective date, for example) sit in their own column, `source_note`, apart from what the law says.
- `data/state-laws-not-listed.csv`: nine laws that came up and are not in the table, each with its reason.
- `data/340b-state-laws.json`: both, with the seven kinds.
- `laws/` (the tables as kept by hand, the kinds, and the 58 official sites linked to) and `sources/laws/` (the saved text of each official page: 125 files).
- `src/filings340b/laws.py`: the rules. The build stops unless each law's saved text names the program, its quoted passage is in that text word for word, each filled date is printed on a saved page, and each link is on a listed official site.
- `tools/save_law_text.py`, which saves an official page's words, and `tests/test_laws.py`.
- METHODS.md section 10, and the new files in DATA_DICTIONARY.md and the README.

### Changed (0.6.0)

- `dataset_version` in both JSON files is 0.6.0.
- The two tools that save page text now also replace a toll-free telephone number written with a leading 1 (`tools/save_law_text.py`, `tools/extract_text.py`). No saved text of a filing changes.

## 0.5.0 (tagged `v0.5.0`, 15 November 2026)

Adds Idaho. No Rhode Island, Vermont or Minnesota value, row or order changes, and no column is added.

### Added (Idaho, 0.5.0)

- One record, `id-2025-statewide`: the Idaho State Controller's statewide report for calendar year 2025 under Idaho Code § 41-351 (seven pages, 62 covered entities added together, none named). `record_kind` is `state_report_totals`. 105 rows in `line_items.csv`: 90 printed cells and 15 `page_note` rows.
- Form `id-sco-340b-report` (`src/filings340b/forms.py`) and its rules (`src/filings340b/idaho.py`): 53 in all. Three differences are listed in `discrepancies.csv`, each with a note of what the report prints.
- `amount` now appears in the unit `count` (Idaho's claim totals, submissions, child sites and covered entities). The unit already existed in `discrepancies.csv`.
- `sources/id/2025/` (the PDF unchanged, its manifest and page text), `transcriptions/id/2025/`, `verification/id/2025/` (the second reader's cell file and the normalised copy).
- `tools/compare_id_image_read.py`, `tests/test_idaho.py`.

### Changed (0.5.0)

- `tools/extract_text.py` replaces a telephone or fax number in the saved page text with a marker, as it already does an e-mail address. Idaho's report prints an office's numbers; no other state's saved text has one, and those files are byte for byte as they were.
- `dataset_version` in the JSON file is 0.5.0.

## 0.4.0 (tagged `v0.4.0`, 12 November 2026)

The first tagged release, and the one ClinX.org is built from. A claim count of 1 to 5 is no longer republished. Described first; 0.3.0 follows it.

### Added (0.4.0)

- `line_items.csv` and the JSON file: a column `claims_withheld`, placed after `claims`. It is empty on every row except those whose count is left out: `fewer_than_6` or `beside_small`. See METHODS.md section 9.
- `src/filings340b/smallcounts.py`: the rule, with its limits (1 and 5) set in one place. The build stops, naming the filing and schedule, if a `total` or `below_threshold` row has a count of 1 to 5, or if no row can be left out beside a single small count.
- `tests/test_small_counts.py`.

### Changed (0.4.0)

- 310 Rhode Island Schedule G rows (`fewer_than_6`) have empty `claims_as_filed` and `claims` in `line_items.csv` and in the JSON file. No `beside_small` row arises. Their other fields, every other row, and every other file are unchanged. Vermont and Minnesota rows gain only the empty `claims_withheld` column.
- The working files no longer hold these counts either; see the next section.
- `dataset_version` in the JSON file is 0.4.0.
- The Rhode Island pin on `line_items.csv` since 0.1.0 no longer includes the two claim columns; the tests of the new rule cover them.

### The README reads in plain words

The README now opens with what the dataset is and why it can be trusted, a table of the states, the four files to start with, and a picture of how a figure gets from a PDF into the dataset. No data and no method changed.

### Working files hold no small counts (no change to `data/`)

The small-number rule now covers every table file in the repository. No file in `data/` changes, and the version number is the same.

- `transcriptions/ri/2025/*.csv` and `verification/ri/2025/*.image-read.csv`: a last column `claims_withheld`. On the 310 left-out rows the claim cell is empty and the column holds `fewer_than_6`. Every other cell is as it was. Vermont and Minnesota files have no left-out row and no new column.
- The counts are kept in `private/small-counts.csv`, which is in `.gitignore` and is not committed.
- `verification/ri/2025/claim-sums.csv`: the sum of the claim counts of each Schedule G, for a run without the private file.
- `filings340b seal`: moves the small counts of a newly transcribed filing into the private file and writes the sums. Safe to run twice.
- `check`, `tieout` and `textcheck` print one line that says whether they ran with or without the private small counts. Without them, the text check and the image-read comparison skip the left-out cells and say how many.
- `src/filings340b/sealing.py`, `src/filings340b/seal.py`, `src/filings340b/errors.py` (`DataError` moved here; `load.py` still imports it), `tests/test_sealing.py`.
- `tools/apply_image_read.py` writes the columns of the file it reads.

Version 0.3.0 (not tagged). Adds Minnesota. No Rhode Island or Vermont value, row or order changes; the only change to their rows is the new columns listed below. Version 0.2.0 (also not tagged) is described after it.

### Added (Minnesota, 0.3.0)

- Minnesota, data year 2024: the Minnesota Department of Health's report to the legislature ("340B Covered Entity Report, 2025", cover date February 27, 2026). It is the State's published figures about the entities it names, one net 340B revenue figure and one percentage each, not the entities' own filings. 27 records: one for each of the 26 rows of Appendix Table 6.1, and one statewide record (`mn-2024-statewide`) holding the six rows of Appendix Table 6.2 and the report's running text around the two tables as six `page_note` rows. 70 rows, each citing its PDF page (42 to 45).
- The report PDF with its SHA-256 and the text of pages 42 to 45 (the other pages are left empty in the text file, because they name people).
- A separate reader's image read of pages 42 to 45, compared with the transcription as printed (`tools/compare_mn_image_read.py`); the two agree on every name, type, city and figure.
- A Minnesota form with rules across its records: `table_6_1.rows=stated_entities`, `table_6_1.sum=table_6_2.top_unadjusted`, the two Table 6.2 sums (`form`), and the percentage comparisons on each entity row and on Table 6.2 (`comparison`). Seven differences recorded as printed.
- Minnesota has no measures and is not in the chart.
- `tools/extract_text.py --pages N-M` keeps the text of only those pages.
- `filings340b tieout` and `textcheck` take records that share one PDF page into account.

### Added columns (0.3.0; Rhode Island and Vermont rows gain these, their other values are unchanged)

- `filings.csv`: `record_kind` (`filing` for Rhode Island and Vermont; `state_report_row` and `state_report_totals` for Minnesota).
- `entities.csv`: `entity_type_as_filed` and `city_as_filed`, blank for Rhode Island and Vermont. New `entity_type` values: `other` and `state_total` (Minnesota only).

### Changed (0.3.0)

- `dataset_version` in the JSON file is 0.3.0.
- `tieout.checks` takes all filings as a second argument, for rules that compare records. Rhode Island's and Vermont's rules are unchanged.
- Tests pin every Vermont table to its 0.2.0 values, as Rhode Island's are pinned to 0.1.0. The Rhode Island chart is byte-for-byte what it was.

## 0.2.0 (not tagged)

Adds Vermont. No Rhode Island figure, row or order changes; the only change to the Rhode Island rows is the new columns listed below.

### Added (Vermont)

- Vermont, fiscal year 2025: the 13 hospital financial reports ("340B Program Financial Reporting Detail", as submitted to the Green Mountain Care Board in 2026), 157 rows, each citing its PDF page. The page marks itself draft; that notice is kept in `filings.csv`.
- The 26 Vermont PDFs (13 financial, 13 narrative) with their SHA-256, the page address that lists each, and the text of the 13 financial pages. The narratives are listed in `attachments.csv` (kind `narrative`) with address, SHA-256 and page count, and are not transcribed.
- A separate reader's image read of the 13 pages, compared with the transcription as printed (`tools/compare_vt_image_read.py`); the two agree on every row.
- A Vermont form with four rules and the same three measures as Rhode Island, worked on Vermont's rows; four differences recorded as filed (Gifford Medical Center net revenue and operating margin, Porter Medical Center payments, University of Vermont Medical Center expenses).
- `forms.py`: each filing names its form. Rhode Island's and Vermont's rules, rows and units are kept apart.

### Added columns (Rhode Island rows gain these; their other values are unchanged)

- `line_items.csv`: `unit` (`usd`, `percent`, `count` or `none`). Rhode Island's rows are `usd`, and Schedule I rows `none`.
- `discrepancies.csv`: `unit`. Rhode Island's claim-count rules are `count`, the others `usd`.
- `filings.csv`: `form`, `status_as_filed`, `status_notice_as_filed`, `period_as_filed`, `submission_as_filed`, `cover_page_url`. The last five are blank for Rhode Island.
- `attachments.csv`: `document_file`, `document_url`, `document_cover_page_url`, `document_sha256`, `document_bytes`, blank for Rhode Island.

### Changed

- The meta file of each Rhode Island filing names its form, `ri-oag-340b`. It was assumed before.
- `N/R` is read as a cell with no figure, like `N/A`.
- `dataset_version` in the JSON file is 0.2.0.
- The chart stays Rhode Island's and is byte-for-byte what it was.
- Tests pin every Rhode Island table and both charts to their 0.1.0 values.

### Added (Rhode Island, 0.1.0 content)

- Rhode Island, calendar year 2025: the 14 filings on Form RIOAG-340B (seven health centers, seven hospital filings), 2,989 rows across Schedules A to I, each citing its PDF page.
- The archived PDFs with their SHA-256, and the text each PDF carries.
- An independent read of every filing's page images, and the comparison that marks a row as checked.
- Sums and comparisons for the form, each marked `form` or `comparison`; 22 differences recorded as filed.
- Measures: gross margin, external cost, external share of margin, and Schedule E spending by category.
- Normalized vendor names beside the names as filed.
- A deterministic build (`filings340b build`) and a check that the published files are what the sources rebuild to (`filings340b check`).
