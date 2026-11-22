# Read-out: landing-view test (fixture, not a live result)

**Fixture, not a live result.** Every number below comes from synthetic counts made by `src/tickmark_analytics/readout.py` (seed 7, true relative effect 20 %). No visitor was assigned.

Design as pre-registered (`experiments/preregistration.md` and amendment 1): baseline 0.1, minimum detectable effect 20 % relative, alpha 0.05 two-sided, power 0.8, 5 looks, O'Brien-Fleming spending, 3936 visits per arm at most.

## Decision

**Ship B.** The test stopped at look 4 of 5 (efficacy boundary crossed).

## Effect

| Measure | Value |
|---|---|
| Visits, A and B | 3149 and 3149 |
| Conversion to the trades view, A | 10.26 % |
| Conversion to the trades view, B | 12.38 % |
| Effect B − A, CUPED-adjusted | 1.97 percentage points (19.2 % relative) |
| 95 % repeated confidence interval | 0.14 to 3.79 percentage points |
| Effect B − A, unadjusted | 2.13 percentage points |
| Z, CUPED-adjusted and unadjusted | 2.47 and 2.665 |
| Boundary at the stopping look | 2.2898 |
| CUPED variance reduction | 0.64 % |

The interval is the estimate plus or minus the boundary value at the stopping look times the standard error, so it keeps 95 % coverage under the five-look design.

## Looks

| Look | Visits per arm | Z, CUPED-adjusted | Boundary |
|---|---|---|---|
| 1 | 788 | -2.27 | 4.8769 |
| 2 | 1575 | 0.434 | 3.357 |
| 3 | 2362 | 1.554 | 2.6803 |
| 4 | 3149 | 2.47 | 2.2898 |

## Guardrails

| Guardrail | A | B | Limit | Status |
|---|---|---|---|---|
| Page load p75, ms | 1240.0 | 1275.0 | B at most 10 % above A | ok |
| Bounce proxy, % of landing visits with one page view | 41.0 | 42.5 | B at most 5 points above A | ok |
| Record freshness, largest age in minutes | 9.0 | same record | at most 30 minutes | ok |

## Limits

- The primary metric is a ratio of counts per path. A visit that opens the trades view twice counts twice.
- The covariate is a stratum mean, so CUPED can only remove the part of the variance that lies between strata.
- One site, one change, one primary metric. The result says nothing about other changes.
