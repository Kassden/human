# Complete documents from human sources

Use for substantial explanations, reports and rewrites. A short email usually needs
only a brief purpose/ask check; do not force a JSON workflow onto every answer.
Apply writing.md to the content and composition before polishing individual words.

## Fix coverage before wording

Derive a required-content checklist from the user's brief and actual input artifact,
before choosing excerpts. Record scope, intended reader and facts/explanations the
reader must understand. Preserve it across revisions. In an assumptions guide this
includes material assumptions and calculation/timing rules, not only quotations
available in conversation. A later version must not lose coverage merely to be
shorter, more literal or easier to verify. User-authorized removals are explicit.

For each required item retain factual input/value/unit/source, intended meaning,
borrowed wording/source or declared adaptation, final output location and unresolved
gaps. Data evidence and prose evidence are separate. Strict does not permit editing
numbers inside a borrowed sentence. A technical document may need separately sourced
data tables and adapted explanations: label those operations honestly and respect
the actual requested wording policy. There is no "numbers exemption" for invented
strict prose. Never preserve an obsolete statement just to retain literal wording.

## Select prose that works for the reader

Prefer readable human originals that actually explain the subject. The source may
be a supplied document, expert manual, author-attributed publication or the user's
own suitable writing. Check author/origin evidence and applicable reuse limits.
General strict is not restricted to owner chat. When one pool is insufficient,
search appropriate accessible alternatives before claiming no source exists.

Inspect the assembled document as a new whole. Resolve antecedents, contradictions,
ordering, stale context, unexplained abbreviations and missing explanations by
selecting better originals, or by documented edits in adapt/general modes. Copied
instructions such as "double these numbers" do not explain which numbers or what
the current model does. Do not imitate spelling mistakes to prove human origin.

Give the reader decision-relevant content. Keep production-process assurances,
repeated source-category labels and source housekeeping in audit material unless
they help that reader. Preserve uncertainty that affects interpretation; removing
filler is not permission to hide assumptions, qualifications or attribution.

## Inspect the delivered artifact

Read back the actual final file. For PDF/DOCX, extract its text and inspect rendered
pages. Compare required coverage, sourced passages, data and adaptations to this
result, not only to a builder's arrays. Layout checks and exact copying are separate
from meaning and completeness. An agent-generated originals.json cannot certify
provenance without replay to independently retained actual sources.

For a substantial document, scripts/human_document.py checks an independently
maintained requirements list against exact final-text spans. `--help` describes
the schema. It fails missing/explicitly gapped items and altered output spans.
Its pass means mechanical coverage evidence exists; it does not establish that the
passage explains the topic. Review each mapping for meaning and audience fit.

Requirements schema (freeze it before selecting prose):
`{"version":1,"requirements":[{"id":"capacity","description":"Explain the capacity assumption","required":true}]}`.
Coverage schema:
`{"version":1,"requirements_sha256":"HASH_OF_REQUIREMENTS_FILE","output_sha256":"HASH_OF_FINAL_TEXT","items":[{"id":"capacity","status":"covered","start":0,"end":28,"quote":"Exact text at those offsets."}]}`.
Use real offsets and hashes; these are schema illustrations, not passing fixtures.
A gap item instead uses `{"id":"capacity","status":"gap","reason":"Specific missing explanation"}`.
Optional items are declared in the original requirements, not dropped in the mapping.

Run `python3 scripts/human_document.py extract --artifact final.pdf --output final.txt`
then `python3 scripts/human_document.py check --requirements requirements.json --mapping coverage.json --text final.txt --artifact final.pdf`.
For native readback include `"artifact":{"path":"/absolute/final.pdf","sha256":"PDF_HASH"}`
in the mapping. The checker reruns the canonical extractor and compares the actual
file's text; a builder-produced substitute does not qualify. PDF needs Poppler's
pdftotext; DOCX uses the Python standard library. Other native formats require their
own domain checks, not an invented claim of support. Keep these private sidecars
outside the portable skill repo.
DOCX with hidden-text styling, tracked changes or unsupported embedded text is
rejected: render/export the final document to PDF and check that delivered PDF.
Even ordinary text extraction is not a visibility or layout certificate; inspect
rendered pages separately. White-on-white or clipped text cannot count as useful
reader coverage merely because a parser finds it.

## Honest completion

Missing material content fails document completion even if every selected word is
literal. Continue bounded sourcing or other independent work. If a genuine source
gap remains, tell the requester exactly what is missing in a short delivery note
outside recipient copy. Keep the machine partial/incomplete verdict in task evidence;
do not turn it into a stock "draft/not final" paragraph. State a consequential status
when the reader actually needs it. A hidden coverage_gaps.json is insufficient
disclosure. Do not rename a quotation
appendix as a complete assumptions guide. Do not invent glue to claim a strict pass.

Success requires all three: qualified origins/transformations, retained material
coverage, and a coherent useful final artifact. No script, model reviewer or
checklist alone is a certificate of semantic quality or real-world truth.
