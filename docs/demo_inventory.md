# API inventory

4 endpoints from 8 calls.

| Method | Path | Calls | Statuses | Median ms | Credentials seen | Query parameters |
|---|---|---|---|---|---|---|
| GET | /api/orders | 3 | 200 x3 | 16 | yes | status?, token? |
| GET | /api/users | 1 | 200 x1 | 32 | yes | - |
| POST | /api/users | 1 | 201 x1 | 2 | yes | - |
| GET | /api/users/{userId} | 3 | 200 x2, 404 x1 | 2 | yes | - |

## Notes

- Path templates come from a heuristic: numeric, UUID, long hex and mixed letter-and-digit segments become parameters. Check the table for IDs it missed or words it mistook for IDs.
- Everything is inferred from the calls in the recording. A field that was always present may be optional in the real API, and unrecorded endpoints are absent.
- Calls without a JSON response body (pages, scripts, images) are not listed.
- Query parameters marked with ? were absent on some calls.
