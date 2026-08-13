## Decision summary

Index growth is observed across the window: about 56 roots and roughly 24.8k members in this fixture's sanitized extract. The chained write path is the leading mechanism and remains unconfirmed.

## Evidence ledger

- C-ROOTS observed: the extract covers about 56 roots at the end of the observed window.
- C-MEMBERS observed: those roots hold roughly 24.8k members in total, up from the start of the window.
- C-CHAIN inferred: chaining each index onto its parent would explain the member growth; no run confirms it.

Evidence delivery: degraded

### Evidence media

#### EIMG001 — Observed index membership composite

![Composite dashboard graph of index roots and members across the observed window](https://github.example/assets/index-membership-composite)

Provenance: Datadog composite; supplied query and observed time window
Supports: C-ROOTS, C-MEMBERS

#### EOMIT001 — privacy_blocked

Candidate CIMG003 was not included.
Affected claims: C-MEMBERS
Detail: privacy review state is unknown; review was not completed to safe

#### EOMIT002 — unsupported_host_reference

Candidate CIMG004 was not included.
Affected claims: C-ROOTS
Detail: no resolvable HTTPS reference with a nonempty hostname exists for this image

### Focused source excerpts

#### ECODE001 — example/repository/search_index.rb:20-25@deadbeef

The caller adds every member of every root to the index

Supports: C-ROOTS

```ruby
roots.each do |root|
  members_for(root).each { |member| index.add(root, member) }
end
```

#### ECODE002 — example/repository/search_index.rb:41-46@deadbeef

The accessor chains each index onto its parent index

Supports: C-MEMBERS

```ruby
def index
  @index ||= Index.new(index_config).chain(parent_index)
end
```

## Conflicts and unknowns

- Unknown: whether the chained write path executes outside this fixture's extract.
- Unknown: the privacy state of the reporter's console capture; no attestation was supplied.
- Conflict: the report describes one capture that has no resolvable host reference, so its content was never seen.

## Review map

- Start with the chained write in the index accessor, then the caller that fans members out per root.
- Treat the member count as an extract total, not a production or organization-wide measurement.
