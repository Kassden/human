# Literal strict mode

Strict is optional and concerns literal wording reuse. It does not make a sourced
claim true or a collage suitable. It applies to text assembly; for a non-text strict
request clarify the intended reuse constraint if it is not inferable. Do not pretend
sentence verification proves geometry, code behavior or artifact equivalence.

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
author. Tiffany's copy may suit a general task but does not become Gabriel's voice.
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

A helper pass establishes exact mapping against recorded originals and labels,
not author identity, real-world facts, reuse rights or coherence. Inspect those
separately. If sources lack a suitable opening/ask/statement, search further within
a useful bound or provide the usable sourced units plus the precise remaining gap.
Do not pad the strict deliverable with explanatory generated prose; put any status
or provenance note outside the deliverable. Changing mode requires actual user
scope, not a retry budget or invented approval mechanism.
