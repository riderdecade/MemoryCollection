# Notion Setup

## What this connector does

The Notion connector can collect:

- pages returned by Notion search
- databases and recent database rows
- selected block content from pages the token can access

Everything is normalized into local records for the Memory Library.

## Recommended credential

Store a Notion API token in:

```env
NOTION_API_TOKEN=<your-token>
```

MemoryCollection accepts a Notion API token from either:

- a Notion personal access token (user-scoped)
- an internal connection installation token (workspace-scoped bot)

## Which token to choose

Choose one of these:

1. Personal access token: simplest for a personal script, CLI workflow, or trusted local tool acting as you.
2. Internal connection token: better when you want a dedicated workspace bot with explicitly shared pages and databases.

MemoryCollection works with either as long as the token can read the content you want to collect.

## How to create it

### Option A: personal access token

Use this when you want the token to act with your own Notion permissions.

Official docs:

- https://developers.notion.com/guides/get-started/personal-access-tokens

### Option B: internal connection

Use this when you want a workspace-scoped bot token.

1. Open the Notion developer portal.
2. Go to `Internal connections`.
3. Create a new connection.
4. Open its `Configuration` tab.
5. Copy the installation access token.
6. Grant the connection page or database access before collecting data.

Official docs:

- https://developers.notion.com/guides/get-started/internal-integrations
- https://developers.notion.com/guides/get-started/authorization

## Important access rule

Having a token is not enough by itself.

- Personal access token: the token can only read content you can already access.
- Internal connection: the connection must be granted access to the relevant pages or databases, either from the developer portal or from the page's `Connections` menu.

If the token has no access to the content, the API will return errors or empty results.

## Store it locally

Repository-local option:

1. Open `local.env`.
2. Add `NOTION_API_TOKEN=<your-token>`.
3. Never commit `local.env`.

API-assisted local write:

- `PUT /api/integrations/notion/link`

## Verify with MemoryCollection

```powershell
python -m memorycollection.cli probe-integration --connector notion
python -m memorycollection.cli collect-integration --connector notion --query memory --save
python -m memorycollection.cli collect-integration --connector notion --query 申请季 --save
```

Start with a targeted query such as a project, workspace, or topic keyword. Broad no-query collection can be much slower because the connector may read block content for multiple recent pages and databases.

Expected behavior:

- `probe-integration` should report whether a local token is configured and whether the Notion API accepted it.
- `collect-integration` should save normalized records to `data/integration_memory_store.json`.

## Common failures

- `not_configured`: no `NOTION_API_TOKEN` was found.
- `auth_error`: the token is invalid, revoked, or malformed.
- empty results: the token can authenticate, but the pages or databases were not shared or do not match the query.
- partial content: the connector can only read the pages, databases, and blocks that the token is allowed to access.
- slow runs: start with a narrower query before attempting a broad recent-content pull.

## Related files and commands

- `local.env.example`
- `src/memorycollection/integrations/notion.py`
- `python -m memorycollection.cli integrations`
- `python -m memorycollection.cli probe-integration --connector notion`
- `python -m memorycollection.cli collect-integration --connector notion --query memory --save`
