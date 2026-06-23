# GitHub Setup

## What this connector does

The GitHub connector can collect:

- local git repository context from the current checkout
- authenticated account context
- repository search results, README text, and recent commits for matching repositories

Without a token, MemoryCollection can still read local git metadata in a repository. A token is recommended when you want authenticated account context or repository search that can include repositories you can access.

## Recommended credential

Use a GitHub personal access token and store it in:

```env
GITHUB_PERSONAL_ACCESS_TOKEN=<your-token>
```

MemoryCollection currently looks for `GITHUB_PERSONAL_ACCESS_TOKEN` first and also accepts `GITHUB_TOKEN`.

## How to create it

Recommended path: fine-grained personal access token.

1. Open GitHub `Settings`.
2. Open `Developer settings`.
3. Open `Personal access tokens`.
4. Open `Fine-grained tokens`.
5. Select `Generate new token`.
6. Choose the minimal resource owner, repositories, expiration, and read permissions that fit your use case.

Classic tokens still exist, but GitHub recommends fine-grained tokens when possible.

Official docs:

- https://docs.github.com/en/github/authenticating-to-github/creating-a-personal-access-token
- https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens

## Minimum practical access

- Public-repository-only collection can often work with no token.
- For private repository memory, choose only the repositories you want MemoryCollection to read.
- Keep permissions read-only. If you are unsure, start with the minimum repository access needed for metadata and contents reads, then widen only if GitHub rejects a specific request.
- If the resource owner is an organization, the token may require org approval before it can read anything beyond public resources.

## Store it locally

Repository-local option:

1. Open `local.env`.
2. Add `GITHUB_PERSONAL_ACCESS_TOKEN=<your-token>`.
3. Never commit `local.env`.

API-assisted local write:

- `PUT /api/integrations/github/link`

## Verify with MemoryCollection

```powershell
python -m memorycollection.cli probe-integration --connector github
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli collect-integration --connector github --query finchat --save
```

Expected behavior:

- `probe-integration` should show the connector status and whether an auth token was detected.
- `collect-integration` should save normalized records to `data/integration_memory_store.json`.

## Common failures

- `configured=false`: no token was found in `local.env` or the environment.
- public results only: your token may be missing org approval or repository access.
- empty repo search: the query may not match a repository name, description, or README.
- auth errors: the token may be expired, revoked, or missing the needed repo access.

## Related files and commands

- `local.env.example`
- `src/memorycollection/integrations/github.py`
- `python -m memorycollection.cli integrations`
- `python -m memorycollection.cli probe-integration --connector github`
- `python -m memorycollection.cli collect-integration --connector github --query memory --save`
