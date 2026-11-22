# Pre-registration amendment 1

Written on 2026-11-22, after version 1 (`experiments/preregistration.md`, sha256 800cae89128d0c8002009bc5fe3d3614c3e9f4e7328fc7c75dfcc136a29806ce) and before any analysis code was committed. No archive click or impression outcome had been analysed. Only the archive's file layout and the count of eligible tests had been read.

## What changes

The spending function. Version 1 wrote the two-sided form alpha(t) = 2 − 2Φ(z(0.975) ÷ √t) for |Z|. This amendment replaces it with the per-side form used by the published tables and by the standard software (gsDesign `sfLDOF`, ldbounds, rpact `asOF`): each side spends

alpha_side(t) = 2 − 2Φ(z(1 − 0.0125) ÷ √t), with alpha_side(1) = 0.025,

so the two-sided total is 2 × alpha_side(t) and reaches 0.05 at the last look.

## Why

Computing both forms with `src/tickmark_analytics/boundary.py` gave these boundaries for 5 equally spaced looks:

| Form | Look 1 | Look 2 | Look 3 | Look 4 | Look 5 |
|---|---|---|---|---|---|
| Version 1, two-sided form | 4.383 | 3.100 | 2.553 | 2.254 | 2.064 |
| Amendment 1, per-side form | 4.877 | 3.357 | 2.680 | 2.290 | 2.031 |

The published values for the Lan-DeMets O'Brien-Fleming design with 5 looks and two-sided alpha 0.05 are 4.877, 3.357, 2.680, 2.290 and 2.031. The design was meant to be that published design, so version 1 named the wrong formula. Both forms spend exactly 0.05 in total.

## What stays

Everything else in version 1: hypothesis, unit, assignment, metrics, guardrails, alpha, power, number of looks, minimum detectable effect, variance reduction, stopping, shipping and deferral rules.
