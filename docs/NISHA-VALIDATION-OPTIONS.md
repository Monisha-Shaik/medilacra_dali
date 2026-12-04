# DALI — Options for clinical research validation
Discussion draft | December 3, 2026

## Purpose
DALI now represents synthetic clinical reality, clinical assertions and controlled information availability as separate layers. Engineering tests check whether it creates the intended data. We want your input on whether these are the right clinical cases and distinctions for your allergy label reconciliation research. You do not need to validate software mechanics or repeat engineering regression tests.

These are options, not assigned tasks. We can choose or combine them according to the research questions and your preferred workflow.

| Option | Activity | Output |
|---|---|---|
| A | Review clinical scenarios and synthetic histories (register, table, chart or discussion) | Clinically meaningful scenario definitions and missing cases |
| B | Explore baseline and experimental charts through the workbench | Case-level feedback and usability issues |
| C | Annotate information quality independently of implementation | Clinically authored quality categories and reference annotations for later PIQI work |
| D | Interpret available evidence and define reconciliation criteria, including insufficient evidence | Clinical interpretation/decision criteria, not prepopulated answers |
| E | Blinded assessment of clinical-only cases after preparation | Independent assessments without revealing designed condition or truth |
| F | Review FHIR representation and downstream assessment behavior after D | Joint representation and assessment validation |

A and C are suggested starting points, with B available for exploration. You may prefer a spreadsheet, narrative review or live discussion rather than software UAT. D requires agreement on clinical assessment categories. E requires a separate study design, neutral identifiers, removal of scenario metadata, treatment of related patient variants and separation of research materials; current exports are not blinded. F follows FHIR work. None is a prerequisite to engineering completion of the pre-FHIR instrument.

## Example questions
- Is susceptibility onset distinct from a first observed reaction in a way that is useful to the research? What can a chart actually establish?
- Is confirmed verification combined with assumed-history source appropriate in a control?
- Are text-only, vague, missing, malformed and contradictory terminology distinct quality problems?
- Is reaction information absent from the label but recoverable elsewhere different from unavailable event-specific evidence and explicit uncertainty? Which independent chart sources matter?
- Does bounded no-reaction evidence differ meaningfully from a missing outcome? Does a prescription establish exposure?
- Which clinically relevant cases are missing or need revision? Are additional variables needed?

## Review materials and feedback
Current corpus: 27 cases across 11 families, including 15 information-defect variants. See [scenario register](CLINICAL-SCENARIO-REGISTER.md). For optional interactive review, see [workbench UAT guide](NISHA-UAT.md). Start with a small representative subset; no requirement to review all 27. Agree on the reference categories before annotating or evaluating assessment performance. Keep clinically authored judgments separate from DALI's mechanical expected-contents contracts.

For each reviewed case: case ID, clinical suitability, information distinction, specific concerns, proposed changes, whether the concern affects planned research. For quality annotation, agree on categories and whether to include insufficient/uncertain findings before seeing intended defect labels. For assessment, distinguish quality of information from justified clinical action. Do not enter real patient data.

## Boundaries
Engineering validation does not establish clinical suitability, safe decisions, clinical efficacy or authoritative terminology. All histories are synthetic. Current pre-FHIR corpus is bounded to three medications, outpatient fixtures and no negative testing/relabeling lifecycle. Clinical UAT is open-label, not a blinded trial. Clinical interpretation and decision reference standards remain to be agreed.
