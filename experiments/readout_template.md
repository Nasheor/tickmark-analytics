# Read-out: landing-view test{% if r.label %} ({{ r.label }}){% endif %}

{% if r.label %}**{{ r.label | capitalize }}.** Every number below comes from synthetic counts made by `src/tickmark_analytics/readout.py` (seed {{ r.seed }}, true relative effect {{ (100 * r.true_relative_effect) | round(0) | int }} %). No visitor was assigned.

{% endif %}Design as pre-registered (`experiments/preregistration.md` and amendment 1): baseline {{ r.design.p0 }}, minimum detectable effect {{ (100 * r.design.mde_relative) | round(0) | int }} % relative, alpha {{ r.design.alpha }} two-sided, power {{ r.design.power }}, {{ r.design.looks }} looks, O'Brien-Fleming spending, {{ r.design.n_per_arm }} visits per arm at most.

## Decision

**{{ r.decision[0] | upper }}{{ r.decision[1:] }}.** The test stopped at look {{ r.stop_look }} of {{ r.design.looks }} ({{ r.stop_reason }}).

## Effect

| Measure | Value |
|---|---|
| Visits, A and B | {{ r.visits_a }} and {{ r.visits_b }} |
| Conversion to the trades view, A | {{ r.rate_a_pct }} % |
| Conversion to the trades view, B | {{ r.rate_b_pct }} % |
| Effect B − A, CUPED-adjusted | {{ r.effect_pp }} percentage points ({{ r.effect_relative_pct }} % relative) |
| 95 % repeated confidence interval | {{ r.rci95_pp[0] }} to {{ r.rci95_pp[1] }} percentage points |
| Effect B − A, unadjusted | {{ r.effect_unadjusted_pp }} percentage points |
| Z, CUPED-adjusted and unadjusted | {{ r.z_cuped }} and {{ r.z_unadjusted }} |
| Boundary at the stopping look | {{ r.boundary_at_stop }} |
| CUPED variance reduction | {{ r.cuped_variance_reduction_pct }} % |

The interval is the estimate plus or minus the boundary value at the stopping look times the standard error, so it keeps 95 % coverage under the five-look design.

## Looks

| Look | Visits per arm | Z, CUPED-adjusted | Boundary |
|---|---|---|---|
{% for lk in r.looks %}| {{ lk.look }} | {{ lk.visits_per_arm }} | {{ lk.z_cuped }} | {{ lk.boundary }} |
{% endfor %}
## Guardrails

| Guardrail | A | B | Limit | Status |
|---|---|---|---|---|
| Page load p75, ms | {{ r.guardrails.page_load_p75.A }} | {{ r.guardrails.page_load_p75.B }} | {{ r.guardrails.page_load_p75.limit }} | {{ r.guardrails.page_load_p75.status }} |
| Bounce proxy, % of landing visits with one page view | {{ r.guardrails.bounce_proxy.A }} | {{ r.guardrails.bounce_proxy.B }} | {{ r.guardrails.bounce_proxy.limit }} | {{ r.guardrails.bounce_proxy.status }} |
| Record freshness, largest age in minutes | {{ r.guardrails.record_freshness.max_minutes }} | same record | {{ r.guardrails.record_freshness.limit }} | {{ r.guardrails.record_freshness.status }} |

## Limits

- The primary metric is a ratio of counts per path. A visit that opens the trades view twice counts twice.
- The covariate is a stratum mean, so CUPED can only remove the part of the variance that lies between strata.
- One site, one change, one primary metric. The result says nothing about other changes.
