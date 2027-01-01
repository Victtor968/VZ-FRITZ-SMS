# User manual

[Italiano](../Manuale.md) · [Installation](INSTALL.md) · [FAQ](FAQ.md)

The historical screenshots refer to v0.5.0; polling, quota v5 and the bilingual panel refer to 0.5.2. Version 0.5.0 had an Italian-only panel and a 1/min, 5/hour quota. The documented physical configuration is FRITZ!Box 6850 LTE, FRITZ!OS 8.25, Raspberry Pi 4 and HA Core 2026.12.4. Check SMS support and SIM tariff in the router. Use only a trusted local network.

## 1. Dedicated router account

1. Find the router LAN IP in the router network overview or your connected device's gateway details. Open the trusted router locally.
2. In System → FRITZ!Box Users → Add user, create a dedicated user with a unique strong password.
3. Enable FRITZ!Box settings permission. On the tested firmware this also enables telephony and Smart Home; it is broader than SMS-only. Disable remote access, NAS and VPN. Apply and complete any required physical confirmation.

[Redacted historical router instructions and screenshots](../Manuale.md#1-crea-un-utente-fritzbox-dedicato).

## 2. Public HTTPS certificate

Under Internet → Permit Access → FRITZ!Box Services → Certificate, download the public certificate. Do not open Internet ports or enable remote access. The integration uses a pinned certificate. Paste the public PEM or its SHA-256 fingerprint. For DER: `openssl x509 -inform DER -in boxcert.cer -noout -fingerprint -sha256`. For PEM: `openssl x509 -in boxcert.pem -noout -fingerprint -sha256`. Paste only the fingerprint after `=` (not the `sha256 Fingerprint=` prefix). Never paste a private key or the SHA-1 fingerprint. Independently verify unexpected certificate changes.

## 3. TOTP

Open the dedicated user and configure confirmation via authenticator app. Complete physical confirmation if requested. Associate the app with the QR and obtain the Base32 secret from the same QR before closing it. The six-digit code confirms association; HA needs the Base32 secret. Use the router's manual key if displayed. Never upload QR codes to online decoders, chat or support. The optional [local macOS decoder](../strumenti/Decode-TOTP.swift) uses Vision. Compile locally with `swiftc Decode-TOTP.swift -o Decode-TOTP`, run `./Decode-TOTP --selftest` with synthetic data, copy only the QR area with Ctrl+Cmd+Shift+4, then run `./Decode-TOTP`. The tool reads the clipboard immediately; it does not wait for Enter. Paste the secret directly into HA and overwrite the clipboard afterward. Avoid Universal Clipboard and clipboard managers for this procedure. If the router issues a new QR, repeat both association and secret extraction.

## 4. Set up HA

Follow [installation](INSTALL.md). Add the integration, enter the local IP and public PEM or SHA-256 pin, then dedicated username, password and Base32 secret. Password and secret fields are masked, but Home Assistant stores both in the local integration configuration (`.storage`), together with the recipient. Protect administrative access, files and encrypted backups; do not share them. The setup checks access without sending an SMS; actual send TOTP verification requires an approved test. Start with reading only; sending, manual sending and selective deletion have separate controls. For Notify enter the approved international destination starting with +. Open the SMS sidebar: the admin panel loads the journal once on foreground opening. If the read fails or the privacy lease expires, use Load messages / Reload. A current journal is required before composing manually.

## 5. Panel and verification

- The admin panel reads once when opened in the foreground. Refresh on demand. Filter incoming, outgoing or unknown messages and search by number or text. An unknown direction is never guessed. The panel warns at 90 and sending is blocked at 100; use the native router for oversized journals.
- To send, enable sending in Devices & services → integration → Configure → Settings, then Verify SMS sending. Review destination and prior outcome, consent to exactly one test and check actual handset receipt. The fixed test body is Italian. In the native fallback forms, the translated legend explains neutral direction and outcome symbols; ✓ means router acceptance, not delivery, and ⚠ means uncertain outcome. Enable manual sending separately if needed. Compose with an international number and up to 70 UTF-16 units. The integration rejects emoji and symbols such as `°` (write `30 C`); it does not truncate or split the text. An ordinary restart or upgrade preserving configuration and verification does not require another test SMS. Reply only to a verifiable international sender. Review the exact preview and explicitly consent; Notify retains its fixed recipient.
- Selective deletion is experimental; enable it independently. Open one message or select up to ten, review the irreversible preview, check consent and confirm. Check confirmed/uncertain/not-attempted counts and refresh. Never retry automatically. An HA backup does not restore router messages.
- In 0.5.2, the panel uses HA user language (Italian, English or English fallback); content remains original. A language change cancels a still-pending consent.

## 6. Notify and automation

After verification identify the actual Notify entity in HA. Use native `notify.send_message` with the entity target and a message without a title:

```yaml
action: notify.send_message
target:
  entity_id: notify.example_sms
data:
  message: "Synthetic alert"
```

Replace the example entity with the verified one. No alternative recipient is passed. A user with control permission on the Notify entity can send to the fixed recipient and consume quota; panel management remains administrative. Home Assistant silently skips unavailable entities: no SMS is attempted or queued. `unknown` before the first Notify send is not unavailable. Ordinary quota exhaustion instead raises an error. See the [availability guide](NOTIFY.md) and use an independent channel for critical alerts. Automation traces may retain outgoing text; avoid secrets. Optional [synthetic alarm package](../../examples/alarm-demo.en.yaml) is disabled initially. Install only one language version of the demo package. If packages are configured, copy it into the packages directory; otherwise add the following under your existing Home Assistant configuration, then check configuration and restart.

```yaml
homeassistant:
  packages: !include_dir_named packages
```
 Set the verified entity and test with consent only. Use another notification channel for critical events.

From Developer Tools as an administrator (not an automation), use `vz_fritz_sms.delivery_status` to inspect the last attempt, actual safety hold and legacy transition without message or destination. 0.5.2 quota profiles Cautious (1/min, 5/hour, 20/24h) and Home automation (1/min, 12/hour, 30/24h) count all reservations in rolling windows. During hourly-only legacy migration, 5/hour and the selected daily ceiling on known reservations apply for 24 hours of verified elapsed time. Ordinary restart and wall-clock correction preserve proven quota age. An accepted router result does not certify handset delivery. An uncertain outcome requires checking the router and phone before any further deliberate action.

## 7. Optional polling (0.5.2, experimental)

**iPhone incoming-SMS test:** in Messages, address a text SMS to the FRITZ!Box SIM and write only in the message body, leaving **Subject** blank. In the owner’s test, filling Subject resulted in a delivery failure; the integration handles text SMS, not MMS. A green bubble alone does not establish router receipt. See [iMessage, RCS and SMS/MMS differences](https://support.apple.com/en-gb/104972).

**Why do messages not appear automatically?** Polling observes the journal in the background and emits an event for automations if it detects an incoming change after the initial baseline. The initial read occurs once when the admin panel opens in the foreground and is independent of polling. Polling never refreshes the visible panel; select **Reload** to view new messages. A failure or privacy expiry requires Load messages; no implicit retry occurs. The panel does not need to be open for polling to work; this is neither a delivery guarantee nor an automatic visual alert.

Polling is off by default. In a controlled environment enable reading and choose 15, 30 or 60 minutes (30 suggested as a balance of frequency and router access). The first cycle and reload establish a baseline. The empty event `vz_fritz_sms_incoming_observed` may occur once per cycle; event timing may be recorded. Busy I/O takes priority, failures trigger backoff and authentication or BlockTime stops observation. A stopped poller remains stopped until explicit reload after reviewing the cause. A zero SID with positive BlockTime in the credential POST requires successful manual reauthentication before automatic logins resume in the current process. No event is guaranteed during downtime. Download integration diagnostics to inspect stable codes; do not share raw configuration. Firmware incoming/new unread direction, read effects and login load still require hardware verification. Observe naturally occurring SID/BlockTime results or simulate them in the LAB; do not deliberately cause a real lockout. [Detailed contract in English](../POLLING-SMS-Q02.md#english).

### Example: local notice when polling observes a change

After checking polling, use the [English example package](../../examples/incoming-observation-demo.en.yaml). Install only one language variant. The automation starts disabled; deliberately enable it under Settings → Automations & scenes. It creates a fixed-ID persistent Home Assistant notification with no SMS send, alarm action, sender or message text. In Developer Tools → Events, fire `vz_fritz_sms_incoming_observed` with `{}` data to test only the automation wiring, not real SMS reception or hardware polling. Other HA code can produce this event: it is not an authenticated command or proof of a new/unread SMS. Disable the example afterward. [Details and privacy](../POLLING-SMS-Q02.md#english).

## 8. Reconfiguration and recovery

For changed password/TOTP use Reauthenticate when requested or Reconfigure. Verify router identity before changing address or certificate. The flow rejects changing both IP and pin simultaneously: retain the verified value while changing the other. If impossible, disable all mutation, preserve backups and ledgers, remove the entry and configure again read-only. Reconfigure and reauthentication revoke verified sending, manual sending and deletion. Reverify sending with a new approved test (possible SIM charge), then enable desired capabilities separately.

Use the [installation maintenance instructions](INSTALL.md#upgrade-rollback-and-removal) for backup, cache refresh, rollback and removal. See [security](SECURITY.md) and [FAQ](FAQ.md).


### Outcomes and quota in 0.5.2

A committed reservation counts even when sending never starts. The panel
distinguishes insufficient session time before or after reservation, a changed
reply source, and an authentication pause. The remaining quota time, when
available, is a minimum for the detected limit; other rolling windows may
still block sending. An unavailable outcome ledger suspends deletion, while an
interrupted operation requires checking the register and outcomes. Native
confirmation after an uncertain previous outcome displays a dedicated warning
and requires the same consent. The fixed verification SMS body is Italian.
See the [quota and rollback guide](../ROLLBACK-QUOTA-SMS.md#english).
