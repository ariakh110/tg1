# CRM SMS-panel lead import handoff

Date: 2026-11-08. Status: importer and backend release bundle prepared locally;
production import is pending the owner's PuTTY deployment and confirmation.

## Source and accepted mapping

The supplied XLSX has one sheet and 222 populated rows. The `Number` column has
222 valid, unique Iranian mobile numbers. `Fullname`, `Birthdate` and `Email` are
empty. The owner chose the phone itself as the CRM customer name. Each new record
uses stage `new`, source `other`, a note identifying the SMS panel and its
`AddDate`, and no message consent or communication channel is inferred.

Existing CRM phone numbers are skipped without updates. Rows duplicated inside
the workbook or with invalid numbers prevent apply. No task is created and no
outbound message is sent. Customer rows are inserted with `bulk_create`, which
does not trigger the CRM post-save automation signal. There is no schema change.

## Implementation and package

- Command: `customers/management/commands/import_sms_panel_leads.py`
- Server helper: `ops/manual_deploy/import_sms_panel_leads.sh` resolves the
  running service's Python and database environment without printing secrets.
- Release files: `C:\Users\aria\deploy\crm-sms-leads-import-20261108`
- `backend.tar.gz` includes the management command; `frontend.tar.gz` is carried
  unchanged from the CRM phone-intake fix package. The updater is also unchanged.
- The workbook is not included in the release bundle.
- Preview is read-only. Apply requires the same file's SHA-256 and the
  `would_create` count shown by preview. An optional `--created-by USERNAME`
  records the CRM account on the new customers.

## Next action

The owner uploads the release files using the established PuTTY/WinSCP flow,
deploys the backend, then uploads the XLSX to a private server directory. Run the
server helper once without `--apply` for preview. Apply only with the exact
preview hash and proposed count. No
production import, test run, frontend build, provider send, commit or push was
performed in this task.
