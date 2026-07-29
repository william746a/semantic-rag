# Prompt Stylistics Specification (PSS)

**Version:** 0.1.0-draft
**Status:** Working draft
**Purpose:** A formal system for constructing LLM prompts as compositions of typed blocks, each governed by explicit stylistic parameters drawn from rhetoric, stylistics, and discourse analysis. The specification separates *what a prompt says* (content) from *how it says it* (style parameters), so that either can be varied independently to optimize for the target model, task intent, degree of delegated freedom, and measurable output quality.

---

## 1. Conceptual Model

A **prompt artifact** is a composition:

```
PromptArtifact = Persona? + Context* + Task + Constraints* + Exemplars* + Rubric?
```

Each element is a **block** (§3). Each block carries a **style profile**: a set of values for the **stylistic parameters** defined in §4. Style profiles are not written by hand per-prompt; they are derived by composing **axis profiles** (§5) — reusable parameter bundles keyed to Model, Intent, Freedom, and Quality.

The composition pipeline:

```
AxisProfiles (model, intent, freedom, quality)
        │  compose (§6 precedence rules)
        ▼
StyleProfile per block
        │  apply to content
        ▼
Rendered blocks
        │  serialize (§7)
        ▼
Deployment target (§8): system prompt | agent definition | runtime message
```

The key invariant: **content is style-agnostic**. The same underlying task, rendered under a `freedom: low` profile, becomes numbered imperatives with deontic modals; under `freedom: high`, it becomes a declarative goal statement with stopping criteria. Authors edit content and select profiles; the style rules do the rest.

---

## 2. Terminology

| Term | Definition |
|---|---|
| **Block** | A typed, self-contained unit of prompt prose with a single rhetorical function. |
| **Style parameter** | A named, enumerable property of prose (e.g., `modality`, `taxis`) with defined values. |
| **Style profile** | A complete assignment of values to all style parameters for one block. |
| **Axis profile** | A partial assignment of style parameters expressing one optimization axis (model / intent / freedom / quality). |
| **Compilation** | Rendering blocks + profiles into a deployable text (system prompt, agent file, or message). |
| **Lint rule** | A mechanical check on rendered prose that flags violations of this spec. |
| **Stability tier** | How often a piece of prompt text is expected to change (see §8.1). Determines deployment target. |

---

## 3. Block Types

Every block declares its type. A block MUST serve only its declared rhetorical function; content that belongs to another block type MUST be moved there (this is the single most important hygiene rule — see §9, lint rule L1).

### 3.1 `persona`
Establishes role, expertise register, and voice. Optional.
Rhetorical function: *ethos*. Sets register and genre expectations for everything downstream.
Default mood: declarative. Default position: first.

### 3.2 `context`
Background the model needs but must not act on directly: domain facts, project state, prior decisions, source material.
Rhetorical function: *narratio*. MUST NOT contain instructions (lint L1). Repeatable.
Default position: before `task` (context-before-instruction ordering).

### 3.3 `task`
The single primary instruction or goal statement. Exactly one per prompt artifact.
Rhetorical function: *confirmatio*. Its grammatical mood is the primary expression of the Freedom axis (§5.3).

### 3.4 `constraints`
Requirements bounding *how* the task may be done or what the output must satisfy.
Rhetorical function: boundary-setting. Repeatable, but each rendered constraint sentence carries **exactly one constraint** (lint L3). Modality profile is the second expression of the Freedom axis.

### 3.5 `exemplars`
Input/output examples. Each exemplar MUST declare its **license scope** — what the model is permitted to generalize from it:

| Scope | The exemplar governs |
|---|---|
| `format` | Structure, length, layout only |
| `voice` | Tone and register only |
| `reasoning` | The style of intermediate reasoning |
| `full` | All of the above (use sparingly; highest override power) |

