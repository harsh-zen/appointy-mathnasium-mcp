- Added experimental, read-only `mathnasium_find_appointments` with bounded calendar filtering and cursor paging.

- Add API-key-verified support reads, native filtered appointment/staff/service pagination, scoped settings fallback, safe group student search and bounded GCP page continuation; exclude backend-only gaps.

- Derive guardian active status from the admin UI enrollment-window rule; preserve unknown status on incomplete reads and add frontend-parity regressions.
- Reject unsupported activity-log target filters; add API-key-verified upstream event-name and actor filters with filter-bound pagination.
- Add production-key-verified monthly utilization, overbooking and EMAIL send-history report reads with bounded scope, pagination, strict filters and agent usage instructions.

- Add a scoped enrollment PUT log read that separates incoming balances, successful response balances and failures.

- Fix scoped student and surname lookups; expose booking restrictions, availability exceptions, calendar blocks and newest guardians.
