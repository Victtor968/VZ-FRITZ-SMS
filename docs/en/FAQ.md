# FAQ

[Italiano](../FAQ.md) · [Manual](Manual.md) · [Installation](INSTALL.md)

| Symptom | Action |
|---|---|
| Router unreachable | Check local IP, verified certificate, dedicated account and TOTP. No HTTP fallback. |
| IP and certificate changed | Change one verified value at a time; follow [reconfiguration](Manual.md#8-reconfiguration-and-recovery) if impossible. |
| Stale panel | Wait for HA startup, reload browser/cache and check complete component files for the same version. |
| Notify unavailable | Check permission, verification, quota and `vz_fritz_sms.delivery_status`. |
| Uncertain outcome | Check router journal and handset; never retry automatically. |
| Full journal | Sending blocked at 100; above 100 use native router. No automatic deletion. |
| Reauthentication | Revokes send verification, manual send and deletion. Sending requires a new single approved test. |
| Quota blocked | Preserve ledger and markers, await expiry and follow [rollback](INSTALL.md#upgrade-rollback-and-removal). |
| Polling enabled but journal not updated | Expected: background observation and an automation event; select Load messages / Reload to view the current journal. |
| Polling with no events (development) | Check baseline, reading permission, interval and diagnostics; no guaranteed events during downtime or from unknown direction. |
| Italian test SMS body | Fixed historical test text. SMS data is kept in its original language. |

For examples and safety see the [manual](Manual.md).
