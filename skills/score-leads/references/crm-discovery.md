# CRM / connector discovery protocol

ICP-scorer is **tool-agnostic**. It never assumes a specific CRM. At runtime, inspect whatever MCP
servers are connected and map their tools to the capabilities needed. This single protocol serves
**both** uses: PLG enrichment **reads** (usage/account data) and the optional ingest stage
**writes** (upsert scored leads). Discover once, reuse.

## 1. Enumerate connected tools
List every available tool. Match on tool **descriptions**, not names — every vendor names things
differently. Group into a `crm` capability bucket:

| Capability | What it does | Example name fragments (non-exhaustive) |
|------------|-------------|------------------------------------------|
| `search` | Find records by query/filter | `search_records`, `search`, `query`, `list_contacts` |
| `get` | Fetch one record by id | `get_deal`, `get_company`, `get_contact`, `get_object` |
| `list` | Page through records | `list_deals`, `list_companies`, `get_objects` |
| `update`/`create` | Write/upsert a record | `update_record`, `create_contact`, `upsert`, `batch_update` |

Recognize common CRMs as hints, not a whitelist: **HubSpot, Salesforce, Pipedrive, Close,
Attio, Zoho, Copper, MS Dynamics**.

## 2. Resolve the active CRM
- Exactly one → use it.
- Several → ask the user once which to use; remember the choice for the session.
- None → **disclose**. For PLG read: degrade to web-search-only. For ingest: tell the user there is
  nothing to push to and skip the stage. Never fabricate.

## 3. Probe shape before bulk use
Call the `search`/`list` tool once with a small limit to learn parameter names, pagination (cursor/
page/offset), date filtering, and the **stable id field** used for dedup. If no stable id exists,
synthesize one from domain. Record the resolved tool map for the session so later calls skip
re-probing.

## 4. Pagination & rate discipline
Always paginate to completion; never assume page one is all. Pull in batches; persist after each
batch so a long read/write is **resumable** via cursor. Back off on rate limits. Dedup by stable id
(domain).

## 5. Write discipline (ingest)
Probe the write tool's shape on **one** record first. **Dry-run** the upsert mapping and show the
user before bulk writes. Upsert by domain / stable id so re-runs update rather than duplicate.
