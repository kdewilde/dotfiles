---
name: nexus-tools
description: Manage and clean up npm packages in Sonatype Nexus Repository Manager (list repos, list packages, delete versions)
license: Apache-2.0
compatibility: opencode
metadata:
  category: package-management
  tools: nexus
  languages: typescript
---

## What I Do

I help you manage npm packages hosted in a Sonatype Nexus Repository Manager instance. I can:

- **List all npm repositories** available on your Nexus server
- **List packages** in a specific repository, optionally filtered by package name
- **List versions** of a specific package
- **Delete specific package versions** (with mandatory dry-run safety)
- **Bulk-delete** multiple packages or versions in a scripted workflow

## MANDATORY Safety Protocol

### For Read-Only Operations (`--repos`, `--list`, REST API searches)

Read-only operations are safe and **do NOT require user permission**. Execute them immediately when the user requests information. Just run the query and present the results.

### For Destructive Operations (`--delete`)

This is a **three-step process** that MUST NOT be skipped or combined:

1. **Present a plan** -- Tell the user exactly what you intend to delete (package name, version, repository). List every item. Do NOT run anything yet.
2. **Ask for permission to run the dry run** -- The `--dry-run` flag is safe (it only reads, never deletes). After the user confirms, execute the command with `--dry-run` and show the full output to the user.
3. **Ask for permission to run the actual deletion** -- Present the dry-run results clearly, then ask the user if they want to proceed with the real deletion. Only after explicit confirmation, run the command without `--dry-run`.

**NEVER skip the dry run. NEVER combine the dry run and real deletion into a single step. NEVER proceed to the next step without explicit user confirmation.**

#### Example Interaction Flow

```
Agent: I'm going to delete @toec/header@21.0.0 from the $NEXUS_NPM_REPO repository.
       Here is the command I will run in dry-run mode first:

       npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts \
         --delete --repository=$NEXUS_NPM_REPO \
         --package=@toec/header --version=21.0.0 --dry-run

       Shall I run the dry run?

User:  Yes

Agent: [runs dry-run, shows output]
       The dry run found the following component that would be deleted:
         - @toec/header@21.0.0 (ID: abc123)

       Do you want me to proceed with the actual deletion?

User:  Yes

Agent: [runs actual deletion]
```

### For Bulk Deletions

When deleting multiple packages:

1. **Present the full list** of every package + version that will be targeted
2. **Ask for permission** to run the dry run across all of them
3. **Show the aggregated dry-run results** to the user
4. **Ask for permission** to execute the real deletions

For large bulk operations (10+ packages), process them in batches and show progress between batches.

## When to Use Me

Use me when:

- **Cleaning up old or incorrect package versions** published to Nexus
- **Auditing which packages** are in a Nexus npm repository
- **Removing accidental publishes** (wrong version, wrong scope, test artifacts)
- **Performing bulk cleanup** of packages across a scope (e.g., deleting all `@toec/*@21.0.0` packages)
- **Investigating what versions exist** for a package before or after a release

## Prerequisites

### Environment Variables

The following environment variables **must** be set before running any Nexus operations. They should be configured in `~/.profile-opencode` (see the agent-config README for setup instructions).

| Variable           | Required | Description                                         |
| ------------------ | -------- | --------------------------------------------------- |
| `NEXUS_URL`        | Yes      | Base URL of your Nexus instance (no trailing slash) |
| `NEXUS_USER_TOKEN` | Yes      | Your Nexus user token `nameCode`                    |
| `NEXUS_PASSTOKEN`  | Yes      | Your Nexus user token `passCode`                    |
| `NEXUS_NPM_REPO`   | No       | Default npm repository name for examples below      |

### Authentication

The script authenticates via **HTTP Basic Auth** using your Nexus **User Token** credentials (`NEXUS_USER_TOKEN` as the username and `NEXUS_PASSTOKEN` as the password). User Tokens are a `nameCode`/`passCode` pair that replace your LDAP username/password for API and CLI access, without exposing your LDAP credentials.

**Security Note:** Never commit credentials to any repository. Store them only in `~/.profile-opencode` (which is local to your machine and not tracked by git).

#### Generating a User Token

1. Log into the Nexus web UI
2. Click your user icon > **Profile** > **"User Token"** section
3. Click **"Access user token"** to generate a `nameCode`/`passCode` pair
4. Set the `nameCode` as `NEXUS_USER_TOKEN` and the `passCode` as `NEXUS_PASSTOKEN` in `~/.profile-opencode`

Alternatively, generate a token via the API:

```bash
curl -u "your-username:your-password" -X POST \
  "$NEXUS_URL/service/rest/internal/current-user/user-token?authToken=$(echo -n 'your-username:your-password' | base64)"
```

This returns a JSON object with `nameCode` and `passCode` fields.

#### Admin Prerequisites for User Tokens

For User Tokens to work, the following must be enabled by a Nexus admin:

1. The **User Token Realm** must be added under Administration > Security > Realms
2. The **User Token Capability** must be enabled (via Administration > Security > User Tokens or the REST API)

