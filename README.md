# Appointy Mathnasium MCP Server

Support-native MCP server for Mathnasium Appointy core lookup workflows.

## Experimental Warning

This MCP is an experimental support automation PoC.
It is intentionally built on top of existing Appointy APIs as-is, without changing existing APIs and without introducing new backend wrapper endpoints.
Behavior and response shapes can evolve as the underlying APIs evolve.

## P0 Tools Implemented:

- `mathnasium_get_group_context`
- `mathnasium_find_center`
- `mathnasium_find_guardian`
- `mathnasium_find_student`
- `mathnasium_get_entity`
- `mathnasium_find_appointments`
- `mathnasium_search_custom_logs`
- `mathnasium_get_enrollment_sync_history`


## Data Source Notes:

- `mathnasium_get_group_context` uses GraphQL `AppQuery`.
- `mathnasium_find_center` uses cached GraphQL context index.
- `mathnasium_find_guardian` is GraphQL-first (`customers`) with guardian-student enrichment from `CustomerDetailQuery`.
- `mathnasium_find_student` uses verified group-scoped `mathnasiumSearchEntity(type: Student)` and hydrates validated IDs; guardian-scoped reads retain `students(guardianId: ...)`.
- `mathnasium_get_entity` is a common read-only entity lookup for objects not covered by the first-class center/guardian/student tools.
- Guardian and student responses include enrollment-rich fields where available (`enrollments`, membership/session details, delivery methods, holds).
- `mathnasium_search_custom_logs` searches the same production GKE logs using custom text, queryId, path, message, and endpoint filters without exposing raw Cloud Logging syntax.

## Environment Variables

Required:

- `APPOINTY_API_BASE_URL`
- `APPOINTY_API_KEY`
- `MATHNASIUM_GROUP_ID`

Optional:

- `DEFAULT_SUPPORT_USER_ID`
- `DEFAULT_FIRST` (default `25`)
- `GROUP_CONTEXT_CACHE_TTL_SECONDS` (default `900`)
- `APPOINTY_TIMEOUT_SECONDS` (default `20`)
- `ENABLE_PII_MASKING` (default `false`)
- `APPOINTY_BOOKING_URL_TEMPLATE` (default `https://mathnasium-booking.appointy.com/{locationSlug}`)
- `GOOGLE_APPLICATION_CREDENTIALS_JSON` (preferred deployed secret containing the service account JSON)
- `GOOGLE_APPLICATION_CREDENTIALS` (local path to service account key, or use ADC/workload identity)
- `GCP_PROJECT_ID` (default `waqt-prod`)
- `GCP_LOG_LOCATION` (default `europe-west1-c`)
- `GCP_CLUSTER_NAME` (default `mathphase2-prod-gke`)
- `GCP_NAMESPACE` (default `prod`)
- `GCP_POD_APP_LABEL` (default `deployment`)
- `GCP_LOG_DEFAULT_LOOKBACK_HOURS` (default `48`)
- `GCP_LOG_MAX_LIMIT` (default `200`)
- `GCP_LOG_CHUNK_HOURS` (default `48`)
- `GCP_LOG_QUERY_TIMEOUT_SECONDS` (default `20` per chunk)
- `GCP_LOG_TOTAL_TIMEOUT_SECONDS` (default `45`; effective application cap is `25` seconds)
- `GCP_LOG_MAX_ATTEMPTS` (default `2` per chunk)
- `GCP_LOG_RETRY_BACKOFF_SECONDS` (default `1`)

## Tool Input Notes

- `mathnasium_find_guardian`
  - Requires `parentId` (`companyId` or `locationId`).
  - Searches only inside that scope (no cross-company scan).
  - Accepts at least one of: `email`, `name`, `firstName`, `lastName`, `phone`.
  - `name` can be a full/partial name; `firstName` and `lastName` are available when the agent has separated name parts.
