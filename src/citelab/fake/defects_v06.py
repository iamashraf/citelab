"""The v0.6 defects (contract_v06 mode only). Each one breaks the case named in its text."""

V06_DEFECTS: dict[str, str] = {
    "v6_p50_over_p95": "V6-1: latency.found has p50_ms above p95_ms",
    "v6_inflight_below_concurrency": "V6-1: limits.max_inflight is below model_concurrency",
    "v6_queue_max_differs": "V6-1: load.queue_max is not limits.queue_max",
    "v6_found_after_deadline": "V6-2: a spent deadline gives a found reply 300 ms late",
    "v6_429_no_retry_after": "V6-3: a 429 busy has no Retry-After",
    "v6_429_reason_overloaded": "V6-3: a 429 body says overloaded, not busy",
    "v6_shed_slow": "V6-3: a shed reply takes 600 ms",
    "v6_shed_leaks_slot": "V6-4: a shed request keeps a slot, so later calls are shed too",
    "v6_429_with_queue": "V6-5: the second request is 429 although queue_max is 1 or more",
    "v6_cache_without_timings": "V6-6: a reply has cache although timings was not asked",
    "v6_bypass_other_doc": "V6-6: cache bypass cites another document_id",
    "v6_timings_unasked": "V6-7: timings_ms is sent although timings was not asked",
    "v6_timings_sum_over_total": "V6-7: the stage times add up to more than total",
    "v6_hit_has_model_time": "V6-7: a cache hit reports model time",
    "v6_abandoned_keeps_slot": "V6-8: a request the client closed keeps its slot until it ends",
}
