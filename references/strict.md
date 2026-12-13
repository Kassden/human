# Literal strict mode

Strict is optional and concerns literal wording reuse. It does not make a sourced
claim true or a collage suitable. It applies to text assembly; for a non-text strict
request clarify the intended reuse constraint if it is not inferable. Do not pretend
sentence verification proves geometry, code behavior or artifact equivalence.

Strict limits changes to wording; it does not waive the task's required coverage,
accuracy or usefulness. Read documents.md for reports/explanations. Inventory the
required topics from the brief and factual sources before selecting quotations.
Do not drop a model input or explanation because no convenient sentence is found.
Search further within a reasonable boundary, then identify any missing item in a delivery note to the requester, separate from the
recipient's copy. Keep the partial/incomplete machine verdict in task evidence;
avoid stock status disclaimers. A hidden sidecar does not make omissions visible. Never mark the requested document complete merely
because all selected quotations copied correctly.

General strict can use eligible human authors other than the user. Search readable
professional originals where chat fragments cannot stand on their own. Me strict
alone adds the target-author restriction. Do not solve poor prose by preserving
conversation shorthand that requires missing context. A copied sentence must still
convey the intended meaning and fit its neighbors. Choose another complete passage
when antecedents, chronology or assumptions are wrong; do not add invented glue.

Select complete existing sentences, paragraphs or coherent whole originals from
inspected, eligible human sources. Reordering and layout spacing are allowed.
No newly written transitions, spelling/punctuation fixes, translations, name/number
substitutions, paraphrases or generated subject/greeting/signature. Each emitted
unit is exact source text. A subject or non-sentence greeting may be an explicitly
identified original unit, not a loophole for constructing new sentences from words.

Qualify sources before assembling: `human` origin means the agent has recorded
specific evidence such as supplied original human writing or author confirmation.
A From header or user-role wrapper alone does not establish unaided authorship.
`attributed`, `unknown` and `ai` do not pass helper strict eligibility. Check mixed
passages individually, exclude quoted/forwarded/assistant-authored content, and
record ambiguity. Caller-supplied evidence remains an assertion to inspect.

For **me strict**, every selected unit must also belong to the resolved target
author. A colleague's copy may suit a general task but does not become your voice.
Never infer the target solely from someone named in a quoted email.

## Actual helper workflow

Run paths relative to this skill, with a private store:

```sh
python3 scripts/human.py --store /private/store add --file original.txt --author author-id --origin human --evidence 'Specific origin evidence' --register email --uri source-locator
python3 scripts/human.py --store /private/store list
python3 scripts/human.py --store /private/store units --source SOURCE_ID
python3 scripts/human.py --store /private/store assemble --selection selection.json --output /private/output.txt --author author-id
python3 scripts/human.py --store /private/store verify --output /private/output.txt
```

`selection.json` is a list of objects with `source_id` and an optional `unit_id`
returned by `units`; without unit_id it selects the whole original. Do not guess
IDs or edit the source snapshot to manufacture a matching sentence. Omit `--author`
for general strict; supply it for me strict. The output's `.human.json` sidecar
retains mappings for verification. Keep both outside the portable repository.

For derived excerpts, record the actual original snapshot hash and an exact text,
JSON or JSONL anchor. `verify --require-anchors` additionally requires those anchors
for every selected source. A compiled list labelled "originals" is not a substitute
for replay to the real source. Old unanchored files can still receive a mechanical
copy check, not qualified original-source verification. Run the document coverage
check separately against text extracted from the final PDF/DOCX, not only the build
script's selection list. Neither helper can certify the author's identity or whether
a passage explains the required topic; perform that substantive review.

A helper pass establishes exact mapping against recorded originals and labels,
not author identity, real-world facts, reuse rights or coherence. Inspect those
separately. If sources lack a suitable opening/ask/statement, search further within
a useful bound or provide the usable sourced units plus the precise remaining gap.
Do not pad the strict deliverable with explanatory generated prose; put any status
or provenance note outside the deliverable. Changing mode requires actual user
scope, not a retry budget or invented approval mechanism.
