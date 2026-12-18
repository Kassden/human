# HUMAN

HUMAN helps Codex build useful work from existing human writing, artifacts and
methods. Start with a good original, understand what makes it work, and adapt it
to the task.

Use it to write an email from correspondence you like, explain a model using a
clear technical reference, or apply a proven method to new work. For writing,
HUMAN covers the choice of content, the order of ideas, paragraph flow and sentence
structure.

## Install

Clone this repository into your personal Codex skills folder:

```sh
mkdir -p ~/.agents/skills
git clone https://github.com/Kassden/human.git ~/.agents/skills/human
```

Mention `$human` in your next Codex prompt. If it does not appear in the skill
selector, restart Codex. See the [Codex skills guide](https://learn.chatgpt.com/docs/build-skills)
for project-level installation and other supported locations.

## Try it

Give HUMAN the task, the audience and any originals you want it to use:

```text
$human Rewrite this customer email using the attached correspondence as a reference.
Keep the agreed terms and ask for the two missing schedules.
```

```text
$human Explain these model assumptions for a customer. Cover every input and show
where the numbers came from.
```

```text
$human me Write a short follow-up in my usual business-email style.
```

HUMAN looks for relevant examples, checks their fit and produces the requested
work. General mode allows new wording and reasoning where the task needs them.

## Choose a mode

Select a mode in your prompt:

| Prompt | Use it for |
| --- | --- |
| `$human <task>` | Source, select, adapt or extend useful existing work. |
| `$human adapt <task>` | Edit existing passages and keep a record of meaningful changes. |
| `$human strict <task>` | Assemble eligible original sentences or passages literally. |
| `$human me <task>` | Write using your originals, preferences and audience-appropriate voice. |
| `$human me strict <task>` | Assemble literal passages from your eligible originals. |
| `$human me build <sources>` | Build private examples and profiles from supplied writing. |
| `$human collect <brief>` | Find and inspect suitable originals. |
| `$human verify <artifact>` | Check sources, changes and the delivered result. |

Strict mode keeps each selected unit exact. It preserves spelling and punctuation
and requires suitable sources for greetings, transitions and other copy. General
strict can draw on eligible authors beyond your own writing. Add `me` to restrict
the source pool to your originals.

## Writing that fits the task

HUMAN starts with the reader's purpose and chooses content to serve it. A useful
original may provide a whole approach, a passage or a method. The agent then reads
the finished piece for meaning, flow and unnecessary material.

Facts and evidence limits should be stated directly. Outstanding checks become
concrete work in a plan. Documents keep their operative terms, useful warnings
and material assumptions; routine comments about the agent's diligence stay in
the work record. [Writing guidance](references/writing.md) covers these choices.

## Your writing stays outside the repository

Personal emails, conversation snapshots and profiles belong in a separate store,
usually `~/.local/share/human`. The helpers reject private-data writes into the
installed skill folder. Keep that store out of Git.

The scripts run locally. Material supplied to an agent enters that agent's
processing context. Email and conversation imports retain attribution and source
locations; inspect authorship evidence before treating a passage as eligible for
strict reuse. [Personal writing](references/me.md) explains profiles and imports.

## Optional helpers

For third-party communication, HUMAN keeps internal engineering and process notes
in the work record. A separate outgoing check reviews what the recipient needs,
retains necessary disclosures and binds the review to the exact message and
attachment bytes. Edits require a fresh review. The optional hook checks configured
send calls before execution. See [outgoing communication](references/outbound.md)
for setup, supported paths, review examples and user controls.

The bundled scripts use Python 3.11 or later on macOS or Linux. Each exposes its
arguments through `--help`:

```sh
python3 scripts/human.py --help
python3 scripts/human_import.py --help
python3 scripts/human_document.py --help
```

| Script | What it does |
| --- | --- |
| `human.py` | Inspect a private source store, select exact units, assemble text, replay source checks and build profiles. |
| `human_import.py` | Import bounded normalized email records or structured Codex user messages. |
| `human_document.py` | Extract final text and check required topics against exact spans in the delivered artifact. |
| `human_outbound.py` | Scan third-party content, record contextual review, check freshness and install a scoped send hook. |

PDF readback uses Poppler's `pdftotext`. DOCX extraction uses the Python standard
library. Mechanical checks cover copying, source freshness and document coverage;
meaning, factual support and reader usefulness need a separate review.

## Check the installation

From the cloned repository, run:

```sh
python3 -m unittest discover -s tests -v
```

Install `pdftotext` to include the PDF readback test. GitHub Actions runs the suite
with Poppler on Python 3.11 and 3.14.

## Guides

- [Sources and adaptations](references/sources.md): choose originals and keep facts linked to their evidence.
- [Strict assembly](references/strict.md): literal wording, eligibility and source anchors.
- [Explicit adaptation](references/adapt.md): retain the original and record substantive edits.
- [Personal writing](references/me.md): build and use private examples for the right audience.
- [Complete documents](references/documents.md): preserve required topics and inspect the final artifact.
- [Megaskill and THINK](references/integration.md): combine sourcing with reasoning and execution workflows.

The skill's entrypoint is [SKILL.md](SKILL.md). Evaluation scenarios live in
[evals/evals.json](evals/evals.json).
