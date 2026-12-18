# Third-party communication

Apply this guidance to emails, messages, proposals, quotations, reports, published
documents and attachments intended for third parties. Begin with the recipient's
task. A supplier pricing request needs the specification, quantity, price question
and delivery requirements. Internal engineering calculations stay with engineering.

Keep internal checks, approval status, unresolved internal decisions and commentary
about the agent's work in internal notes. Retain a qualification when the user
requests it, disclosure is required, or the recipient needs it to act or decide
accurately. Record the reason and evidence in the review. Preserve operative terms,
material assumptions and safety instructions. Resolve anything preventing accurate
communication before sending. Removing a sentence must not create a false assurance.

For the cable example, request the quoted 10 mm² cable and its quantity/delivery.
Record the fresh voltage-drop calculation for approximately 300 m runs internally.
If the supplier is explicitly commissioned to review voltage drop, make that a
clear requested engineering deliverable. Do not silently change the supplier's role.

## Review the actual outgoing content

Save the exact tool arguments as JSON outside the installed skill repository. Keep
the source user request and engineering notes separately. Inspect every recipient,
subject, MIME body/alternative, quoted passage, attachment and material commitment.
Use a separate reviewer for substantial or consequential correspondence. The
reviewer must read the complete content even if no phrases are flagged.

```sh
python3 scripts/human_outbound.py scan --tool mcp__codex_apps__gmail_send_email --input /absolute/private/outgoing.json > /absolute/private/scan.json
```

The scan returns a `fingerprint`, lexical `findings`, binary/encoded `manual_review`
locations and `incomplete` coverage. Findings are investigation candidates. Review
each in context. Phrase absence cannot establish that the message is appropriate.
Scans contain outgoing content; keep them private and outside Git.

Create a review JSON with these fields, using the actual fingerprint and reviewer:

```json
{
  "version": 1,
  "fingerprint": "COPY_FROM_CURRENT_SCAN",
  "reviewer": "ACTUAL_REVIEWER_REFERENCE",
  "request": "The user's actual communication request and recipient purpose",
  "verdict": "pass",
  "rationale": "Specific assessment of this complete outgoing communication",
  "checks": {
    "recipient_relevance": true,
    "internal_notes_separated": true,
    "material_disclosures_preserved": true,
    "facts_and_commitments_supported": true,
    "complete_content_reviewed": true
  },
  "dispositions": [],
  "manual_review": []
}
```

Do not fill a passing template mechanically. Every retained finding needs one
`dispositions` entry with its exact `id`, a `reason` of `user_requested`,
`required_disclosure`, `recipient_action` or `false_positive`, and concrete `evidence`.
Remove inappropriate material, keep required internal follow-up in the work record,
rescan and review the revised message. Each binary/encoded location needs a
`manual_review` entry with exact `location` and actual readback `evidence`, such as
the rendered attachment pages inspected. Byte hashes alone do not inspect a PDF.

```sh
python3 scripts/human_outbound.py record-review --tool mcp__codex_apps__gmail_send_email --input /absolute/private/outgoing.json --review /absolute/private/review.json
python3 scripts/human_outbound.py check --tool mcp__codex_apps__gmail_send_email --input /absolute/private/outgoing.json
```

Receipts normally expire after one hour (`--ttl` permits 1–86400 seconds). The full
JSON arguments and local attachment paths/bytes are fingerprinted. Recipients,
subject, body, attachment edits and helper/policy revision changes invalidate review.
Relative attachments use `--cwd`; it must match the eventual tool-event cwd.
These local records attest a review; they cannot authenticate reviewer identity,
prove semantic correctness, or authorize sending. Do not claim otherwise.

## Install the scoped hook

```sh
python3 scripts/human_outbound.py install-hook
```

The installer merges a separate HUMAN `PreToolUse` entry into `~/.codex/hooks.json`,
keeps the existing hooks and writes a timestamped backup. It does not enable
disabled hooks or alter trust. Follow the host's hook trust/reload procedure and
inspect a genuine native event before claiming live coverage. Official protocol:
[Codex hooks](https://learn.chatgpt.com/docs/hooks), checked 2026-12-18.

Default tools are `mcp__codex_apps__gmail_send_email` and
`mcp__codex_apps__gmail_send_draft`. Exact configured sends require a current review.
The hook returns no permission override on success. Missing/stale reviews deny
only that call with a repair instruction. Correct, review and retry; no Stop retry,
role ceiling, session lock or persistent pause is created.

Saved drafts are remote and mutable; a draft ID cannot bind their current content.
Read back the saved draft and prepare an explicit full-content `send_email` call
for review. Automatic `reply_message_id` quotations also add unseen content: include
inspected quoted text explicitly in the full outgoing payload. Preserve the user's
intended recipients, threading requirements and content; if the available tool
cannot preserve a requirement, report that specific integration gap before sending.

Configure another exact tool with `install-hook --tool EXACT_TOOL` only after
inspecting its schema. The generic checker fingerprints JSON arguments and local
`attachment_files`; server-added content and other remote references require a
dedicated adapter. Browser sends, shell mailers, functions wrappers, tool aliases,
other publishers and remote mutations are uncovered unless the host presents the
configured inner tool event and the adapter has complete content. Do not claim
universal interception. No real message is sent by these helpers or their tests.

User control: remove the entry whose `statusMessage` is `HUMAN outbound review`
to disable this integration, retaining other hook entries. The agent must not
disable it itself to get an unreviewed send through. Native hook failures/timeouts
can be host-dependent; this is a quality check, not an adversarial security boundary.
