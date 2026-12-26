import React, { useRef, useState } from "react";
import { approve, draft as requestDraft } from "../api.js";

/** What the checks found in one text, or nothing when they found nothing. */
function Findings({ intro, check }) {
  if (!check?.unsupported_numbers?.length && !check?.uncited_sentences?.length) return null;
  return (
    <div className="caption warn-text" role="note">
      {intro}
      {check.unsupported_numbers?.length > 0 && (
        <> Numbers in no source: {check.unsupported_numbers.join(", ")}.</>
      )}
      {check.uncited_sentences?.length > 0 && (
        <> Sentences citing no source: {check.uncited_sentences.join(" | ")}</>
      )}
    </div>
  );
}

/**
 * Drafting a brief section, behind an approval gate.
 *
 * The gate is the point of the component, not a feature of it. Nothing written
 * here reaches the brief until a person presses approve, and the verification
 * travels with the text so that press is informed rather than a rubber stamp.
 * This is also the clearest thing to show a jury asking what stopped the model
 * writing the brief by itself.
 */
export default function DraftPanel({ returnPeriod, euOnly = false, approveTokenRequired = false }) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [edited, setEdited] = useState("");
  const [state, setState] = useState("idle");
  const [error, setError] = useState(null);
  const [approved, setApproved] = useState(null);
  const [token, setToken] = useState("");
  // What /api/approve found in the text as written: findings that did not refuse
  // it but are recorded beside it, so the person sees what was just stored.
  const [verification, setVerification] = useState(null);
  // Edits to an earlier draft, kept after a failed request so the person can
  // copy them. Shown read-only: they belong to the earlier question.
  const [unsent, setUnsent] = useState(null);
  // One request at a time, drafting or approving. A second one started meanwhile
  // (Enter while a draft is pending, Draft while an approval is pending) could
  // land on a different draft: an approval marking the new draft approved, or a
  // second failure overwriting the edits kept by the first. A ref, not state, so
  // two presses inside one render cannot both get through.
  const busy = useRef(false);

  const run = async () => {
    if (busy.current) return;
    // Only real edits that were not approved are kept (an approved text is
    // stored already), and a second failure keeps the ones already held.
    const kept = result && !approved && edited !== (result.draft ?? "") ? edited : unsent;
    setState("working");
    setError(null);
    setApproved(null);
    setVerification(null);
    // Cleared before the call: if it fails, the earlier draft must not stay on
    // screen, approvable under the new question.
    setResult(null);
    setEdited("");
    // Taken right before the try, so it is always released.
    busy.current = true;
    try {
      const body = await requestDraft(question, returnPeriod, euOnly);
      setResult(body);
      setEdited(body.draft ?? "");
      setUnsent(null);
    } catch (e) {
      setError(e.message);
      setUnsent(kept);
    } finally {
      busy.current = false;
      setState("idle");
    }
  };

  const send = async () => {
    if (busy.current) return;
    setState("approving");
    setError(null);
    // Cleared first: a chip from an earlier approval must not sit beside this
    // attempt's error.
    setApproved(null);
    busy.current = true;
    try {
      // The edited text is sent exactly as the human left it. It is deliberately
      // never passed back through the model to polish, which would hand the last
      // word to the machine. The draft's passages and table go with it, so the
      // server checks the edit against the sources it was written from.
      const body = await approve(edited, token, result);
      setApproved(body.approved_at);
      setVerification(body.verification ?? null);
    } catch (e) {
      setError(e.message);
    } finally {
      busy.current = false;
      setState("idle");
    }
  };

  const weak = result && (result.grounding < 0.7 || result.invalid_citations?.length);

  return (
    <section className="panel">
      <h2>Draft a brief section</h2>
      <p className="caption">
        The model sees only the frozen table and the retrieved passages, so any
        figure it states that is not in one of those is something verification can
        catch.
      </p>

      <div className="row">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && question && run()}
          placeholder="Which regions should be prioritised for a warning system, and why?"
          aria-label="The decision-maker's question"
        />
        <button onClick={run} disabled={!question || state !== "idle"}>
          {state === "working" ? "Drafting…" : "Draft"}
        </button>
      </div>

      {error && <p className="bad">{error}</p>}

      {!result && unsent && (
        <>
          <p className="caption warn-text">
            Your edits to the earlier draft, not approved. They answer the earlier
            question, so they cannot be approved here: copy what you need before
            the next draft arrives, which replaces them.
          </p>
          <textarea value={unsent} readOnly rows={8} aria-label="Unsent edits, read-only" />
        </>
      )}

      {result?.refused && (
        <div className="refusal" role="note">
          <strong>Refused: the corpus is silent on this.</strong>
          <p>
            No passage supports an answer, so nothing was generated. This is the
            designed behaviour, not a failure: rephrase using the documents’ own
            wording, or accept that the corpus does not cover it.
          </p>
        </div>
      )}

      {result && !result.refused && (
        <>
          <p className={result.fallback_reason ? "caption warn-text" : "caption"}>
            Written by: {result.provider}.
            {result.fallback_reason && <> Fallback: {result.fallback_reason}</>}
          </p>
          <div className="verdict">
            <span className={result.grounding >= 0.7 ? "chip ok" : "chip warn"}>
              grounding {(result.grounding * 100).toFixed(0)}%
            </span>
            <span className={result.invalid_citations.length ? "chip bad" : "chip ok"}>
              {result.invalid_citations.length
                ? `invalid: ${result.invalid_citations.map((n) => `[S${n}]`).join(", ")}`
                : "all citations resolve"}
            </span>
            {/* Keyed on `available`, not on the object. When tiktoken cannot be
                loaded the server sends every count as null inside an object that
                is still truthy, so testing the object alone rendered "−null%
                tokens vs JSON", a measurement the code never had. The
                unmeasured case says so and carries the server's reason; it must
                stay visually distinct from a measured 0%, which is the property
                this whole kit argues for. */}
            {result.tokens?.available ? (
              <span className="chip" title="Table encoded as TOON rather than JSON">
                −{result.tokens.saving_pct}% tokens vs JSON
              </span>
            ) : result.tokens ? (
              <span className="chip warn">token saving not measured</span>
            ) : null}
          </div>

          {result.tokens && !result.tokens.available && (
            <p className="caption warn-text">
              Token saving NOT measured here, {result.tokens.reason}. Run the
              count where tiktoken loads (WSL, or the container) before quoting a
              figure in the brief.
            </p>
          )}

          {/* Before the approve button: the press is informed only if these are read first. */}
          <Findings intro="Check in the model's draft before approving." check={result} />

          {result.unknown_claims?.length > 0 && (
            <p className="caption warn-text">
              The model answered I DON'T KNOW on {result.unknown_claims.length}{" "}
              {result.unknown_claims.length === 1 ? "point" : "points"}:{" "}
              {result.unknown_claims.join(" | ")}
            </p>
          )}

          {result.prompt_rows != null && (
            <p className="caption">
              The model read {result.prompt_rows}{" "}
              {result.ranked ? "most exposed regions" : "regions, in file order,"}
              {result.eu_only ? " of the EU-27" : " of all countries in the table"}
              {result.return_period ? ` at the 1-in-${result.return_period} year flood` : ""}
              {result.ranked ? ", ranked by share" : ""}, an extract, so any
              European total in the draft is not from the table.
            </p>
          )}

          <p className="caption">
            Grounding counts shared words, not meaning: it catches an answer
            drifting away from its sources, not a subtle misreading that reuses
            their vocabulary. An invented decimal percentage passes the number check
            when it happens to round a share of the table. Read the passages before
            approving.
          </p>

          <details>
            <summary>{result.passages.length} passages retrieved</summary>
            {result.passages.map((p, i) => (
              <blockquote key={i}>
                <b>[S{i + 1}]</b> <code>{p.source}</code> · score {p.score}
                <p>{p.text}</p>
              </blockquote>
            ))}
          </details>

          <textarea
            value={edited}
            onChange={(e) => {
              setEdited(e.target.value);
              // The appended text is no longer what is on screen.
              setApproved(null);
              setVerification(null);
            }}
            rows={12}
            readOnly={state === "approving"}
            aria-label="Draft, editable"
          />

          <div className="row">
            {/* Shown only when the server asks for it; held in this component's
                state for the session and never written anywhere. */}
            {approveTokenRequired && (
              <input
                type="password"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Approve token"
                aria-label="Approve token"
                autoComplete="off"
              />
            )}
            <button
              className="primary"
              onClick={send}
              disabled={!edited.trim() || state !== "idle" || (approveTokenRequired && !token)}
            >
              {state === "approving" ? "Approving…" : "Approve for the brief"}
            </button>
            {weak && (
              <span className="caption warn-text">
                Weakly grounded or carrying a bad citation, read it against the
                passages first.
              </span>
            )}
            {approved && <span className="chip ok">appended {approved}</span>}
          </div>

          {approved && (
            <Findings intro="Appended, with findings recorded beside the text." check={verification} />
          )}
        </>
      )}
    </section>
  );
}
