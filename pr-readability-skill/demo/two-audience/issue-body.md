## Summary

Enterprise team sync is reported to drop some members when a group grows past
about 5,000 users. The failure is intermittent and not yet reproduced.

## Evidence / Context

Two operators reported missing members after large-group syncs; one attached a
sync log showing the job completing without an error. No reproduction steps,
affected member list, or frequency data were supplied.

## Requested outcome

Reproduce the drop against a >5,000-member group, identify where in the sync path
members are lost, and measure how often it happens.

## What we are NOT claiming

We are not claiming a confirmed root cause, a measured drop rate, or that every
large-group sync is affected — only the two reports above.

## Chesterton's Fence

The size-based batching in team sync likely exists to bound job runtime; any fix
should preserve that bound rather than remove batching outright.
