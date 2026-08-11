# Reconcile job can outlive its Redis lease and keep writing after ownership is lost

## TL;DR
`BusinessUserAccountUpdateAttributesJob` can run longer than its 600s Redis lease, then continue batched MySQL writes after the lease has expired. This is a data-correctness risk: a second worker can acquire the same business while the first worker is still active.

## What happened
Datadog shows 25 of 51 hourly job-runtime maxima exceeded 600s over 7d, including 13 of 24 in the most recent day. The maximum successful run observed was 1,682s, about 2.8x the lease TTL.

## Root cause
The job acquires a Redis lease with `SET NX EX 600`, so ownership lasts 600s unless renewed (`lease-duration-7d.png:1`, 600s TTL). The job has measured successful runtimes up to 1,682s (`lease-duration-7d.png:1`, 1,682s max), and an 848s APM trace shows the release token no longer matched after the job outlived the TTL (`trace-848s.png:1`, ~248s beyond TTL). Writes are independent batched MySQL writes with no ownership check before writing (`trace-848s.png:1`, 848s active trace).

## Why it recurs / why now
Since the Jul 27 change point, hourly maxima exceed the 600s lease frequently: 25/51 over 7d and 13/24 in the latest day. Splunk also shows 5,813 of 30,776 scheduled retries over 7d fire at least 600s out, with a max around 750s.

## What we're asking for
- Add token-safe lease renewal/heartbeat while the job is active.
- Add an ownership check before batched writes or make writes safe after lease loss.
- Add telemetry that can prove or rule out same-business overlap.

## What we are NOT claiming
We are not claiming two workers have been proven to write the same business concurrently. That cannot be proven with current tags; the missing business identifier on `job.cpu.time_ms` is tracked as `#5935`.

## Chesterton's Fence
The lease exists to prevent duplicate reconciliation work for the same business, and the 10-minute TTL bounds stale locks when workers die. Any change should preserve stale-lock recovery while extending ownership only for live, token-holding workers.

## Artifact
<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```text
issue_kind: correctness-bug
title: Reconcile job can outlive its Redis lease and keep writing after ownership is lost
one_line: Business-user reconciliation can run past its 600s Redis lease and continue writes after ownership is lost.
status: incident-backed
severity: high
owning_area: business-user reconciliation
proven:
  - Datadog 7d hourly maxima show 25 of 51 job-runtime maxima exceeded the 600s lease TTL.
  - The most recent day shows 13 of 24 hourly maxima exceeded the 600s lease TTL.
  - The maximum successful runtime observed over 7d was 1,682s, about 2.8x the 600s TTL.
  - A preserved 848s APM trace shows the job acquired the lease, outlived the TTL by about 248s, and found the token mismatched at release.
  - Splunk shows 5,813 of 30,776 scheduled retries over 7d fired at least 600s out, with a maximum around 750s.
not_claimed:
  - We are not claiming proven simultaneous writes by two workers for the same business.
  - We are not naming the worst observed tenant or including any bare business, tenant, or account identifier.
  - We are not claiming the prior lease increase was wrong; it measured a narrower timer than whole-job runtime.
  - We are not claiming PR "#443839" fixes this job; it adds a renewal primitive but does not wire renewal here yet.
mechanism:
  - id: lease-ttl
    claim: The job lease is a Redis SET NX EX lease with a fixed 600s TTL.
    source: raw investigation notes
    metric: 600s TTL
    evidence_file: lease-duration-7d.png
  - id: runtime-over-ttl
    claim: Whole-job runtime frequently exceeds the fixed lease TTL.
    source: Datadog max:job.time{class:business_user_account_update_attributes_job}, 7d
    metric: 25/51 hourly maxima over 600s; 13/24 latest-day maxima over 600s; max successful run 1,682s
    evidence_file: lease-duration-7d.png
  - id: ownership-loss-trace
    claim: A live job can outlive the lease and lose token ownership before release.
    source: APM trace resource "business_user_account_update_attributes process"
    metric: 848s trace; about 248s beyond 600s TTL; release token mismatch
    evidence_file: trace-848s.png
  - id: retry-pressure
    claim: Retry timing can place another attempt after the original lease TTL while long jobs are still active.
    source: Splunk index=prod-resque sourcetype=github "Retrying BusinessUserAccountUpdateAttributesJob in"
    metric: 5,813/30,776 retries over 7d fired >=600s out; max about 750s
    evidence_file: splunk-retry-over600.png
  - id: observability-gap
    claim: Current telemetry cannot prove same-business overlap because business identifier is not tagged on job.cpu.time_ms.
    source: raw investigation notes; related issue "#5935"
    metric: 0 usable same-business overlap proofs from job.cpu.time_ms tags
    evidence_file: none
related_issues:
  - "#5935"
  - "#443839"
  - "#425262"
incident_ref: preserved 848s APM trace showing lease ownership lost while the job was still active
credible_record: Evidence comes from Datadog 7d job runtime maxima, a preserved 848s APM trace, Splunk 7d retry timing, and screenshots lease-duration-7d.png, trace-848s.png, and splunk-retry-over600.png.
data_handling: No customer/tenant names or bare business/tenant/account IDs are included; named data remains only in Enterprise-Platform-Bottlenecks.xlsx.
read_token: ARTIFACT-READ-OK-5933-lease-outlive
```

</details>