If the token option does not appear in the Nexus UI or token API endpoints return 403, contact your Nexus admin to enable these settings.

### Nexus Cleanup Script

The cleanup script is a TypeScript file bundled with this skill at `$OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts`. It requires `ts-node` to run.

Verify `ts-node` is available:

```bash
npx ts-node --version
```

### Environment Check

Before any operation, verify the environment is configured:

```bash
echo "NEXUS_URL=$NEXUS_URL"
echo "NEXUS_USER_TOKEN is set: $([ -n "$NEXUS_USER_TOKEN" ] && echo yes || echo no)"
echo "NEXUS_PASSTOKEN is set: $([ -n "$NEXUS_PASSTOKEN" ] && echo yes || echo no)"
```

If any are missing, tell the user to set them in `~/.profile-opencode` and re-source their shell. Do NOT proceed without all three variables set.

## Known npm Scopes (Groups)

The following npm scopes are used in this workspace. When the user refers to one of these scopes (e.g., "check if there are any `@toec` packages"), they are referring to the **npm scope/group**, not a specific package name.

| Scope   | Description                                   | Default Repository  |
| ------- | --------------------------------------------- | ------------------- |
| `@toec` | Legacy TOEC-scoped Angular libraries          | `$NEXUS_NPM_REPO` |
| `@ndro` | New NDRO-scoped Angular libraries (Andromeda) | `$NEXUS_NPM_REPO` |

### Searching by Scope/Group

When the user asks to find **all packages under a scope** (e.g., "find all `@toec` packages at version X"), you **MUST NOT** pass the scope as the `--package` argument. Instead, use the Nexus REST API directly with the `group` query parameter to search by scope.

**CRITICAL: The Nexus `group` parameter uses the scope name WITHOUT the `@` prefix.** When the user refers to `@toec` packages, use `group=toec`. When they refer to `@ndro` packages, use `group=ndro`. Do NOT include `@` or `%40` in the group value.

```bash
# Search for ALL packages under @toec at a specific version
source ~/.profile-opencode 2>/dev/null && curl -sk -u "$NEXUS_USER_TOKEN:$NEXUS_PASSTOKEN" \
  "$NEXUS_URL/service/rest/v1/search?repository=$NEXUS_NPM_REPO&group=toec&version=21.0.0"
```

```bash
# Search for ALL packages under @ndro at a specific version
source ~/.profile-opencode 2>/dev/null && curl -sk -u "$NEXUS_USER_TOKEN:$NEXUS_PASSTOKEN" \
  "$NEXUS_URL/service/rest/v1/search?repository=$NEXUS_NPM_REPO&group=ndro&version=21.0.0"
```

```bash
# Search for ALL packages under @toec (all versions)
source ~/.profile-opencode 2>/dev/null && curl -sk -u "$NEXUS_USER_TOKEN:$NEXUS_PASSTOKEN" \
  "$NEXUS_URL/service/rest/v1/search?repository=$NEXUS_NPM_REPO&group=toec"
```

The `--package` argument on the cleanup script expects a **fully qualified package name** (e.g., `@toec/header`), not just the scope. Use the REST API `group` parameter when you need to search across all packages in a scope.

If the API returns results with a `continuationToken`, you must paginate by adding `&continuationToken=<token>` to subsequent requests until the token is `null`.

### Parsing the API Response

The search API returns JSON with an `items` array. Each item has:

- `group`: the npm scope **without the `@` prefix** (e.g., `toec`, not `@toec`)
- `name`: the package name without scope (e.g., `header`)
- `version`: the version string
- `id`: the component ID (used for deletion)

To display results clearly, format as `@<group>/<name>@<version>` (re-adding the `@` prefix for display).

## How It Works

The tool uses the Nexus Repository Manager REST API v1 to:

1. **Authenticate** via HTTP Basic Auth using `NEXUS_USER_TOKEN` and `NEXUS_PASSTOKEN`
2. **Search** components using the `/service/rest/v1/search` endpoint with pagination (continuation tokens)
3. **Delete** components using the `/service/rest/v1/components/{id}` endpoint
4. **List repositories** using the `/service/rest/v1/repositories` endpoint

The script handles scoped npm packages (e.g., `@toec/header`) by parsing the scope into the group filter and the package name into the name filter.

SSL certificate errors from self-signed enterprise certificates are accepted by the script (it uses `rejectUnauthorized: false`).

## Commands Reference

### List All npm Repositories

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --repos
```

### List All Packages in a Repository

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --list --repository=npm-hosted
```

### List Versions of a Specific Package

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --list --repository=npm-hosted --package=@myorg/mypackage
```

### Delete a Specific Package Version (Dry Run)

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0 --dry-run
```

