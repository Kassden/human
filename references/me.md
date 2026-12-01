# HUMAN me

Use the user's originals, expressed judgments and audience-appropriate voice.
This is author-specific sourcing and adaptation, not a single personality filter.
Professional email, investor email, technical discussion and informal chat can
have different vocabulary, cadence, greetings and directness. Match language and
relationship; do not copy frustration, typos or casual slang into customer copy
unless the actual task calls for it. Do not turn observed habits into universal rules.

## Locate or build the private profile

Default store: `~/.local/share/human`, or the task's explicit `--store`. If present,
read its `me.json` identity/source/profile registry; resolve the target author and
relevant profile paths from there, not a hardcoded identity in this skill. Check
profile/source freshness and coverage. Without an existing profile, inspect relevant
supplied writing and accessible originals and build a bounded seed. Ask only for
material missing access/identity that cannot be established from available sources.

`scripts/human_import.py --help` documents bounded `emails` and `conversation`
imports. Email import accepts the existing normalized record schema, an explicit
author ID and sender aliases, not display-name guessing. It imports current-message
text as `attributed` because sent mail does not prove unaided human writing. Quoted,
forwarded, automated, incomplete or ambiguous records are excluded conservatively.
Inspect actual bodies before treating examples as personal evidence. Connector
reads can be exported with their native IDs/coverage into that schema; this helper
does not authenticate Gmail or run a background collector.

Conversation import reads native structured Codex user messages and excludes skill,
hook/environment packets, assistant/tool/system/developer content, quoted/pasted
material and ambiguous multiline blocks. Imported candidates remain attributed;
only specifically inspected user-written originals can be re-added as `human`
with an origin explanation. Role alone is not human-origin proof. Retain parent
file/hash/message locator for derived snippets; compaction and duplicate representations
must not inflate independent example counts.

An active rollout is copied into a private immutable completed-record snapshot
before ingestion. Later conversation appends are outside that snapshot's coverage;
they do not invalidate already captured examples. Reimport explicitly to expand
coverage. A normalized email archive is an existing dated source, not a live inbox.

Profiles are private retrieval/example records, not model fine-tuning. Build
register-specific profiles with `human.py profile --author ID --register email`
or `chat`, optionally `--include-attributed` when assistance-unknown examples are
useful for style. That flag never makes them strict-eligible. State which evidence
is confirmed, attributed or mixed. Rebuild after source changes or forget; do not
use a stale cached profile as an independent original.

For a task, retrieve examples matching audience, purpose and register; inspect them
alongside explicit user corrections. General me permits new phrasing grounded in
those examples and current facts. Preserve tighter task-specific wording constraints.
Me strict permits only literal eligible originals from that author. A profile's
style description is not a source sentence and cannot satisfy me strict.

Keep required coverage and reader usefulness when applying the personal voice.
If an author-restricted corpus lacks suitable explanations, expose the source gap;
do not replace a requested guide with context-dependent chat quotations. General
strict has no me restriction. Explicit adapt or ordinary me can make documented
changes, but an explicit me strict task cannot be silently relaxed.

## Evaluate and maintain

Keep source-linked positive examples, exceptions and observed statistics separate
from explicit user preferences. A simple count or sentence-length statistic is not
proof of voice. Compare held-out briefs with/without matched personal examples,
keeping facts, source access, transformation policy and model conditions constant.
Hide condition labels where practical; score recognizable voice separately from
general preference and usefulness. Do not train and evaluate on the same thread
or duplicate message. User feedback determines their preference; an independent
agent can identify mismatches but cannot substitute for that judgment.

Record a small source/change note outside the deliverable. Keep raw mail/chat,
profile examples and real task evidence out of Git; the portable skill contains
only generic instructions and clearly labelled synthetic tests. `forget` removes
retrieval entries and cached profiles and blocks implicit reimport; it reports
retained source snapshots, parent files and profile exports. It is not complete
erasure of raw imports, originals, backups, external exports or global memories.
Inspect its report and handle those separately when needed. No automatic memory
writes, sending or mailbox draft creation.
