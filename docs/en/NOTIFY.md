# Notify availability and quota

[Italiano](../NOTIFY-DISPONIBILITA-QUOTA.md) · [Manual](Manual.md)

Notify is unavailable when sending is disabled or not verified, authentication is revoked, a mandatory router login confirmation is outstanding, the quota ledger is invalid or unreadable, a verified safety hold is active, or configuration is reloading. Availability does not certify router connectivity or delivery. Ordinary quota exhaustion (1/minute; Cautious 5/hour and 20/24h, Home automation 12/hour and 30/24h) raises an explicit error rather than making Notify unavailable.

Home Assistant can silently skip unavailable entities: no SMS is attempted, recorded or queued. `unknown` alone is not unavailable; it is normal before the first successful call to the native Notify action. Replace the entity ID in this example with the verified one. A persistent notification is local, not an independent critical-alert channel.

```yaml
- if: "{{ states.notify.sms_fritz_box is none or is_state('notify.sms_fritz_box', 'unavailable') }}"
  then:
    - action: persistent_notification.create
      data:
        message: "SMS unavailable: alert not sent"
  else:
    - action: notify.send_message
      target:
        entity_id: notify.sms_fritz_box
      data:
        message: "Alert: check Home Assistant"
```

Check automation traces for errors and always provide an independent channel for critical alerts. The integration does not automatically retry. Notify retains its fixed recipient; users with control permission on the entity can consume the shared quota.

Ordinary restart or an in-place upgrade preserving valid configuration and recipient verification does not require another verification SMS. Quota history and proven elapsed time persist. Legacy hourly-only history uses the 5/hour ceiling for 24 hours of verified elapsed time with the selected daily ceiling on known reservations. Unknown downtime receives no quota credit. Do not edit or reset the ledger.

Availability is evaluated on activation, after an attempt, on administrator-only `vz_fritz_sms.delivery_status`, during an administrative panel load, and at expiration of a known safety wait. A local timer observes a blocked ledger every 15 minutes. Ordinary quota exhaustion is checked again by the backend on every reservation. A router offline between checks is possible.

See [recovery](../ROLLBACK-QUOTA-SMS.md#english), [FAQ](FAQ.md) and [security](SECURITY.md).
