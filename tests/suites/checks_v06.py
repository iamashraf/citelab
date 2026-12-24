"""Which defect each contract-v0.6 case must fail against, and the fake it runs on.

V6-9 and V6-10 never run (no purge identity, a host case) and have no failing fake.
"""

from suites.harness import Check

SUITE = "contract-v0.6"
V = {"contract_v06": True}
SHED = {**V, "max_concurrency": 1, "service_delay_s": 0.2}  # a second request finds the slot taken
QUEUE = {**SHED, "queue_max": 1}
SLOW = {**V, "max_concurrency": 1, "service_delay_s": 1.8}  # model time over the 1500 ms deadline
ABANDON = {**V, "max_concurrency": 1, "service_delay_s": 2.0}

CHECKS: list[tuple[str, Check]] = [
    ("V6-1", Check("v6_p50_over_p95", V, SUITE)),
    ("V6-1", Check("v6_inflight_below_concurrency", V, SUITE)),
    ("V6-1", Check("v6_queue_max_differs", V, SUITE)),
    ("V6-2", Check("v6_found_after_deadline", SLOW, SUITE)),
    ("V6-3", Check("v6_429_no_retry_after", SHED, SUITE)),
    ("V6-3", Check("v6_429_reason_overloaded", SHED, SUITE)),
    ("V6-3", Check("v6_shed_slow", SHED, SUITE)),
    ("V6-4", Check("v6_shed_leaks_slot", SHED, SUITE)),
    ("V6-5", Check("v6_429_with_queue", QUEUE, SUITE)),
    ("V6-6", Check("v6_cache_without_timings", V, SUITE)),
    ("V6-6", Check("v6_bypass_other_doc", V, SUITE)),
    ("V6-7", Check("v6_timings_unasked", V, SUITE)),
    ("V6-7", Check("v6_timings_sum_over_total", V, SUITE)),
    ("V6-7", Check("v6_hit_has_model_time", V, SUITE)),
    ("V6-8", Check("v6_abandoned_keeps_slot", ABANDON, SUITE)),
]
