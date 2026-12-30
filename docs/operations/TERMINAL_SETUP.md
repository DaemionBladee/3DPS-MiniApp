# Local Telegram testing with 3dps

The simulation starts in invitation-only mode on a trusted Linux desktop or server. To let any verified Telegram user register as a customer, see [Public registration](../guides/PUBLIC_REGISTRATION.md). It needs no VPS. Keep the computer on. The Funnel option below supports startup without an interactive login. This is separate from the development Compose project. Use a dedicated test bot and synthetic uploads, never real orders or receipts.

## First run

Extract the complete project to a private, writable folder. Keep that folder in place for subsequent launches. Open a terminal in the extracted folder and run

```sh
./3dps setup
```

The launcher locates its own checkout, including paths with spaces. If executable bits were lost, use `bash 3dps setup`. Avoid commas in paths because Docker's worker mount syntax reserves them.

1. On CachyOS and Arch, setup offers to install missing packages with pacman and to start Docker. Review the system prompts. You need Bash, Python 3.11+, Git, uv, age, Trivy, system Docker Engine with Compose v2 and Buildx, and a systemd user session. Use a trusted operator account with access to the local system Docker socket. Docker access is effectively root access. The launcher never changes group membership or socket permissions. Rootless Docker and missing cgroup v2 limits block this workflow.
2. Create a separate bot through @BotFather with /newbot. Use a bot without a webhook or another polling process. Enter its token in the hidden prompt and supply your numeric Telegram ID and optional comma-separated customer IDs. Keep the token off the command line and out of chat. Check the owner ID carefully. An empty customer list means owner only.
3. Setup generates random passwords and session settings, private directories, a unique Compose project, a PostgreSQL volume, and loopback ports. It uses uv for the trusted controller and Docker for the web build, API, bot, gateway, database and slicer. Allow time and disk space for the native build and scanner database. No manual .env editing, database creation, Node install or URL copying is needed.
4. Review the security results and approve the immutable slicer image when prompted. Profiles are uncalibrated and for simulation only. The launcher never enables real payments, printing, binding quotes or mock sign-in. Business settings such as prices, inventory and verification decisions remain yours.
5. Setup starts privately. Use `./3dps funnel` to publish the gateway over Tailscale HTTPS and configure the Telegram menu. The launcher verifies public health before starting the bot. Send /start in a private chat with the dedicated bot and open the new button.
6. Run `./3dps stop` to end testing and disable automatic startup. Telegram may still show the offline button. Run `./3dps funnel` to resume.

## Stable HTTPS on a local server

Use a dedicated Linux machine or VM with a persistent home directory available before login. No VPS, purchased domain or inbound router forwarding is needed. For a new installation or an existing private setup, run

```sh
./3dps funnel
```

