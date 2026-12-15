# Academic and visual method

## Evidence before slide structure

Read the actual paper or supplied research records before choosing the narrative. Separate four classes of statement:

- **reported finding**: directly supported by a section, figure, table, equation, or supplied dataset;
- **computed result**: derived by a recorded operation from supplied data, with inputs and code retained;
- **interpretation**: the presenter’s explanation of a reported or computed result;
- **unsupported or uncertain statement**: retained only with an explicit limitation, or removed.

A slide claim may compress language but may not strengthen a result, reverse causality, reconcile conflicting experiments silently, or introduce numerical precision absent from the source. Preserve comparator, population, model, conditions, unit, significance qualifier, and direction of effect when they are necessary to interpret the claim.

Use locators such as `paper.pdf, v3, p. 7, Fig. 3b`, `supplement.pdf, Table S2, row 4`, or `results.csv, column response, rows specimen-01…12`. Link every figure image to a declared source and an exact evidence entry on the same slide. When cropping a multi-panel figure, name the retained panel and ensure that crop does not detach a scale bar, legend, condition label, or significance marker.

For every evidence entry, classify its physical form (`figure`, `table`, `equation`, `section`, `data`, `supplement`, or `other`) and its attribution (`current_work`, `prior_work`, `external_context`, `computed_from_source`, or `unclear`). A schematic illustrates a proposed mechanism; it is not experimental validation. Prior-work performance is not a result obtained by the current study. A locally computed value requires the actual data, operation, and code/record that produced it.

For text-locked claims, retain a short `source_excerpt` containing the critical value, comparator, conditions, unit, and qualifier. During scientific review, compare the visible statement and source excerpt with the actual located page. Check numbers and units even when there are no numeric claims on a slide: in that case, `values_units_checked` records that their absence was verified rather than assumed.

## Build one spoken argument

The slide sequence should answer questions in a deliberate order rather than mirror the paper’s section order mechanically. A typical academic sequence is:

1. context and unsolved problem;
2. precise research question or hypothesis;
3. why the method can answer it;
4. experimental or analytical design and necessary controls;
5. principal results in decreasing explanatory importance;
6. limitations, alternative interpretations, and scope;
7. conclusion and justified next step.

Adapt this order to the actual material and case instructions. Do not add a methodology or limitation that the source does not support merely to complete a template. A short presentation may combine related functions on one slide; a fixed slide count takes precedence over this illustrative sequence.

For each slide, record a single claim, its supporting evidence, the visual that carries the evidence, and the verbal transition to the next slide. Speaker notes should explain what the audience should conclude and why, including qualifications that do not fit on the slide. They should not repeat the exact visible bullets.

## Claim-to-visual mapping

Use the evidence type to select the page object:

- quantitative comparison → original chart or a regenerated chart from actual data with transformation records;
- mechanism or causal sequence → original figure/panel or an explicitly source-bound redraw;
- study design → concise sequence of actual controls, interventions, and measurements;
- qualitative observation → source image with stain/scale/condition labels retained;
- literature consensus or gap → specific section or table locators, not a broad thematic assertion.

Do not stretch an image to fill placeholders. `contain` preserves the whole image with possible whitespace; `cover` fills the container through a deliberate symmetric crop. Use `cover` only when the discarded areas contain no required evidence. Check that axis text and legends remain legible at the final slide size.

Visible captions and in-speech references must use consistent figure/table identifiers. If the slide introduces a new local number, record the correspondence, for example `Slide Fig. 2 = paper Fig. 5c`; never silently relabel a source panel.

## Template and layout adaptation

Inspect the actual master/layout hierarchy and choose layouts by semantic function. Placeholder indices are stable only within the supplied template; a zero-based slide-layout index is likewise template-specific. Record the actual layout name and part for every slide after building.

Prefer placeholder text so theme and layout rules continue to operate. Use textboxes when the template has no suitable placeholder or when the case requires a distinct evidence/caption region. A textbox fallback must identify its own font and bounds, and the change record must state which inheritance was not available.

Applying a target template to an existing scientific narrative often requires reflow rather than one-to-one text transfer. Respect the target page dimensions and usable area. If content no longer fits, revise wording or split/recombine slides while respecting the requested count. Do not leave old-template shapes hidden behind new ones as an unreported substitute for adaptation. When the starting deck and target template are different files, rebuild in create mode; adapt mode is one-to-one in-place editing and does not transfer a different master.

## Versioned local editing

Before each rebuild, archive the current deck together with the exact plan, build/render reports, diff, and reviews. Use a new version directory rather than overwriting the only prior artifact. For a requested local edit, identify target slides by position and stable plan ID and target existing objects by exact shape name or integer shape ID. Review the resulting diff to ensure unrelated titles, notes, layouts, images, and shapes did not change.

A shape diff is positional and structural: it can show that a textbox changed or an image payload differs, but not that the new statement is scientifically justified or visually legible. To roll back, promote an archived deck to a new current version and rerun rendering, audit, diff, and review. Preserve the rejected version and its reason rather than deleting the evidence trail.

## Typography and spacing

The template and explicit case requirements are the first constraints. When they leave freedom, establish a small readable hierarchy and apply it consistently. For projected academic presentations, body text commonly needs a larger floor than a document export; the builder’s configurable 12-point default is a technical lower bound, not a recommendation for all rooms. Select the actual floor from audience, template, slide density, and task requirements.

Use explicit formatting only for semantic emphasis. Excessive color, boldface, or unrelated font changes weaken rather than improve hierarchy. Check CJK and Latin glyph coverage together; a family that supports one may substitute the other. Font availability is environment-dependent, so record both requested and observed rendering behavior. Do not infer successful font resolution from a font-name string in the PPTX.

Maintain fixed title, footer, and page-number positions across corresponding layouts. Treat text extending beyond its container, clipping in the PDF, and unreadably small labels as failures even when every shape remains technically inside the slide canvas.

## Page-level review record

Anchor the review set to the exact deck SHA-256. A rebuild invalidates earlier reviews. Use the contact sheet for deck-level sequence/consistency and full-resolution PNGs for page decisions. For each slide, retain enough information for independent review:

- slide ID and actual layout;
- visible title and claim;
- source IDs and precise locators;
- figure/table correspondence and any crop or transform;
- speaker-note and uncertainty presence;
- before/after deck hashes and the page's added, removed, and modified objects;
- template/geometry/font checks;
- rendered PNG path and visual-review outcome;
- changes made to resolve failures.

A structural pass proves a relationship or file condition, not scientific adequacy. Scientific review compares claims and visuals with the original sources. Visual review compares the rendered pages with the intended layout. Record these as separate checks so one cannot silently substitute for another.

## Local comparison when requested

A fair local comparison uses identical inputs, template, tool environment, slide constraints, and evaluation criteria for the baseline and Skill-assisted run. Record elapsed time, number of rebuilt slides, failed checks, and scientific/visual deviations separately. The organizer’s official baseline and repeated fixed-case evaluation remain authoritative; a synthetic local test is only a software and interface check, not evidence of benchmark improvement.
