# Public rubric coverage and evidence boundaries

This map connects the public rubric to concrete workflow records. It is a design and
review aid, not an internal scoring key, score prediction, or substitute for the
platform's three fixed cases and baseline comparison.

| Public dimension | Workflow evidence | What this can establish | What it cannot establish alone |
|---|---|---|---|
| Actual effect (40) | source inventory/hash; entity/relationship manifest; provenance report; editable SVG; source-data chart mapping; export report; `result.json`; change log | Input identity, quoted-source locations, editable deliverables, declared dimensions and checks | Correct biological interpretation, complete case coverage, good figure quality, successful required export unless the real output exists and is inspected |
| Usage gain (25) | platform-controlled baseline and Skill runs on identical cases; platform runtime/repetition records; native trace | The platform can compare actual result quality and runtime under its fixed conditions | Self-reported time savings or claims inferred from synthetic examples; do not create a participant whiteboard or substitute a local benchmark |
| Innovation (15) | evidence-first relationship manifest; deterministic rank/layout draft; CSV-row-to-mark mapping; source-preserving SVG edits; explicit error/status reports | Method boundaries and reproducible intermediate artifacts that reviewers can inspect | Novelty or superiority by assertion; compare only with the actual baseline and documented existing tool capabilities |
| Reliable experience (10) | frontmatter and usage instructions; package validator; deterministic scripts; partial/error statuses; source/edit validation reports | Invocation structure, package limits, tested error reporting, and repeatable operations for tested inputs | Reliability across all fonts, renderers, source formats, or official cases without those runs |
| Ecosystem contribution (10) | README, `SUBMISSION.md`, schemas, synthetic examples, dependency notes, export checklist, maintenance boundaries | Reusable interfaces and honest constraints | Community adoption or promotion unless independently evidenced |
| GitHub bonus (+5) | root `GITHUB_URL.txt` pointing to the exact public folder/file | Reviewers can locate the submitted work once it is pushed and publicly accessible | A URL to a repository that does not yet contain this package; verify in a logged-out browser before claiming the bonus |

## Fair comparison protocol

The platform owns the official cases, whiteboard, repeated runs, and comparison.
Keep the Skill generic, use the actual input materials, and leave native traces and
artifacts intact. Do not ship fixed-case answers, fabricated timing, generated
whiteboards, or claimed scores. When a local synthetic example is used for interface
checking, label it synthetic and do not treat it as evidence of benchmark gain.

For every runtime case, the output contract and `result.json` should retain the case
identity, sources/versions, uncertainty, change records, and actual artifact paths.
Only record a check as complete if its corresponding report and real output exist.
