Title: Reconcile job can outlive Redis lease and write after losing ownership

## Context

`BusinessUserAccountUpdateAttributesJob` acquires a Redis distributed lease for a business using `SET NX EX 600`. The job then performs eager role and license recalculation followed by independent batched MySQL writes.

The job frequently runs longer than the 600s lease TTL. Because the lease is not renewed and the job does not re-check ownership before writing, Redis can expire the lease while worker A is still active. Worker B can then acquire the same business and run concurrently. This is a data-correctness risk, not a latency issue.

## Evidence

### Runtime regularly exceeds the lease TTL

Datadog query: `max:job.time{class:business_user_account_update_attributes_job}`

Past 7 days:
- 25 of 51 hourly maxima exceeded 600s since the Jul 27 change point.
- 13 of 24 hourly maxima exceeded 600s in the most recent day.
- 7-day max successful run: 1,682s, about 2.8x the Redis TTL.

Worst caught run:
- Tenant: Northwind Traders
- `business_id`: `4471002`
- Runtime: `1,682s`

Screenshot available: `lease-duration-7d.png`

### APM trace shows the job losing lock ownership while still active

A preserved 848s APM trace for resource `business_user_account_update_attributes process`:
1. Job acquired the lease.
2. Job ran past the 600s TTL by about 4 minutes.
3. At release, the token no longer matched.
4. That means ownership was lost while the job was still active.

## Current Risk

The unsafe interleaving is:
1. Worker A acquires lease for business X with TTL 600s.
2. Worker A runs longer than 600s.
3. Redis expires the lease.
4. Worker B acquires the lease for business X.
5. Worker A continues batched MySQL writes without proving it still owns the lease.
6. Worker B also calculates and writes for the same business.

## Attachments
- lease-duration-7d.png
- trace-848s.png
- splunk-retry-over600.png

```yaml
triage:
  team: enterprise-primitives
  issue_type: bug
  severity: high
  risk_type: data_correctness
  component: BusinessUserAccountUpdateAttributesJob
  affected_lock:
    backend: redis
    acquire: "SET NX EX 600"
    ttl_seconds: 600
  evidence:
    max_successful_runtime_seconds_7d: 1682
    apm_trace_runtime_seconds: 848
```
