# Why a fixed path and not an agent

An agent chooses its next step; here the path is fixed in advance. For a document a
public authority might act on, the path must be inspectable before it runs and
explainable after, and an agent that can skip verification because it judged its draft
good enough has exactly the autonomy this tool should not have.

```
retrieve --> draft --> verify --> human approves --> approved.md
   |
   `--> refuse (nothing retrieved, no model called)
```

`POST /api/draft` and the Streamlit draft tab both follow it. They retrieve passages
(`rag.search`), ask the model for one draft (`rag.complete_with_provider`), check it
offline (`rag.verify`) and show the checks and the model's name beside the text. No tool
loop and no redraft: a weak draft arrives flagged, because resending the same prompt is a
re-roll, not a correction.

The only step with a consequence outside the system is a separate human action
("Approve for the brief", or `POST /api/approve`). It re-verifies the text it is given and
is the only writer of `data/processed/approved.md`. Blank text and a citation outside the
passages are refused. The verdict stamped next to the text says its numbers were checked
against the sources the client sent, because the server does not keep the draft's
passages. An edited draft is used as it is and never sent back to the model, which would
hand the last word to the machine.

The table is cut to `rag.PROMPT_CHAR_BUDGET` and to one return period before it is sent.
The extents are nested, so rows from two periods cannot be read together, and past the
budget Groq answers 413 and the Ollama fallback drops the start of the prompt without
saying so.

## Verification is not a model call

`rag.verify` runs offline in Python: citation markers in range, lexical grounding, every
number found in a passage or the table (`unsupported_numbers`; a percentage with decimals
may be a rounded table share), a citation on every claim sentence (`uncited_sentences`).
A model grading its own output is a second opinion from the same source. These checks look
at form, not meaning: they miss a flipped negation, a claim that says the opposite of the
passage it cites (a real draft did, see [decisions.md](decisions.md), 2026-12-26), a claim
cited to the wrong passage and a true figure on the wrong region, which is why the gate
shows the passages, not only the scores.

## Idempotency in `src/fetch.py`

`fetch_all()` run twice must not download twice. `_fetch_one` returns the hash and the
write date of a non-empty file that passes the same body check as a fresh download
(`why_not_a_document_on_disk`); one that fails is moved aside as `<name>.rejected` and
refetched. Entries must point at files, not directories: a directory listing is valid HTML
above the minimum size and would be stored as the data, a silent permanent success, so
`expand()` turns an entry's `files:` list into one job per file.
