# Product specification — spreadsheet-cleaner

> Status: draft. A coding agent must not implement product code until this specification is approved through Genesis.

## Problem

Repeated spreadsheet exports need the same corrections. The owner should be able to inspect every proposed edit, reuse approved rules and download a clean Excel copy in one session.

## Users

One owner on a personal computer. The owner controls the workbook, RecallDesk account and deployment.

## Functional requirements

- FR-1: Upload one .xlsx file, select a worksheet and confirm the source name used for matching rules.
- FR-2: Suggest trimming extra spaces and standardizing status labels. Flag exact duplicate rows and ambiguous dates for explicit decisions.
- FR-3: Show the row, column, original value, proposed value and reason. Allow editing, selecting, skipping and undoing changes before export.
- FR-4: Preview the selected changes and download a new .xlsx file. Preserve skipped cells, formulas and other worksheets in supported workbooks.
- FR-5: Save approved reusable mappings locally by source, sheet, column and original value. Send the approved rule verbatim to RecallDesk through add_memories with infer false.
- FR-6: Search RecallDesk through MCP on subsequent uploads. Verify candidates against exact local mappings and show their origin. Require approval before applying changes.
- FR-7: Report unavailable memory, denied writes and unconfirmed saves separately from workbook export. Allow retry without repeating a confirmed save.

## Non-functional requirements

- NFR-1: Light theme with readable contrast, keyboard navigation, visible focus and a review table usable at desktop and phone widths.
- NFR-2: Keep the API key server-side. Send only source, column and approved rule information to RecallDesk. Keep workbooks out of logs and remove temporary files after use or expiry.
- NFR-3: Validate workbook structure and limit expanded size before parsing. Reject unsupported features when safe round trips cannot be guaranteed.
- NFR-4: Bind the service to loopback. Use a private SSH tunnel for remote access. Keep secrets, personal workbooks and runtime data out of public Git history.

## Constraints

- Proposed stack: FastAPI, openpyxl, SQLite and a light browser UI served by the same application. Use a single Docker service with persistent rule storage.
- RecallDesk personal-account MCP endpoint /mcp/http with a dedicated Read + Write bearer key.
- Public source repository after review. Private runtime on the existing EC2 host, subject to deployment checks.

## Non-goals

- Multi-user accounts, registration, roles, public uploads, Excel add-ins, macros and automatic edits without approval.

## Acceptance criteria

- AC-1: A sample export shows all proposed edits. Unchecking one restores the original preview value and preserves that cell in the downloaded copy.
- AC-2: A duplicate and an ambiguous date stay unchanged until explicitly resolved. The original file hash stays identical.
- AC-3: Approving a reusable mapping sends infer false and preserves the exact values. A second workbook from the same source shows the suggestion for a matching value on a different row. A different column, source or original value receives no automatic mapping.
- AC-4: A denied write or unavailable MCP service still allows export and shows the actual memory status.
- AC-5: Keyboard-only review and download work. The light UI remains usable at 390 and 1440 pixels.
- AC-6: A private deployment survives restart with approved mappings intact. An external connection without the tunnel cannot reach the cleaner.

## Risks

- Semantic search can return similar rules. Verify the source, worksheet, column and original value against the local mapping before suggesting an edit. Label local matches accurately when MCP is unavailable.
- Workbook conversion can lose unsupported content. Test round trips and reject unsafe files with a clear explanation.
- A shared host can expose private data. Isolate the service, verify the listening address and inspect the publication diff.

## Open questions

- Confirm the first workbook shape with a synthetic example. Proposed default is a header row followed by tabular data.

## Proposed delivery stages

1. **Upload and inspect** — build the light workspace with a file picker, worksheet selector and source field. Verify valid and invalid files.
2. **Review changes** — build the before/after table, reason labels, filters and editable selections. Verify keyboard and mobile layouts.
3. **Export** — apply approved edits to a copy. Reopen the result and compare untouched cells and formulas.
4. **RecallDesk integration** — connect MCP, save approved rules and verify reuse across two uploads. Exercise denied writes and offline behavior.
5. **Private release** — run the full workflow, inspect the public repository contents, deploy separately and verify access and restart behavior.

These stages are a review draft. Genesis will generate the executable task plan after specification approval.