- `mathnasium_find_student`
  - Uses group-level student search (`MATHNASIUM_GROUP_ID`) directly.
  - `guardianId` is supported as a direct filter.
  - `guardianEmail` is only a hint and is ignored unless `guardianId` is also provided.
- `mathnasium_get_entity`
  - Use for exact scoped reads of entities not covered by center/guardian/student tools.
  - Supported `entityType` values: `appointments`, `services`, `employees`, `resources`, `group_settings`, `company_settings`, `location_settings`, `apps`.
  - For `appointments`, `services`, and `resources`, pass a location-level `parentId`.
  - `services` returns session-type linkage data: `membershipTypeIds`, `gradeRangeIds`, linked names, durations in seconds/minutes, active status, and booking-rule metadata. This lets support compare a student's enrollment IDs with the session types configured at that center.
  - For `employees`, pass a company-level `parentId`.
  - For `company_settings` and `apps`, pass `companyId`.
  - For `location_settings`, pass both `companyId` and `locationId`.
  - Optional `entityId` filters exact IDs from returned list results; no fuzzy name matching is performed.
  - This intentionally does not replace `mathnasium_find_center`, `mathnasium_find_guardian`, or `mathnasium_find_student`.
- `mathnasium_search_custom_logs`
- `mathnasium_get_enrollment_sync_history`

  - Use for non-standard log investigations where the agent already has exact terms, query IDs, request paths, endpoint names, or error/message text.
  - `source` can be `all`, `admin_requests`, `graphql`, or `radius_wrappers`.
  - Accepts `textTerms`, `identifiers`, `messages`, `queryIds`, `paths`, `endpointNames`, `statusCodes`, ISO `startTime`/`endTime`, and `matchAllTerms`.
  - For Radius wrapper sync logs, use `source="radius_wrappers"` with identifiers and optional `endpointNames` such as `customer-account`, `student`, or `appointment`.
  - Requires at least one meaningful filter; it will not run a broad unfiltered production log scan.
  - Long date ranges are searched sequentially in newest-first 48-hour chunks. Results are deduplicated and share one global limit.
  - Raw payloads are automatically omitted for long-range searches. After finding relevant timestamps, rerun a 48-hour-or-shorter window with `includePayload=true`.

Transport/runtime (optional):

- `MCP_TRANSPORT` (`stdio` by default, supports `sse`, `streamable-http`)
- `MCP_HOST` (default `127.0.0.1`)
- `MCP_PORT` (default `8010`)
- `MCP_STREAMABLE_HTTP_PATH` (default `/mcp`)
- `MCP_SSE_PATH` (default `/sse`)
- `MCP_JSON_RESPONSE` (default `false`)
- `MCP_STATELESS_HTTP` (default `false`)
- `MCP_LOG_LEVEL` (default `INFO`)

## Local Run

```bash
cd appointy_mathnasium_mcp
uv run appointy-mathnasium-mcp --transport stdio
```

For remote transport:

```bash
cd appointy_mathnasium_mcp
uv run appointy-mathnasium-mcp --transport streamable-http --host 0.0.0.0 --port 8010
```

Health endpoint:

- `GET /health`

## Docker

Build:

```bash
docker build -t appointy-mathnasium-mcp .
```

Run (uses existing env vars):

```bash
docker run --rm -p 8080:8080 \
  -e APPOINTY_API_BASE_URL \
  -e APPOINTY_API_KEY \
  -e MATHNASIUM_GROUP_ID \
  -e GOOGLE_APPLICATION_CREDENTIALS_JSON \
  -e GOOGLE_APPLICATION_CREDENTIALS \
  -e GCP_PROJECT_ID \
  appointy-mathnasium-mcp
```
## Verified Support Reads (API key)

The support additions use existing GraphQL reads, not new Appointy backend endpoints.
`mathnasium_get_entity` accepts these additional exact `entityType` values:

