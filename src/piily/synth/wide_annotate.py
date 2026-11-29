"""Annotator pass of the wide generator: Claude Sonnet 5.5 labels the spans of the annotated classes.

    PYTHONPATH=src python -m piily.synth.wide_annotate gate --docs data/synth/<name>/docs.jsonl --spans 30 --out results/logs/<name>_gate.json

The writer may write values of the annotated classes freely (taxonomy.CLASS[..].completion == "annotated"),
so the sheet does not know them all. annotate() finds the others in the final text and gives each its entity type.

How it works:
- Families (label space v2, decision D37): find, then kind. v2 split three annotated classes of v1: HEALTH into 7 annotated classes
  (and the closed MEDICAL_CODE), LOCATION into 3, DATE into 2. The model still finds spans with the 18 names of v1 (FIND_CLASSES: the
  families of the 27 annotated classes, ANNOTATED, in the order of the v1 class table), so the split changes no enum and no schema of
  the find steps, and the prompt prints each family where its v1 class stood. Every
  label inside the find steps is a family name: the spans of the model, the dates of code, and the marks of the sheet spans of the
  annotated classes (as_marks: a MEDICATION value of the sheet is the mark ⟦HEALTH|...⟧). The prompt prints each family with the
  texts of its classes (class_text) and says that the answer names the group.
- Kind step (kind_step), after all find steps and checks: each new span gets an entity type, and its class is the class of that
  type (taxonomy.ENTITY). Code types what it can (wide_kinds.code_kind: every date and amount, places after a birth cue, the
  countries and regions of the gazetteer, codes, the fixed mental-health list); one call of wide_kind_model.model_kinds types the
  rest, with its own prompt. A document whose new spans are all dates and amounts makes no kind call. annotate() returns
  Annotated: the new spans with their v2 classes and types, and the tokens of all calls.
- The prompt is built by code from taxonomy.py: the definition and the boundary of each annotated class, the
  examples and the look-alikes of its entity types, and the rule paragraphs of the module text (a text that ends
  the boundary of every class of a family stands once, in the head line of the family: SHARED_BOUNDARY). A change in
  the taxonomy changes the prompt (prompt_sha256 in the gate report). SHARPENED_RULES add what the taxonomy
  text leaves open, with short cases in the six languages.
- Dates that code labels (date_spans): a time stamp that holds a day ("2026-11-24T09:14:07+01:00",
  "11-29 09:14:02.113", "20220227101500", "24/Nov/2026:09:14:07 +0100", "Nov 24 09:14:07", "24/11/2026,
  09:14"), a full date in digits with a year of four digits ("24/11/2026", "2026-11-24"), the dates
  without a year in the date column of a statement ("12/03 13/03 PRLV ..." in three rows or more), the dates of
  an EDIFACT message (date_shapes.EDIFACT_DATE: a DTM value with the format code 102, 203 or 204, the stamp of the UNB header, and the two
  forms of a passenger list message, "DTM+36:150723'" and "DTM+189:1303221615:201'"), and since round 5 the YYMMDD dates of the tags
  of a bank message (date_shapes.BANK_DATE;
  decision D40 B3: ":60F:C260317EUR1234,56", ":61:2603180318D250,00", ":32A:260317EUR1234,56", the records 01, 02
  and 16 of a BAI2 file). Code
  gives them the label DATE by their shape, so every line of a log gets the same label in every run. The
  model does not decide them. The model keeps the dates in words without a clock time, a month with its
  year, a day with its month, a date with a year of two digits and no clock time, and dates of 6 or 8
  digits without a separator. Code leaves a full date to the model when it is the birth date of a person
  of the sheet or stands after a version cue.
- The clock time of a time stamp (TIME; round 3). It is inside the span where it stands right after the
  date, after a space or a comma and a space: with its seconds and milliseconds ("21:52:52,114"), its zone
  ("+0100", "GMT", "UTC"), its AM or PM ("8:58 PM", "9:40 am", "7:02 a. m.") or its unit ("17:53 h",
  "13.56 Uhr", "08h42"). This also holds after a full date in words (date_shapes.WORD_DAY): the Date line of a mail
  ("Date: Tue, 3 Mar 2026 09:14:02 +0100") and "12 de noviembre de 2025, 17:53 h" are one span. A clock
  time after a word ("le 30/09/2024 à 08:55", "am 21.05.2026 um 08:12 Uhr") stays outside. In a German
  text a lower-case "am" after the time is the preposition of the next words and stays outside.
- A date of the sheet inside a longer time stamp (replaced_dates; decision D37, step 2). The sheet gives the day of a chat as a
  DATE value and the writer puts it into the head of every message ("[09.01.2024, 14:02] Swantje:"); a sheet stamp stands in a
  line stamp with milliseconds ("2026-02-11 21:52:52" in "2026-02-11 21:52:52,114"). The pass drops the sheet span
  (Annotated.dropped) and code labels the whole stamp, like the stamps of every other line. Until round 4 such a document was
  rejected (2 of 1,103 in wide_pilot2, 3 of 360 in wide_pilot4).
- Checks before the first model call. check_dates rejects the document when a DATE of the sheet or a date that code labels
  stands right after a birth cue ("nasceu em 13-01-2023": the text makes it a date of birth), and when code cannot label the
  whole stamp around a replaced sheet date. check_birth_places rejects it when a place of the sheet that is no place of birth
  stands right after a birth-place cue ("born in [Leeds]" with the town where the person lives; decision D37, step 3).
- A place of the sheet inside the name of a body (PlaceInName). Code labels every occurrence of a town of
  the sheet as LOCATION, also in "Stadtspital Ittigen", where the taxonomy wants one ORGANIZATION span and
  no LOCATION. The prompt asks the model to report such a name as an ORGANIZATION span over the mark; code
  then rejects the document.
- The model gets the text with marks. ⟦CLASS|value⟧ is a span that code already labelled: from the sheet
  (with the name of its family when its class is annotated), or a date by its shape. ⟦?3|value⟧ is a
  candidate: a string that a regex found as a date or as an amount of money (candidates(); since the fix round of wave 2 also the
  amount with its currency code after the date of a tag of a bank message, BANK_AMOUNT, and since wave 3 the bare amount of a ":61:"
  line, STATEMENT_AMOUNT). ⟦NONE|value⟧ is a
  look-alike of the sheet with the shape of a date or an amount (no_label_spans()): code knows that it has no
  label, so it is no candidate and no span can stand on it.
- First step: the model decides each candidate (DATE, AMOUNT, INCOME or NONE) and lists every other span as
  a quote with its context: the quote with a few words around it. Code finds the context in the text and
  labels the quote at every place where the context stands. A context that stands nowhere as the model wrote
  it is searched once more without case and with any run of spaces or tabs for each of its runs, inside the
  lines that it names (context_places; wide_pilot4-en-000041 was rejected for a small "n"). A candidate has a
  fixed span, so the many dates of a log or a table get the same span in every run.
- Second step (review): the model sees the document again with the spans of the first step as numbered
  marks ⟦7:CLASS|value⟧. It names each wrong span by its number with the rule that the span breaks
  (WRONG_RULES) and lists the missed spans as quotes with context. A wrong span is dropped; a span of the
  review wins over a first-step span that it touches. The rule is asked for because the review often answers
  without thinking (about 20 output tokens): asked for numbers alone, it dropped the right DATE "27 aprile
  2022" of wide_pilot-it-000003 in 3 of 3 answers; asked for the rule too, in 0 of 2.
- Third step, only for a dense clinical text (decision D29; needs_health_recall): a text layout whose spans after the
  review hold HEALTH_RECALL_MIN or more HEALTH spans (sheet and model). A form, a table and a data file get no third
  step. The model sees every span as a mark and looks only for HEALTH spans that have none (health_additions): it
  decides each further place of a term that has a HEALTH span elsewhere (repeated_terms gives these places as
  candidates, so "contractura lumbar" in a recommendation gets its decision; since round 5 also with another ending
  of its last word: "Oberbauchschmerz" beside "Oberbauchschmerzen"), and it lists what is missed with a kind
  for each span (HEALTH_KINDS): mostly findings that the text denies, findings in the lines of an examination and
  terms in the middle of a long sentence. Since round 5 this recall call is made twice on the same marks
  (HEALTH_RECALL_CALLS) and the additions of both calls are united. Then review() checks the additions alone and drops
  the wrong ones with their rule. The step never changes a span of the steps before, and a text with fewer HEALTH
  spans is not changed.
- Checks of the places after the last step (check_places). The document is rejected when a LOCATION or ORGANIZATION
  value of the sheet stands at one more place without a span (UnlabelledPlace; a place inside a time zone, a host
  name or a path is left out), and when a LOCATION span of the model stands inside the name of a body by the words
  around it (PlaceInName: "Banque nationale de [Belgique]", "Amtsgericht [Esslingen]"). Code rejects and does not
  repair: it cannot know the right span of the name, and both cases are rare (see the measures of round 4).
- A span is cut to one piece per line without white space at its ends. A new span that touches a given span
  is dropped. Where two new spans overlap, a sensitive class wins over a context class, then the longer span.
- When an answer cannot be used (a context is not in the text, a context does not place its quote, a
  candidate has no decision, the review names a number that no span has, the answer stopped at the token
  limit), the model is asked once more with the reason. Then the document is rejected (NotPlaced, a
  write.Rejected that holds the tokens of all calls): no document gets a part of its spans. Since the final step
  (item 3) every stop at the token limit is such an answer, also when a text block stands before the cut (pilot 5b
  accepted 3 documents after such a response), and the call after it gets a larger limit (larger_limit). The pass
  gives one entry for each answer of a find step that could not be used, with its step, its stop reason and its
  problems (unusable_answer): on its result and on every NotPlaced, so that the row of the document can log them. A
  response that did not end by itself (a refusal) rejects the document as NotFinished, a NotPlaced too: the entries of
  the answers before it reach the row like those of every other reject of the pass.
- A new span can stand on a look-alike of the sheet that has no date or amount shape ("Weight at last check:
  33 kg" for the weight of a parcel). The pass does not judge this: wide_write.check_lookalikes rejects the
  document after the pass.
- All find steps use one system prompt, the same for every document, so ask() puts it in the prompt cache: the
  second step reads what the first step wrote. It had about 22,000 tokens with the texts of label space v1
  (55,118 characters). With the class texts and the rules of label space v2 it had 92,095 characters and 36,449 tokens in
  the live check of wave 2 (prompt hash 79fa05a1aa9c; 11,575 of the characters are the rules that wave 2 added). The
  taxonomy changes until the end of round 5, and the prompt with it.
- All steps run with adaptive thinking and effort "high". With effort "medium" the model answered without
  thinking (0 thinking tokens) and broke rules that the prompt states. With "high" it still answers the short
  documents with little or no thinking: 13 of 60 fresh documents had under 60 output tokens for both calls. A
  field for free written reasons in the answer is not possible: the API refuses such a request (stop_reason
  refusal, category reasoning_extraction). A reason from a fixed list (WRONG_RULES) is accepted.

What was measured for this form (results/logs/wide_fix/annotator; one reader, not blind):
- Regression set: 39 documents of wide_smoke2 where two readers found errors, 51 expected spans. Right:
  21 with the first prompt, 46 with the sharpened rules at effort "medium", 51 at effort "high" (first step).
- 60 fresh documents (wide_smoke3, wide_smoke4, wide_verify_live), first step alone with the first set of
  sharpened rules: 13 documents with an error. They gave the cases for the look-alike marks, the compact
  timestamp and six more rule sentences.
- 59 other fresh documents, both steps: 4 documents with an error (190 spans: 1 wrong, 4 missed). The first
  step alone had 5 documents with an error on them. Over both fresh sets the review took the errors out of
  4 documents and put a wrong span into 2 (GENDER on "a man of 38", OCCUPATION on a department).

What was measured in round 4 (results/logs/wide_fix4/labels; pilot set data/synth/wide_pilot3, 532 accepted documents; one
reader, not blind, who also wrote the rules; "doubtful" spans are left out of the rates):
- HEALTH in the 14 dense clinical texts (8 or more HEALTH spans in a text layout; they hold 43% of the HEALTH spans of the
  set). Each text read in full; 243 HEALTH facts found by the reader or by one of the versions of the pass.
  Pilot run: 162 spans of the pass, precision 160/161 = 99.4% (95% interval 96.6 to 99.9), recall 153/243 = 63.0% (56.7 to 68.8).
  New rules without the third step: 178 spans, precision 178/178 (97.9 to 100), recall 176/243 = 72.4% (66.5 to 77.7).
  New pass, first run: 237 spans, 10 of them doubtful, precision 226/227 = 99.6% (97.5 to 99.9), recall 224/243 = 92.2%
  (88.1 to 94.9). Second run of all steps: 230 spans, 11 doubtful, precision 219/219 (98.3 to 100), recall 217/243 = 89.3%
  (84.8 to 92.6). With the doubtful spans counted as wrong the precision is 226/237 = 95.4% and 219/230 = 95.2% (pilot run:
  160/162 = 98.8%). Texts with a wrong or a missed span: pilot 13, new rules alone 12, new pass 7 and 10 of 14. Three versions of the recall call, one run each on the same spans and without the review of the additions,
  added 36, 41 and 63 spans; 2, 3 and 5 of them were wrong ("deudas", "Konflikten", a clause with its verb). The last
  version with the review of the additions added 59: 1 wrong, 11 doubtful.
- The regression cases: es-000014 (9 of 9 missed spans), pt-000048 (2 of 2) and de-000089 are right in 2 of 2 runs; fr-000099,
  en-000056 "Child: [boy]", it-000079, pt-000037 "Chat OLX", pt-000084 "Ministério Público", es-000091 and fr-000042 in one
  run each.
- Fresh sample, 60 other documents, 10 per language: 1 rejected (a sheet town inside the name of a body); 4 of 59 with an
  error, 6.8% (2.7 to 16.2); 140 spans of the model, 2 wrong, 2 missed. The pilot spans of the same documents: 4 of 59. The
  new pass took 2 errors out and put 2 in ("Ingenieurin" as the object of a sentence, a test with an empty box). The target
  of 5% is not shown. 2.0 calls, 1,701 fresh input tokens, 43,920 cached input tokens and 386 output tokens per document;
  a dense text takes 3 or 4 calls (about 6,500 fresh input tokens and 3,200 output tokens).
- check_places on the final text of the three pilot sets (2,647 documents): 2 UnlabelledPlace (es-000091 "Argentina", a
  miss; wide_pilot2-pt-000173 "Português (Portugal)", doubtful) and 4 PlaceInName, all label errors ("[Shepparton]
  hospital", "Amtsgericht [Esslingen]", "Questura di [Ferrara]", "Tribunale civile di [Verona]"). 13 other LOCATION
  spans of the model after a capital word in wide_pilot3 read: none is a part of the name of a body. A wider list of
  body nouns (office, centre, region, province) gave 12 hits with 7 right LOCATION spans, so these nouns are not in it.

What round 5 changed without a new measure (0 model calls in the build; results/logs/v2_build/annotator-core/report.md):
- Two recall calls. The reason is the check of wide_pilot4 in round 4 (fix4_workflow_result.json, verify.annotated): 5 of the 9
  dense texts still had a missed HEALTH span and another run found 4 of these 5 misses. The gain of the second call and the
  precision of the union are not measured. The lead measures one call against two on the 23 dense texts of pilots 3 and 4 and
  keeps the second call only if the recall rises and the additions stay right (HEALTH_RECALL_CALLS).
- Other endings of a term (term_forms) and the context without case (context_places): tested on the two cases of round 4
  (wide_pilot4-de-000002, wide_pilot4-en-000041) and on made-up texts only.
- Families and the kind step. The prompt now prints 27 class texts in 18 families and one line on the groups; no document was
  annotated with it. The numbers of the rounds below are those of the v1 prompt.
- Fix round of wave 1 (code only, 0 model calls; results/logs/v2_build/annotator-core/report.md, "Fix round"):
  - The families stand in the v1 order again (HEALTH stood last), and the header of the context list names PLACE_OF_BIRTH, a class of
    the tier direct that stands there with its group LOCATION.
  - date_shapes.MONTH has "septiembre", "octubre", "Jänner" and "Feber". On the 11,725 documents of wide_pilot3, wide_pilot4 and
    train_wide_r2r3: 226 new date candidates in 165 documents (221 Spanish, 5 German), none lost; 181 of them have the ends of a DATE
    span that the model had given as a quote. 10 Spanish stamps in words with a clock time are now code dates. wide_kinds.date_kind
    gives the same type for all 34,443 DATE spans.
  - Other endings of a term (term_forms), counted on the final spans: 4 more candidates in the 23 dense texts of pilots 3 and 4 (12
    with the exact term alone), 16 more in the 278 dense texts of train_wide_r2r3 (133 with the exact term alone); 4 of the 16 are
    another word ("giorni" for the dose "al giorno", three times; "reflects" for "reflux"). What the recall calls decide for them is
    not measured.

What wave 2 of round 5 changed and measured (package annotator-rules; scripts and numbers in results/logs/v2_build/annotator-rules):
- Rules (SHARPENED_RULES and the texts of the review and the recall step). The five cases of the hand check of wide_pilot4 and two
  lead lines: the month and year of a billing or pay period (DATE), a sentence in day units (CRIMINAL_RECORD), the sex adjective of
  the clinical shorthand (GENDER), an aid in a care report and a general state that is not normal (HEALTH), the language of an
  interpreter (ETHNICITY), a past age (AGE). The kinds of label space v2: family history, sick leave, use of tobacco, alcohol or
  drugs, administrative health status, blood type and donor status with a cue, scores, codes (no span), drug and dose as one span,
  the wider CRIMINAL_RECORD, the first person, membership, custody and adoption, leave, enrolment and study, maintenance and
  garnishment, and a date with a year long ago. The entity types of some of these kinds do not exist in the kind step (its
  prompt is frozen): their spans get the generic type of their class (decision D37).
- Code. A sheet date inside a longer time stamp is replaced by the whole stamp (replaced_dates). A place of the sheet that is no
  place of birth right after a birth-place cue rejects the document (check_birth_places): 0 of the 10,247 sheet spans of a place
  in the 10,865 documents of train_wide_r2r3_v2s2 have such a cue, so the reject is rare on the sheets of today. The YYMMDD dates
  of a bank message are code dates (date_shapes.BANK_DATE; the kind code types them date_partial, see the backlog of the package; what
  the stored documents hold: see the fix round below). A dot after a full month name is no longer in a date candidate:
  114 of 33,124 candidates of train_wide_r2r3_v2s2 change, 111 of them now have the ends of a stored DATE span; no code date
  changes; wide_kinds.date_kind gives the same type for all 31,947 DATE and TIMESTAMP spans, and wide_kinds.code_kind the same
  answer for all 43,142 spans of the pass.
- Live check, 297 calls in all. 40 documents of wide_pilot4 (the documents of the round 4 cases, the three rejected chats, and
  documents where a word list of a new kind has a hit), 2 runs each with the prompt 79fa05a1aa9c: 242 calls, no run rejected.
  The 15 missed spans of the round 4 cases are there with the same ends in 2 of 2 runs each; the rules were written from these
  documents, so this is no measure on fresh text. The three chats: every head line has one TIMESTAMP span (13, 14 and 18 lines)
  and every sheet date of a head is dropped. Spans of the pass of round 4 that a run gives again with the same ends and family:
  195 and 193 of 210 (HEALTH 57 and 58 of 63, DATE 41 and 40 of 44, LOCATION 26 and 25 of 26). Agreement of the two runs over all
  families: F1 0.961 (272 and 271 spans, 261 in both); HEALTH 0.933 (73 and 77 spans), OCCUPATION 0.882 (18 and 16),
  CRIMINAL_RECORD 0.75 (4 and 4), every other family 0.94 or more.
  Per run of a text that is not dense: 2.7 calls, 2,765 fresh input tokens, 81,870 cached input tokens, 705 output tokens; a
  dense text: 6.4 calls. One reader, not blind, read the 59 spans of the two runs that are not in round 4 (dates and amounts left
  out): 3 are wrong or doubtful (a denied
  psychiatric history "in the family", in one run; "WINCHCOMBE PUPIL ADMISSIONS" as ORGANIZATION, in one run; "Belize" in "her
  Belize card", in both). pilot 4 has no document where a sick leave, a parental leave, a maintenance payment, a score, a code
  without a mark, a driving ban or a protected witness stands without a span: these rules were not exercised.
- Both runs lost 12 spans of round 4 in 6 documents (one is a term inside a question, doubtful in round 4). A/B on the 5 other
  documents with one taxonomy (the rules of wave 1, hash
  8630552be8a8, 3 runs; the rules of wave 2, 3 runs; 55 more calls): stored spans found again 160 of 201 with the old rules and
  165 of 201 with the new ones. The two INCOME lines of a payslip without a currency sign ("Net pay 3,096.64", wide_pilot4-
  en-000021) and the three dates "finales de 2019" and "verano de 2021" (es-000055) have no span in 3 of 3 runs with either
  rule set: these losses came with the prompt of label space v2 or with the model, not with the rules of wave 2. Not found:
  which of the two.
- Fix round of wave 2 (after the gate and the five reviews; scripts and numbers in results/logs/v2_build/annotator-rules/fix):
  - Bank messages. train_wide_r2r3_v2s2 holds 14 ":32A:" lines in 13 documents of banking_swift_mt103 (the text above said none). One has
    a space after the tag (":32A: 260317CHF1250,00"): BANK_DATE now takes one space or tab there and reads 14 of 14 (13 before); 13 have
    the ends of a stored DATE span and 1 had no span; no other document type of the 10,865 documents has a match. wide_kinds.date_kind
    and code_kind give the same answers as before (0 of 31,947 and 0 of 43,142 change). The amount after such a date is a candidate now
    (BANK_AMOUNT): 14 candidates, 13 with the ends of a stored AMOUNT span. The rule "Bank message" says that the amount of a tag with its
    currency code is an AMOUNT, also a balance (decision D40 B3), and that a number without a currency code has no label (the amount of a
    ":61:" line; the class text of AMOUNT). The reviewer saw INCOME on the balances and no span on the ":61:" amounts in 2 of 2 runs before
    the rule. The class text of INCOME gives the balance of a person to INCOME: the lead confirms the rule or turns it.
  - A code of a coding system without a mark is a HEALTH span of its own again (the rule of wave 2 said "no span"). The kind code makes it
    MEDICAL_CODE and wide_write.generate rejects the new document (decision D33.3), so a code that the writer invents cannot stay without a
    label before package writer has its closed-pattern check. In an old document the span is kept (decision D38).
  - A word of degree right before or after a finding is inside the span ("[leichte altersbedingte Atrophie]"). The reviewer measured
    HEALTH agreement 0.847 on 12 documents with this as the main difference. Of the stored HEALTH spans of the pass in train_wide_r2r3_v2s2
    with a degree word at their edge, 193 hold it and 64 leave it outside (degree_words.py), so the rule states what the pass mostly did.
  - A vital value is one span with the name of what was measured ("[Frecuencia cardíaca: 68 latidos por minuto]"), as the class text of
    MEDICAL_TEST_RESULT says; an official degree, licence points and a driving ban in a field are one span from the term to the value
    ("[Grad der Behinderung: 50]"), the form of the planted values ("[GdB 60]") spelled out. The line above on "Grad der Behinderung: 40"
    is about label space v1, where the taxonomy showed the number alone.
  - The recall step has a tenth kind, "a health status without a diagnosis". The sub-rules that had fewer than six cases have six.
  - The gate writes each row when its document is done and goes on from the file.
  - Not changed, for the lead: "[Allergies: none]" (the module text of taxonomy.py and the rule on denied facts) against "a bare none is
    never a span" (taxonomy.HEALTH_COMMON); "multa de [40 dias]" (lead answer Q6).
  - Live probe of these rules (probe.py; prompt hash c28d4cfe1b97, 95,736 characters; kind prompt 270336bec3c6): 9 made-up texts with an
    empty sheet, 2 runs each, 56 calls, no run rejected. 6 bank messages (3 MT940, 2 MT103, 1 BAI2): every amount with a currency code
    is AMOUNT with the ends of its candidate (15 amounts, 9 of them balances), no ":61:" amount and no BAI2 amount has a span, every tag
    date is a DATE, in 2 of 2 runs. On the MT940 text of the reviewer the balances were INCOME in 2 of 2 runs before the rule. 3 other
    texts (two of the reviewer): the 3 codes without a mark are spans that the kind code makes MEDICAL_CODE (before: no span);
    "[Grad der Behinderung: 50]", "[Discapacidad reconocida: 33 %]", "[Punkte in Flensburg: 5]", "[Fahrerlaubnis: für 9 Monate entzogen]"
    and "[Puls 96/min]" are one span each; 4 findings with a word of degree hold it; all in 2 of 2 runs. 52 of 52 expected cases are
    right in both runs; the two runs agree on 99 spans of 101 and 100 (F1 0.985). The texts were written by the engineer who wrote the
    rules, and they are short: this shows that the model follows the rule texts, not how the pass does on documents of the generator.
- Rule batch of wave 3 (package rules-2; the decisions of the lead at gate G2 on the live gate of prompt c28d4cfe1b97; scripts and numbers
  in results/logs/v2_build/rules-2). One sentence or one case line per item; no other rule is rewritten or moved:
  - A health field whose value is only a word for an empty record ("Allergies: none", "Medicamentos actuales: Ninguno") is one span from
    the field name to that word, like "[Vorstrafen: keine]", and the kind step gives it the class of the field. taxonomy.HEALTH_COMMON and
    point (7) of the module text of taxonomy.py said "a bare yes, no or none is never a span" and now say the same as the rule; "Diabetes:
    yes" keeps the span on the term. The model gave the one span in about half of the gate runs before.
  - HEALTH_COMMON ends the boundary of each of the 7 annotated health classes; class_text prints it once, in the head line of the family
    (SHARED_BOUNDARY). Before, the prompt held it 7 times.
  - New cases: a season or a part of a year in words with its year is a DATE ("finales de 2019"); the term of a ticked "yes" can stand in
    the question or in the heading above the boxes ("5. Handicap" above "☒ Oui"); a history that the text denies for the family as a group
    has no span; a conviction or a charge that the text denies with a verb has the span on its term ("n'a jamais été [condamné]"); the
    sums that a payment demand lists as owed are AMOUNT; the gross, net and paid-out lines of a payslip are INCOME also without a currency
    sign; a job title in a field or in a signature line is OCCUPATION also without a name beside it. The class texts of INCOME, AMOUNT,
    DATE, OCCUPATION and CRIMINAL_RECORD say the same.
  - Bank messages: every amount is an AMOUNT, a balance too, and where the syntax writes the amount without a currency code the bare number
    is the span (the ":61:" line, a BAI2 record 03 or 16, an amount element of an ISO 20022 file); a control total, a count and an exchange
    rate have no label. This turns the sentence of the fix round of wave 2 ("a number without a currency code has no label"). The bare
    amount of a ":61:" line is a candidate (STATEMENT_AMOUNT). The amounts of a BAI2 record and of an ISO 20022 file have no candidate: the
    model quotes them.
  - Live checks (live.py; kind prompt 270336bec3c6; 253 calls). The find prompt changed twice during the checks, by the sentence on a denied
    conviction only, so each number has its hash. Prompt fbbf7309eaf0 (98,573 characters): 20 health fields with a negation word in 10
    made-up forms of the six languages are one span in 2 of 2 runs (20 of 20), with the class of the field, and the 20 control fields with
    a yes or a no have the span on the term; the named regressions of the gate on their 12 pilot documents, sheet spans of the annotated
    classes hidden: 21 expected spans or no-spans are right in 2 of 2 runs. On the 11 of these documents that the gate holds, 122 spans
    stand in both gate runs and in both new runs; 8 gate spans are gone in both new runs (4 by the new rules, 2 other ends of a denied
    charge and of a sentence, 1 HEALTH span, and "QUESTURA DI TORINO" as ORGANIZATION, which came back in 3 of 3 runs of the next prompt).
    Prompt fa3fd948beb3 (98,763 characters): 7 made-up bank messages, 33 expected cases right in 2 of 2 runs, no INCOME span. Prompt
    35fa924bb8d1 (98,781 characters, the rules of this file with the taxonomy of that moment): the two documents with a denied conviction,
    3 runs each: the term is the span in 3 of 3, and the sentence of the stated conviction has the same ends in 3 of 3. Limits: the probe
    texts were written by the engineer who wrote the rules; one reader; 2 or 3 runs per text; no family score was measured (the lead runs
    the gate on pilots 3 and 4 against c28d4cfe1b97).
  - Fix round of wave 3 (results/logs/v2_build/rules-2/fix; 46 calls, 299 of 300 in all). Three sentences changed:
    - A family-history field with a none or a no ("Family history: none", "Antécédents familiaux de cancer : non") has no span: it is the
      denied history of the family as a group. The sentence on a health field with a none and the sentence on the family as a group gave
      two answers (one span in 4 of 4 runs of the reviewer); both now name the exception, and taxonomy.HEALTH_COMMON too.
    - A maintenance payment and a garnishment: the term is a span and the amount after it is a span of its own, both INCOME. The entity
      type that wave 3 added shows the term ("verse une [pension alimentaire]"), the rule of wave 2 showed the amount alone; with both
      texts in the prompt (d20ec927c94b) one made-up text got the two terms and the other got none (1 run each).
    - No rule for the citation of a court decision (decision D40, J1 to J6) was added. Measured without one: on two made-up texts (en, de)
      25 of 25 expected cases are right in 1 run with prompt d20ec927c94b and in 1 run with 22b9a4fbd366 (each organisation as a party
      without the words "and Others", the date of each decision, no span on an ECLI code, a paragraph number or the citation of a statute).
      "BGH" before a German citation was ORGANIZATION in 1 of the 2 runs. Since the final step (item 8) the prompt holds two
      sentences for such a text: the class text of ORGANIZATION says that the court in the citation of a decision has no label, and
      the OCCUPATION rule shows the job noun before a name in a heading in capitals (OPINION OF [ADVOCATE GENERAL] BELL).
    Prompt 22b9a4fbd366 (105,862 characters; the entity types of the other packages of wave 3 are in it), first step and review, empty
    sheet, 2 runs: the three family-history fields have no span in 2 of 2; "Regular medication: nil" is one span and "Recreational drugs:
    never" has the span on the term in 2 of 2; the four terms and the four amounts of two maintenance texts (en, fr) are INCOME in 2 of 2.
    Not fixed, seen in these runs: "Allergies: none known" ends at "none" in one run and at "known" in the other; a table row "Traitement en
    cours | néant" is one span over the cell separator in 2 of 2 (the rule says that the word alone in its cell has no label). The pilot
    documents wide_pilot4-it-000025 and wide_pilot3-es-000097 through all steps, 2 runs: their 4 expected cases are right in 2 of 2.
  - Code dates of a passenger list message (fix round; date_shapes.EDIFACT_DATE): the six digits of a DTM segment without a format code
    ("DTM+36:150723'") and the departure stamp with the format code 201 ("DTM+189:1303221615:201'") are code dates; the six digits after
    "DTM+329" are the birth date of the passenger and stay with the sheet. On train_wide_r2r3_v2s2 the 201 form stands 6 times in 3
    documents and each place has a DATE span with the same ends from the model; the other form stands 0 times. The frozen kind code
    types both forms date_partial, so the stamp is a DATE, not a TIMESTAMP, until wide_kinds knows it (backlog).
- Batch 5 (after pilot 5; lead decisions D3 and D4 of 2026-11-28; 0 model calls; scripts and numbers in results/logs/v2_build/batch5/annotator).
  Nothing here is measured live: pilot 5b measures it.
  - CRIMINAL_RECORD (item M5). The gate of pilot 5 had agreement 0.792 (72 and 72 spans, 57 in both); 17 of the 30 one-run spans were a denied
    conviction or a no-record field, and three rules gave three ends ("the negation and the verb stay outside", "[sin antecedentes penales]",
    "[casier judiciaire : néant]"). One end rule now, in the rule on denied facts: the span is the record or offence term with its own
    adjectives; the negation, the verb, a time word and a field name that is not the term stay outside; a no-record status keeps its span on
    the term ("sin [antecedentes penales]", "[Vorstrafen]: keine"). The health fields keep the one span of lead decision B7 ("[Allergies:
    none]"). Two more sentences: a sentence is one span with its suspended part, and a measure that is only proposed or named in passing is a
    span. Not settled: the points of a licence with or without the register after them (1 pair of the gate; the examples of the prompt and of
    the taxonomy show both ends). Fix round 1: a field of licence points or of a driving ban ("[Punkte in Flensburg: 5]", "[Permis de conduire :
    suspendu 6 mois]", wave 2) is named as the one exception to the end rule in both rules; before, such a field fitted "the field name stays
    outside" too. No end changes. The lead can take the other way (the field name outside) with one text change. Fix round 2: the exception
    holds only with a count or a length as the value; a search field with a record term ("no [record] found") is told from the bare no hit
    of a screening; the Italian time word of the list is "pregresse" ("precedenti" is the head noun of "[Precedenti penali]").
  - MEDICAL_PROCEDURE and OCCUPATION (item M6). The blind read of 100 documents had 13 known misses of MEDICAL_PROCEDURE beside 43 spans and 5
    of OCCUPATION beside 34. New cases: a test named without a value in a sentence, a later and shorter mention of a procedure or a device, a
    job title in a closing signature block and in a field that describes a person, and one rule for a job noun right before a name (a span;
    a short title like Dr. is none). The risk is more spans on instructions and on general job nouns: no case shows one. Fix round 1, three
    points where two sentences gave two ends, each settled the way of the older text: a title written in full before a name ("la doctora X",
    "Maître X") is none like "Dr." (class text of OCCUPATION; 5 of 12 job or title nouns before a name in pilot 5 are of this kind, count of a
    reviewer); an order to the staff in the imperative is an instruction of rule (1) and has no span; a later mention of a test on a line that
    says only that it is normal has none. Fix round 2: that last clause stood before six span cases and four of them are a line that says
    that a device is right ("Lage des [Stents] regelrecht"): the exception is now a sentence of its own, on a test only, after the cases.
    The titles in full that are none are a closed list (Doctor, Professor, Maître); every other job noun in full before a name is a span
    ("l'[avvocato] X"). A request to the staff has a word of address (please, bitte, merci de); a plan line of a note keeps its span
    ("Plan: repeat [FBC] in one week"). The last two are choices of the fix round, open for the lead.
  - A place after "born and raised in" (item M4): one case line in the rule on places; the class comes from wide_kinds.birth_place_cue, whose
    word list now holds "regional" and other words for the kind of area. On the 1,763 spans of the LOCATION family in the 2,147 accepted
    documents of pilot 5, 3 change from "far" to "near", all "regional [Victoria]" or "regional [New South Wales]" after a birth verb. The
    French and the Italian case of the line have no cue of code: the kind call of the model types them.
  - A quote of ORGANIZATION or LOCATION is placed only between word boundaries (item S4, quote_places): 1 of the 1,465 spans of these families
    that the pass added in pilot 5 stood inside a token ("TP" in "Flight TP1694"). The boundaries are those of the text, not of the context
    string: a second answer with the context "Flight TP" does not place the quote (fix round 1).
- Final step (after pilot 5b; lead decisions E1 to E8 of 2026-11-28; 0 model calls; scripts and numbers in
  results/logs/v2_build/final_step/annotator). Nothing here is measured live: the paired gate on the 300 pilot-5 documents and the
  targeted check measure it.
  - Birth place (item 1; wide_kinds only). 2 birth places of pilot 5b had no PLACE_OF_BIRTH ("nata e cresciuta in provincia di [Rovigo]",
    "Né et élevé en [région parisienne]"): the French and the Italian form of "born and raised" and the first person of the Spanish and
    the Portuguese verb had no cue of code. Now they have one, so code types all six cases of the line of batch 5. Replay on the 2,670
    spans of the LOCATION family in the accepted documents of pilots 5 and 5b: 4 change to "near", the 4 known cases, and 0 others.
    Known look-alike: the birth of an animal ("Le veau est né et élevé en [France]").
  - Unusable answers (item 3). Every stop at the token limit is an unusable answer, also after a text block. The call after it has twice
    the limit, up to MOST_TOKENS. The pass returns one entry per unusable answer (unusable_answer). The kind call (wide_kind_model, frozen
    in the step) has the strict rule through write.finished_answer, but the same limit on its second call and no entry.
  - One small text step (item 8; this module adds 1,539 characters and 22 span cases). OCCUPATION: the job noun of a heading in capitals
    ("OPINION OF [ADVOCATE GENERAL] BELL"; the sheet labels the same noun, item 6), a title with an article in a closing block ("Die
    [Gerichtsschreiberin]"), and the role nouns of a closing line (no label). HEALTH: a group word for tests ("[Estudios de sangre]
    pendientes"), one end for a control word (outside the span, unless it is one word with the test or has just an adjective after it),
    the specialty that a visit names, the scope of the request rule (a test or a check only), and a fourth kind in the recall paragraph.
    The class texts of the step are of package taxonomy (the title before a name, the court of a citation, the field of points or of a
    ban). Not ruled by the lead, so not shown: a notary alone in a closing line, the adjective of a specialty ("sorveglianza
    oncologica"), a request in a letter to another doctor.
- Known noise of the kind step (measured by package kinds, wave 1): a psychiatric symptom outside the fixed list (thought disorder,
  anxious mood, impulsive traits) is MENTAL_HEALTH in one call and HEALTH_CONDITION in the next; a drug class inside a therapy
  phrase is MEDICATION or MEDICAL_PROCEDURE.

What was measured in round 3 (results/logs/wide_fix3/labels; pilot set data/synth/wide_pilot2, 1,103 accepted documents):
- Two runs of the first step, not adopted. The reader of pilot 2 found an annotator error in 12 of 120 documents and 5 of 10
  were right in a re-run, so the first step was run twice and the two span lists were combined before the review in three
  ways: union, agreement (the spans of both runs), and union for the sensitive classes with agreement for the context
  classes. Measured against one run (S):
  - 46 judged documents (50 minus 4 that code now rejects): the two runs gave the same spans in 44; every way gave the same
    final spans in 45; 13 of the 14 documents with a reader error are right or rejected in every way.
  - Gate sample, 42 documents with the sheet spans of the annotated classes hidden, two passes each, exact-span F1 between
    the passes after the review: one run 0.988 (451 and 454 spans, 447 in both), union 0.978, agreement 0.980.
    CRIMINAL_RECORD 0.930 / 0.884 / 0.976 (21 spans), HEALTH 0.992 / 0.985 / 0.952 (64 spans). Hidden sheet spans found with
    the same ends: 498 of 562 with one run and with the union, 495 with agreement. Before the review: one run 0.971, union
    0.964, agreement 0.976, per class 0.969.
  - 60 fresh documents read in full (one reader, not blind): documents with an error 5 with one run, 5 with the union, 6
    with agreement. The union added 2 right spans in 2 documents and 2 wrong spans in 2 others.
  A second run costs one more call per document (3.0 against 2.0) and no measure is better with it, so annotate() keeps one
  run. A run that misses a span and a run that adds a wrong one are about as frequent: the union trades one for the other.
- Fresh sample with the final prompt (hash dccb299e5e34), 60 documents, 10 per language: 5 documents with an error, 8.3% (95%
  interval 3.6 to 18.1), 1 of them certain; 216 spans of the pass, 1 wrong, 8 missed (4 of them CRIMINAL_RECORD in two prose
  texts). The target of 5% is not shown. 2.0 calls, 1,636 fresh input tokens, 39,284 cached input tokens and 473 output
  tokens per document.
- Clock times by code: 2,153 code dates; 2,028 are equal to a span of the pilot run and 125 in 45 documents are longer (the
  clock time, the zone, AM or PM or the unit is now inside); none is new. 60 of the 125 read, 60 right.
- check_dates rejects 2 of the 1,103 documents (pt-000113: birth cue; fr-000165: sheet stamp inside a longer stamp).
- PlaceInName: the three documents of the reader with a sheet town inside the name of a body are rejected in 2 of 2 runs each.

What was measured in round 2 (results/logs/wide_fix2/annotator; pilot set data/synth/wide_pilot, 1,012 accepted documents):
- A blind reader found an error of an annotated class in 11 of 120 pilot documents; in 6 the pass had put ORGANIZATION
  on a body that the first line names with general words only ("CITY PUBLIC SAFETY OFFICE"). The rule now stands
  once in the taxonomy text of ORGANIZATION and the letterhead rule depends on it. Regression set of 30 pilot
  documents with 44 expected spans (regression2.json): 44 right in one run.
- Dates by code on the 1,012 documents: 1,553 DATE spans in 585 documents. In the 753 documents without a post
  transform, 1,165 are equal to a span of the pilot run and 56 are new (30 Android log stamps, 22 statement rows,
  2 HL7 stamps, 2 dates in digits); 100 read, 100 right.
- A span of the pilot run or a code date touches a look-alike of the sheet in 9 of the 753 documents: 5 look-alikes
  used as a fact, 3 clock times right after a date (the date and its time are one right DATE span), 1 month word
  that is also a name. The short number "15" of one sheet also stands inside the date "15/10/2025".
- First fresh sample, 60 documents, before the review named its rule: 6 documents with an error (4 certain). They
  gave the rule field of the review and five rule cases. Second fresh sample, 60 other documents, final prompt:
  5 documents with an error, 8.3% (95% interval 3.6 to 18.1), 4 of them certain; 355 spans, 0 wrong, 11 missed
  (8 of them HEALTH in two clinical texts). One reader, not blind. The target of 5% is not shown.
- Cost per document on the second sample: 2.0 calls, 1,737 fresh input tokens, 38,786 input tokens read from the
  cache, 483 output tokens.
- Gate with the sheet spans hidden (gate.json: 107 documents, --spans 28, so 22 to 28 spans of the model for the
  rare classes; 105 compared): no class under 0.85. Lowest: HEALTH 0.91,
  OCCUPATION 0.93, CRIMINAL_RECORD 0.94; micro F1 0.972. Of 665 hidden sheet spans the first run found 638 with
  the same ends and touched 652. CRIMINAL_RECORD: 16 and 17 of 21. Of the 9 sheet values that the first run did
  not touch at all, the second run found 5 ("Crime: vandalismo", "Military status: veteran"): the recall of a
  field value differs from run to run.

Why this form (30 documents of train_v0, two runs each, exact-span F1 between the runs over all classes):
the whole text with inline marks 0.83 (a run can skip every date of a log), quotes with context alone 0.93
(the clock time after a date is in or out), candidates and quotes 0.96. Two calls by class group and a
prompt without the entity-type examples gave no better agreement on 12 documents; without the examples the
spans grew cue words ("Grad der Behinderung: 40").

Span of a date candidate: the date. A clock time is inside a span only in the time stamps that code labels
(see "The clock time of a time stamp"). A weekday before the date stays outside.

The gate command is the PILOT_GATE measure of taxonomy.py. On a sample of accepted documents (with their sheets: sheets.jsonl
stands next to docs.jsonl) it runs the pass twice, and the kind step once more on the spans of the first run. It writes:
- per find family ("families"): the spans, the exact-span agreement between the two runs and the hidden sheet spans that the first run
  found. A span counts under the name of its family, so these numbers measure the find steps alone and compare with the gates of rounds
  2 to 4, which were per v1 class.
- per annotated class of label space v2 ("classes"): the numbers of the kind step. Precision and recall of the class on the hidden sheet
  spans that the first run found (the sheet knows their class; "n" is their count), and the agreement of the two kind calls on the spans
  of the first run. A class without a case has None, not 0.
- the tokens per run and of the second kind call, and <out>.spans.jsonl with the spans of all calls for the hand check. The row of a
  document is written when the document is done, and a second run with the same --out goes on from that file (fix round of wave 2: an
  error that is no reject lost the calls of all documents).
Two things make the gate measure every class:
- The sample is drawn by class (sample_by_class): documents are added until each class has --spans spans, or
  all that the set has.
- The gate hides the sheet spans of the annotated classes from the pass (gate_spans). In the pipeline the pass
  sees them as marks, so for most sensitive classes the model had almost nothing to decide: under 5 spans for
  11 of the 18 classes in 102 documents. With the spans hidden, the model must find the religion, the
  nationality or the conviction of the sheet again, and the report gives how many it found ("sheet_found":
  same ends; "sheet_touched": a span of the family touches it). This is harder than the pipeline: read the
  agreement as a lower bound.
The dates that code labels are left out of the agreement, because they are equal in every run. Agreement does
not show an error that both runs make: on 60 documents of wide_smoke2 the micro F1 was 0.98 before and after
the changes of round 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import anthropic

from ..types import Doc, Span, read_jsonl
from . import taxonomy, wide_kind_model, wide_kinds
from .date_shapes import BALANCE_TAG, BANK_DATE, CODE_DATE, DATE, DAY_WITHOUT_YEAR, EDIFACT_DATE, ENTRY_MARK, FULL_DAY, GERMAN_AM, STATEMENT_TAG, VALUE_TAG, YYMMDD
from .makers import CELL_LAYOUTS, FIELD_LAYOUTS
from .wide_types import LABEL_SPACE, WideSheet, read_sheets
from .write import LANGUAGES, Rejected, finished_answer

MODEL = "claude-sonnet-5-5"
ANNOTATED = tuple(label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "annotated")  # the 27 classes of label space v2
# ---- Find families (decision D37; see "Families" in the module text) ----
# What the model names in the find steps: the 18 annotated classes of label space v1, in the order of the v1 class table, so the enum of the
# find steps and the order of the class texts are those of the v1 prompt. A class that v2 split is the family of its v2 classes.
FIND_CLASSES = ("AGE", "GENDER", "NATIONALITY", "MARITAL_STATUS", "OCCUPATION", "EDUCATION", "INCOME", "PHYSICAL_DESCRIPTION", "ETHNICITY", "RELIGION",
                "POLITICAL_OR_UNION", "SEXUAL_ORIENTATION", "HEALTH", "CRIMINAL_RECORD", "ORGANIZATION", "LOCATION", "DATE", "AMOUNT")
if len(set(FIND_CLASSES)) != len(FIND_CLASSES) or set(FIND_CLASSES) != {taxonomy.family(name) for name in ANNOTATED}:
    raise ValueError(f"find families: FIND_CLASSES is not the set of the families of the annotated classes: {sorted({taxonomy.family(name) for name in ANNOTATED})}")
MEMBERS = {family: tuple(name for name in ANNOTATED if taxonomy.family(name) == family) for family in FIND_CLASSES}  # the annotated classes of each family
HEALTH, LOCATION, DATE_FAMILY, ORGANIZATION = "HEALTH", "LOCATION", "DATE", "ORGANIZATION"  # the families that code tests by name
NAME_FAMILIES = frozenset({ORGANIZATION, LOCATION})  # a quote of them is a name: it stands as a word of its own (quote_places)
BIRTH_PLACE = taxonomy.ENTITY["place_of_birth"].label_class  # the one class of the LOCATION family that a birth-place cue asks for
# The family of every label that a span can carry here: a class of the sheet gives its family, also a closed one (MEDICAL_CODE is of
# the HEALTH family); a family name, the label of a span of the model, stands for itself.
FAMILY: dict[str, str] = {**{name: taxonomy.family(name) for name in taxonomy.CLASS}, **{name: name for name in FIND_CLASSES}}
# The families whose spans state a fact about a person. LOCATION is none: its class PLACE_OF_BIRTH is direct, and the find step reads a
# place as a name, as in v1.
SENSITIVE_FAMILIES = frozenset(name for name, members in MEMBERS.items() if all(taxonomy.CLASS[member].tier == "sensitive" for member in members))
_mixed = sorted(name for name, members in MEMBERS.items() if name not in SENSITIVE_FAMILIES and any(taxonomy.CLASS[member].tier == "sensitive" for member in members))
if _mixed or not {HEALTH, LOCATION, DATE_FAMILY, ORGANIZATION} <= set(FIND_CLASSES):
    raise ValueError(f"find families: sensitive and other classes in one family ({_mixed}), or a family that code names is missing: {FIND_CLASSES}")
CANDIDATE_CLASSES = (DATE_FAMILY, "AMOUNT", "INCOME")  # what a candidate can become
# A text that ends the boundary of every class of a family: the prompt prints it once, in the head line of the family, not with each class
# (the 7 annotated health classes end with taxonomy.HEALTH_COMMON; see class_text).
SHARED_BOUNDARY = {HEALTH: taxonomy.HEALTH_COMMON}
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
OPEN, CLOSE = "⟦", "⟧"
NO_LABEL = "NONE"  # mark of a string that code knows has no label
MARK_SYNTAX = re.compile(r"⟦(?:[A-Z_]+|\?\d+|\d+:[A-Z_]+)\||⟧")  # the head and the end of a mark; the text itself holds neither character
# The trimmed content of each line of a string: from its first to its last character that is not white space.
LINE_CONTENT = re.compile(r"\S(?:[^\r\n]*\S)?")

CURRENCY = r"(?:€|US\$|R\$|\$|£|CHF|EUR|USD|GBP|BRL|MXN|CAD|AUD|ARS|COP|Fr\.|euros?|Euro|dollars?|d[oó]lares?|pounds?|francs?|Franken|pesos?|reais|libras?)"
CRYPTO_AMOUNT = r"\d+(?:[.,]\d{1,18})? ?(?:BTC|ETH|USDT|USDC|XRP|LTC|SOL|ADA|DOGE|BNB|XMR)(?!\w)"  # 0,0042 BTC: more decimals than money has
NUMBER = r"(?:\d{1,3}(?:[.,' \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d{1,2}|[.,]-)?"
AMOUNT = re.compile(rf"(?<![\w.,])(?:{CURRENCY} ?{NUMBER}(?![\w%])|{NUMBER}[ \u00a0\u202f]?{CURRENCY}(?!\w)|{CRYPTO_AMOUNT})")
# The amount of a balance tag or of the tag :32A: of a SWIFT message: a currency code of three letters and a number with a decimal comma,
# glued to the date before it (":60F:C260317EUR1234,56"), where AMOUNT finds nothing. The group is the amount with its code, the span that
# the stored MT103 documents have ("CHF1250,00" in 13 of the 14 ":32A:" lines of train_wide_r2r3_v2s2). The format is written from memory
# (decision D43), like date_shapes.BANK_DATE.
BANK_AMOUNT = re.compile(rf"(?:{BALANCE_TAG}|{VALUE_TAG}){YYMMDD}([A-Z]{{3}}\d{{1,15}},\d{{0,3}})(?![\w.,])", re.MULTILINE)
# The amount of a statement line of an MT940 (":61:2603180318D250,00NTRFNONREF"): the syntax writes it without a currency code, after the
# value date, the entry date MMDD, the debit or credit mark (C, D, RC, RD) and the letter of the funds code, and before the transaction type
# (N, F or S with three characters). The group is the bare number, the span of an AMOUNT there (lead decision B6 at gate G2). The format is
# written from memory (decision D43); its start is the one that date_shapes.BANK_DATE reads the value date with (STATEMENT_TAG, ENTRY_MARK).
STATEMENT_AMOUNT = re.compile(rf"{STATEMENT_TAG}{YYMMDD}{ENTRY_MARK}[A-Z]?(\d{{1,15}},\d{{0,2}})(?=[NFS][A-Z0-9]{{3}})", re.MULTILINE)

# ---- Dates that code labels by their shape (see "Dates that code labels" in the module text; the shapes stand in date_shapes.py) ----
# The date at the start of a row of a statement, and the value date after it: "12/03 13/03 PRLV SEPA ...".
ROW_DATE = re.compile(rf"^[ \t|]*({DAY_WITHOUT_YEAR})(?:[ \t|]+({DAY_WITHOUT_YEAR}))?(?=[ \t|;])", re.MULTILINE)
MIN_ROWS = 3  # rows that start with a date without a year, before code takes them as the date column of a statement
VERSION_CUE = re.compile(r"(?:version|versi[oó]n|versão|versione|build|release)\W{0,4}$", re.IGNORECASE)
# What stands right before a date of birth, in the six languages: "born on ", "née le ", "geb. am ", "Data di nascita: ", "nasceu em ".
BIRTH_CUE = re.compile(
    r"\b(?:born|birth(?:day|date)?|d\.?o\.?b\.?|née?s?|naissance|nacid[oa]s?|nació|nacimiento|geboren|geb\.|geburt\w*|nat[oaie]|nascita"
    r"|nasceu|nascid[oa]s?|nascimento)\W{0,3}(?:(?:on|le|el|el día|am|il|em|a|no dia|en|in)\W{0,2})?$",
    re.IGNORECASE,
)

SPAN_ENTRY = {
    "type": "object",
    "properties": {"class": {"type": "string", "enum": list(FIND_CLASSES)}, "quote": {"type": "string"}, "context": {"type": "string"}},
    "required": ["class", "quote", "context"], "additionalProperties": False,
}
DECISION = {
    "type": "object",
    "properties": {"number": {"type": "integer"}, "class": {"type": "string", "enum": [*CANDIDATE_CLASSES, "NONE"]}},
    "required": ["number", "class"], "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {"candidates": {"type": "array", "items": DECISION}, "spans": {"type": "array", "items": SPAN_ENTRY}},
    "required": ["candidates", "spans"], "additionalProperties": False,
}


# Rules that sharpen the taxonomy text where readers found errors of the pass (see the module text). Each rule is general
# and shows short cases in several of the six languages; square brackets mark the span.
SHARPENED_RULES = (
    "No person, no label. A sensitive term gets a label only where the sentence or the field says that one person has it, had it, does not have it "
    "or may have it. A term that only names what a cost, a form, a rule, a course, a leaflet, a filter or a ticket is about has no label: "
    "\"aucun frais lié au diabète n'est déclaré\" (fr); \"Antrag auf Bürgergeld\" as a title (de); \"folleto sobre la diabetes\" (es); "
    "\"alert on the word 'cancer' in an attachment\" (en); \"corso sulla celiachia\" (it); \"campanha de vacinação contra a gripe\" (pt). "
    "A school level that names what a form or a grant is for is such a term: \"DEMANDE DE BOURSE D'ÉTUDES – ÉCOLE PRIMAIRE\"; "
    "\"MODULO DI ISCRIZIONE – SCUOLA PRIMARIA\".",
    "First person. \"I\" and \"my\" name a specific person in every sensitive class: a fact that a writer states about himself in a prompt, a chat or a "
    "mail gets its span like a fact about a third person: I have [asthma] and I'm [unemployed]; je suis [diabétique]; soy [católica]; ich bin "
    "[geschieden]; sono [disoccupato]; sou [bissexual].",
    "A fact that the text denies or excludes for a person. The span is the term; the negation words stay outside: denies [chest pain]; "
    "pas de [douleur] au repos; sin [fiebre]; Kein Nachweis einer [Teilleistungsstörung]; [cancro da mama] excluído; non riferisce [vertigini]; "
    "niega [enfermedad crónica] o [discapacidad reconocida]; nessuna [reazione avversa] rilevata; sans [effet indésirable] signalé; "
    "sin [efectos adversos] referidos; sin [cirugías previas]; sem [hematúria] significativa; nega [febre] e [dor lombar intensa]. "
    "A statement about the criminal record of a person has one end rule, whether the text states the record or denies it: the span is the record or "
    "offence term with its own adjectives, and the negation, the verb, a word of time (prior, previous, antérieur, previos, anteriores, bisher, "
    "pregresse) and a field name that is not the term stay outside. "
    "A conviction or a charge that the text denies with a verb has its term: the span is the term, and the negation and the verb stay outside: has "
    "never been [convicted]; no [charge] has been brought; n'a jamais été [condamné]; nunca ha sido [condenada]; wurde nie [verurteilt]; non è mai "
    "stato [condannato]; nunca tinha sido [condenado] antes. A conviction that the text states keeps its span on the offence or on the sentence, and "
    "its verb stays outside (condenado a [dois anos de prisão com pena suspensa]). "
    "A status of no record keeps its span, and the span is the term alone: no [convictions]; has no prior [criminal record]; aucune [condamnation]; "
    "absence d'[antécédents judiciaires]; sin [antecedentes penales]; no tiene [antecedentes penales] previos; no constan [condenas] anteriores; "
    "ausencia de [antecedentes]; keine [Vorstrafen]; nessun [precedente penale]; sem [antecedentes criminais]. "
    "A field follows the same rule. Where its value holds a term, that term is the span and the field name stays outside: State court search: no "
    "[record] found; Antécédents judiciaires : aucune [condamnation]; Strafregister: keine [Eintragungen]. A bare no hit of a screening holds no record "
    "term and has no span, as the rule on CRIMINAL_RECORD says (Sanctions screening: no hit). Where its value is only a word that says "
    "that the record is empty (none, keine, néant, aucun, nessuno, ninguno, nenhum), the term in the field name is the span and that word stays "
    "outside: [Criminal record]: none; [casier judiciaire] : néant; [Antecedentes penales]: ninguno; [Vorstrafen]: keine; [Eintragungen]: keine; "
    "[Precedenti penali]: nessuno; [Antecedentes criminais]: nenhum. The one exception to the end rule is a field of licence points or of a driving "
    "ban with a count or a length as its value: it is one span from the field name to its value, as the rule on CRIMINAL_RECORD shows. "
    "In a field of another class whose value is only such a word, the span runs from the term in the field name to that word: [Allergies: none]. "
    "A health field is such a field: its name and the word are one HEALTH span, and "
    "code gives the span the class of the field, so \"Medication: none\" is one span of the medication class: [Medication: none]; [Implants: None]; "
    "[Traitement en cours : aucun]; [Medicamentos actuales: Ninguno]; [Síntomas actuales: Ninguno]; [Allergien: keine]; [Farmaci in uso: nessuno]; "
    "[Alergias: nenhuma]. A yes or a no as the value is no such word: there the term alone is the span ([Diabetes]: yes). "
    "A family-history field is the exception: with such a word or with a no it denies a history for the family as a group and has no span "
    "(Family history: none; Antécédents familiaux de cancer : non). "
    "Where such a word stands alone in its line or in its table cell, it has no "
    "label. A plain negation word (no, none, kein, keine, aucun, non, nessuno, ninguno, nenhum, sans, sin, sem, senza, ohne) is never a span alone.",
    "A fact that a form states with a ticked box or with a yes: label the term in the line of the box: Cittadinanza [italiana]: [X] sì; "
    "[x] [verheiratet]; ☒ [travailleur handicapé]. The term can stand in the question or in the heading above the boxes, as on a form that asks "
    "for a disability: Do you have a [disability]? [x] Yes; 5. [Handicap] in the line above ☒ Oui ☐ Non; ¿Tiene alguna condición de [discapacidad]? "
    "[x] Sí; [Schwerbehinderung]: ☒ ja; Ha una [disabilità]? [X] Sì; Tem alguma [deficiência]? [x] Sim. "
    "A ticked \"no\", or a \"no\" as the value of the field, denies the fact for the person: "
    "the term is a span like every denied fact, and the \"no\" and the boxes stay outside: [Diabetes]: [ ] Sim [x] Não; [Asthma]: ☐ ja ☒ nein; "
    "[Embarazo]: no. A line where no box is ticked states nothing.",
    "GENDER. The value of a sex or gender field is a span, also when it is one letter: Sesso: [M]; Sex: [F]; Geschlecht: [w]; sexe : [F]; "
    "Sexo: [H]. The cue word stays outside: titular do sexo [masculino]. A noun that states the sex of a person (boy, girl, man, woman, Junge, "
    "Mädchen, Mann, Frau, garçon, fille, homme, femme, niño, niña, varón, mujer, bambino, bambina, uomo, donna, menino, menina, homem, mulher) "
    "is GENDER in two places only. One: it is the value of a field, or one of the attributes that the value of a field lists: Child: [boy], "
    "aged [3]; Kind: [Junge], [3 Jahre]; Enfant : [fille], [4 ans]; Paciente: [varón] de [78 años]; Vittima: la denunciante, [donna] di "
    "[37 anni]; Descrição: [homem], cerca de [44 anos]; Funcionária: [mulher], [77 anos]. Two: it stands bare in a list of attributes in "
    "brackets or in the clipped shorthand of a record, beside the age: child = the child ([boy], [2 years]); a second user ([woman], [52]); "
    "pt. [donna] [58 y/o]; [female], [45]. The sex adjective of this shorthand is a span like the noun, where it stands beside the person noun and "
    "the age: Paciente [masculino] de [39 anos]; pt. [femenina] [30 a]; Patient [männlich], [54 J.]; patiente [féminine], [61 ans]; paziente "
    "[maschio] di [45 anni]; [male] pt, [61 y/o]. In a running sentence, which has a verb, the same noun has no label, also with an age and also "
    "between commas after a name: the boy ran home; Nicholas, a man aged [72], presented this morning; der Junge lief nach Hause; eine Frau "
    "von [54 Jahren]; la fille est rentrée seule; analyste sécurité, femme de [36 ans]; comparece el denunciante, varón de [47 años], quien "
    "declara; il protagonista è un uomo di [42 anni]; encaminho o Sr. Nogueira, homem de [72 anos], acompanhado na nossa unidade; the user "
    "is a man of [38].",
    "AGE. The span is the number with its unit. The cue words stay outside: aged [85]; âgée de [42 ans]; im Alter von [37 Jahren]; "
    "de [35 años]; di [28 anni]; com [54 anos]. In a dialogue the number that answers or repeats the age is a span too (- You are sixty years "
    "old? - Yes, [sixty].). A bare number in brackets or between commas right after the name or the noun of a person is the age: the campaign "
    "manager ([89]); Jonas Weber ([34]) wurde befragt; la demandante ([52]). A year, a count or a reference number in brackets is no AGE. The age "
    "that a person had at a past event is a span too: all'età di [diciannove anni]; até os [quinze anos]; at the age of [nineteen]; mit [16 Jahren] "
    "ausgewandert; à l'âge de [dix-sept ans]; a los [veinte años] emigró.",
    "ETHNICITY. The language of the interpreter of a person tells the language of that person and is a span; the language into which the interpreter "
    "speaks has none: Interpreter: [Kriol] to English; Langue de l'interprétation : [russe]; intérprete de [árabe] presente; Dolmetscher für "
    "[Tigrinya] bestellt; interprete di [bengalese]; intérprete de [crioulo].",
    "OCCUPATION. The span is the job title or the status word alone. A field of work that is part of the title stays inside ([chef de "
    "projet]; [head of sales]; [ingénieur d'astreinte]); the employer or the kind of employer after the title stays outside ([coordinadora] de "
    "una academia de idiomas pequeña; [Leiterin] einer Kita; [caissier] dans un supermarché). A job noun that describes the person in a field, "
    "in a comment or in a note line is a span, also next to an age (Plantonista: [engenheira] de [40 anos]; -- [ingénieur d'astreinte], "
    "[40 ans]; analyste_en_charge: [analyste sécurité]); as the subject or the object of a sentence it stands in place of the person and has "
    "no label (une infirmière de [41 ans] a appelé). The kind of contract of one employee is an employment status (Tipo contratto = [Tempo "
    "determinato]; Vertragsart: [befristet]; en [CDI]); in the title of a contract and in an advert it has no label. "
    "A verb (works, travaille, arbeitet, trabaja, lavora, trabalha) is never in "
    "it. The department, the team or the employer where a person works is no OCCUPATION: \"qui travaille au service administratif de la "
    "fondation\", \"he works in finance ops\" and \"lavora presso il reparto frutta e verdura\" have no OCCUPATION span; \"arbeitet als "
    "[Pflegekraft] im Klinikum\" has one. Label a job title also as the value of a field (Funktion: [Pflegekraft] im Dienst), in the line "
    "under a name in an address block or a signature (Oriane Brassard / [Agente de dossier]), right after a name and a comma (Owner: Garnet "
    "Singh, [system administrator]; Ansprechpartnerin: Jana Wolf, [Sachbearbeiterin]) "
    "and in shorthand (trab. [reformada]; [ret.] since 2019). A job title that is the value of a field or stands in a signature line is a span "
    "also where no name stands beside it: the field or the signature stands for one person: Worker: [Social worker], Advice and Support Service; "
    "Rédigé par : [assistante sociale]; Atendido por: [trabajadora social]; Der medizinische Sachverständige / [Facharzt für Psychiatrie und "
    "Psychotherapie]; Operatore: [Assistente di Polizia]; Elaborado por: [técnico de apoio infantil]. "
    "The closing signature block of a letter or a report is such a place, under the name or alone, also where the same title has a span higher up in "
    "the text, and the whole title is the span: Yours sincerely, / [Consultant Physician]; Hélène Garnier / [Éducatrice spécialisée]; Marta Lozano Vera / "
    "[Técnica de inserción laboral]; Mit freundlichen Grüßen / Jörg Albers / [Bewährungshelfer]; Distinti saluti / [Assistente sociale]; Atenciosamente, / "
    "[Técnica superior de reinserção social]. A title with an article is a span there too, and the article stays outside: Die [Gerichtsschreiberin]; "
    "O [Juiz de Direito]; L'[Ufficiale di polizia giudiziaria]; Pela Primeira Outorgante, a [gerente]. "
    "A field that describes a person by the job is such a field too, and the employer after the title stays "
    "outside: Witness 2: [manager] of the shop next door; Témoin 1 : [serveuse] au café d'en face; Testigo 2: [encargado] del bar vecino; Zeuge 1: "
    "[Verkäuferin] im Kiosk nebenan; Testimone 2: [barista] del locale accanto; Testemunha 1: [gerente] da loja ao lado. "
    "A job noun written in full right before the name of the person is the job of that person and is a span, like the job after the name: [nurse] Jane "
    "Hall; l'[avocate] Claire Morel; la [enfermera] Lucía Ramos; der [Generalanwalt] Jonas Brandt; l'[infermiere] Paolo Riva; [instrumentista] Rui "
    "Calado. The same holds in a heading in capitals, where a form of address can stand between the job noun and the name: OPINION OF [ADVOCATE "
    "GENERAL] BELL; CONCLUSIONS DE L'[AVOCAT GÉNÉRAL] M. VINCENT; SCHLUSSANTRÄGE DES [GENERALANWALTS] KAISER; CONCLUSIONES DE LA [ABOGADA GENERAL] "
    "SRA. RUIZ; CONCLUSIONI DELL'[AVVOCATO GENERALE] RIVA; CONCLUSÕES DO [ADVOGADO-GERAL] SOUSA. "
    "A short title or a form of address before a name is none (Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.), and three titles written in full "
    "are none too, in the forms of every language: Doctor, Professor and Maître (Doctor Amy Reid; le docteur Lefèvre; la doctora Elena Vidal; Professor "
    "Lang; il professor Carlo Neri; a doutora Rita Faria; Maître Dupont). Every other job noun in full before a name is a span, also where its short "
    "form is a title: l'[avvocato] Dario Conti; el [ingeniero] Luis Pérez; die [Rechtsanwältin] Karin Vogt. "
    "A word for the part that a person has in the document or in a relation "
    "(supervisor, Vorgesetzter, client, demandeur, titular, testimone, user) is a role noun: no label. "
    "A role noun alone in a closing line has no label either: Il dichiarante; La locataire; Le vendeur; Die Vorsitzende.",
    "More kinds of status. Custody, adoption and foster care are MARITAL_STATUS: [sole custody]; [garde alternée]; [adoptada]; [alleiniges "
    "Sorgerecht]; in [affido familiare]; em [acolhimento familiar]. A leave or an absence in the work record of a person is OCCUPATION (sick leave "
    "and maternity leave are HEALTH): [unpaid leave]; [congé sans solde]; [excedencia voluntaria]; [unbezahlter Urlaub]; [aspettativa non "
    "retribuita]; [licença sem vencimento]. The enrolment status, the field of study and the attendance record of a person are EDUCATION: "
    "[enrolled full-time]; étudiante en [droit]; estudia [Ingeniería Informática]; [exmatrikuliert]; [fuori corso]; [3 faltas injustificadas]. "
    "A maintenance payment and a garnishment of the wages of one person are INCOME, not AMOUNT: decide the candidate as INCOME. The term is a "
    "span too, as the examples of INCOME show, and the amount after it is a span of its own: [maintenance] of [£350] a month; [pension "
    "alimentaire] de [300 €]; [embargo de nómina]: [250,00 €]; [Unterhalt] [412,50 €] monatlich; [pignoramento dello stipendio]: [180 euro] al "
    "mese; [pensão de alimentos] de [150 €].",
    "ORGANIZATION needs a proper name, as the class text says. The test: do the words alone tell which body it is? Yes: Reha-Klinik Waldhof; "
    "Hotel Seeblick Graz; Banca Adriatica di Credito; the one authority that a country has of its kind, also when its words are general "
    "(Receita Federal; Justiça Eleitoral; Ministério Público; Ministerio Fiscal; Guardia Civil; Bundespatentgericht; Agence des services "
    "frontaliers); a sample name "
    "(Acme Test Ltd); the kind of a body with its place, as one span with the place inside and no LOCATION span on the place ([Municipalidad de "
    "Rosario]; [Service des impôts des particuliers de Lyon Nord]; [Fremdenbehörde Wien]; [Comune di Bari]; [Câmara Municipal de Braga]; "
    "[Employment Tribunal, Birmingham]; also with the kind in lower case in a running text: staffing shortages at [Shepparton hospital]). "
    "No: a department, team, desk or unit that any organisation can have, and a kind of body written with "
    "general words only. They have no label at any place: in capitals in the first line, as the sender of the document, as the value of a "
    "company field. No label: Security Operations Center; IT-Helpdesk; Zentrale Informatik; Dipartimento di Economia; service informatique; "
    "Gabinete de Processamento Salarial; Wasserwerk der Stadtgemeinde; Hospital Universitario de la ciudad; Department of Surgery; Área de "
    "Atención al Cliente; CITY PUBLIC SAFETY OFFICE; City General Hospital; JUZGADO DE PRIMERA INSTANCIA E INSTRUCCIÓN; Tribunale ordinario; "
    "KANTONSPOLIZEI – POLIZEIPOSTEN; Klinik am Stadtspital; Istituto di Scienze Sociali, Univ.; Biobanca del Centro di studio clinico; "
    "Hospital da Cidade; Banque alimentaire; SERVICE DE LA JEUNESSE. A word for a kind of place (City, Stadt, Kanton, ciudad, Cidade, Centro) "
    "is no place name.",
    "The name of a party or a union in the data of one member is POLITICAL_OR_UNION, not ORGANIZATION (Sindicato: [CCOO] on a membership "
    "form; Gewerkschaftsbeitrag [ver.di] on a payslip); where the text names no member, it is ORGANIZATION.",
    "Membership. Where the text states that a private person is a member of a body that shows a special category, the body is the span, with the "
    "class of the category: member of the [parish of St. Martin] (RELIGION); membre du [Centre LGBTI de Lyon] (SEXUAL_ORIENTATION); va a "
    "[Alcohólicos Anónimos] cada martes (HEALTH); Mitglied der [Diabetes-Selbsthilfegruppe Kassel] (HEALTH); iscritto all'[Arcigay] "
    "(SEXUAL_ORIENTATION); membro da [Igreja Universal do Reino de Deus] (RELIGION). A works council seat and the membership of a professional "
    "association have no label of a sensitive class (member of the bar association; élue au CSE; miembro del comité de empresa; "
    "Betriebsratsmitglied; iscritto all'Ordine degli Ingegneri; membro da Ordem dos Médicos); the body is an ORGANIZATION where it has a proper name. "
    "A religious practice is a span only as an explicit statement about one person, and the span is the word of the practice: I go to [Mass] every "
    "Sunday; il fait le [ramadan]; guarda el [sabbat]; sie geht jeden Freitag zum [Freitagsgebet]; va a [messa] ogni domenica; frequenta o [culto] "
    "todos os domingos. A meal order or a menu has no span: a kosher meal on a booking; menu halal; menú sin cerdo; vegetarisches Menü; pasto "
    "kosher; refeição halal.",
    "A product, a software, a platform or a payment service has no label, also when it holds the name of its maker: Microsoft 365; \"per Revolut "
    "bezahlen\"; Netflix login; un lien PayPal; l'appli MDM; pago por Bizum. The platform in the title line of a chat export is such a name: "
    "\"Chat OLX · exportado a 27/10/2025\"; \"WhatsApp-Chat mit Jana\"; \"Conversation Leboncoin\". The brand is ORGANIZATION only where the "
    "company itself acts (Amazon refunded me; Revolut hat das Konto gesperrt).",
    "Names of places and organisations are easy to miss in a long text. Before you answer, read the document once more only for them: the first "
    "lines (title, letterhead), every message of a chat, every paragraph of a news text, the notes and the signature. Every town, district, "
    "region and country that the text names as a place is LOCATION, also when it is named once and in passing: la formación en [Barcelona]; "
    "antes de voltar ao [Brasil]; hotel transfer, [Southampton]; Filiale [Ravenna] centro; Bonitätsauskunft der Filiale [Velden]; ein Kunde aus "
    "[Graz]; also in a heading and in the name of a field: 3. DIRECCIÓN EN [COLOMBIA]. "
    "A place after a birth cue is a span like every other place, the name alone: born and raised in "
    "regional [Queensland]; née et élevée à [Roubaix]; nació y creció en la provincia de [Mendoza]; geboren und aufgewachsen in [Kassel]; nato e "
    "cresciuto a [Bari]; nasceu e cresceu em [Joinville]. "
    "Every organisation with a proper name is ORGANIZATION also in the middle of a sentence and in capitals in the first line: liberação pela "
    "[Receita Federal]; [MUNICIPALIDAD DE ROSARIO] above the title of a form. A port, an airport, a station, a square, a hall or a room with a name is a "
    "LOCATION, also when it is named after a person, and then no PERSON_NAME is inside: border post, [Dublin Port]; evento no [Auditório "
    "Machado de Assis]; réunion à la [salle Jean-Jaurès]. A place name inside a technical string has no label: a time zone (Australia/Sydney, "
    "Europe/Paris), a cloud region (eu-west-2), a host name.",
    "DATE. A day with its month and no year is a DATE, also in digits and in the short form of a booking: du [01/09] au [30/11]; [12SET]; "
    "vom [3.4.] bis [17.4.]. The article and the preposition before a date stay outside: the [fourth of June]; el [8 de junio]; am [3. März]. "
    "Candidates of the same form at the same place of each line (the timestamps of a chat, a log or a table) all get the same decision. "
    "A month with its year is a DATE also in capitals in a title: BOLETÍN COMUNITARIO – [MARZO DE 2026]; Rundbrief [Juli 2024]. A season or a "
    "part of a year in words with its year is a DATE, as one span: since [early 2020]; depuis [début 2021]; desde [finales de 2019] hasta el "
    "[verano de 2021]; seit [Ende 2019]; da [fine 2019]; em [meados de 2020]. The event "
    "does not decide: a founding date, a print date and a registration date are DATE (Date established: [12 March 2011]; printed [7 October "
    "2022]; Stand [Mai 2025]); a founding year alone has no label (Gründungsjahr: 1998). A full date that stands alone in its line, as the date "
    "line of a letter, a notice or a press release, is a DATE: decide its candidate as DATE. The month and year of a billing or pay period is a "
    "DATE: Periodo facturado: [junio de 2025]; Abrechnungsmonat [Mai 2025]; pay period: [March 2025]; période de paie : [avril 2025]; busta paga "
    "di [marzo 2025]; recibo de vencimento de [maio de 2025]. A fiscal period has no label (Q3 2025; exercice 2024; ejercicio 2024; Geschäftsjahr 2024/25; "
    "esercizio 2024; exercício de 2024). "
    "The year does not decide: a date with a year long ago is a DATE unless a birth cue stands in its sentence, field or column header: purchased "
    "on [14 March 1987]; acte notarié du [12 mai 1969]; escritura de [4 de abril de 1991]; Heirat am [3. Juni 1978]; immatricolata il [9 settembre "
    "1994]; contrato de arrendamento de [2 de fevereiro de 1983]. A date after a birth cue is a date of birth, a class that code labels from the "
    "sheet: it is no DATE, and its candidate is NONE.",
    "An amount in a crypto currency is an AMOUNT, or an INCOME when it is the balance of a person: Montant: [0,0042 BTC]; Comisión de red = "
    "[0,00002 BTC]. A bonus, an allowance or a pension that one person gets per period is INCOME like the salary: bonus approx. [£400] pa; "
    "prime annuelle de [1 200 €]. The gross, the net and the paid-out line of a payslip are INCOME also where the number has no currency sign: "
    "Gross pay [4,183.33]; Net pay [3,096.64]; Salaire brut [3 250,00]; Net à payer [2 512,48]; Líquido a percibir [1.742,36]; Auszahlungsbetrag "
    "[2.488,17]; Netto in busta [1.795,20]; Líquido a receber [1.432,75]; the other lines of a payslip without a currency sign have no label. "
    "The sums that a payment demand, a reminder or a dunning letter asks a person to pay are AMOUNT, not INCOME: decide the candidate as AMOUNT: "
    "rent arrears: [£1,250.00]; loyers impayés : [1 250,00 €]; rentas impagadas: [1.250,00 €]; Mietrückstand [1.250,00 €]; Canoni di locazione non "
    "corrisposti [1.250,00 €]; rendas em atraso: [1.250,00 €].",
    "Bank message (SWIFT MT103 and MT940, BAI2, ISO 20022). Every amount of a bank message is an AMOUNT, also the opening and the closing balance of "
    "a statement, never an INCOME: decide its candidate as AMOUNT. The amount of a tag is one span with its currency code where the two are glued; "
    "the date and the debit or credit mark before it stay outside: :32A:260317[EUR1234,56]; :33B:[CHF1250,00]; :71G:[EUR5,00]; "
    ":60F:C260317[EUR1234,56]; :62F:C260318[EUR984,56]; :64:C260318[EUR984,56]. Where the syntax writes the amount without a currency code next to "
    "it, the bare number is the span: the amount of a statement line (:61:2603180318D[250,00]NTRFNONREF), the amount field of a BAI2 record 03 or 16 "
    "(16,165,[1500000],V,260318,,REF/; 03,0975312468,USD,010,[500000],,,/), the value of an amount element of an ISO 20022 file "
    "(<InstdAmt Ccy=\"EUR\">[1250.00]</InstdAmt>). A control total, a count and an exchange rate have no label (:36:1,0897; 49,2010000,5/; "
    "<CtrlSum>; <NbOfTxs>), and an amount column without a currency outside a bank message has none, as the AMOUNT text says.",
    "CRIMINAL_RECORD is more than a conviction. A sentence in day units is one span, and the amount per day stays an AMOUNT: eine [Geldstrafe von "
    "30 Tagessätzen] zu je 25 Euro; la [multa di 30 aliquote giornaliere]; une [amende de 40 jours-amende]; multa de [40 dias]; la [multa de 60 "
    "días] con cuota diaria de 6 euros; a [fine of 30 day-fines]. "
    "A sentence is one span with all its parts where they stand together, not its first part alone: the kind and the length of the penalty and the "
    "part of it that is suspended: [three years' imprisonment, 18 months of it suspended]; une peine de [deux ans d'emprisonnement, dont un an "
    "assorti d'un sursis probatoire]; [dos años de prisión, con suspensión de la ejecución de la pena]; [zwei Jahre Freiheitsstrafe, davon ein Jahr "
    "auf Bewährung]; [tre anni di reclusione, di cui uno con pena sospesa]; [três anos de prisão, dos quais um com pena suspensa]. "
    "A sanction or a proceeding of an authority against the person, a supervision "
    "measure, a hit on a watch list and a traffic offence with points or a ban are spans: [deportation order]; [bracelet électronique]; [orden de "
    "alejamiento]; [Entzug der Fahrerlaubnis]; [obbligo di firma]; [pulseira eletrónica]; [driving ban of 6 months]; [retrait de 4 points]; "
    "[retirada de 4 puntos]; [3 Punkte in Flensburg]; [sospensione della patente per 3 mesi]; [inibição de conduzir por 3 meses]. "
    "A measure is a span also where a court, a prosecutor or a report only proposes it or asks for it for the person, and where the text names it in "
    "passing: the report recommends a [community order]; le parquet requiert un [sursis probatoire]; pendant son [contrôle judiciaire]; se propone la "
    "[prohibición de aproximarse a la víctima]; die Staatsanwaltschaft beantragt ein [Fahrverbot]; il PM chiede gli [arresti domiciliari]; propõe-se a "
    "[proibição de conduzir veículos]. "
    "A hit on a watch list is the hit word: watch-list screening: [hit]; criblage sanctions : [correspondance positive]; listas de sanciones: "
    "[coincidencia]; Sanktionslistenprüfung: [Treffer]; liste sanzioni: [riscontro positivo]; listas de sanções: [correspondência positiva]. Points and "
    "a ban in a field are one span from the term to its value: [Punkte in Flensburg: 5]; [Points retirés : 4]; [Fahrerlaubnis: für 9 Monate entzogen]; "
    "[Permis de conduire : suspendu 6 mois]. Such a field is the one exception to the end rule of a record statement, where a field name stays outside: "
    "the measure and its count or its length stand on the two sides of the colon. "
    "The stated status of a person as the victim of an offence against the person, or as a protected witness, "
    "is a span: the status words with the offence: [victim of domestic violence]; [victime de violences conjugales]; [víctima de violencia de "
    "género]; [Opfer häuslicher Gewalt]; [vittima di stalking]; [vítima de violência doméstica]; [protected witness]; [témoin protégé]; [testigo "
    "protegido]; im [Zeugenschutzprogramm]; [testimone di giustizia]; [testemunha protegida]. No label: a fine as an amount alone, which is an AMOUNT "
    "(fine: £60; amende : 135 €; multa: 200 €; Bußgeld: 35 Euro; sanzione: 173 euro; coima: 120 €); a parking fine (parking ticket; amende de "
    "stationnement; multa de aparcamiento; Strafzettel; multa per divieto di sosta; multa "
    "de estacionamento); a bare \"no hit\" of a screening (no hit; aucune correspondance; sin coincidencias; kein Treffer; nessun riscontro; sem "
    "ocorrências); the flag of a politically exposed person (PEP: yes; PPE : oui; PEP: sí; PEP: ja; PEP: sì; PEP: sim); a property offence that the person "
    "reports or suffered (reported the theft "
    "of her bike; victime d'une escroquerie; denunció el robo de su coche; Anzeige wegen Diebstahls erstattet; ha denunciato il furto; apresentou "
    "queixa por burla). A sanction by the employer is OCCUPATION, also when the employer is an authority: [written warning]; [avertissement]; "
    "[suspensión de empleo y sueldo]; [Abmahnung]; [sospensione disciplinare]; [suspensão disciplinar].",
    "HEALTH in a text about one patient. Label each diagnosis, symptom, finding, procedure, therapy, medication and device that the text states "
    "for the patient, also in the middle of a long sentence: underwent an [excision of a recurrent soft tissue lesion] under [general "
    "anaesthesia]; pain controlled with [paracetamol]. A drug and its dose written together are one span: [metformin 850 mg twice daily]; "
    "[amoxicilline 1 g trois fois par jour]; [Ibuprofeno 400 mg cada 8 horas]; [Ramipril 5 mg 1-0-0]; [atorvastatina 20 mg alla sera]; "
    "[sinvastatina 20 mg à noite]; a dose that stands apart from its drug, in another cell or after other words, is a span of its own: Posologie : "
    "[une gélule matin et soir]; [1-0-1]; [500 mg twice daily]. In the line of an examination, what the examination found is a span, and a "
    "vital value is one span with the name of what was measured and its unit, as the text of MEDICAL_TEST_RESULT says: Ultrassonografia: [rins de "
    "dimensões reduzidas bilateralmente]; [Frecuencia cardíaca: 68 latidos por minuto]; [Puls 96/min]; [SpO2 91 %]; Lunge: [Rasselgeräusche] basal; "
    "Abdomen: [défense] en fosse iliaque droite. A result of the laboratory that is not normal is "
    "one span with what was measured: [Colesterol total levemente elevado]; [Creatinina sérica: elevada]; [Hb 9,8 g/dl]. A line that says "
    "only that an organ or a result is normal has no span: Abdomen blando y depresible; Hemograma sin alteraciones; Spirometrie unauffällig. "
    "A test, an examination or a check of the patient that a sentence names without a value is a span, the name of the test alone, where the text says "
    "that it was done, is ordered or is planned: the [full blood count] and the [liver function tests] are in the attached report; un [bilan rénal] de "
    "contrôle est prévu; se solicitó [hemograma] y [perfil hepático]; [Kontroll-EKG] in drei Monaten; [controllo pressorio] fra quattro settimane; "
    "recomenda-se [avaliação neuropsicológica]. A group word for tests is a test name too: se aplicaron [pruebas psicométricas]; [Estudios de sangre] "
    "pendientes; confirmed on [serology]; somministrazione di [test standardizzati di personalità]. A word for a control stays outside the span: "
    "Kontrolle der [Nierenwerte]; contrôle de la [glycémie]. Only a control word that is one word with the test, or has just an adjective after it, "
    "stays inside: [Kontroll-EKG]; [controllo pressorio]; [Control renal]. "
    "A line that says only that the test is normal stays without a span, and a visit or a check-up without "
    "the name of a test too. The specialty that a visit names is a span: Consulta de acompanhamento em [pediatria]. "
    "A request that the text addresses to the staff (please, bitte, merci de) is an instruction and has no span: please repeat "
    "the U&E tomorrow; bitte Blutdruck alle 4 Stunden kontrollieren; merci de recontrôler la glycémie à 22 h. This holds for a test or a check only: a "
    "drug, a device and a procedure that was done keep their span in a request. A plan line of a note or a letter that "
    "names the test is no request: the test is planned and is a span (Plan: repeat [FBC] in one week; Procedere: [Langzeit-EKG] ambulant; Plan: "
    "[ecografía abdominal] en un mes). A later, shorter mention of a procedure, a device or a test of the patient is a span "
    "like the first, also on a line that says that the device sits right or works: [pacemaker "
    "implantation] ... the [pacemaker] was checked; [prothèse totale de hanche] ... la [prothèse] est en place; [marcapasos bicameral] ... el "
    "[marcapasos] funciona bien; [Stentimplantation] ... Lage des [Stents] regelrecht; [protesi d'anca] ... la [protesi] è stabile; [cateterismo "
    "cardíaco] ... após o [cateterismo]. Only a test on a line that says only that the test is normal stays without a span there: se solicitó "
    "[hemograma] ... Hemograma sin alteraciones. "
    "A health fact that a chat, a letter or a note states in passing about one "
    "person is HEALTH too: il nipotino è [allergico]; ma fille est [asthmatique]; mein Vater ist [dement]; my son is [diabetic]. A word for a "
    "medical paper or a visit without its content states no fact: portare i referti; l'ordonnance; der Arztbrief; a check-up next week. A "
    "sentence that only hints at a state of health names no fact, and a service or an aid that a booking notes is no fact: \"My knees aren't "
    "what they were\"; \"je ne suis plus toute jeune\"; \"I'll note mobility assistance on the booking\"; \"Rollstuhlservice gebucht\".",
    "HEALTH: more kinds of fact about one person, in every kind of document. Family history: the span is the disease of the relative, and the "
    "relation noun stays outside: mother had [breast cancer]; antécédents familiaux : [diabète] (mère); madre con [hipertensión]; Vater: "
    "[Herzinfarkt] mit 54; padre deceduto per [ictus]; avó materna com [Alzheimer]. A history that the text denies for the family as a group is "
    "the fact of no one relative and has no span: no psychiatric admissions in the family; pas d'antécédents psychiatriques dans la famille; sin "
    "antecedentes de suicidio en la familia; keine psychischen Erkrankungen in der Familie; in famiglia non risultano ricoveri psichiatrici né "
    "tentativi di suicidio; sem casos de doença mental na família. A family-history field whose value is a none or a no is such a denial and "
    "has no span: Family history: none; Antécédents familiaux : aucun; Antecedentes familiares de cáncer: no; Familienanamnese: keine; Anamnesi "
    "familiare: nessuna; Antecedentes familiares: nenhum. A sick-leave word is a span where it says that the person "
    "cannot work for a health reason: on [sick leave] since March; en [arrêt maladie]; de [baja médica]; seit Montag [krankgeschrieben]; in "
    "[malattia] dal 3 marzo; de [baixa médica]. Maternity leave is a HEALTH span ([maternity leave]; [congé maternité]; [baja por maternidad]; "
    "[Mutterschutz]; [congedo di maternità]; [licença de maternidade]); parental leave is OCCUPATION ([parental leave]; [congé parental]; [permiso "
    "parental]; [Elternzeit]; [congedo parentale]; [licença parental]). The use of tobacco, alcohol or drugs by the person is a span with its "
    "status or its amount, and the span holds the substance or the status word: [Nikotin 10 Zig/Tag]; [Alkohol gelegentlich]; [ex-smoker]; smokes "
    "[20 cigarettes a day]; [tabagisme actif]; [fumador ocasional]; [consumo de cannabis los fines de semana]; [2 bicchieri di vino al giorno]; "
    "[ex-fumador]. A drink or a cigarette in a story has no span: we had a beer; on a bu un verre; tomamos una caña; wir tranken ein Bier; abbiamo "
    "bevuto un bicchiere; bebemos uma cerveja. An administrative health status shows a condition without its name and is a span with its number: "
    "[GdB 50]; [Pflegegrad 3]; en [ALD]; reconnue [RQTH]; [discapacidad del 33 %]; [invalidità civile al 75%]; [incapacidade de 60%]; [registered "
    "disabled]. In a field the span runs from the status term to its number: [Grad der Behinderung: 50]; [Discapacidad reconocida: 33 %]. A blood type and "
    "a donor or directive status are spans only where a field or a cue word names them: Blutgruppe: [A+]; groupe "
    "sanguin [O négatif]; blood type [AB+]; grupo sanguíneo: [0+]; gruppo sanguigno [B-]; tipo sanguíneo [A-]; [organ donor]; [directives anticipées] "
    "rédigées; [testamento vital] registrado; [Patientenverfügung] liegt vor; [DAT] depositate; [dador de órgãos]. A bare yes or no is never a span: the "
    "term of the field is the span ([Smoking]: no; [Tabac] : ☐ oui ☒ non; [Tabaco]: no; [Raucher]: nein; [Fumo]: no; [Álcool]: não).",
    "HEALTH: where a span ends, and what is none. A code of a coding system (ICD-10, CIM-10, CIE-10, CID-10, OPS, CCAM, ATC, LOINC, PZN) is never "
    f"inside the span of the words beside it. A code of the sheet has its mark: Diagnose: [Diabetes mellitus Typ 2] ({OPEN}MEDICAL_CODE|E11.9{CLOSE}). "
    "A code without a mark was not on the sheet: report it as a HEALTH span of its own, the code alone, and code gives it the class of a code: "
    "ICD-10 [F32.1]; CIM-10 : [J45.0]; Código CIE-10 adicional: [E66.9]; OPS [5-511.11]; ATC: [C09AA05]; CID-10 [I10]. "
    "A score with its value is a span: [PHQ-9: 17]; [EVA 7/10]; [Glasgow 15]; [Barthel-Index 60]; "
    "[NIHSS 4]; [BMI 31,4]. Weight and height stay PHYSICAL_DESCRIPTION, also in a clinical text: weight [74 kg]; taille [1,68 m]; peso [68 kg]; "
    "Gewicht [82 kg]; altezza [1,75 m]; altura [1,62 m]. A body part alone (the left knee; le genou gauche; la rodilla izquierda; das linke Knie; il "
    "ginocchio sinistro; o joelho esquerdo), a qualifier alone (severe; chronic; sévère; leve; chronisch; grave) and an event word alone (admitted; "
    "hospitalisé; ingresado; entlassen; ricoverato; internado) have no span; the stage and the body site stay inside the span of the finding: "
    "[stage III colon cancer]; [fracture du poignet gauche]; [fractura de cadera izquierda]; [Gonarthrose rechts]; [carcinoma mammario stadio II]; "
    "[fratura do punho esquerdo]. A word of degree that stands right before or right after the finding in its phrase stays inside the span too: "
    "[mild left ventricular hypertrophy]; [migraines sévères]; [hipopotasemia leve]; [leichte altersbedingte Atrophie]; [lieve anemia normocitica]; "
    "[dor lombar intensa]. After a denied finding, a word like significant, relevant or known belongs to the denial and stays outside: sem "
    "[hematúria] significativa; no relevant [stenosis]. A drug in an order, on a receipt or in a claim of one person is a span, and the other products on "
    "it are not: "
    "1 x [Ibuprofen 400 mg] on a pharmacy receipt; remboursement : [Doliprane 1000 mg]; pedido de [Enantyum 25 mg]; Erstattung für [Marcumar]; "
    "ricetta: [Tachipirina 1000]; reembolso de [Ben-u-ron 1 g]; cosmetics, food supplements and bandages have none. An aid of the person in a "
    "care, a nursing or a disability report is a span: walks with a [walking frame]; se déplace avec un [déambulateur]; camina con [andador]; geht "
    "am [Rollator]; cammina con il [deambulatore]; desloca-se com [andarilho]. A general state that is not normal is a span, the word of the "
    "state alone: general condition [poor]; état général [altéré]; estado general [regular]; condizioni generali [scadute]; estado geral [debilitado]. "
    "The German shorthand AZ is one span with its grade: [AZ mäßig]. A general state that is good has no span (general condition good; bon état "
    "général; buen estado general; AZ gut; buone condizioni generali; bom estado geral).",
)


# Why a span of the first step can be wrong. The review names one of them for each span that it drops (see the module text).
WRONG_RULES = (
    "no person has the fact", "a plain negation word alone", "a unit or a kind of body without a proper name", "a product or a service",
    "a verb or a cue word inside the span", "an implied fact", "no label by the class text (left out on purpose, a look-alike, a month alone)",
    "the class is wrong", "the start or the end is wrong",
)
WRONG_ENTRY = {
    "type": "object",
    "properties": {"number": {"type": "integer"}, "rule": {"type": "string", "enum": list(WRONG_RULES)}},
    "required": ["number", "rule"], "additionalProperties": False,
}
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"wrong": {"type": "array", "items": WRONG_ENTRY}, "missed": {"type": "array", "items": SPAN_ENTRY}},
    "required": ["wrong", "missed"], "additionalProperties": False,
}
REVIEW_HEAD = "REVIEW OF THE FIRST STEP"  # first line of the prompt of the second step
FIRST_EFFORT, REVIEW_EFFORT = "high", "high"  # with effort "medium" the model does not think before it answers (measured: 0 thinking tokens)
CUT_OFF = "the answer stopped at the token limit"
# The token limit of a call of a find step: FIND_TOKENS and one token per character of the text. The call after an answer that stopped at
# the limit gets more (larger_limit), up to MOST_TOKENS: over that number the SDK refuses a call without streaming (it is
# wide_write.WRITE_TOKENS_MOST; wide_write imports this module, so the number stands here once more and a joint test compares the two).
FIND_TOKENS, MOST_TOKENS = 4000, 21333

# ---- The HEALTH recall step of a dense clinical text (decision D29; see "Third step" in the module text) ----
RECALL_HEAD = "HEALTH RECALL"  # first line of the prompt of the third step
RECALL_EFFORT = "high"
HEALTH_RECALL_MIN = 8  # HEALTH spans after the review from which a text gets the recall step
STRUCTURED_LAYOUTS = FIELD_LAYOUTS | CELL_LAYOUTS  # forms, tables and data files: no recall step (their health values stand in fields and cells)
MIN_TERM_LENGTH = 4  # a shorter HEALTH span ("TA", "1-0") is no term that code looks for at other places
# Another ending of a term (round 4: "Oberbauchschmerz" had no span beside "Oberbauchschmerzen"): the last word of a term, when it has
# MIN_STEM_WORD letters or more, may lose its last CUT_LETTERS letters and take up to NEW_LETTERS others.
MIN_STEM_WORD, CUT_LETTERS, NEW_LETTERS = 6, 2, 4
LETTER = r"[^\W\d_]"
LAST_WORD = re.compile(rf"{LETTER}+$")
HEALTH_RECALL_CALLS = 2  # recall calls on the same marks; their additions are united before the review (see "Third step" in the module text)
# What a span of the recall step is. The step names one of them for each span that it adds. Measured on the 14 dense texts of wide_pilot3, one
# run each: 63 additions with the kinds against 41 without. The kinds do not keep wrong spans out; the review of the additions does.
HEALTH_KINDS = (
    "a diagnosis or a condition", "a symptom or a finding of an examination", "a finding that the text denies or excludes",
    "a laboratory result or a vital value", "a medication or its dose", "a procedure, an examination or a therapy", "a device or an implant",
    "a loss of function or an impairment that a diagnosis sentence lists after the diagnosis", "a use of tobacco, alcohol or drugs",
    "a health status without a diagnosis (a sick or maternity leave, an official degree or status, a donor or directive status, a self-help group)",
)
RECALL_ENTRY = {
    "type": "object",
    "properties": {"class": {"type": "string", "enum": [HEALTH]}, "kind": {"type": "string", "enum": list(HEALTH_KINDS)}, "quote": {"type": "string"},
                   "context": {"type": "string"}},
    "required": ["class", "kind", "quote", "context"], "additionalProperties": False,
}
RECALL_SCHEMA = {
    "type": "object",
    "properties": {
        "candidates": {"type": "array", "items": {**DECISION, "properties": {**DECISION["properties"], "class": {"type": "string", "enum": [HEALTH, "NONE"]}}}},
        "missed": {"type": "array", "items": RECALL_ENTRY},
    },
    "required": ["candidates", "missed"], "additionalProperties": False,
}

# ---- Code checks of the places after the last step (see "Checks of the places" in the module text) ----
# The head noun of the name of a body that holds its place: a bank, a court, a university, a hospital, a ministry, a town hall, a police force,
# an embassy, a school. A branch, an office, a region and a centre are not in the list: "Filiale [Velden]" and "provincia di [Genova]" are right.
BODY_NOUN = (
    r"(?i:banque|banco|banca|bank|tribuna\w*|cour|corte|court|\w*gericht|universi\w+|hospital|hôpital|ospedale|\w*klinik\w*|\w*spital|clinique|cl[ií]nica"
    r"|minist(?:erio|ère|ero|ério|erium|ry)|\w+ministerium|municipalidad|ayuntamiento|alcaldía|mairie|comune|c[âa]mara municipal|prefeitura|préfecture|prefettura|questura|gobierno|gouvernement"
    r"|governo|\w*regierung|government|council|police|\w*polizei|polic[ií]a|polizia|embajada|ambassade|ambasciata|botschaft|embaixada|embassy|consulado"
    r"|consulat|consolato|\w*konsulat|consulate|colegio|collège|lycée|escuela|école|scuola|\w*schule|escola|school|college|juzgado|fiscal[ií]a)"
)
BODY_LINK = r"(?:de la|de las|de los|de l'|de|du|des|del|della|dello|dell'|dei|degli|delle|di|do|da|dos|das|d'|von|vom|of|für|for)"
# What stands in the line right before a place inside the name of a body: "Banque nationale de ", "Tribunal de grande instance de ", "Amtsgericht ".
BODY_BEFORE = re.compile(rf"(?<![^\W_])({BODY_NOUN}(?: [\w'’-]+){{0,3}} {BODY_LINK} ?|{BODY_NOUN} )$")
# What stands right after it: " hospital", " Crown Court", " Magistrates' Court".
BODY_AFTER = re.compile(rf" (?:[A-Z][\w'’-]+ ){{0,2}}{BODY_NOUN}(?![^\W_])")
# A sign that joins the parts of a path, a time zone, an address or a host name, right before a string and right after it.
TECHNICAL_BEFORE, TECHNICAL_AFTER = re.compile(r"(?:[/\\@_]|[^\W_]\.)$"), re.compile(r"[/\\@_]|\.[^\W_]")


@dataclass(frozen=True)
class Annotated:
    """What the annotator pass gives for one document.

    types: every span that the pass adds, with its class of label space v2 as label -> its entity type (taxonomy.ENTITY), in reading order.
    dropped: the sheet spans that the pass replaces by a longer span of `types`, as the caller gave them: a date of the sheet inside a
    longer time stamp (replaced_dates).
    usage: the tokens and the calls of all steps.
    unusable: one entry for each answer of a find step that could not be used (unusable_answer), in call order. The step asked once
    more and the second answer was usable.
    """

    types: dict[Span, str]
    dropped: list[Span]
    usage: dict
    unusable: tuple[dict, ...] = ()


class NotPlaced(Rejected):
    """Two answers in a row of one step could not be used. `usage` holds the tokens of all calls for the document. `unusable` holds
    the entries of the answers of the find steps that could not be used (unusable_answer), in call order: annotate() gives them to
    every reject of this kind that leaves it; a caller that raises the reject itself (the kind call, wide_remap) gives none."""

    def __init__(self, reason: str, usage: dict, unusable: tuple[dict, ...] = ()) -> None:
        super().__init__(reason)
        self.usage, self.unusable = usage, unusable


class NotFinished(NotPlaced):
    """A response of a model step did not end by itself or at the token limit (a refusal): ask() and the kind call raise Rejected for it
    (write.finished_answer), and annotate() gives the document this reject with the reason of that Rejected. annotate() gives the
    class to every plain Rejected of its model steps: a refusal is the only one today ("stop_reason ..."), and a count of refusals
    reads that reason text, not the class. `usage` holds the tokens of the steps that ended before the response, `unusable` as in
    NotPlaced."""


class PlaceInName(NotPlaced):
    """A LOCATION span stands inside the name of a body, where the whole name is one ORGANIZATION span. Two cases: the model gave an
    ORGANIZATION span that holds a LOCATION span of the sheet and more ("Stadtspital Ittigen"), so the label that code gave the place
    is wrong; or a LOCATION span of the model stands in such a name by its words ("Banque nationale de [Belgique]"). `usage` as in
    NotPlaced."""


class UnlabelledPlace(NotPlaced):
    """A LOCATION or ORGANIZATION value of the sheet stands at one more place of the text and no span touches it there
    ("País: [Argentina]" and "Residente fiscal solo en Argentina"). `usage` as in NotPlaced."""


def paragraph(start: str) -> str:
    """The paragraph or the list item of the taxonomy module text that starts with `start`, on one line."""
    lines = taxonomy.__doc__.splitlines()
    first = next((index for index, line in enumerate(lines) if line.removeprefix("- ").startswith(start)), None)
    if first is None:
        raise ValueError(f"the module text of taxonomy.py has no paragraph that starts with {start!r}")
    kept = [lines[first].removeprefix("- ")]
    for line in lines[first + 1:]:
        if not line.strip() or line.startswith("- "):
            break
        kept.append(line.strip())
    return " ".join(kept)


def class_text(family: str) -> str:
    """What the taxonomy says about one find family: for each of its annotated classes the definition, the boundary, and each entity
    type with its examples and look-alikes. A family of several classes starts with a line that names them, and its classes are indented.
    A text that ends the boundary of every class of the family (SHARED_BOUNDARY) stands once, in that first line."""
    members = MEMBERS[family]
    grouped = members != (family,)
    indent = "  " if grouped else ""
    shared = SHARED_BOUNDARY.get(family, "")
    head = f"{family}. A group of {len(members)} classes: {', '.join(members)}. A span of each of them has the name {family}."
    lines = [f"{head} {shared}".rstrip()] if grouped else []
    for name in members:
        label_class = taxonomy.CLASS[name]
        if not label_class.boundary.endswith(shared):
            raise ValueError(f"the boundary of {name} does not end with the shared text of its family {family}")
        lines.append(f"{indent}{name}. {label_class.definition} {label_class.boundary.removesuffix(shared).rstrip()}")
        for entity_type in taxonomy.ENTITY_TYPES:
            if entity_type.label_class == name:
                examples = "; ".join(form.partition(": ")[2] for form in entity_type.formats)  # the example with its cue: "Sex: [F]"
                no_label = f" No label: {'; '.join(entity_type.lookalikes)}." if entity_type.lookalikes else ""
                lines.append(f"{indent}  - {entity_type.name}: {examples}.{no_label}")
    return "\n".join(lines)


def system_prompt() -> str:
    """The classes and the rules of the annotator, taken from taxonomy.py, and the form of the answer."""
    by_tier = {sensitive: "\n".join(class_text(family) for family in FIND_CLASSES if (family in SENSITIVE_FAMILIES) == sensitive) for sensitive in (True, False)}
    groups = [family for family in FIND_CLASSES if MEMBERS[family] != (family,)]
    # A class of a context family that is of another tier (PLACE_OF_BIRTH is direct): the header of the context list names it.
    personal = "".join(
        f"; {name} is personal data and stands here with its group {family}"
        for family in FIND_CLASSES if family not in SENSITIVE_FAMILIES for name in MEMBERS[family] if taxonomy.CLASS[name].tier != "context"
    )
    rules = (
        paragraph("Sensitive classes."), paragraph("One span holds street"), paragraph("Left out on purpose"), *SHARPENED_RULES,
        "Label every occurrence. A value that stands at ten places gets ten labels, also in every line of a log or a table.",
        "Read the title, the header, the letterhead and the signature too. Where the company, the authority, the clinic or the hotel that sends or "
        "issues the document has a proper name, the name is an ORGANIZATION span at each place, also when it is named only once and in a field "
        "(\"entreprise\": \"Startup Nuvola\"). The first line is no exception to the ORGANIZATION rule: a sender that it names with general words "
        "only has no label.",
        "A span stays inside one line and has no white space at its ends.",
    )
    return (
        "You label spans in documents. The labels train a tool that detects personal data in text. Every document is fictional.\n\n"
        "CLASSES\n"
        "Each class has a definition, what is not in it, and its kinds of value with examples. Square brackets in an example show the span "
        "where the span is shorter than the example. 'No label' lists look-alikes that get no label.\n"
        f"{', '.join(groups)} are groups of classes. In the marks of the document and in every answer, a span of a class of a group has the name "
        "of the group, not of the class: find the span and its ends by the texts of the classes, and give the group. Code gives each span its "
        "class of the group after your answer.\n\n"
        f"Sensitive classes (an attribute of one person):\n{by_tier[True]}\n\n"
        f"Context classes (not personal alone{personal}):\n{by_tier[False]}\n\n"
        "RULES\n" + "".join(f"- {rule}\n" for rule in rules) + "\n"
        "DOCUMENT AND ANSWER (first step)\n"
        f"- In the document, the values that code already labelled are marked: {OPEN}CLASS|value{CLOSE}. They are complete for their class when the class "
        "is not listed above (names, contact data, numbers, keys): report no span of such a class, and no span on a marked value. Code also "
        f"labelled the time stamps and the full dates in digits by their shape ({OPEN}DATE|2026-11-24 09:14:07{CLOSE}, {OPEN}DATE|24/11/2026{CLOSE}, "
        f"{OPEN}DATE|9/23/26, 8:58 PM{CLOSE}), and a full date in words with its clock time right after it ({OPEN}DATE|3 Mar 2026 09:14:02 +0100{CLOSE} "
        f"in a mail header), and the date of six digits in a tag of a bank message (:60F:C{OPEN}DATE|260317{CLOSE}EUR1234,56): they are done. "
        "Every other date is yours: a date in words without a clock time, a month with its year, a day with "
        "its month. A clock time that code left outside a mark stays outside.\n"
        f"- One exception: a marked LOCATION that is a part of the name of a body (Stadtspital {OPEN}LOCATION|Ittigen{CLOSE}; Centro de Estudos "
        f"Clínicos de {OPEN}LOCATION|Melgaço{CLOSE}; PSP - Comando Territorial de {OPEN}LOCATION|Évora{CLOSE}). When the whole name is an ORGANIZATION "
        "by the class text (a kind of body with its place), the place has no LOCATION label: report the whole name as one ORGANIZATION span, with "
        "the place inside. Code then takes the document out, because its LOCATION mark is wrong. A place that only says where a body or a branch "
        f"is keeps its mark (the clinic in {OPEN}LOCATION|Graz{CLOSE}; Filiale {OPEN}LOCATION|Velden{CLOSE}).\n"
        f"- {OPEN}{NO_LABEL}|value{CLOSE} is a string that code knows has no label: a stock code, a template number or a batch number that only looks "
        "like a date or an amount. Report no span on it.\n"
        f"- Code also marked candidates that look like a date or an amount of money: {OPEN}?number|value{CLOSE}. Decide every candidate in \"candidates\": "
        f"give its number and its class ({', '.join(CANDIDATE_CLASSES)}), or NONE when it gets no label or when its span is not exactly right. A candidate "
        "that holds a date and its clock time is the date-time string of a timestamp: it is one DATE span as marked, also at the head of each message "
        "of a chat, in a mail header and in a log line.\n"
        "- Return every other span of the classes above in \"spans\", in reading order, also a date or an amount that has no candidate mark or whose "
        "candidate span is not exactly right. For each span give: class; quote = the span, copied character for character from the document; "
        "context = the quote with a few words before and after it, copied character for character from the same line of the document, long enough "
        "to stand at one place of the document only. The quote stands exactly once in its context. Where a mark stands inside the quote or the "
        f"context, write only its value, without {OPEN}CLASS| and {CLOSE}.\n"
        "- A value that stands at several places gets one entry per place.\n\n"
        f"REVIEW (second step: the message starts with \"{REVIEW_HEAD}\")\n"
        f"- The document now also shows the spans of the first step, each with a number: {OPEN}7:CLASS|value{CLOSE}. Check them against the classes "
        "and the rules above, then look for what the first step missed. Answer with \"wrong\" and \"missed\" only.\n"
        "- \"wrong\": the first-step spans that must go, each with its number and with the one rule that it breaks: "
        f"{'; '.join(WRONG_RULES)}. A span that breaks none of these rules stays: a date, a name or a fact is not wrong because it stands twice "
        "in the document or because code labelled the same value at another place. For a span with a wrong class or wrong ends, also give "
        "the right span in \"missed\". Keep every span that the rules allow: do not change a span when both forms are right.\n"
        "- \"missed\": every span of the classes above that has no mark yet, in the form of \"spans\" (class, quote, context). Read the document "
        "once only for names, from the first line to the signature: each town, region, country and named place (LOCATION) and each company, "
        "authority, court, clinic, school, bank or association that has a proper name (ORGANIZATION) without a mark. Then read it once for the facts about a person, "
        "also where the writer states them about himself: health (also family history, sick leave, use of tobacco, alcohol or drugs, an "
        "administrative health status), job (also leave and absence), age, sex, status (also custody, adoption), education (also enrolment, field "
        "of study, attendance), origin, belief (also the membership of a body that shows it), criminal record (also a measure, a ban, a hit on a "
        "watch list, a victim status), income (also maintenance and garnishment). Then read it once for dates and amounts of money without a mark. A value "
        "inside a mark is done: report no span on it. The rules above hold for a missed span as for every other span: an implied fact, a department "
        "where a person works and a person noun inside a sentence are not missed spans.\n"
        "- Two empty lists are the right answer when the first step is right.\n\n"
        f"HEALTH RECALL (third step, only for a long clinical text: the message starts with \"{RECALL_HEAD}\")\n"
        f"- The document shows every span of the first two steps as a mark {OPEN}CLASS|value{CLOSE}. A long clinical text holds more health facts than "
        "two readings find. Look only for HEALTH spans that have no mark yet. Answer with \"candidates\" and \"missed\" only.\n"
        f"- {OPEN}?number|term{CLOSE} is a term that has a HEALTH mark at another place of the document and none here. Decide every candidate in "
        "\"candidates\": give its number and HEALTH when this place too states, denies, suspects or dates the fact for the person (a conclusion or a "
        f"recommendation that names a finding of the patient again: Consultar con kinesiología por la {OPEN}?1|contractura lumbar{CLOSE}), or NONE when "
        f"the place is general information, a warning or an instruction for a case that may come (return in case of {OPEN}?2|fever{CLOSE}), a part of "
        f"the title of a physician or of the name of a department (Facharzt für Psychiatrie und {OPEN}?3|Psychotherapie{CLOSE}).\n"
        "- \"missed\": read the document line by line and list each HEALTH span that has no mark, in the form of \"spans\" (class, quote, context), "
        f"each with its kind: {'; '.join(HEALTH_KINDS)}. A word that is none of these kinds is no HEALTH span (debts, conflicts, a quarrel). "
        "Four kinds are missed most. (1) A finding that the text denies or excludes for the person. The term is the span; the negation word and "
        "words like known, reported, significant stay outside: sin [edemas]; sin [déficit neurológico]; sin signos de [isquemia] ni [trastornos de "
        "conducción]; niega [consumo problemático de alcohol]; sem [hematúria] significativa; sans [effet indésirable] signalé; pas de [fièvre] ni "
        "de [frissons]; keine [Ödeme]; kein Hinweis auf eine [Fraktur]; no [fever] or [chills]; non [vomito] né [diarrea]. (2) A finding in the line "
        "of an examination, a vital value with its unit, and a result of the laboratory that is not normal, as the HEALTH rule above says: "
        "[Frecuencia cardíaca: 68 latidos por minuto]; Ultrassonografia: [rins de dimensões reduzidas bilateralmente]; [Hemoglobina: discretamente "
        "reduzida]. (3) A diagnosis, a symptom, a medication with its dose, a procedure, a therapy or a device of the person in the middle of a "
        "long sentence or in a list, also a loss of function or an impairment that the sentence lists after the diagnosis: padece [agorafobia], con "
        "[evitación marcada de lugares concurridos] y [deterioro funcional laboral parcial]. (4) A test or an examination that the text names without a "
        "value, where it was done, is ordered or is pending, as the HEALTH rule above says: [Estudios de sangre] pendientes; confirmed on [serology]. "
        "The use of tobacco, alcohol or drugs by the person is a "
        "HEALTH span too, with its status or its amount: [Nikotin 10 Zig/Tag]; [fumador ocasional].\n"
        "- The classes and the rules above hold for this step too. A span is a term, never a clause with its verb: where a sentence states a "
        "finding, the span is the noun phrase or the adjective that carries it (l'attenzione risulta [discontinua]; Die Prostata ist [vergrößert]). "
        "Report no span for: a line that says only that an organ or a result is normal; general information; a warning, an advice on diet or "
        "sport and an instruction for a case that may come; a drink or a cigarette in a story (we had a beer); a word for a medical paper or a "
        "visit without its content; height and weight; a value inside a mark. Two empty "
        "lists are the right answer when nothing is missed."
    )


SYSTEM = system_prompt()


def candidates(text: str, given: list[Span]) -> list[Span]:
    """The strings that look like a date or an amount of money and touch no given span, as spans with the labels "?1", "?2", ... in reading
    order. The amount after the date of a tag of a bank message (BANK_AMOUNT) and the bare amount of a statement line (STATEMENT_AMOUNT)
    are two of them."""
    found = [Span(match.start(), match.end(), "?") for pattern in (DATE, AMOUNT) for match in pattern.finditer(text)]
    found += [Span(match.start(1), match.end(1), "?") for pattern in (BANK_AMOUNT, STATEMENT_AMOUNT) for match in pattern.finditer(text)]
    kept: list[Span] = []
    for span in sorted(found, key=lambda span: (span.start - span.end, span)):  # the longer string wins where two overlap
        if all(span.end <= other.start or other.end <= span.start for other in (*given, *kept)):
            kept.append(span)
    return [Span(span.start, span.end, f"?{number}") for number, span in enumerate(sorted(kept), 1)]


def marked(text: str, spans: list[Span]) -> str:
    """The text with a mark around each span: its label, then its characters. The spans must not overlap."""
    parts, end = [], 0
    for span in sorted(spans):
        if span.start < end:
            raise ValueError(f"the span {span} overlaps the span before it")
        parts += [text[end:span.start], f"{OPEN}{span.label}|{text[span.start:span.end]}{CLOSE}"]
        end = span.end
    return "".join(parts) + text[end:]


def unmarked(piece: str) -> str:
    """A piece of the marked document as it stands in the text: the marks are removed, their content stays. A piece
    may start or end inside a mark ("Anda⟧, de 24 años"): the half of the mark is removed too."""
    return MARK_SYNTAX.sub("", piece)


def between_boundaries(string: str) -> str:
    """Regex of the string as a word of its own: no letter or digit stands right before a first, or right after a last, letter or digit of it."""
    before = r"(?<![^\W_])" if string[0].isalnum() else ""
    after = r"(?![^\W_])" if string[-1].isalnum() else ""
    return before + re.escape(string) + after


def in_family(span: Span, family: str) -> bool:
    """True if the span is of this find family: its label is the name of the family (a span of the model, a date of code, a sheet span as
    the marks show it) or a class of the family (a sheet span as wide_write gives it). A mark without a class (NO_LABEL) is of no family."""
    return FAMILY.get(span.label) == family


def quote_places(text: str, start: int, end: int, quote: str, label_class: str) -> list[int]:
    """Where in the text the quote stands inside its context text[start:end]; an empty list when the context does not place it.
    `label_class`: the family name of the entry.

    The name of an organisation or of a place (NAME_FAMILIES) counts only between word boundaries: "TP" has no place in
    "Flight TP1694" (batch 5: 1 of the 806 ORGANIZATION spans of the model in the accepted documents of pilot 5 was the first
    letters of a flight number, 0 of the LOCATION spans). The boundaries of a name are those of the text: the context "Flight TP"
    ends at the quote, and the "1" that follows it in the text counts. A quote of another family that stands at several places
    of its context counts only between word boundaries too ("w" in "88 J., w, kommt wegen"), and there the ends of the context
    are boundaries; at one place it may stand inside a token ("75F", "46-jährig").
    If a quote still stands at several places, a name, a date or an amount (context classes) is a span at each of them ("Puebla,
    Puebla, a 27 de noviembre": the town and the state); a sensitive term is not placed, because it can be a fact about
    a person at one place and general at the other. A quote that the model wrote in another case stands where the
    context has it ("physio" for "Physio").
    """
    context = text[start:end]
    whole_word = between_boundaries(quote)
    written = whole_word if label_class in NAME_FAMILIES else re.escape(quote)  # the quote as it must stand in the context
    places = [match.start() for match in re.finditer(written, context)]
    if len(places) > 1:
        places = [match.start() for match in re.finditer(whole_word, context)]
        if len(places) > 1 and label_class in SENSITIVE_FAMILIES:
            return []
    elif not places:
        places = [match.start() for match in re.finditer(written, context, re.IGNORECASE) if len(match.group()) == len(quote)][:1]
    if label_class in NAME_FAMILIES:
        in_text = re.compile(whole_word, re.IGNORECASE)  # matched at a place of the text, it sees the characters around the context
        places = [place for place in places if in_text.match(text, start + place)]
    return [start + place for place in places]


def context_places(context: str, text: str) -> list[tuple[int, int]]:
    """(start, end) of every place where the context stands in the text.

    First the context as the model wrote it. Only when it stands nowhere: once more without case, and with each run of spaces
    or tabs of the context matched by one or more spaces or tabs of the text ("no focal consolidation" for "No focal
    consolidation", wide_pilot4-en-000041). A space never stands for a line break, so a context stays inside the lines that it names.
    """
    exact = [match.span() for match in re.finditer(re.escape(context), text)]
    if exact:
        return exact
    loose = r"[ \t]+".join(re.escape(part) for part in re.split(r"[ \t]+", context))
    return [match.span() for match in re.finditer(loose, text, re.IGNORECASE)]


def place_quotes(entries: list[dict], text: str) -> tuple[list[Span], list[str]]:
    """The quotes of an answer as spans of the text, and the entries that have no place.

    A quote gets a span at every place where its context stands (context_places). An entry has no place when its context is
    not in the text or does not place the quote (quote_places, on the context as the text has it and, for a name, on the
    characters of the text around it).
    """
    spans, problems = [], []
    for entry in entries:
        quote, context = unmarked(entry["quote"]), unmarked(entry["context"])
        placed = [
            Span(place, place + len(quote), entry["class"])
            for start, end in (context_places(context, text) if quote else [])
            for place in quote_places(text, start, end, quote, entry["class"])
        ]
        if not placed:
            problems.append(f"{entry['class']} quote {entry['quote']!r} in context {entry['context']!r}")
        spans += placed
    return spans, problems


def decided(decisions: list[dict], proposed: list[Span]) -> tuple[list[Span], list[str]]:
    """The candidates that the answer gave a class, and the candidates without a decision as one problem."""
    by_label = {f"?{decision['number']}": decision["class"] for decision in decisions}
    missing = [span.label for span in proposed if span.label not in by_label]
    spans = [Span(span.start, span.end, by_label[span.label]) for span in proposed if by_label.get(span.label, "NONE") != "NONE"]
    return spans, [f"no decision for the candidates {', '.join(missing)}"] if missing else []


def tidy(text: str, span: Span) -> list[Span]:
    """The span as one piece per line, each without white space at its ends."""
    return [Span(span.start + match.start(), span.start + match.end(), span.label) for match in LINE_CONTENT.finditer(text[span.start:span.end])]


def without_overlaps(found: list[Span], given: list[Span]) -> list[Span]:
    """The found spans that share no character with a given span or with each other.

    Among the found spans, which carry family names, a sensitive family wins over a context family, then the longer span wins.
    """
    kept: list[Span] = []
    for span in sorted(set(found), key=lambda span: (span.label not in SENSITIVE_FAMILIES, span.start - span.end, span)):
        if all(span.end <= other.start or other.end <= span.start for other in (*given, *kept)):
            kept.append(span)
    return sorted(kept)


def check_names(text: str, found: list[Span], given: list[Span], usage: Counter) -> None:
    """Raise PlaceInName when a found ORGANIZATION span holds a given LOCATION span and more."""
    places = [span for span in given if in_family(span, LOCATION)]
    names = sorted({
        text[span.start:span.end] for span in found if in_family(span, ORGANIZATION)
        for place in places if span.start <= place.start and place.end <= span.end and span.end - span.start > place.end - place.start
    })
    if names:
        raise PlaceInName(f"place of the sheet inside the name of an organisation: {'; '.join(names)}", dict(usage))


def ask(client: anthropic.Anthropic, prompt: str, schema: dict, effort: str, max_tokens: int) -> tuple[dict | None, dict]:
    """One annotator call: write.call with thinking, and with the system prompt in the prompt cache, because it is the same for
    every document and for both steps. The answer is the finished answer of the response (write.finished_answer): None when
    the model stopped at the token limit, also when a text block stands before the cut.

    input_tokens counts only the tokens that were not read from or written to the cache.
    """
    response = client.messages.create(
        model=MODEL, max_tokens=max_tokens, system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}], thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    usage = {key: getattr(response.usage, key) or 0 for key in USAGE_KEYS}
    text = finished_answer(response)
    return (None if text is None else json.loads(text)), usage


def larger_limit(max_tokens: int) -> int:
    """The token limit of the call after an answer that stopped at the limit `max_tokens`: twice that limit, MOST_TOKENS at most, and
    never under `max_tokens` (a long text has a first limit over MOST_TOKENS)."""
    return max(max_tokens, min(2 * max_tokens, MOST_TOKENS))


def unusable_answer(step: str, answer: dict | None, problems: list[str]) -> dict:
    """The log entry of an answer that a step could not use: the step ("find", "review" or "recall"), the stop reason of the response and
    the problems that the next call names. ask() gives no answer only for a stop at the token limit and an answer only for a response
    that ended by itself, so the answer tells the stop reason."""
    return {"step": step, "stop_reason": "max_tokens" if answer is None else "end_turn", "problems": problems}


def first_step(client: anthropic.Anthropic, head: str, text: str, given: list[Span], unusable: list[dict]) -> tuple[list[Span], Counter]:
    """The spans that the model finds in the text with the given spans and the candidates marked, and the token usage. Each answer
    that cannot be used adds its entry to `unusable` (unusable_answer), the list of the document."""
    proposed = candidates(text, given)
    prompt = f"{head}\n\nDOCUMENT\n{marked(text, [*given, *proposed])}"
    usage: Counter = Counter()
    problems: list[str] = []
    max_tokens = FIND_TOKENS + len(text)
    for _ in range(2):
        retry = f"\n\nAn earlier answer was not usable: {'; '.join(problems)}. Answer again in full." if problems else ""
        answer, used = ask(client, prompt + retry, SCHEMA, FIRST_EFFORT, max_tokens=max_tokens)
        usage.update(used, calls=1)
        if answer is None:
            problems, max_tokens = [CUT_OFF], larger_limit(max_tokens)
        else:
            quoted, unplaced = place_quotes(answer["spans"], text)
            confirmed, undecided = decided(answer["candidates"], proposed)
            problems = unplaced + undecided
            if not problems:
                found = [piece for span in (*quoted, *confirmed) for piece in tidy(text, span)]
                check_names(text, found, given, usage)
                return without_overlaps(found, given), usage
        unusable.append(unusable_answer("find", answer, problems))
    raise NotPlaced(f"annotation not placed: {'; '.join(problems)}", dict(usage))


def review(client: anthropic.Anthropic, head: str, text: str, given: list[Span], found: list[Span], unusable: list[dict]) -> tuple[list[Span], Counter]:
    """The spans after the second step: the model sees the spans of the first step, names the wrong ones with the rule that each
    breaks and adds the missed ones.

    A wrong span is dropped. A span that the review adds wins over a first-step span that it touches (a corrected class or
    corrected ends). The usage is that of the review calls alone. Each answer that cannot be used adds its entry to `unusable`.
    """
    numbered = [Span(span.start, span.end, f"{number}:{span.label}") for number, span in enumerate(found, 1)]
    prompt = f"{REVIEW_HEAD}\n{head}\n\nDOCUMENT\n{marked(text, [*given, *numbered])}"
    usage: Counter = Counter()
    problems: list[str] = []
    max_tokens = FIND_TOKENS + len(text)
    for _ in range(2):
        retry = f"\n\nAn earlier answer was not usable: {'; '.join(problems)}. Answer again in full." if problems else ""
        answer, used = ask(client, prompt + retry, REVIEW_SCHEMA, REVIEW_EFFORT, max_tokens=max_tokens)
        usage.update(used, calls=1)
        if answer is None:
            problems, max_tokens = [CUT_OFF], larger_limit(max_tokens)
        else:
            wrong = {entry["number"] for entry in answer["wrong"]}
            unknown = sorted(number for number in wrong if not 1 <= number <= len(found))
            quoted, problems = place_quotes(answer["missed"], text)
            if unknown:
                problems.append(f"no first-step span has the numbers {', '.join(map(str, unknown))}")
            if not problems:
                missed = [piece for span in quoted for piece in tidy(text, span)]
                check_names(text, missed, given, usage)
                added = without_overlaps(missed, given)
                kept = [span for number, span in enumerate(found, 1) if number not in wrong]
                return sorted([*added, *without_overlaps(kept, added)]), usage
        unusable.append(unusable_answer("review", answer, problems))
    raise NotPlaced(f"review not placed: {'; '.join(problems)}", dict(usage))


def needs_health_recall(sheet: WideSheet, spans: list[Span]) -> bool:
    """True if the document gets the HEALTH recall step: a text layout with HEALTH_RECALL_MIN or more spans of the HEALTH family (the spans
    of the model, and the sheet spans of every class of the family)."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    return layout not in STRUCTURED_LAYOUTS and sum(in_family(span, HEALTH) for span in spans) >= HEALTH_RECALL_MIN


def term_forms(term: str) -> str:
    """Regex of a term between word boundaries, with its own ending or with another one (MIN_STEM_WORD): "Oberbauchschmerzen" also
    finds "Oberbauchschmerz", and the reverse; "Fieber" does not find "Fieberkurve"."""
    last_word = LAST_WORD.search(term)
    if not last_word or len(last_word.group()) < MIN_STEM_WORD:
        return between_boundaries(term)
    before = r"(?<![^\W_])" if term[0].isalnum() else ""
    # The term itself has this form too: its last word without CUT_LETTERS letters, then CUT_LETTERS letters.
    return rf"{before}{re.escape(term[:-CUT_LETTERS])}{LETTER}{{0,{NEW_LETTERS}}}(?![^\W_])"


def repeated_terms(text: str, spans: list[Span]) -> list[Span]:
    """The places where a term with a HEALTH span stands once more, between word boundaries, in any case and with any of its endings
    (term_forms), and no span touches it: candidates with the labels "?1", "?2", ... in reading order. Where two terms overlap, the
    longer one is the candidate."""
    terms = {text[span.start:span.end].lower(): text[span.start:span.end] for span in spans if in_family(span, HEALTH) and span.end - span.start >= MIN_TERM_LENGTH}
    found = [Span(match.start(), match.end(), "?") for term in terms.values() for match in re.finditer(term_forms(term), text, re.IGNORECASE)]
    kept: list[Span] = []
    for span in sorted(found, key=lambda span: (span.start - span.end, span)):
        if all(span.end <= other.start or other.end <= span.start for other in (*spans, *kept)):
            kept.append(span)
    return [Span(span.start, span.end, f"?{number}") for number, span in enumerate(sorted(kept), 1)]


def health_additions(client: anthropic.Anthropic, head: str, text: str, marks: list[Span], unusable: list[dict]) -> tuple[list[Span], Counter]:
    """The HEALTH spans that the recall call adds to the spans that the text has (`marks`), and the token usage: the model sees every
    span as a mark, decides each further place of a HEALTH term (repeated_terms) and lists the HEALTH spans that have no mark. A new
    span that touches a mark is dropped. Each answer that cannot be used adds its entry to `unusable`.
    """
    proposed = repeated_terms(text, marks)
    prompt = f"{RECALL_HEAD}\n{head}\n\nDOCUMENT\n{marked(text, [*marks, *proposed])}"
    usage: Counter = Counter()
    problems: list[str] = []
    max_tokens = FIND_TOKENS + len(text)
    for _ in range(2):
        retry = f"\n\nAn earlier answer was not usable: {'; '.join(problems)}. Answer again in full." if problems else ""
        answer, used = ask(client, prompt + retry, RECALL_SCHEMA, RECALL_EFFORT, max_tokens=max_tokens)
        usage.update(used, calls=1)
        if answer is None:
            problems, max_tokens = [CUT_OFF], larger_limit(max_tokens)
        else:
            quoted, unplaced = place_quotes(answer["missed"], text)
            confirmed, undecided = decided(answer["candidates"], proposed)
            problems = unplaced + undecided
            if not problems:
                return without_overlaps([piece for span in (*quoted, *confirmed) for piece in tidy(text, span)], marks), usage
        unusable.append(unusable_answer("recall", answer, problems))
    raise NotPlaced(f"health recall not placed: {'; '.join(problems)}", dict(usage))


def counted(usage: Counter, step, *arguments):
    """The result of one step (a function that returns its result and its token usage). The tokens go to `usage`, also when the step
    rejects the document: the NotPlaced then holds the tokens of all calls that `usage` has counted."""
    try:
        result, used = step(*arguments)
    except NotPlaced as problem:
        usage.update(problem.usage)
        raise type(problem)(str(problem), dict(usage)) from None
    usage.update(used)
    return result


def health_recall(client: anthropic.Anthropic, head: str, text: str, given: list[Span], found: list[Span], unusable: list[dict]) -> tuple[list[Span], Counter]:
    """The spans after the third step of a dense clinical text, and the token usage of the step. The calls of the step add their
    answers that cannot be used to `unusable`.

    HEALTH_RECALL_CALLS recall calls add HEALTH spans (health_additions), each on the same marks: a call does not see what the other
    found. Their additions are united; a span of both calls counts once and the longer of two that overlap stays. Then review()
    checks the union alone: it sees the additions as numbered marks beside the spans of the steps before, drops each wrong one with
    the rule that it breaks and may correct its ends. The spans of the steps before stay as they are.
    """
    marks = [*given, *found]
    usage: Counter = Counter()
    additions = [span for _ in range(HEALTH_RECALL_CALLS) for span in counted(usage, health_additions, client, head, text, marks, unusable)]
    if not additions:
        return found, usage
    checked = counted(usage, review, client, head, text, marks, without_overlaps(additions, marks), unusable)
    return sorted([*found, *checked]), usage


def is_technical(text: str, start: int, end: int) -> bool:
    """True if the string at this place is a part of a path, a time zone, an address or a host name: a sign of such a string
    stands right before or right after it (Europa/Zürich; portugal.example.org; export_Lisboa)."""
    return bool(TECHNICAL_BEFORE.search(text[max(0, start - 2):start]) or TECHNICAL_AFTER.match(text, end))


def check_places(text: str, sheet_spans: list[Span], spans: list[Span], usage: Counter) -> None:
    """Reject a document whose place labels are not sound after the last step. `spans`: every span of the document.

    - UnlabelledPlace: a LOCATION or ORGANIZATION value of the sheet stands at one more place, between word boundaries, and no span
      touches it there. The model left it out in every step, so code cannot know if the place is a name of its own ("Residente fiscal
      solo en Argentina": a miss) or a part of another name. A place inside a technical string is no such place (is_technical).
    - PlaceInName: a LOCATION span of the model stands inside the name of a body by the words before or after it in its line
      (BODY_BEFORE, BODY_AFTER): "Banque nationale de [Belgique]", "Amtsgericht [Esslingen]", "[Shepparton] hospital". The whole name is
      one ORGANIZATION span by the class text.
    """
    def touched(start: int, end: int) -> bool:
        return any(span.start < end and start < span.end for span in spans)

    values = sorted({text[span.start:span.end] for span in sheet_spans if in_family(span, LOCATION) or in_family(span, ORGANIZATION)})
    bare = sorted({
        text[max(0, match.start() - 20):match.end() + 20] for value in values for match in re.finditer(between_boundaries(value), text)
        if not touched(match.start(), match.end()) and not is_technical(text, match.start(), match.end())
    })
    if bare:
        raise UnlabelledPlace(f"place or organisation of the sheet without a span: {'; '.join(bare)}", dict(usage))
    names = []
    for span in (span for span in spans if in_family(span, LOCATION) and span not in sheet_spans):
        line_start, line_end = text.rfind("\n", 0, span.start) + 1, text.find("\n", span.end)
        before, after = BODY_BEFORE.search(text[line_start:span.start]), BODY_AFTER.match(text, span.end, len(text) if line_end < 0 else line_end)
        if before or after:
            names.append(text[line_start + before.start() if before else span.start:after.end() if after else span.end])
    if names:
        raise PlaceInName(f"place inside the name of a body: {'; '.join(names)}", dict(usage))


def no_label_spans(sheet: WideSheet, text: str, given: list[Span]) -> list[Span]:
    """The places where a look-alike of the sheet stands that has the shape of a date or of an amount ("Stock location code:
    11-03-1976"): code knows that the string has no label. A place that touches a given span is left out."""
    lookalikes = {value.text for value in sheet.values if not value.pieces}
    shapes = (DATE, AMOUNT, CODE_DATE)
    places = {Span(match.start(), match.end(), NO_LABEL) for pattern in shapes for match in pattern.finditer(text) if match.group() in lookalikes}
    return sorted(span for span in places if all(span.end <= other.start or other.end <= span.start for other in given))


def is_birth_date(day: str, sheet: WideSheet) -> bool:
    """True if a full date in digits is the birth date of a person of the sheet, read as day-month or as month-day."""
    numbers = [int(number) for number in re.findall(r"\d+", day)]
    year, (first, second) = (numbers[0], numbers[1:]) if numbers[0] > 31 else (numbers[2], numbers[:2])
    births = {tuple(int(part) for part in person.birth.split("-")) for person in sheet.persons}
    return bool({(year, first, second), (year, second, first)} & births)


def row_dates(text: str) -> list[Span]:
    """The dates without a year in the date column of a statement (ROW_DATE), as DATE spans.

    None when fewer than MIN_ROWS rows start with such a date, and none when the column counts its rows (01/12, 02/12, 03/12 is
    instalment 1, 2, 3 of 12).
    """
    rows = list(ROW_DATE.finditer(text))
    firsts = [re.findall(r"\d+", row.group(1)) for row in rows]
    counts_rows = len({second for _, second in firsts}) == 1 and [int(first) for first, _ in firsts] == list(range(1, len(rows) + 1))
    if len(rows) < MIN_ROWS or counts_rows:
        return []
    return [Span(row.start(group), row.end(group), DATE_FAMILY) for row in rows for group in (1, 2) if row.group(group)]


def code_dates(sheet: WideSheet, text: str) -> list[tuple[int, int]]:
    """(start, end) of every string with a shape of CODE_DATE. In a German text an "am" after the clock time stays outside (GERMAN_AM)."""
    places = []
    for match in CODE_DATE.finditer(text):
        cut = GERMAN_AM.search(match.group()) if sheet.lang == "de" else None
        places.append((match.start(), match.start() + cut.start() if cut else match.end()))
    return places


def date_spans(sheet: WideSheet, text: str, given: list[Span]) -> list[Span]:
    """The DATE spans that code labels by their shape: time stamps that hold a day and full dates in digits (CODE_DATE), the dates of an
    EDIFACT message (EDIFACT_DATE), the YYMMDD dates of the tags of a bank message (BANK_DATE: ":60F:C260317EUR1234,56"), and the date
    column of a statement (row_dates). A place that touches a given span is left out.

    A full date without a clock time is left to the model in two cases: it is the birth date of a person of the sheet (the class is
    DATE_OF_BIRTH, which the sheet labels), or it stands after a version cue ("api_version": "2022-11-15" names a version).
    """
    found = row_dates(text)
    for match in EDIFACT_DATE.finditer(text):
        day = match.group(match.lastindex)
        if match.lastindex != 1 or not is_birth_date(f"{day[:4]}-{day[4:6]}-{day[6:]}", sheet):
            found.append(Span(match.start(match.lastindex), match.end(match.lastindex), DATE_FAMILY))
    found += [Span(match.start(match.lastindex), match.end(match.lastindex), DATE_FAMILY) for match in BANK_DATE.finditer(text)]
    for start, end in code_dates(sheet, text):
        line_start = text.rfind("\n", 0, start) + 1
        if FULL_DAY.fullmatch(text, start, end) and (is_birth_date(text[start:end], sheet) or VERSION_CUE.search(text[line_start:start])):
            continue
        found.append(Span(start, end, DATE_FAMILY))
    return sorted(span for span in found if all(span.end <= other.start or other.end <= span.start for other in given))


def code_marks(sheet: WideSheet, text: str, spans: list[Span]) -> tuple[list[Span], list[Span]]:
    """What code knows before the model reads the text: the look-alikes with the shape of a date or an amount (no_label_spans), and
    the DATE spans that code labels by their shape (date_spans)."""
    blocked = no_label_spans(sheet, text, spans)
    return blocked, date_spans(sheet, text, [*spans, *blocked])


def replaced_dates(sheet: WideSheet, text: str, spans: list[Span]) -> list[Span]:
    """The spans of the DATE family among the sheet spans that are a part of a longer string that code labels by its shape (code_dates):
    the day of a chat in the head stamp of each message ("09.01.2024" in "[09.01.2024, 14:02] Swantje:"), the sheet stamp "2026-02-11
    21:52:52" in the line stamp "2026-02-11 21:52:52,114". The pass replaces each by the whole string (Annotated.dropped)."""
    stamps = code_dates(sheet, text)
    return [span for span in spans if in_family(span, DATE_FAMILY)
            and any(start <= span.start and span.end <= end and end - start > span.end - span.start for start, end in stamps)]


def check_dates(sheet: WideSheet, text: str, spans: list[Span], dated: list[Span], replaced: list[Span]) -> None:
    """Reject a document where a DATE label of code is wrong in this text, before a model call is made. `spans`: the sheet spans that
    stay; `dated`: the dates that code labels by their shape; `replaced`: the sheet spans that the pass drops (replaced_dates).
    - A DATE of the sheet or a date that code labels by its shape stands right after a birth cue ("nasceu em 13-01-2023"): the text
      makes it a date of birth, which is another class.
    - A replaced date of the sheet has no code date around it: the stamp that holds it touches another span of the sheet or a
      look-alike, or code leaves it to the model (date_spans), so the pass cannot put the whole stamp in the place of the sheet span.
    """
    for span in (span for span in (*spans, *dated) if in_family(span, DATE_FAMILY)):
        line_start = text.rfind("\n", 0, span.start) + 1
        if BIRTH_CUE.search(text[line_start:span.start]):
            raise Rejected(f"DATE after a birth cue: {text[line_start:span.end]!r}")
    for span in replaced:
        if not any(whole.start <= span.start and span.end <= whole.end for whole in dated):
            stamp = next(text[start:end] for start, end in code_dates(sheet, text) if start <= span.start and span.end <= end)
            raise Rejected(f"sheet date inside a time stamp that code cannot label: {stamp!r}")


def check_birth_places(sheet: WideSheet, text: str, spans: list[Span]) -> None:
    """Reject a document where a place of the sheet that is no place of birth stands right after a birth-place cue ("born in [Leeds]"
    with the town where the person lives), before a model call is made. `spans`: the sheet spans with their classes. The text makes
    the place a place of birth, which is another class of the family (BIRTH_PLACE; masked by default, a town is not). The cue is the
    one of the kind step (wide_kinds.birth_place_cue, "near"): in the line before the place with a few words between, in the line
    above a place that stands alone, or in the header of its column."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    for span in spans:
        if in_family(span, LOCATION) and span.label != BIRTH_PLACE and wide_kinds.birth_place_cue(text, span, layout) == "near":
            line_start = text.rfind("\n", 0, span.start) + 1
            raise Rejected(f"place of the sheet after a birth-place cue: {text[line_start:span.end]!r}")


def as_marks(spans: list[Span]) -> list[Span]:
    """The sheet spans as the find steps show them: a span of an annotated class carries the name of its family (a MEDICATION value of
    the sheet is a HEALTH mark, like the HEALTH spans that the model gives); a span of a closed class keeps its class."""
    return [Span(span.start, span.end, FAMILY[span.label]) if span.label in ANNOTATED else span for span in spans]


def kind_step(client: anthropic.Anthropic, head: str, text: str, layout: str, marks: list[Span], new: list[Span]) -> tuple[dict[Span, str], Counter]:
    """The kind step: the entity type of each new span, by its span with the class of the type as label, and the token usage.

    `new` are the spans that the pass adds, with family names as labels; `marks` are the other spans of the document. Code types
    what it can (wide_kinds.code_kind: every date and amount, the places and the health terms that it knows). The model types the
    rest in one call (wide_kind_model.model_kinds), and no call is made when nothing is left. The class of a span is the class of
    its type; a type of another family than the span is an error of the kind code, not of the document.
    """
    types = {span: kind for span in new if (kind := wide_kinds.code_kind(text, span, layout)) is not None}
    left = [span for span in new if span not in types]
    usage: Counter = Counter()
    if left:
        types |= counted(usage, wide_kind_model.model_kinds, client, head, text, [*marks, *new], left)
    typed = {}
    for span in new:
        label_class = taxonomy.ENTITY[types[span]].label_class
        if FAMILY[label_class] != span.label:
            raise ValueError(f"the kind step gave the type {types[span]!r} ({label_class}) to the {span.label} span {text[span.start:span.end]!r}")
        typed[Span(span.start, span.end, label_class)] = types[span]
    return typed, usage


def head_of(sheet: WideSheet) -> str:
    """The first lines of the prompt of every step: the language and the kind of the document."""
    return f"Language: {LANGUAGES[sheet.lang]}\nKind of document: {taxonomy.DOCUMENT[sheet.document_type].name}"


def annotate(client: anthropic.Anthropic, sheet: WideSheet, text: str, spans: list[Span]) -> Annotated:
    """The spans of the annotated classes that code did not label from the sheet, each with its entity type, and the token usage
    of all steps (Annotated).

    `spans` are the spans that code labelled from the sheet, with class names as labels. The new spans are the dates that code
    labels by their shape (date_spans) and the spans of the model. They overlap neither each other nor the sheet spans that stay,
    and none stands on a look-alike of the sheet that has the shape of a date or an amount. A new span on another look-alike of
    the sheet is possible: wide_write.check_lookalikes rejects such a document. A date of the sheet inside a longer time stamp is
    replaced (replaced_dates): the sheet span is in `dropped`, and the whole stamp is a new span with the type that the kind step
    gives it (datetime_timestamp where it holds a clock time).
    The find steps work with family names (FIND_CLASSES; as_marks). A text layout with HEALTH_RECALL_MIN or more HEALTH spans
    after the review gets a third step that only adds HEALTH spans (health_recall); every other document has the spans of the
    review. The kind step (kind_step) then gives each new span its entity type and with it its class of label space v2. A new span
    can get a closed class there (a code of a coding system in a HEALTH span is MEDICAL_CODE): the pass returns it and
    wide_write.generate rejects the document.
    Raise Rejected before a model call when a DATE label of code is wrong in this text (check_dates) or a place of the sheet
    that is no place of birth stands right after a birth-place cue (check_birth_places). Raise NotPlaced when two
    answers in a row of one step, the kind step too, cannot be used, PlaceInName when the model gives an ORGANIZATION span over
    a LOCATION span of the sheet or a LOCATION span inside the name of a body, and UnlabelledPlace when a place or an
    organisation of the sheet stands once more without a span (check_places); all hold the tokens of all calls and, like the
    result, the entries of the answers of the find steps that could not be used (unusable_answer). Raise NotFinished when a
    response of a step did not end by itself (a refusal), with the tokens of the steps before it and the same entries.
    """
    if OPEN in text or CLOSE in text:
        raise Rejected("the text holds a mark character")
    replaced = replaced_dates(sheet, text, spans)
    of_sheet = [span for span in spans if span not in replaced]
    given = as_marks(of_sheet)
    blocked, dated = code_marks(sheet, text, given)
    check_dates(sheet, text, given, dated, replaced)
    check_birth_places(sheet, text, of_sheet)
    known = [*given, *blocked, *dated]
    head = head_of(sheet)
    usage: Counter = Counter()
    unusable: list[dict] = []
    try:
        found = counted(usage, first_step, client, head, text, known, unusable)
        found = counted(usage, review, client, head, text, known, found, unusable)
        if needs_health_recall(sheet, [*given, *found]):
            found = counted(usage, health_recall, client, head, text, known, found, unusable)
        check_places(text, given, [*known, *found], usage)
        types = counted(usage, kind_step, client, head, text, taxonomy.DOCUMENT[sheet.document_type].layout, given, sorted([*dated, *found]))
    except NotPlaced as problem:
        raise type(problem)(str(problem), problem.usage, tuple(unusable)) from None
    except Rejected as problem:
        raise NotFinished(str(problem), dict(usage), tuple(unusable)) from None
    return Annotated(types, replaced, dict(usage), tuple(unusable))


def scores(a: int, b: int, both: int) -> dict:
    """Agreement of run b with run a from the span counts: precision and recall of b against a, and F1."""
    return {
        "spans_a": a, "spans_b": b, "both": both,
        "precision": round(both / b, 4) if b else None, "recall": round(both / a, 4) if a else None,
        "f1": round(2 * both / (a + b), 4) if a + b else None,
    }


def agreement(spans_a: list[Span], spans_b: list[Span]) -> dict[str, dict]:
    """Exact-span agreement between two runs on one document, for each class that one of the runs found."""
    a, b = set(spans_a), set(spans_b)

    def count(spans: set[Span], name: str) -> int:
        return sum(span.label == name for span in spans)

    return {name: scores(count(a, name), count(b, name), count(a & b, name)) for name in sorted({span.label for span in a | b})}


def sheet_spans(doc: Doc) -> list[Span]:
    """The spans of an accepted document that code labelled from the sheet: those with the source "sheet" (meta["span_sources"]; in
    label space v2 a span of the annotator pass has an entity type too)."""
    if doc.meta["label_space"] != LABEL_SPACE:
        raise ValueError(f"{doc.id}: label space {doc.meta['label_space']!r}, not {LABEL_SPACE!r}")
    return [span for span, source in zip(sorted(doc.spans), doc.meta["span_sources"], strict=True) if source == "sheet"]


def gate_spans(doc: Doc) -> tuple[list[Span], list[Span]]:
    """The sheet spans of an accepted document in two parts: those of the closed classes, which the gate gives to the pass, and
    those of the annotated classes, which the gate hides so that the pass must find them again."""
    of_sheet = sheet_spans(doc)
    return [span for span in of_sheet if span.label not in ANNOTATED], [span for span in of_sheet if span.label in ANNOTATED]


def to_decide(doc: Doc, sheet: WideSheet) -> Counter:
    """Per annotated class, how many spans of an accepted document the model must find in the gate: the sheet spans of the class
    (hidden in the gate) and the spans of the first run, without the dates that code labels by their shape."""
    by_code = {(span.start, span.end) for span in code_marks(sheet, doc.text, gate_spans(doc)[0])[1]}  # a code date is a DATE or a TIMESTAMP in the document
    return Counter(span.label for span in doc.spans if span.label in ANNOTATED and (span.start, span.end) not in by_code)


def sample_by_class(counts: dict[str, Counter], target: int, rng: random.Random) -> list[str]:
    """The ids of documents that together hold `target` spans of each class, or every span of a class of which the set has fewer.

    `counts`: per document id, the spans per class (to_decide). The next document is always the one that fills most of what the
    classes still need; the random order of the documents decides between equal ones.
    """
    order = sorted(counts)
    rng.shuffle(order)
    need = {name: target for counter in counts.values() for name in counter}
    picked: list[str] = []
    while True:
        gains = {doc_id: sum(min(count, need[name]) for name, count in counts[doc_id].items()) for doc_id in order if doc_id not in picked}
        best = max(gains, key=gains.__getitem__, default=None)
        if best is None or not gains[best]:
            return picked
        picked.append(best)
        need = {name: max(0, left - counts[best][name]) for name, left in need.items()}


def model_spans(row: dict, spans: list[dict]) -> list[Span]:
    """The spans of one run of a gate row without the dates that code labels by their shape, which are equal in every run."""
    by_code = {(span["start"], span["end"]) for span in row["code_dates"]}
    return [Span(**span) for span in spans if (span["start"], span["end"]) not in by_code]


def find_counts(rows: list[dict]) -> dict[str, Counter]:
    """Per find family, the counts of the find steps over the rows of the compared documents: the spans of the model in run a, in run b and
    in both, the hidden sheet spans, and how many of them run a found with the same ends or touched. Every span counts under the name of
    its family (FAMILY), so the kind step does not count here."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        run_a, run_b = ([Span(span.start, span.end, FAMILY[span.label]) for span in model_spans(row, spans)] for spans in row["runs"])
        for name, score in agreement(run_a, run_b).items():
            counts[name].update(a=score["spans_a"], b=score["spans_b"], both=score["both"])
        for hidden in (Span(span["start"], span["end"], FAMILY[span["label"]]) for span in row["hidden"]):
            touching = [span for span in run_a if span.label == hidden.label and span.start < hidden.end and hidden.start < span.end]
            counts[hidden.label].update(sheet=1, found=hidden in run_a, touched=bool(touching))
    return counts


def kind_counts(rows: list[dict]) -> dict[str, Counter]:
    """Per class, the counts of the kind step over the rows of the compared documents.

    Two kind calls on the spans of run a (the call of run a itself, and "kinds_again"): the spans that each call gave the class, and the
    spans that both gave it. The hidden sheet spans, whose class the sheet knows: how many run a found with the same ends and the name
    of their family (n: the cases of the kind step), how many found spans the kind step gave this class (given), and how many of these
    have it on the sheet (right)."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        first, again = model_spans(row, row["runs"][0]), model_spans(row, row["kinds_again"])
        for one, other in zip(first, again, strict=True):
            counts[one.label].update(first=1, both=one.label == other.label)
            counts[other.label].update(again=1)
        found = {(span.start, span.end): span.label for span in first}
        for hidden in (Span(**span) for span in row["hidden"]):
            counts[hidden.label].update(sheet=1)
            given = found.get((hidden.start, hidden.end))
            if given is not None and FAMILY[given] == FAMILY[hidden.label]:
                counts[hidden.label].update(n=1, right=given == hidden.label)
                counts[given].update(given=1)
    return counts


def find_table(counts: dict[str, Counter]) -> dict[str, dict]:
    """The gate numbers of each find family: the agreement of the two runs and the hidden sheet spans that run a found."""
    return {name: {**scores(counts[name]["a"], counts[name]["b"], counts[name]["both"]), "sheet_spans": counts[name]["sheet"],
                   "sheet_found": counts[name]["found"], "sheet_touched": counts[name]["touched"]} for name in FIND_CLASSES}


def kind_table(counts: dict[str, Counter]) -> dict[str, dict]:
    """The gate numbers of the kind step for each annotated class. A rate without a case is None, not 0."""
    def rate(part: int, whole: int) -> float | None:
        return round(part / whole, 4) if whole else None

    return {name: {
        "spans": count["first"], "spans_of_the_second_kind_call": count["again"], "same_in_both_kind_calls": count["both"],
        "kind_agreement": scores(count["first"], count["again"], count["both"])["f1"],
        "sheet_spans": count["sheet"], "n": count["n"], "kind_given": count["given"], "kind_right": count["right"],
        "kind_precision": rate(count["right"], count["given"]), "kind_recall": rate(count["right"], count["n"]),
    } for name, count in ((name, counts[name]) for name in ANNOTATED)}


def gate(docs: list[Doc], sheets: dict[str, WideSheet], workers: int, rows_path: Path) -> tuple[dict, list[dict]]:
    """Run the pass twice on each document, with the sheet spans of the annotated classes hidden (gate_spans), and the kind step once
    more on the spans of the first run. Return the report and one row per document with the spans of all calls.

    Each row goes to `rows_path` (JSON lines) when its document is done, also the row of a rejected document. A document that has a row
    there is not run again, so a run that an error stopped (an API error after its retries, an error of the kind code) goes on from the
    file. A row holds the hashes of the find prompt and of the kind prompt; a file with a row of another prompt is refused.

    "families" measures the find steps, per find family, as the gates of rounds 2 to 4 did per v1 class: the agreement of the two
    runs on the spans of the model with every span under the name of its family (the dates that code labels are equal in every run
    and are left out), and how many of the hidden sheet spans the first run found, with the same ends ("sheet_found") or as a span
    of the family that touches them ("sheet_touched").
    "classes" measures the kind step, per annotated class of label space v2 (kind_table):
    - "spans": the spans of the model in the first run with this class; "kind_agreement": the F1 between the two kind calls on the
      spans of the first run (the call of the run itself and the second call). Code types the dates, the amounts and a part of the
      places and the health terms, so a part of this agreement is by construction.
    - "n": the hidden sheet spans of the class that the first run found with the same ends and the name of their family. The sheet
      knows their class. "kind_recall": the share of them that the kind step gave this class. "kind_precision": of the found sheet
      spans that the kind step gave this class ("kind_given"), the share that have it on the sheet.
    A rate without a case is None. "closed_class_spans" counts the spans of the first run that the kind step gave a closed class
    (a code in a HEALTH span): wide_write.generate rejects such a document.
    """
    client = anthropic.Anthropic(max_retries=6)
    prompts = {"prompt_sha256": hashlib.sha256(SYSTEM.encode()).hexdigest(), "kind_prompt_sha": wide_kind_model.PROMPT_SHA}
    done = {row["id"]: row for row in map(json.loads, rows_path.read_text().splitlines())} if rows_path.exists() else {}
    other = sorted(doc_id for doc_id, row in done.items() if any(row[key] != value for key, value in prompts.items()))
    if other:
        raise ValueError(f"{rows_path} holds rows of another prompt ({', '.join(other[:5])}): remove the file or give another --out")
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    writing = threading.Lock()

    def run(doc: Doc) -> dict:
        if doc.id in done:
            return done[doc.id]
        given, hidden = gate_spans(doc)
        sheet = sheets[doc.id]
        by_code = code_marks(sheet, doc.text, given)[1]
        row = {"id": doc.id, "lang": doc.lang, **prompts, "text": doc.text, "given": [asdict(span) for span in given],
               "hidden": [asdict(span) for span in hidden], "code_dates": [asdict(span) for span in by_code], "runs": [], "usage": [],
               "kinds_again": None, "kinds_again_usage": None, "rejected": None}
        try:
            for _ in range(2):
                result = annotate(client, sheet, doc.text, given)
                row["runs"].append([asdict(span) for span in sorted(result.types)])
                row["usage"].append(result.usage)
            first = [Span(span["start"], span["end"], FAMILY[span["label"]]) for span in row["runs"][0]]
            again, used = kind_step(client, head_of(sheet), doc.text, taxonomy.DOCUMENT[sheet.document_type].layout, as_marks(given), first)
            row["kinds_again"], row["kinds_again_usage"] = [asdict(span) for span in sorted(again)], dict(used)
        except Rejected as problem:
            row["rejected"] = str(problem)
        with writing, rows_path.open("a") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(run, docs))
    compared = [row for row in rows if not row["rejected"]]
    usage, usage_again = Counter(), Counter()
    for row in compared:
        usage_again.update(row["kinds_again_usage"])
        for used in row["usage"]:
            usage.update(used)
    families = find_table(find_counts(compared))
    limit = taxonomy.PILOT_GATE["agreement_f1"]
    report = {
        "model": MODEL, **prompts,
        "documents": len(rows), "documents_by_language": dict(Counter(row["lang"] for row in rows)),
        "rejected": {row["id"]: row["rejected"] for row in rows if row["rejected"]},
        "gate_agreement_f1": limit,
        "families_below_gate": [name for name in FIND_CLASSES if families[name]["f1"] is not None and families[name]["f1"] < limit],
        "tokens_per_run": {key: round(usage[key] / (2 * len(compared)), 1) for key in (*USAGE_KEYS, "calls")} if compared else {},
        "tokens_of_the_second_kind_call": {key: round(usage_again[key] / len(compared), 1) for key in (*USAGE_KEYS, "calls")} if compared else {},
        "code_date_spans": sum(len(row["code_dates"]) for row in compared),
        "closed_class_spans": sum(span.label not in ANNOTATED for row in compared for span in model_spans(row, row["runs"][0])),
        "families": families,
        "classes": kind_table(kind_counts(compared)),
    }
    return report, rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    gate_parser = commands.add_parser("gate", help="run the pass twice on a sample; report the agreement of the find steps per family and the kind step per class")
    gate_parser.add_argument("--docs", type=Path, required=True, help="docs.jsonl of accepted documents of the wide generator; sheets.jsonl stands next to it")
    gate_parser.add_argument("--spans", type=int, required=True, help="spans of each annotated class that the sample must hold (30), where the set has them")
    gate_parser.add_argument("--out", type=Path, required=True, help="report file (.json); the rows with the spans go to <out>.spans.jsonl, one when "
                             "each document is done; a second run with the same --out goes on from that file")
    gate_parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    docs = {doc.id: doc for doc in read_jsonl(args.docs)}
    sheets = {sheet.id: sheet for sheet in read_sheets(args.docs.with_name("sheets.jsonl"))}
    sample = sample_by_class({doc_id: to_decide(doc, sheets[doc_id]) for doc_id, doc in docs.items()}, args.spans, random.Random(0))
    report, _ = gate([docs[doc_id] for doc_id in sample], sheets, args.workers, args.out.with_suffix(".spans.jsonl"))
    args.out.write_text(json.dumps({"docs": str(args.docs), **report}, indent=2, ensure_ascii=False))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
