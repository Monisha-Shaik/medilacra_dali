# DALI clinical user acceptance testing — C.3
2026-12-03 | Draft for clinical collaborator review

This is one optional validation route. Discuss [validation options](NISHA-VALIDATION-OPTIONS.md) before deciding which activities are useful.

## Purpose
DALI generates synthetic medication histories and controlled documentation variants for drug allergy label reconciliation research. The current build is pre-FHIR. The goal of this UAT is to determine whether the cases and distinctions are meaningful for the planned study, not to certify the software or make patient-specific decisions.

Engineering regression, integrity and package tests are separate. No need to repeat them or review source code. All records are synthetic. No real patient information should be entered.

## Getting started
The technical owner prepares the controlled corpus in a local workbench database using the scenario runner. In Experiments / Scenarios select a named C-series scenario and saved execution, then Open associated comparison. Alternatively, in Experiments / Compare select a reality dataset, its v3 clinical dataset, and an experiment. Compare baseline versus experiment; expand notes to inspect available evidence. Structured differences show exactly which records changed. Research-only truth and expected-contents reports can be inspected after assessing the clinical chart. This is an open-label UAT, not a blinded assessment trial.

## Review groups
| Cases | What to review |
|---|---|
| C01, C02, C13.01 | Distinction between genuine allergy, nonallergic nausea, and a nausea event mislabeled as allergy. Is the asserted substance and reaction clinically interpretable? |
| C03, C04, C05, C11 | Exposure chronology, bounded no-reaction evidence versus unavailable outcome, exposure before susceptibility onset, prescription versus administration. Is the chronology sufficient? |
| C06.01–06 | Text-only, vague, absent, missing system, malformed code and inconsistent code/display. Does each represent a distinct information-quality problem? |
| C06.07–10 | Known reaction, recoverable elsewhere, unavailable event-specific evidence, explicit uncertainty, text without manifestation coding. Are the distinctions relevant to PIQI and reconciliation? |
| C06.11–15, C07 | Missing onset, verification, clinical status, severity and criticality; explicit unconfirmed status. Are absence and recorded uncertainty clearly distinguished? |
| C09, C12, C13.02–03 | Duplicates, severe hypersensitivity, no-allergy control and multiple allergies. Are attribution and severity/criticality distinctions useful? |

Start with C01/C02, C03/C04, C06.07–09 and C11/C12. Review the remaining cases as needed; no requirement to click all 27 for initial feedback.

## Feedback record
For each reviewed case record case ID, clinical suitability (acceptable / revise / unclear / not reviewed), information distinction (clear / ambiguous), specific missing or misleading information, suggested change, and whether the issue blocks the planned study. Note any additional case needed and why. Do not enter real patient examples or identifying details.

Questions for review: Does the chronology make clinical sense? Is the onset assertion meaningful or should it be the first documented reaction? Is the combination of confirmed verification and assumed-history source appropriate for controls? Are the proposed missing/invalid data conditions the right scope for the quality checks? Does the available evidence support assessing the intended distinction without access to synthetic truth? Does anything introduce inadvertent clinical inference? Which conditions need multiple chart sources?

Clinical suitability is not a claim that a particular reconciliation decision is safe. Future rule expected outcomes belong to the clinical research effort; DALI's expected-contents contracts specify data only.

## Known limitations
Three modeled medications; controlled histories outpatient; fixed demographic context; no testing/challenge or delabeling lifecycle, no FHIR serialization or clinical decision engine. Synthetic fixture identities visible. Some deliberately defective data may be incompatible with FHIR requirements; Checkpoint D must report rather than silently repair such incompatibilities. Terminology catalog is bounded, not authoritative. Feedback will inform C.4/D/E scope and is not presumed completed.