| Type | Required arguments | Meaning / limits |
| --- | --- | --- |
| `booking_rules` | location `parentId` | Location rules; optional `serviceId` reads the service override. Interpret `policyType` before interval values. |
| `portal_settings` | location `parentId` | Guardian portal/booking and recurring-booking toggles. |
| `availability_rules` | location `parentId` | Configured current/expired blocks, recurrence, services, resources and capacity; native cursor. |
| `availability_window` | location `parentId`, `startFrom`, `startTo` | Rules intersecting a window up to 31 days; bounded local continuation. |
| `bookable_slots` | location `parentId`, `studentId`, `enrollmentId`, `serviceId`, `durationSeconds`, dates | Existing slot and eligible-service results; at most 7 days. Empty slots are not a complete diagnosis. |
| `bookable_durations` | location `parentId`, `studentId`, `serviceId`, dates | Durations in seconds; at most 7 days. |
| `enrollment_balance` | `studentId`, `guardianId` | Monthly remaining-bookable buckets; set the actual `timezone`. Not attendance counts or Radius history. |
| `recurring_series` | seed appointment `entityId` | Series occurrences and recurrence rule. Use a seed appointment; direct `rec_`-only lookup is not supported by this tool. |
| `attendance_statuses` | location `parentId` | Custom attendance names/IDs such as No-show, separate from overall appointment status. |
| `activity_logs` | `parentId`, dates | Audit evidence up to 90 days; optional exact `eventIds`; offset wrapped in a filter-bound cursor. Deleted snapshots can be incomplete. |
| `guardian_profile` | guardian `entityId` | Stored profile timezone and available audit dates. |
| `student_audit` | student `entityId` | Explicit audit field-mask read. |
| `record_metadata` | `companyId`, optional `locationId` | Raw and decoded metadata, including separately stored AutoInvites; unknown timestamps remain null. |
| `instructor_services` | location `parentId`, `instructorId` | Assigned services with native pagination. |
| `consumer_appointment_count` | location `parentId`, `studentId` or `guardianId` | Undated upstream counter, not a monthly usage report. |
| `radius_student` | Radius student ID in `entityId` | Current wrapper projection, not last received payload/history. |

Use full IDs returned by lookup. Short company IDs are supported; short location IDs
need a company or a unique center-context match. Never substitute IDs from another group.
For list reads, follow `next_cursor` with identical filters until `has_more=false`.
The local continuation used for slots/window reads re-fetches the bounded window; it
is not a snapshot and results can move if availability changes.

`employees` now includes roles with their applicable scope, module names, location
assignments and profile timezone. `employees` and `services` paginate with native cursors.
Settings lookups accept short/full company/location IDs and fall back to a direct read
when an otherwise valid record is absent from cached group context.

### Filtered appointments

Use `mathnasium_find_appointments` (or `get_entity` type `appointments` with
`studentId`/`guardianId`, `startFrom`/`startTo`, `parentId` and `cursor`).
Student, booking-customer, date and overall status filters execute upstream.
The dedicated tool also accepts `custom_status_ids` from `attendance_statuses`.
Default order is newest first; `order=asc` is supported. At most 50 rows per page,
with a native filter-bound continuation. A location alone is rejected; provide an
identity or a positive date window no longer than 62 days. When dates are omitted
with an identity, the default is 31 days before through 31 days after now.
An overall `APPOINTMENT_*` status is not an attendance label. Creator IDs do not
by themselves identify a Radius sync. History is evidence, not a fabricated actor/source.

### Log search continuation

