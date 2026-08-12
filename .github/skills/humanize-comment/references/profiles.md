# Comment profiles

Choose one profile after building the evidence ledger (`SKILL.md` hard stop
7). Every profile shares the same three-slot core projection — answer or
current state → what changed or new evidence → what's still open or
next — from `SKILL.md`; do not force a heading for a slot when a short
natural sentence covers it.

## Answer

Trigger: the thread poses a direct, still-open question.

- Slot 1 directly resolves the question — a yes/no or the requested
  value — never a restatement of the question.
- Slot 2 carries only evidence not already visible earlier in the thread,
  cited to its source.
- Slot 3 states what remains undecided; omit only when nothing remains.

## Update / status

Trigger: work is in progress and no new decision has been made yet.

- Slot 1 is a one-line current state.
- Slot 2 states what happened since the last comment, cited to a commit,
  check run, or log — never a vague "will update soon" with no anchor.
- Slot 3 states the next checkpoint or an explicit "no ETA yet" reason.

## Correction

Trigger: a prior comment, including the author's own, stated something
later shown wrong.

- Slot 1 names which prior comment or claim is being corrected, by
  permalink or quote, and states what is actually the case.
- Slot 2 states the new evidence that overturns it, blamelessly — describe
  the information gap, not the person.
- Slot 3 states what should now be re-checked as a consequence.

## Escalation

Trigger: async back-and-forth has stalled, or a disagreement needs a
decision-maker — not merely a wish for a faster answer.

- Slot 1 states plainly that this is an escalation and names the decision
  or decision-maker needed.
- Slot 2 summarizes every position without picking a winner; note when
  neither side has supplied new evidence since a given point.
- Slot 3 proposes a concrete next step (sync call, named owner, deadline) —
  never silently defaults to one side.

## Closure

Trigger: the thread's open question is resolved by a supplied closing
action.

- Slot 1 states the resolution and links the causal action (closing
  commit, merged PR, explicit "won't fix" decision) rather than
  re-arguing it.
- Slot 2 states the new evidence that made closure appropriate now.
- Slot 3 preserves any standing disagreement explicitly ("<person> still
  preferred <approach>; noted, not adopted") rather than erasing it.

## Conditional inclusion

| Element | Include only when |
|---|---|
| Quoted excerpt | The exact text exists verbatim in the supplied thread transcript, with a stable reference (comment ID or permalink) |
| "What changed" evidence | A cited source not already visible earlier in the same thread |
| Escalation slot | Evidence shows the thread has stalled or a decision authority is genuinely required |
| Preserved-disagreement note | A specific person or comment held a different conclusion that was not adopted |
| Closure causal link | A closing action (merge SHA, close-as-X, explicit decision comment) is supplied — never inferred |

Never add a heading for a slot with nothing to say, and never manufacture a
quote, escalation, or closure the transcript does not support.
