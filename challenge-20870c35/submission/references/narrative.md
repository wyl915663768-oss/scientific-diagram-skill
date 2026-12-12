# Narrative, evidence, and Q&A method

## 1. Convert the assignment into testable choices

Extract five constraints before drafting pages:

| Constraint | Required operational decision |
|---|---|
| Report goal | One observable audience outcome, such as evaluating novelty, understanding progress risk, or assessing whether evidence supports a conclusion. |
| Audience | Prior knowledge, terminology requiring explanation, decision-relevant evidence, and likely objections. |
| Duration | Speaking time after any included Q&A reserve; a time allocation for every main slide. |
| Slide count | Exact main and total counts, including whether an appendix is allowed. |
| Template/deck | Real master/layout relationships, usable placeholders, and content that must remain editable. |

The success criterion must be checkable from the deck. “Understand the paper” is too diffuse; “distinguish the proposed method from the stated baseline and identify the evidence supporting each claimed improvement” gives a basis for selection. Do not promise an outcome that the source evidence cannot support.

## 2. Separate evidence from presentation choices

Maintain four evidence classes:

- **Reported finding:** directly supported by a section, figure, table, equation, or supplied research record.
- **Computed result:** derived by a recorded operation from supplied data; retain code, inputs, and output.
- **Interpretation:** the presenter’s explanation of reported or computed evidence; phrase as interpretation, not observation.
- **Context or limitation:** supported background, scope condition, conflicting result, or unresolved issue.

A page claim may compress language but may not strengthen a result, reverse causality, turn association into mechanism, generalize beyond the study population/model, or add precision absent from the source. Retain comparators, conditions, units, sample scope, direction, statistical qualifiers, and unfavorable findings when necessary for interpretation.

Use evidence-strength labels as provenance, not as an uncalibrated quality score:

| Label | Appropriate use |
|---|---|
| `direct` | The exact claim is reported or visibly supported at the cited locator. |
| `derived` | The claim is reproducibly computed from supplied data and the derivation is retained. |
| `interpretive` | The claim is an inference from cited evidence; the basis and alternative/boundary are stated. |
| `contextual` | The claim frames question, method, scope, or limitation without asserting a new result. |
| `unsupported` | No sufficient source support; remove the affirmative claim or recast it as an explicitly unresolved question. |

The `strength_basis` field explains why the label applies. Multiple citations do not by themselves increase strength. Conflicting findings remain conflicting; do not silently select the favorable one.

## 3. Build a question-driven spoken argument

Start with the research question and the audience’s decision, then order pages so that each claim answers a question raised by the preceding page. A common sequence is:

1. context and unresolved problem;
2. precise question or hypothesis;
3. why the method can answer it;
4. design and necessary controls;
5. results in decreasing explanatory or decision relevance;
6. limitations, alternative interpretations, and scope;
7. conclusion and justified next step.

This is not a mandatory page template. A methods-focused group meeting may place design and progress risk earlier; a defense may foreground novelty relative to prior work; a review talk may expose evidence strength and robustness before broad interpretation. A short talk may combine functions, while a fixed page count takes precedence.

For every main page, state its **single claim**, evidence, visual role, audience relevance, and transition. If a slide needs several unrelated claims to justify its existence, split it only if constraints allow; otherwise revise the narrative rather than overloading the page. Cover and agenda pages also need contextual evidence entries, but should not consume time needed for the central argument.

Record exclusions with a source locator and reason such as redundant with a stronger figure, outside the audience’s decision, not deliverable within the time budget, or moved to Q&A. “Less important” without a reason is not reviewable. Do not exclude limitations or contradictory evidence merely because they weaken the story.

## 4. Bind claims to visuals and notes

Choose a page object according to evidence type:

- quantitative comparison → original chart or a regenerated chart from actual data with a transformation record;
- mechanism or causal sequence → original figure/panel or explicitly source-bound redraw;
- study design → actual interventions, controls, measurements, and analysis order;
- qualitative observation → source image retaining condition, stain, scale, and annotation;
- literature gap → precise section/table references rather than an uncited field-wide assertion.

A figure on a slide is not automatically evidence for that slide’s claim. `evidence_indices` records which evidence entries each visible title, paragraph, textbox, and image supports. When combining panels or results, provide multiple evidence entries. “Entire paper” is not a precise locator for a numeric or figure-specific statement. A slide-level bibliography cannot substitute for element-level bindings when the page contains several statements.

Use `contain` to preserve the full image. `cover` requires a crop rationale and a check that no necessary label, axis, legend, scale bar, condition, or significance marker is lost. If a new local figure number is introduced, record the correspondence explicitly, for example `Slide Fig. 2 = paper Fig. 5c`.

Speaker notes supply what the visible page cannot: why the evidence supports the claim, relevant qualifications, how to phrase the conclusion without overstatement, and the transition to the next question. Notes must not be the paper paragraph or the visible bullets repeated verbatim. Keep Q&A wording consistent with these notes.

## 5. Allocate time by explanatory burden

First compute:

$$
T_{\mathrm{talk}} = 60\left(T_{\mathrm{duration}} - T_{\mathrm{QA\ reserve}}\right)
$$

when duration includes Q&A; otherwise use the stated speaking duration directly. Assign seconds to each main slide according to evidence and explanation burden, not equal page duration. The plan audit checks that allocations sum exactly within a one-second rounding tolerance. Backup slides have zero main-talk time.

A dense figure may require more time and fewer words; a transition page may require little time but still needs a purpose. Do not use timing fields as decorative metadata: read the notes against the allocation and shorten or reallocate when the talk cannot be delivered.

## 6. Prepare Q&A as a continuation of the evidence map

For each anticipated question, retain:

- the concern category and exact question;
- concise answer points with source IDs and precise locators;
- linked main slides and any permitted backup slide;
- the boundary beyond which the source cannot answer;
- any disagreement with an alternative interpretation.

Cover method, data/evidence, and limitation/scope when supported. Add mechanism and controls when relevant to the actual study. Do not manufacture answers for unsupported categories; state what cannot be determined from the supplied material.

Backup slides are optional and constraint-dependent. When appendices are prohibited, use `qa-brief.json` and existing slide links only. When allowed, a backup slide follows the same evidence and visual standards as a main slide but receives zero talk time.

## 7. Keep three checks independent

- **Scientific review:** source comparison of claims, values, visuals, notes, strength labels, and Q&A.
- **Structural review:** PPTX relationships, plan consistency, notes metadata, bounds, fonts, and export identity.
- **Visual review:** every rendered page for legibility, clipping, template conformance, and figure integrity.

A pass in one category cannot substitute for another. A local comparison, when separately requested, must use identical inputs and conditions and record time, rework, and failed checks. Synthetic interface tests are not evidence of benchmark quality gains; organizer-run fixed cases remain authoritative.