`mathnasium_search_custom_logs` reads one native GCP page (up to 50 rows) before
returning, and scans empty newest-first chunks within a hard application budget of
at most 25 seconds. The GCP RPC has an explicit timeout and automatic SDK retries
are disabled; application retry attempts remain bounded by that deadline.
Use `cursor` with the identical arguments for `next_cursor`. A timed-out chunk
returns `partial=true`, a reason and a retryable continuation, not an empty success.
`summaryOnly=true` omits rows and returns **page-level** counts/latest error, not a
full-window aggregate. A partial/limited search never proves that no request exists.
Infrastructure/proxy 503s outside the application cannot be guaranteed absent.
Name/identifier search retains existing text-match semantics; exact structured-field
indexing is not claimed by these changes.

### Excluded backend gaps

No direct recurring-ID reads, provider delivery/suppression, sync/balance history, complete deleted-availability
snapshots or authoritative all-reasons eligibility endpoint is added. Null audit
fields remain unknown. There are no writes, new authentication settings or deployment changes.


### Guardian active-status semantics

`mathnasium_find_guardian.active` now mirrors the QA admin **guardian detail badge**,
not a hard-coded true value, account-enabled state, or student booking eligibility.
`activeStatus` is `active`, `inactive` or `unknown`; `activeStatusSource` is
`admin_ui_enrollment_windows` when calculated, otherwise `unavailable`.
A failed, partial or incomplete detail read returns `active: null` with warnings.

The traced frontend source is QA release `3ffc4d0`,
`98.2ff17b35.chunk.js`, helper module 1975 and guardian detail module 4755.
The view maps `students.edges` to nodes, invokes the helper with the configured
UI timezone and shows Inactive when `allStudentsInactive` is true after loading.
The helper compares instants without day rounding; timezone-aware API timestamps
are compared as UTC instants here.

- No students, or students with no enrollments: inactive.
- Finite enrollment windows: a student is inactive if every window is wholly
  past or wholly future. A current window makes that student active.
- The exact year-1/Unix-epoch sentinel end dates are open-ended; an open-ended
  enrollment is inactive before its start, active once started.
- The frontend's mixed finite/open-ended branch uses **OR** between “all finite
  windows outside now” and “all open-ended starts future”. This counterintuitive
  behavior is preserved for UI parity, not silently corrected in the MCP.
- Guardian active means at least one linked student is active under this rule.
- Holds, remaining balance and raw activeMembership do not decide this badge.
  A future enrollment can still allow advance booking while its guardian badge
  is inactive. Student scheduling calculations are intentionally unchanged.

`tests/fixtures/guardian_ui_status.json` contains 21 expected cases generated by
executing the published frontend helper with its original Moment dependency and
fixed `moment.now`, including boundaries, offsets and mixed-window behavior.

### Activity-log filters

For `mathnasium_get_entity(entityType="activity_logs")`, use `parentId`,
`startFrom`, `startTo` (maximum 90 days), `eventIds`, `displayEventName`,
`userEmail`, `userId`, `ipAddress`, `limit` and `cursor`. Event IDs identify
activity event types; user fields identify the actor, not an affected guardian.
The new fields are forwarded to Appointy's `ListActivityLogFilterInput`, not
filtered locally after downloading pages. All supplied filters are cursor-bound;
continue with the same arguments. Upstream matching semantics are retained.

`entityId`, `serviceId`, `studentId`, `guardianId`, `enrollmentId`, `instructorId`
and `durationSeconds` are rejected for activity logs instead of silently ignored.
The unsupported legacy `type` argument is explicitly rejected; it is not an alias
for `entityType` or an event filter. Actor/event filters are rejected for other
entity types. No new tool, raw query access or mutation was added.

```json
{
  "entityType": "activity_logs",
  "parentId": "grp_.../com_.../loc_...",
  "startFrom": "2026-11-01T00:00:00Z",
  "startTo": "2026-11-02T00:00:00Z",
  "displayEventName": "<event name confirmed from audit evidence>",
  "userId": "usr_...",
  "limit": 25
}
```

A stopped two-page scan is partial coverage, not evidence that no change occurred.
Direct service/entity filtering still needs upstream support. Before/after setting
values are only established if the audit payload actually contains them.