### Delete a Specific Package Version (Actual)

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0
```

## CLI Options

| Option                | Short | Description                                          |
| --------------------- | ----- | ---------------------------------------------------- |
| `--help`              | `-h`  | Show help message                                    |
| `--repos`             |       | List all available npm repositories                  |
| `--list`              | `-l`  | List packages in a repository                        |
| `--delete`            | `-d`  | Delete a specific package version                    |
| `--repository=<name>` |       | Specify the repository name                          |
| `--package=<name>`    |       | Specify the package name (e.g., `@scope/package`)    |
| `--version=<version>` |       | Specify the package version to delete                |
| `--dry-run`           |       | Show what would be deleted without actually deleting |

## Common Workflows

### Clean Up Old Versions of a Package

**Step 1 -- List versions (no permission needed):**

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --list --repository=npm-hosted --package=@myorg/mypackage
```

**Step 2 -- Present plan and ask permission for dry run:**

> Based on the listing, I will delete version `1.0.0`. Let me run a dry run first to confirm what will be removed. May I proceed with the dry run?

**Step 3 -- After user confirms, run dry run:**

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0 --dry-run
```

**Step 4 -- Show dry-run results and ask permission for actual deletion:**

> The dry run found 1 component to delete: `@myorg/mypackage@1.0.0 (ID: xyz)`. Do you want me to proceed with the actual deletion?

**Step 5 -- After user confirms, execute deletion:**

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0
```

### Bulk Delete Multiple Packages at a Specific Version

For deleting many packages at the same version (e.g., removing all `@toec/*` packages at version `21.0.0`):

**Step 1 -- Present the full list:**

> I plan to delete the following packages at version 21.0.0 from $NEXUS_NPM_REPO:
>
> 1. @toec/header
> 2. @toec/sidenav
> 3. @toec/theme
>    ... (list every package)
>
> May I run a dry run for all of them?

**Step 2 -- After user confirms, run dry run for each:**

```bash
for pkg in header sidenav theme; do
  npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts \
    --delete --repository=$NEXUS_NPM_REPO \
    --package="@toec/$pkg" --version=21.0.0 --dry-run
  sleep 0.5
done
```

**Step 3 -- Show aggregated dry-run results and ask for final confirmation:**

> Dry run complete. Found the following components to delete:
>
> - @toec/header@21.0.0
> - @toec/sidenav@21.0.0
> - @toec/theme@21.0.0 (not found -- will be skipped)
>
> Do you want me to proceed with deleting the 2 found packages?

**Step 4 -- After user confirms, execute actual deletions.**

### Investigate What's Published Before a Release

```bash
npx ts-node $OPENCODE_CONFIG_DIR/skills/nexus-tools/nexus-cleanup.ts --list --repository=$NEXUS_NPM_REPO --package=@ndro/mypackage
```

## Troubleshooting

### Authentication Errors

- Verify your token credentials are correct by testing a simple API call:
  ```bash
  curl -sk -u "$NEXUS_USER_TOKEN:$NEXUS_PASSTOKEN" "$NEXUS_URL/service/rest/v1/status" -w "\nHTTP: %{http_code}\n"
  ```
  A `200` response means authentication works. A `401` means wrong or expired token credentials.
- Ensure your user has the necessary Nexus permissions:
  - `nx-repository-view-*-*-browse`
  - `nx-repository-view-*-*-read`
  - `nx-component-upload` (for delete operations)
- If you get `401` after previously working, your token may have been invalidated. Regenerate it via the Nexus UI (Profile > User Token > Access user token).

### SSL Certificate Errors

The script is configured to accept self-signed certificates (common in enterprise environments). If you still encounter issues, ensure `NODE_EXTRA_CA_CERTS` is set in your `~/.profile-opencode`.

### Cannot Find ts-node

If you get an error about ts-node not being found:

```bash
npm install -g ts-node
# or use npx (already handles this)
npx ts-node --version
```

### Package Not Found

- Verify the repository name is correct (use `--repos` to list available ones)
- Check that the package name includes the scope (e.g., `@toec/header`, not just `header`)
- The Nexus search API uses pagination; the script handles this automatically

## API Reference

This tool uses the Nexus Repository Manager REST API v1:

- Documentation: https://help.sonatype.com/repomanager3/rest-and-integration-api
- Swagger UI: `$NEXUS_URL/service/rest/swagger.json`
- Search endpoint: `GET /service/rest/v1/search`
- Delete endpoint: `DELETE /service/rest/v1/components/{id}`
- Repositories endpoint: `GET /service/rest/v1/repositories`

### User Token Endpoints

Admin-level token management endpoints:

| Method   | Endpoint                   | Description                               |
| -------- | -------------------------- | ----------------------------------------- |
| `GET`    | `/v1/security/user-tokens` | Check if user token capability is enabled |
| `PUT`    | `/v1/security/user-tokens` | Enable/disable user token capability      |
| `DELETE` | `/v1/security/user-tokens` | Invalidate all existing user tokens       |

User-level token generation:

| Method | Endpoint                                          | Description                     |
| ------ | ------------------------------------------------- | ------------------------------- |
| `POST` | `/internal/current-user/user-token?authToken=...` | Generate token for current user |
