# Local Telegram testing with 3dps

This launcher is for invitation-only simulation on a trusted Linux desktop. It needs no VPS. Keep the computer on and the user session signed in. This is separate from the development Compose project. Use a dedicated test bot and synthetic uploads, never real orders or receipts.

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
5. To test Telegram, accept the tunnel prompt or run `./3dps tunnel` later. This makes the gateway publicly reachable through Cloudflare, including its static page and sign-in endpoint. The backend restricts authenticated access to your ID list. Cloudflare terminates HTTPS. The launcher checks the public health URL before starting the bot, which sets and checks its Telegram menu. Send /start in a private chat with the dedicated bot and open the new button. No BotFather Main Mini App or domain change is made.
6. Run `./3dps stop` before ending the session. Quick Tunnel URLs are temporary. The previous menu can point to an expired URL after shutdown. Always launch a fresh tunnel and use the latest button for the next test.

## Operation

Run `./3dps` to select an action or append a command.

| Command | Behavior |
|---|---|
| `doctor` | Check local host prerequisites without starting services. |
| `setup` | Install or rebuild, migrate and start. Reuses private settings and the simulation volume. |
| `start`, `restart` | Recheck images, stop prior services and start privately. No public tunnel or polling. |
| `telegram` | Save or rotate credentials and change invitations. Stops existing services. The same bot ID and owner must be retained. |
| `tunnel` | Recheck and restart with a new HTTPS origin and the bot after confirmation. |
| `status`, `logs` | Inspect containers, controller and readiness or display recent local service logs. Treat diagnostics as private. |
| `security` | Block high/critical findings and failed isolation checks. Includes the gateway and pinned tunnel image. |
| `backup` | Stop writers, make a database dump, check every ready upload, encrypt using age and verify decryption. Leave services stopped. |
| `restore` | Choose a trusted local snapshot. Verify bot and owner, restore into a separate database and directory, revoke sessions, check files and ask before selecting the new project. |
| `update` | In a clean Git checkout of MiniApp, check the upstream branch, confirm, back up, fast-forward and rerun setup. A downloaded source archive lacks Git history and cannot self-update. |
| `stop` | Stop the tunnel, application, controller and database. Keep persistent data. |

## Data and recovery

Settings, including the bot token, are plaintext inside the owner-only `.local/console/settings.json` (0600). Keep the checkout private and use disk encryption. Never share that directory. It is excluded from Git and Docker builds. Docker administrators can inspect service environments. The raw slicer has neither credentials nor Docker access. The host controller has the local database URL and Docker access and runs in a transient systemd user service.

Encrypted backups appear in `.local/console/backups`. Retain the passphrase separately. Backups include the database and ready files, excluding credentials from settings and unfinished blobs. Copy encrypted backups off the machine yourself if needed. Local temporary plaintext exists during backup and recovery. Allow room for several copies. After restore, rerun setup privately and reconcile pending tasks and notifications before enabling the bot. The original project and its previous settings are retained. Never delete a volume or point this launcher at a production or development database to fix a startup error.

## Verification

Run `python3 -m unittest discover -s scripts -p test_console.py` for launcher checks. On a compatible target host test a complete setup, an owner and invited customer login, rejection of an uninvited account, an upload and analysis, restart, backup and isolated recovery. Confirm delivery in a real Telegram client before relying on the integration. This launcher does not certify a production deployment.