The command uses the setup prerequisites above and needs sudo for host configuration. Install a current [Tailscale client](https://tailscale.com/download/linux) if your package manager doesn't provide it. The launcher can install the package from configured Arch or apt repositories. Sign in to Tailscale when prompted. Use a tailnet with MagicDNS, HTTPS certificates and [Funnel permission](https://tailscale.com/kb/1223/funnel) for this machine. Review the plan's usage terms and bandwidth limits. The machine and tailnet names appear in public DNS and certificate logs. Choose non-sensitive names.

- Confirm public exposure and reboot startup. The launcher enables Docker and tailscaled at boot, enables systemd user lingering, and offers to make the current user the Tailscale operator. Grant that permission only to a trusted server administrator. Existing Serve or Funnel routes must stay on a separate node.
- Approve any Tailscale authorization prompts using the link from the indicated service journal. Tailscale forwards HTTP to a loopback-only relay that connects to the gateway’s private Unix socket. The public page and sign-in endpoint are reachable by anyone. By default, sign-in requires an invited Telegram ID.
- The launcher checks the Funnel configuration and HTTPS health, then starts polling and verifies the bot menu points to `https://<machine>.<tailnet>.ts.net/app`. Open the dedicated bot from a phone on cellular data with Tailscale off and tap **Open 3DPS**. This outside check matters because the server can resolve its own tailnet address internally.
- After successful verification the launcher enables a user startup unit. On reboot it rechecks Docker, Tailscale identity, image scans and worker approval, checks the private gateway socket, reopens Funnel and verifies the menu. Startup retries temporary failures up to eight times in 30 minutes. No automatic build or new profile approval occurs. Keep the checkout and installed tools in place.
- Run `./3dps status` after reboot and repeat the phone check. For startup failures inspect `journalctl --user -b -u '3dps-boot-*' -u '3dps-funnel-*'` privately. The URL stays stable while the same node and tailnet DNS names are retained. Renew expired Tailscale access when necessary. Renames require explicit reconfirmation with `./3dps funnel`.
- `./3dps stop` removes automatic startup and closes the managed foreground Funnel session. Switching to private mode, rebuilding, changing invitations, backup and recovery also disable Funnel startup when they stop the stack. Run `./3dps funnel` to enable it again. This leaves host services, operator rights and lingering in place. Telegram may retain the last button while offline.

### Race conditions and safe upgrades

Follow the [upgrade steps](#updating-the-project-layout) when changing source layouts. Use a current Tailscale client with Funnel support, util-linux (flock), and a short private checkout path such as `~/3dps`. The full socket path must fit in 107 bytes.

The launcher serializes operations per checkout. A second lock limits managed Funnel sessions to one per Linux user across checkouts. The relay reserves its loopback port and holds the original gateway socket open by file descriptor. It stops Funnel if that socket changes. The launcher verifies the node, session, destination and socket identity around Telegram menu configuration. A mismatch stops startup. Telegram may retain the last menu if the change happens during the provider request.

Settings, lock files and selected backups are checked on open file descriptors. Backup verifies the bytes copied to the archive against the database before publishing the encrypted file. Use a dedicated trusted account. These checks cannot constrain root, Docker administrators or independent clients that change Tailscale settings outside the launcher.

## Updating the project layout

Use the full source archive for this change. Older UI-only patches depend on the previous directory structure.

1. In the current project, run `./3dps backup`. Keep the verified encrypted backup and its passphrase separately. If backup fails, resolve that before continuing. Run `./3dps stop` and confirm the services are stopped.
2. Extract the new ZIP in a **separate, private directory**. Check that it contains `3dps`, `backend/telegram_bot/` and `deploy/postgres/` together at its root.
3. Keep the original project directory and its absolute path. Set the old source aside outside it for rollback, including the old top-level `telegram_bot/`, `tools/`, `staging/`, `prompts/` and `compose.m14.yaml`. Leave `.local/`, private configuration such as `.env`, and Docker volumes untouched. The encrypted backup excludes credentials.
4. Copy the new source into the original project directory, including hidden project files such as `.dockerignore`. Avoid nesting a second project inside it. If needed, run `chmod +x 3dps`.
5. Run `./3dps setup` to rebuild privately, then `./3dps status`. Verify the existing data. For Telegram access, run `./3dps funnel` and check `./3dps status` again.

## Troubleshooting Telegram launch

If the launcher stops at Telegram menu confirmation, the services are stopped
and storage is retained. Run `./3dps logs | grep -Eo 'telegram_startup_(failed|retry) stage=[a-z_]+ code=[a-z_]+'`
to check which Telegram operation failed. Share only those codes.
The simulator checks the webhook, private commands and exact menu before
polling. It updates only mismatched settings and verifies the resulting menu.
A timeout or network or server error triggers one retry after two seconds
with a fresh check of the remote state. Each attempt has a 15-second limit.
For a rate limit, wait before retrying. An active webhook must be resolved
with the bot owner. Never remove a webhook automatically. Once ready,
run `./3dps funnel` again. Avoid reconfiguring a working token because
`./3dps telegram` rotates the session secret and resets registration to invite-only.


If Android only shows Telegram's spinner, open the same HTTPS host with
`/api/v1/health` in Chrome on the phone. Expect `{"status":"ok"}`. If it
fails, compare Wi-Fi and cellular access before changing the server. If the
main application script loads but the Telegram SDK stalls, 3DPS signals
Android to reveal the local loading screen after 2.5 seconds. This event
carries no user data. Authentication still waits for the Telegram SDK.

If the Android bridge is present but the SDK loads without sign-in data,
3DPS reveals the page and waits up to five seconds for the SDK to supply it.
No session request starts during that wait. If the message persists, close
the window and use the new **Open 3DPS** button in the bot's private
`/start` reply. A lone `me 401` does not establish that Telegram login ran.

Check a fresh launch with other Mini App windows closed. Earlier log entries
may be from other devices. A `pricing_policy_missing` response occurs only
when calculating an estimate and cannot block either dashboard on startup.

The launcher checks the API health response, app HTML, and the MIME type and size of the local JavaScript and CSS bundles. A ready status cannot confirm that the phone can reach Telegram or keep a session cookie. If the app reports that the Telegram script failed to load, check access to telegram.org from the phone and retry.

A first `me 401` can be normal for a new launch. After `telegram_login 200`, expect `me 200` before the workshop opens. If the app reports a missing cookie, close all 3DPS tabs, update Telegram and Android System WebView, restart Telegram and send the bot `/start`. Tap the new button in its reply. If the problem persists, compare a fresh launch on another official Telegram client. Share only the endpoint names, response codes and error codes. Keep cookies, bot tokens and launch data private.

For a staging login, check `./3dps logs | grep auth.cookie_mode` for the
cookie mode and whether the browser returned a storage probe. A partitioned
cookie can work in an embedded view that blocks Lax cookies. If no marker
returns, verify that the client allows site storage and that the gateway
forwards each Set-Cookie header separately. Never share the headers themselves.

## Operation

Run `./3dps` to select an action or append a command.

| Command | Behavior |
|---|---|
| `doctor` | Check local host prerequisites without starting services. |
| `setup` | Install or rebuild, migrate and start. Reuses private settings and the simulation volume. |
| `start`, `restart` | Recheck images, stop prior services and start privately. No public tunnel or polling. |
| `public` | Allow verified Telegram customers on an existing Funnel and rebuild the shared API and bot image. |
| `invite-only` | Restore the saved invitation list and restrict existing sessions. |
| `telegram` | Save or rotate credentials and return to invitation-only access. Stops existing services. The same bot ID and owner must be retained. |
| `funnel` | Set up or resume stable Tailscale HTTPS and enable automatic startup. |
| `status`, `logs` | Inspect containers, controller and readiness or display recent local service logs. Treat diagnostics as private. |
| `security` | Block high/critical findings and failed isolation checks. Checks dependencies and the API (shared with the bot), database, worker and gateway images. |
| `backup` | Stop writers, make a database dump, check every ready upload, encrypt using age and verify decryption. Leave services stopped. |
| `restore` | Choose a trusted local snapshot. Verify bot and owner, restore into a separate database and directory, revoke sessions, check files and ask before selecting the new project. |
| `update` | In a clean Git checkout of MiniApp, check the upstream branch, confirm, back up, fast-forward and rerun setup. A downloaded source archive lacks Git history and cannot self-update. |
| `stop` | Stop Funnel, application, controller and database. Keep persistent data. |

## Data and recovery

Settings, including the bot token, are plaintext inside the owner-only `.local/console/settings.json` (0600). Keep the checkout private and use disk encryption. Never share that directory. It is excluded from Git and Docker builds. Docker administrators can inspect service environments. The raw slicer has neither credentials nor Docker access. The host controller has the local database URL and Docker access and runs in a transient systemd user service.

Encrypted backups appear in `.local/console/backups`. Retain the passphrase separately. Backups include the database and ready files, excluding credentials from settings and unfinished blobs. Copy encrypted backups off the machine yourself if needed. Local temporary plaintext exists during backup and recovery. Allow room for several copies. After restore, rerun setup privately and reconcile pending tasks and notifications before enabling the bot. The original project and its previous settings are retained. Never delete a volume or point this launcher at a production or development database to fix a startup error.

## Verification

Run `python3 -m unittest discover -s scripts -p test_console.py` for launcher checks. On a compatible target host test a complete setup, an owner and invited customer login, rejection of an uninvited account, an upload and analysis, restart, backup and isolated recovery. Confirm delivery in a real Telegram client before relying on the integration. This launcher does not certify a production deployment.
