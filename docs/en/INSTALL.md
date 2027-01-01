# Installation and maintenance

[Italiano](../INSTALL-GITHUB.md) · [Manual](Manual.md) · [FAQ](FAQ.md)

Use stable **v0.5.0** for the documented tested configuration (Core 2026.12.4, FRITZ!Box 6850 LTE, FRITZ!OS 8.25). RC1 v0.5.1 and 0.5.2 are candidates. Make a verified backup before changes.

## Manual GitHub installation

1. From the [project releases](https://github.com/Victtor968/VZ-FRITZ-SMS/releases), select v0.5.0. Download `VZ-FRITZ-SMS-0.5.0.zip` and `SHA256SUMS-0.5.0.txt`.
2. Verify the archive using `shasum -a 256 -c SHA256SUMS-0.5.0.txt` on macOS, `sha256sum -c SHA256SUMS-0.5.0.txt` on Linux, or PowerShell `Get-FileHash VZ-FRITZ-SMS-0.5.0.zip -Algorithm SHA256` and compare the checksum. Stop on mismatch.
3. Extract and copy the whole `custom_components/vz_fritz_sms` directory under the HA configuration directory. Confirm `<config>/custom_components/vz_fritz_sms/manifest.json` exists. Do not copy test fixtures or credentials.
4. Check HA configuration, restart Core, wait for startup to complete and add VZ FRITZ!Box SMS (LAB) under Settings → Devices & services → Add integration. Follow the [manual](Manual.md).
5. For the development build, ensure the full [component inventory](../INVENTARIO-COMPONENTE.md) is present, including all three frontend modules and both native translation catalogs.

## HACS custom repository

If HACS is already installed, open HACS → menu → Custom repositories, enter the public repository URL and select Integration. If accepted, select the stable version v0.5.0, restart HA and follow the manual. HACS installation has not been demonstrated; the documented tested path is the verified manual ZIP.

## Upgrade, rollback and removal

Disable polling and all mutating capabilities; wait for pending operations to finish. Disabling sending revokes verification, so re-enabling requires a new explicitly approved test SMS which may cost money. Back up HA and the complete quota and deletion ledgers with their initialization markers and SQLite journals while writes are stopped. Replace the entire component folder with the verified version. Restart HA and fully reload the browser, closing old HA tabs or clearing site cache if stale. Test read-only access first.

Development quota v5 preserves proven quota age after host reboot and clock correction. Hourly-only legacy migration uses 5/hour for 24 hours of verified elapsed time, with the selected daily limit on known reservations. Active v3 holds use actual quota windows, conservatively counting missing IDs at the minimum proven age. Inherited v4 holds without sufficient evidence remain in force. Old code rejects newer ledgers. Never reset or edit the ledger to bypass safety limits. For rollback preserve the current ledger and latest possible attempt; if restored history is uncertain wait at least 24 hours without sends, and check the authoritative router journal. An HA backup cannot recover deleted router SMS.

For removal disable polling and mutating capabilities, wait for operations to finish, remove the integration entry in Devices & services, remove its component folder or uninstall in HACS, restart and reload the browser. Remove any optional demo package and automations. Retain the quota and deletion files under `.storage` together with their markers and journals. Removing the integration does not erase the router journal.

[Historical verified ZIP installation (Italian)](../INSTALL-GITHUB.md#collaudo-eseguito-da-repository-pubblico-il-1-gennaio-2027--pass) · [Detailed quota rollback (English)](../ROLLBACK-QUOTA-SMS.md#english) · [Polling stop policy (English)](../POLLING-SMS-Q02.md#stop-policy-for-the-1-january-2027-lab-candidate)