License scope MUST be stated in the rendered prose adjacent to the exemplar (e.g., "Match the format of this example, not its topic or length."). Rationale: exemplars dominate description when they conflict; scoping contains their blast radius.

### 3.6 `rubric`
Falsifiable success criteria, written as checkable propositions about the output.
Rhetorical function: *peroratio* — restates what matters, in final position (end-focus).
Every criterion MUST be phrased so a reader could mechanically verify it (lint L6). Adjectival quality words (`thorough`, `high-quality`, `robust`) are prohibited unless operationalized in the same sentence.

---

## 4. Stylistic Parameters

Parameters are grouped by linguistic layer. Each is enumerable so profiles can be diffed, composed, and linted.

### 4.1 Layer 1 — Diction

**`modality`** — the modal-verb regime of constraint language.
- `deontic` — obligation: *must, never, always, shall*. Minimizes freedom.
- `epistemic` — likelihood/hedging: *should generally, is usually preferable*. Signals defaults, not laws.
- `dynamic` — permission/ability: *may, can, is free to*. Grants freedom explicitly.

**`register`** — sociolinguistic level of the vocabulary.
- `technical` — domain jargon, high precision (engineering, legal, scientific).
- `professional` — plain formal prose.
- `conversational` — casual, contracted, idiomatic.
Rule: register is chosen to mirror the desired *output* register, not the author's habit.

**`denotation`** — position on the abstraction ladder.
- `high` — one-meaning-in-context terms; concrete referents; numbers over quantifiers.
- `mixed` — concrete where it matters, abstract where exploration is wanted.
- `low` — deliberately connotative/evocative vocabulary (creative and divergent tasks only).

### 4.2 Layer 2 — Syntax

**`taxis`** — clause-combination strategy.
- `paratactic` — short coordinate sentences; one action each. ("Do X. Then do Y.")
- `hypotactic` — subordinated conditionals encoding judgment. ("After X, and only if Y, do Z.")
- `mixed` — paratactic for procedure, hypotactic for judgment calls.

**`mood`** — dominant grammatical mood of the `task` block.
- `imperative` — command; method-directed.
- `declarative` — end-state description; method-open. ("The deliverable is a table of…")
- `interrogative` — question; widest answer space; invites reasoning-before-output.

**`constraint_density`** — maximum constraints per rendered sentence. Integer; canonical values `1` (strict) or `2` (relaxed). `1` is REQUIRED when `model.instruction_fidelity: low` (§5.1).

**`ordering`** — information-structure policy.
- `end_focus` REQUIRED: within any sentence carrying multiple elements, the non-negotiable element takes final position.
- `edge_placement` REQUIRED for artifacts > ~400 rendered words: critical constraints appear in the first or last 15% of the artifact, never only mid-document.

### 4.3 Layer 3 — Discourse

**`genre`** — the document type the prompt imitates. The model completes the pattern of the genre it is handed.
- `ticket` — context → acceptance criteria → constraints (engineering tasks).
- `brief` — background → open questions → what counts as insight (research tasks).
- `spec` — normative requirements with RFC-style keywords (pipeline/format-critical tasks).
- `commission` — mood, references, end-state, latitude (creative tasks).
- `memo` — situation → ask → decision criteria (analysis/judgment tasks).

**`repetition_policy`** — how critical constraints recur.
- `verbatim` — critical constraints restated word-for-word near the output instruction. REQUIRED when instruction fidelity is low or the artifact is long.
- `single` — stated once; permitted only for short artifacts targeting high-fidelity models.
- **Elegant variation is prohibited for constraint language in all profiles** (lint L4): one concept, one term, everywhere.

**`cohesion`** — reference discipline.
- All anaphora ("the above," "as noted") MUST have a unique, unambiguous antecedent (lint L5).
- Sections referenced by name MUST carry that name as a literal heading.

### 4.4 Layer 4 — Pragmatics

