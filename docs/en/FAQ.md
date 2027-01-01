# FAQ

[Italiano](../FAQ.md) · [Manual](Manual.md) · [Installation](INSTALL.md)

| Symptom | Action |
|---|---|
| Router unreachable | Check local IP, verified certificate, dedicated account and TOTP. No HTTP fallback. |
| IP and certificate changed | Change one verified value at a time; follow [reconfiguration](Manual.md#8-reconfiguration-and-recovery) if impossible. |
| Stale panel | Wait for HA startup, reload browser/cache and check complete component files for the same version. |
| Notify unavailable | HA may silently skip the action, with no SMS. Check consent, verification and diagnostics; `unknown` alone is not unavailable. Use an independent channel for critical alerts. |
| Uncertain outcome | Check router journal and handset; never retry automatically. |
| Full journal | Sending blocked at 100; above 100 use native router. No automatic deletion. |
| Reconfigure or reauthenticate | Revokes send verification, manual send and deletion. Sending requires a new single approved test. |
| Quota blocked | Wait only for an exhausted quota window; a missing or corrupted ledger requires assistance, not a countdown. Preserve the files and markers and follow [rollback](../ROLLBACK-QUOTA-SMS.md#english). |
| Polling enabled but journal not updated | Polling observes in the background and emits an event; the panel loads once on visible opening, then select Reload to view the current journal. |
| Polling with no events (0.5.2) | Check baseline, reading permission, interval and diagnostics; no guaranteed events during downtime or from unknown direction. |
| Ordinary restart or upgrade | Sending verification remains valid if configuration and recipient are unchanged and there is no authentication error; do not send another test SMS merely because of a restart. |
| Italian test SMS body | Fixed historical test text. SMS data is kept in its original language. |

For examples and safety see the [manual](Manual.md).
