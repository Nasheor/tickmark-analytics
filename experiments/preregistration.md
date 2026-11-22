# Pre-registration: landing-view test on tickmarklabs.io

Version 1, written on 2026-11-22 before any analysis code. Its sha256 is committed to `results/preregistration_hash.json` in a commit that precedes every commit of the archive read-out code. Any later change is an amendment with its own file, date and hash. This file is never edited.

## Status

Designed, not started. The live test starts only when the deferral rule below is met. Until then the design is proven on the Upworthy Research Archive (`src/tickmark_analytics/upworthy.py`).

## Hypothesis

One layout or copy change on the landing view (variant B) changes the share of visits that go on to open the trades view, compared with the current landing view (variant A). The test is two-sided: B may be better or worse.

## Unit and assignment

- Unit of randomisation and of analysis: the visit.
- On the first page view of a visit the page creates a random first-party id and keeps it in `sessionStorage` for that visit only. No cookie is set and no id outlives the browser tab.
- Arm: the first 8 hexadecimal digits of SHA-256(id + ":" + experiment salt), read as an integer, modulo 2. 0 is A, 1 is B. The salt is fixed when the test starts and recorded in the read-out.
- Exposure is visible to the analytics beacon as the path prefix. Arm A is served at `/` and arm B at `/b/`. The trades view is `/trades` in arm A and `/b/trades` in arm B. Cloudflare Web Analytics has no custom events, so paths are the only way to attribute views to arms.

## Measurement

Cloudflare Web Analytics reports visits and page views per path, per day, per device type and per country. It does not report individual visits. The primary metric is therefore a ratio of counts per arm:

conversion rate = page views of the arm's trades path ÷ visits that land on the arm's landing path.

A visit that opens the trades view more than once is counted more than once in the numerator. The read-out reports this as a limit. The beacon samples low-traffic sites at high rates, so the counts are treated as exact.

## Metrics

- Primary: conversion rate as defined above, difference B minus A in percentage points.
- Guardrail 1, page load p75: the 75th percentile of page load time in arm B is not more than 10 % above arm A.
- Guardrail 2, bounce proxy: the share of landing visits with exactly one page view is not more than 5 percentage points higher in arm B than in arm A.
- Guardrail 3, record freshness: the public record's `as_of` is at most 30 minutes old at every look. This is a site-wide check. A breach pauses the test for both arms until the record is fresh again.

## Design parameters

| Parameter | Value |
|---|---|
| Baseline rate p0 | measured from the beacon over 14 days before the start. Until then 0.10 is used for planning only |
| Minimum detectable effect | 20 % relative (p1 = 1.2 × p0) |
| Alpha | 0.05, two-sided |
| Power | 0.80 |
| Looks | 5, at 20, 40, 60, 80 and 100 % of the maximum sample size |
| Boundary | O'Brien-Fleming alpha spending (Lan-DeMets), alpha(t) = 2 − 2Φ(z(0.975) ÷ √t) |
| Sample size | per arm, two proportions, normal approximation, multiplied by the inflation factor of the sequential design (`src/tickmark_analytics/power.py`) |

If a look falls off schedule, the boundary at that look is recomputed from the spending function at the observed information fraction, so the total alpha stays 0.05.

## Test statistic and variance reduction

- At each look k the statistic is Z(k) = (rate B − rate A) ÷ SE, with the pooled-rate standard error.
- Variance reduction by CUPED: strata are device type × country (countries with fewer than 5 % of visits pooled into "other"). The covariate is the stratum's mean page load time in the 14 days before the start. Within each arm the stratum conversion rates are adjusted by θ × (covariate − overall covariate mean), with θ estimated from both arms together, and the arm rate is the visit-weighted mean of the adjusted stratum rates.
- The CUPED-adjusted Z is the primary statistic. If the covariate is missing for more than 10 % of visits, the unadjusted Z is used and the read-out says so. The achieved variance reduction is reported whatever its size or sign.

## Stopping rules

1. Efficacy: stop at look k if |Z(k)| is at least the boundary value at look k.
2. Harm: stop at any look if guardrail 1 or guardrail 2 is breached.
3. No futility stop.
4. Otherwise continue to the next look. The test ends at look 5.

## Shipping rule

- Ship B only if the test stopped for efficacy with B better than A and no guardrail was breached at the stopping look.
- Keep A in every other case: stopped with A better, stopped for harm, or look 5 reached without crossing.
- The read-out reports the effect, the 95 % repeated confidence interval at the stopping look (estimate ± boundary value × unpooled standard error), the guardrails and the decision.

## Deferral rule

The test starts only when the mean visits per day over the last 14 days imply the maximum sample size of both arms within 90 days, that is when 90 × visits per day is at least 2 × n per arm. If it is not met, the plan stops there and the read-out says "not feasible at current traffic". The traffic statement in the README is regenerated from the analytics API and never estimated by hand.

## What is not done

- No real visitor is assigned before the deferral rule is met.
- No analytics vendor other than Cloudflare Web Analytics, and no cookie.
- No interim look other than the five above, and no peeking at the arm difference between looks.