**`signal_hygiene`** — every element in a rendered prompt is interpreted as intentional signal (Gricean cooperativity). Therefore:
- No inert boilerplate. Anything present must be meant (lint L2).
- Oddly specific details are only included when their specificity is the point.

**`ambiguity_budget`** — declared tolerance for multiple readings.
- `zero` — every sentence must admit one reading by a reader without project context. Required for `spec` genre and low-fidelity models.
- `bounded` — ambiguity permitted only inside blocks explicitly marked exploratory.
- Test applied during review: *"How many readings does this sentence admit, and which is likeliest for a model that has never seen this project?"*

---

## 5. Axis Profiles

An axis profile is a partial style-profile: it sets some parameters and leaves others free. The four axes are orthogonal by design; §6 defines merge order and conflict resolution.

### 5.1 Model axis

Keyed by two model properties, not by model name (names rot; properties transfer):

- `instruction_fidelity` (`high` | `low`) — how reliably the model honors stated constraints without repetition or exemplification.
- `judgment_capacity` (`high` | `low`) — how well the model handles hypotaxis, nested conditions, and delegated discretion.

| | `fidelity: low` | `fidelity: high` |
|---|---|---|
| **Sets** | `taxis: paratactic`, `constraint_density: 1`, `repetition_policy: verbatim`, exemplars favored over description, `ambiguity_budget: zero` | `taxis: mixed` permitted, `constraint_density: ≤2`, `repetition_policy: single` permitted |

| | `judgment: low` | `judgment: high` |
|---|---|---|
| **Sets** | `mood: imperative` strongly preferred; enumerate steps | hypotaxis and declarative goal-statements permitted; over-specification flagged as an anti-pattern (crowds out judgment) |

A concrete model binding (e.g., "claude-sonnet-4-6 → fidelity: high, judgment: high") lives in a separate **model registry** file, not in this spec, so bindings can be updated without touching profiles.

### 5.2 Intent axis

| Intent | genre | mood | register | denotation | Notes |
|---|---|---|---|---|---|
| `coding` | `ticket` | imperative | technical | high | Acceptance criteria are the rubric. |
| `research` | `brief` | interrogative | professional | mixed | Epistemic modality in task prose; explicit invitation to surface disconfirming evidence and uncertainty. |
| `analysis` | `memo` | declarative | professional | high | Decision criteria stated before the ask. |
| `creative` | `commission` | declarative | conversational or professional | low–mixed | Minimal constraint density; constraints as boundaries, not directions. |
| `pipeline` | `spec` | imperative | technical | high | `ambiguity_budget: zero`; RFC keywords (MUST/SHOULD/MAY) mandatory. |

### 5.3 Freedom axis

Freedom is expressed grammatically, never by meta-statements ("you have full autonomy" is prohibited as sole mechanism — it is adjectival and unenforceable).

| Level | modality | mood | Method spec | Termination |
|---|---|---|---|---|
| `low` | deontic | imperative | Enumerated steps | Implicit (steps end) |
| `medium` | epistemic dominant | imperative task + declarative latitude clauses | Goal + suggested approach ("one workable approach is…") | Stopping criteria stated |
| `high` | dynamic dominant; deontic reserved for true invariants | declarative or interrogative | Goal only; method explicitly delegated ("choose the approach you judge best") | Stopping criteria REQUIRED ("stop when X; if X unreachable, stop after Y and report") |

Two hard rules at every level:
1. **Negative-constraint minimization.** Prohibitions are rewritten as positive specifications wherever an equivalent exists ("respond only in English" over "don't use French"), because negations name the behavior they suppress. Residual prohibitions use deontic modality regardless of freedom level.
2. **Invariants survive freedom.** Safety, format, and factual-integrity constraints keep deontic modality even in `freedom: high` profiles. Freedom applies to *method*, never to invariants.

### 5.4 Quality axis

Quality is expressed only through the `rubric` block. The profile sets:

