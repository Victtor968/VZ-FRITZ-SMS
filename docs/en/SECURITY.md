# Security

[Italiano](../../SECURITY.md) · [Manual](Manual.md)

Stable documented version v0.5.0; RC1 and development are candidates. Only the tested hardware/software configuration is documented. Protect dedicated LAN credentials, Base32 secret and HA administrative access. Password and TOTP are stored in local Home Assistant configuration; secure `.storage` and encrypted backups. An HA user with control permission on the Notify entity can send to the fixed recipient and consume quota. Never expose router ports, share QR, secrets, SMS, phone numbers, private certificates, logs or backups. Send only to approved recipients and preserve the ledger. An uncertain outcome must never be automatically retried. Use an alternate channel for critical alerts.

Report vulnerabilities privately through [GitHub security advisories](https://github.com/Victtor968/VZ-FRITZ-SMS/security/advisories/new) if available; otherwise request private contact without sensitive details. Include version, environment and a synthetic reproduction. No general compatibility or critical availability guarantee.
