# Local Development Environment Authentication (template)

Copy to `local-dev-auth.secret.md` (git-ignored) and fill in the real values.
Agents read the `.secret.md` version if it exists; otherwise they ask the user.

## <App name> (`http://localhost:<port>`)

| Piece | Value |
|---|---|
| Local URL | `http://localhost:<port>` |
| Identity provider host | `$KEYCLOAK_TEST_URL` |
| Realm | `$KEYCLOAK_REALM` |
| Client | `<client-id>` |
| Config file | `<path/to/keycloak-config.json>` |

### Known issues
- Bundled Chromium doesn't trust the corporate CA → white page / 3p-cookie iframe timeout.
  Fix: `.playwright/cli.config.json` with `"contextOptions": { "ignoreHTTPSErrors": true }`,
  or open `$KEYCLOAK_TEST_URL` in a new tab and click Advanced → Proceed.

### Login
- Username/password: `<test user>` / password from `<where it is stored>`
- SSO: ask the user to log in in the headed window.

### Save state
`playwright-cli state-save .playwright-cli/auth-state.json`