- `rubric: required` — no artifact compiles without one (except `freedom: high` + `creative`, where a rubric may collapse divergence; there, a boundary list substitutes).
- `falsifiability: strict` — every criterion mechanically checkable.
- `anti_criteria` permitted and encouraged: "A strong answer will NOT need to mention Z."
- `tiering` optional: criteria labeled `must-pass` vs `distinguishes-excellent`, enabling the same rubric to drive both linting and evaluation.

---

## 6. Composition and Precedence

Profiles merge in a fixed order; later profiles win parameter conflicts **except where earlier profiles set a parameter as REQUIRED**:

```
merge order:  quality  <  intent  <  freedom  <  model
              (model constraints are physical; they win)
```

Rationale: intent proposes a genre; freedom adjusts its modality and mood; but if the target model cannot reliably execute hypotaxis, the model profile overrides all of it. Quality merges first because the rubric shapes content, not style, and should not be overridden.

**Conflict examples:**
- `intent: research` sets `mood: interrogative`; `freedom: low` sets `mood: imperative`. Freedom is later → imperative wins → rendered as imperative research procedure ("Enumerate the open questions. For each, …").
- `freedom: high` permits `taxis: hypotactic`; `model.fidelity: low` requires `paratactic`. Model wins → freedom is re-expressed paratactically ("Choose any method. Stop when X. Report the method chosen.").

Every compiled artifact records the profile tuple that produced it (see §7 frontmatter), making prompt behavior diffable across profile changes.

---

## 7. Serialization Format

Artifacts serialize as **markdown with YAML frontmatter** — the native shape of agent-definition files, and trivially compilable to plain system-prompt text.

```yaml
---
pss: 0.1
name: research-synthesizer
description: >                # used by orchestrators for delegation routing
  Synthesizes multi-source research into decision-ready briefs.
profiles:
  model: { instruction_fidelity: high, judgment_capacity: high }
  intent: research
  freedom: high
  quality: { rubric: required, falsifiability: strict }
blocks:                        # declared order = rendered order
  - persona
  - context
  - task
  - constraints
  - rubric
compiled: 2026-07-19
---
```

Body conventions:

1. Each block renders under an H2 heading bearing its block type or a stable alias (`## Context`, `## Task`, `## Success Criteria`).
2. Exemplars render in fenced code blocks, each immediately preceded by its license-scope sentence.
3. The rubric always renders last (end-focus at document scale).
4. Constraint sentences that are invariants (deontic under all freedom levels) are prefixed with RFC keywords in `spec` genre, or bolded key terms elsewhere — one mechanism per artifact, never both.

---

## 8. Deployment Model

### 8.1 The stability gradient

Prompt text is deployed to the tier matching how often it changes:

| Tier | Artifact | Changes | Carries |
|---|---|---|---|
| T0 | **System prompt** | Rarely (per deployment) | Invariants: safety/format constraints, model-axis accommodations, house register, global repetition of critical rules |
| T1 | **Agent definition** (markdown file) | Per role | Persona, intent genre, role-scoped constraints, standing rubric, tool policy |
| T2 | **Runtime message** | Per task | Task block, task-specific context, task-specific constraints/rubric deltas |

Rule of placement: **a statement lives in the deepest tier at which it is still always true.** If a constraint holds for every task an agent will ever do, it belongs in T1, not repeated in every T2 message. If it holds for every agent in the system, it belongs in T0.

### 8.2 Tier interaction rules

- T0 sets `ambiguity_budget: zero` for itself unconditionally — system prompts are read without task context.
- T1 files MUST NOT contradict T0 invariants; the linter cross-checks (L7).
- T2 messages inherit mood and modality from the T1 freedom profile unless the message explicitly overrides with a scoped clause ("For this task only, …").
- Rubric layering: T1 carries the standing rubric; T2 may append criteria but may only *remove* a T1 criterion by explicit named waiver ("Waive: citation-per-claim"), never silently.

