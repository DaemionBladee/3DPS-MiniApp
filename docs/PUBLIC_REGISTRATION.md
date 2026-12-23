# Telegram customer registration for M14.5

This update is for an existing Tailscale Funnel simulation. Extract it in the project directory containing the 3dps launcher. Keep your existing .local directory, Docker volumes and worker files.

Run `./3dps public` and confirm. The launcher rebuilds the shared API and bot image, runs its security checks and restarts services on the existing Funnel. Expect brief downtime. Check `./3dps status` for the saved registration mode, active controller, gateway readiness and bot. Wait for menu verification before testing.

Anyone who finds the bot can now send /start in a private chat. A verified Telegram launch creates a customer account automatically. Only the original owner ID receives owner permissions. Public testers can consume upload space and processing capacity. Use synthetic data, keep the computer online and monitor resources. Payments, binding quotes and physical printing remain disabled.

Check with a second Telegram account outside the invitation list. Send /start, tap Open 3DPS, and confirm that only the customer workspace appears.

The setting persists across Funnel restarts. To restrict access again, run `./3dps invite-only` and confirm. Previously registered users keep their records, but only the owner and saved invitees can sign in. Reconfiguring the bot with `./3dps telegram` or selecting a restored project also resets the mode to invitation-only. To stop access entirely, use `./3dps stop`.
