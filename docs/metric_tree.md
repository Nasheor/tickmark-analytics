# Metric tree for the public trading record

The definitions live in `metrics.yaml`. The formulas live in `src/tickmark_analytics/metrics.py` and nowhere else. The dashboard footer prints the sha256 of `metrics.yaml`, so a reader can check that the page and the definitions are the same.

```
return_pct  (north star: the all book since live_since)
├── inputs
│   ├── trades
│   ├── win_rate_pct ──┐
│   ├── avg_win_usdt   ├── together they set the expectancy per trade
│   ├── avg_loss_usdt ─┘
│   ├── profit_factor
│   ├── avg_pct_margin
│   └── closed_today_usdt, closed_today_pct
├── record guardrails
│   ├── max_dd_pct, max_dd_usdt            (how deep the record has fallen)
│   ├── adjusted_share_pct                 (how much of the listing was corrected after the fact)
│   ├── high_leverage_share_pct            (rows with leverage above 25)
│   ├── freshness_minutes                  (age of as_of, limit 30)
│   └── listing_completeness_pct           (listed rows against the summary, net of the delay)
└── site-health guardrails (from the analytics beacon, when present)
    ├── visits_per_day
    └── page_load_p75_ms
```

## Why each metric is there

**return_pct, the north star.** The record exists to show what the books returned since they went live. One number answers that, and every other metric either explains it or protects the trust a reader can put in it. It is measured on the all book since `live_since`, so a reader cannot pick a flattering book or a flattering start date. The dashboard still offers each book and each epoch, clearly labelled.

**trades.** The count of closed trades in the period, from the daily rows. A return from four trades means something different from a return from four hundred, so the count sits next to the north star.

**win_rate_pct, avg_win_usdt and avg_loss_usdt.** Win rate on its own misleads, because a high win rate with small wins and large losses still loses money. The three together give the expectancy per trade, which is the mechanism behind the return.

**profit_factor.** Gross wins over gross losses. It summarises the same mechanism in one ratio and is the figure most readers of a trading record look for.

**avg_pct_margin.** The mean return on margin per trade. It shows the size of a typical outcome relative to the capital at risk, which the USDT figures hide when position sizes change.

**closed_today_usdt and closed_today_pct.** What changed today. They make a fresh record visibly fresh, and the percentage is taken on the equity before today's closes so that a large day does not shrink its own denominator.

**max_dd_pct and max_dd_usdt, guardrails.** The deepest fall from a running peak. A rising return with a growing drawdown is a riskier record, not a better one. The proposed limits are 15 % and 150 USDT, for Avinash to set.

**adjusted_share_pct, guardrail.** The share of trade rows marked `adjusted`. Corrections are honest, but many of them make the record harder to trust, so the share is watched with a proposed limit of 10 %.

**high_leverage_share_pct, guardrail.** The share of rows with leverage above 25. It keeps the north star from improving through risk that the return figure alone does not show. The proposed limit is 25 %.

**freshness_minutes, guardrail.** Minutes since the summary's `as_of`. A record that stops updating fails quietly, so the dashboard shows the age with a limit of 30 minutes, the same limit the pre-registered test uses.

**listing_completeness_pct, guardrail.** Listed trade rows against the summary's trade count, net of the trades that closed inside the listing delay. The trades closed inside the delay are counted from the equity points after `as_of` minus `delay_minutes`. A shortfall means trades are missing from the public listing. The proposed limit is 95 %.

**visits_per_day and page_load_p75_ms, site-health guardrails.** They come from the Cloudflare Web Analytics API through `results/traffic.json` and are empty until the beacon has data. They protect readers from a slow or unreachable site and feed the deferral rule of the A/B test.

## What is assumed

The field names come from the publisher's allowlist as listed in the build spec (`summary`, `equity`, `daily`, `trades`, `epochs`). The document layout used here (books keyed by name, equity points with `t` and `equity`, daily rows with `date`, `pnl_usdt` and `trades`, trade rows with `closed_at`) and the formulas were written for this repository and have not been checked against the publisher's own `_stats` code. Avinash should check them before the dashboard reads live documents.