### Read-only production reports

Three additional `get_entity` modes are API-key-verified on production. All require
company/location `parentId` and support `limit` 1-50 (default 25). Other entity IDs,
student/guardian/enrollment/service filters and activity filters are rejected;
these reports do not offer those upstream filters. Follow `next_cursor` with
identical arguments, including limit. These modes do not change existing tools.

| Type | Arguments | Returned evidence |
| --- | --- | --- |
| `monthly_utilization` | `reportMonth: YYYY-MM`, actual center `timezone` | Enrollment/student IDs, allowedSessions, maxSessions and raw bookedSessions month/count/outsideBookingWindow buckets. reportMonth is a START month, not an exclusive one-month filter. Native offset paging. |
| `overbooking_report` | `reportMonth: YYYY-MM`; leave `timezone=UTC` | Upstream overbooking rows, enrollment/student IDs, appointment times, session and booking metadata, total/downloadLimit. No upstream timezone/paging argument; uses a UTC first-of-month date anchor and bounded local continuation over returned rows. |
| `notification_history` | `startFrom`, `startTo` at most 24 hours; optional `notificationAddress`; leave `timezone=UTC` | EMAIL send events, recipient address, event ID/description, sent time and actor ID, total/downloadLimit. Native offset paging; explicit timestamp offsets define the window. Not delivery/bounce/suppression status. |

Report dates use a verified first-of-month `00:00:00Z` anchor; utilization also
forwards the supplied timezone. No additional date/time semantics or attendance
attribution are inferred. Scope results to a student/enrollment by inspecting
returned IDs; no local post-filter pretends to be server-side filtering.

Overbooking `source_truncated=true` / `status=partial` means upstream returned fewer
rows than total. Exhausting local pages does not recover omitted rows. Local
continuation re-fetches the report; it is not a stable snapshot. A zero-row report
is not proof of any particular ticket's root cause. Flexible/unlimited allowance
semantics must not be guessed from a zero allowance. Exact #12735 acceptance data
has not been confirmed. Large report windows can still be slow; notification reads
are deliberately capped at one day, with no automatic retry or timeout increase.

Production verification does not imply
QA key grants have been updated; earlier QA report access was denied.

### Enrollment sync history

`mathnasium_get_enrollment_sync_history` reads scoped student PUT outcome logs
for a Radius enrollment ID. It reports observed incoming and successful-response
balances separately from failures. It does not change the general log-search tool.
See [enrollment sync agent instructions](ENROLLMENT_SYNC_AGENT_INSTRUCTIONS.md)
for scope, pagination and evidence limits.

### Scoped student and booking investigations

- Pass `centerId` to `mathnasium_find_student` for upstream location-scoped
  search. Follow `next_cursor` with the same filters, even if post-validation
  drops results from a page. Unscoped name lookup still uses group search.
- `mathnasium_find_guardian` accepts `lastName`; a single-token `name` checks
  both first and last name inside the specified scope.
- `enrollment_balance` can infer the primary guardian from a full student
  ID. `bookable_slots` can infer a single enrollment covering the requested
  dates. If ambiguous, pass `enrollmentId`; location, service, date window
  and duration are still needed. `bookable_durations` already needs no
  guardian or enrollment ID.
- `availability_window` returns exception replacement slots and calendar
  blocks separately. Use the student's enrollment holds for student-specific
  restrictions. Review block source and status; do not assume all blocks are
  instructor time off or all overrides are bookable.
- `guardian_booking_restrictions` takes `companyId` and `guardianId`;
  `guardian_booking_defaults` takes `companyId`. Read booking type and rule
  frequency together; a missing rule is not proof of unlimited booking.
  Defaults are separate evidence, not a substitute for the guardian record.
- `location_guardians` takes a location `parentId`, `limit` and optional
  `cursor`. Results include creation dates, newest first; creation date
  alone does not prove what booking restriction was applied.