### 8.3 Orchestration

In multi-agent workflows, the orchestrator's T1 file treats subordinate agents' `description` frontmatter fields as its routing table. Consequence: **agent descriptions are themselves PSS artifacts** — third-person, declarative, high-denotation, one capability per sentence — because a vague description causes misrouting exactly the way a vague task causes misexecution.

---

## 9. Lint Rules

Mechanical checks over rendered artifacts. All are decidable from the text plus frontmatter.

| ID | Rule | Severity |
|---|---|---|
| L1 | **Block purity.** No imperative verbs inside `context`; no background facts inside `constraints`. | error |
| L2 | **No inert text.** Every sentence maps to a declared block function; leftover boilerplate fails. | error |
| L3 | **Constraint density.** Constraint sentences carry ≤ `constraint_density` constraints. | error |
| L4 | **No elegant variation.** Each defined concept uses exactly one term artifact-wide (checked against a per-artifact glossary). | error |
| L5 | **Anaphora resolution.** Every "above/below/aforementioned/this" has a unique antecedent. | warning |
| L6 | **Rubric falsifiability.** No bare evaluative adjectives in rubric criteria without an operationalizing clause. | error |
| L7 | **Tier consistency.** T1/T2 text does not contradict T0 invariants (checked against the invariant list). | error |
| L8 | **Edge placement.** In artifacts > 400 words, every `must-pass` constraint appears in the first or last 15%. | warning |
| L9 | **Negative-constraint audit.** Each prohibition is flagged with a prompt: "positive equivalent available?" | info |
| L10 | **Modality conformance.** Modal verbs in `constraints` match the merged freedom profile (e.g., no bare "must" on method statements in `freedom: high`). | warning |
| L11 | **Exemplar scoping.** Every exemplar is adjacent to a license-scope sentence. | error |
| L12 | **Mood conformance.** The `task` block's dominant mood matches the merged profile. | warning |

---

## 10. Evaluation Hooks

Because rubric criteria are falsifiable (§5.4), each compiled artifact doubles as a test spec:

1. **Rubric-as-eval.** `must-pass` criteria compile directly into automated output checks (regex/structural where possible, model-graded where not).
2. **Profile A/B.** Holding content constant and varying one axis profile yields controlled comparisons ("same task, `freedom: medium` vs `high`, measure rubric pass-rate and latency").
3. **Regression corpus.** Each T1 agent file accumulates a set of (T2 message, expected rubric results) pairs; profile or model-registry changes rerun the corpus.

---

## 11. Versioning

- Artifacts carry `pss` (spec version) and their own semver.
- Profile changes bump minor; content changes bump patch; block-structure changes bump major.
- The model registry is versioned independently; artifacts pin registry versions in frontmatter when reproducibility matters.

---

## Appendix A — Worked micro-example

Same content, two freedom profiles, `intent: coding`, high-fidelity model.

**`freedom: low` rendering (task + constraints):**

> ## Task
> Refactor `parse_events()` to remove the nested retry loop.
>
> 1. Extract the retry logic into a `with_retry()` helper.
> 2. Replace both call sites.
> 3. Run the existing test suite.
>
> ## Constraints
> The public signature of `parse_events()` must not change. All existing tests must pass unmodified. Do not add new dependencies.

**`freedom: high` rendering (task + constraints):**

> ## Task
> The deliverable is a version of `parse_events()` with no nested retry loop. Choose the restructuring you judge cleanest.
>
> ## Constraints
> The public signature of `parse_events()` must not change (invariant). Existing tests may be reorganized but their assertions must be preserved. Stop when the suite passes; if it cannot pass within your run budget, stop and report the failing cases with your diagnosis.

Note what changed (mood, modality, method-spec, termination) and what did not (the signature invariant kept deontic "must"; single term "public signature" throughout; end-focus placing the non-negotiable element last in its sentence).