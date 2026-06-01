# Linked App Setup Guides

This directory is the public setup-guide surface for token-backed and account-backed MemoryCollector connectors. It is meant for both users and mounted agents.

Current guides:

- `linked_apps/github.md`: create and configure a GitHub personal access token for repository memory collection.
- `linked_apps/notion.md`: create and configure a Notion API token for page and database memory collection.

Reserved expansion points:

- `linked_apps/_template.md`: copy this when adding a new connector guide.
- add `<connector_id>.md` and `<connector_id>.zh-CN.md` for every new app

Rules:

1. Keep setup steps aligned with the connector's real env keys and CLI/API commands.
2. Link to official vendor docs for token creation and permission details.
3. Tell users to store secrets in `local.env` or through the existing link API, never in chat.
