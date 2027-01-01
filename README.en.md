# VZ FRITZ SMS

[Italiano](README.md) · [English](README.en.md)

**[v0.5.3](https://github.com/Victtor968/VZ-FRITZ-SMS/releases/tag/v0.5.3) · Durable quota, experimental optional observation and bilingual interface. Use the documentation at the corresponding tag for historical releases.**

Manage SMS on a supported mobile FRITZ!Box through Home Assistant. Read the journal when opening the admin dashboard and refresh on demand, search messages, send with explicit consent, selectively delete up to ten messages and use native Notify with a fixed authorized recipient.

The stable version was physically tested on FRITZ!Box 6850 LTE with FRITZ!OS 8.25 and Raspberry Pi 4 running Core 2026.12.4. Other combinations are unverified. The 0.5.0 native menus supported Italian and English, its panel was Italian and the quota was 1/minute, 5/hour. The 0.5.2 panel follows the HA user language with English fallback, includes durable quota v5 and optional experimental polling. Verified elapsed reservation age survives reboots; unknown downtime earns no quota credit. Hourly-only legacy ledgers use a 24-hour progressive transition at 5/hour and the daily ceiling on known reservations. An active v3 hold becomes quota accounting for retained attempts and a bounded virtual debt for missing IDs at their minimum proven age. Unproven inherited v4 holds and legacy hourly holds remain in force. The admin panel loads the journal once on foreground opening. Polling observes incoming SMS in the background and emits an event for automations; it does not refresh the visible journal. Use **Reload** afterward. Privacy expiry does not trigger a new read. Hardware checks for unread direction, read side effects and authentication BlockTime remain outstanding. On the physical Raspberry Pi the admin panel loaded the journal twice on opening without manual refresh; the owner confirmed sending from the physical iPhone panel and receipt on the handset. Spook reported no active findings. In a real polling test, a text SMS from iPhone arrived at 16:16; at 16:28:55 Core received the local empty-data event without a manual refresh. Read/unread side effects and other models remain unverified. [Code CI evidence](docs/CI.md#verifica-del-codice-052): 385 Python tests, seven Core scenarios and 119 JavaScript scenarios; measured Python statement/branch and JavaScript statement/branch/function/line coverage all 100%.

## FRITZ!Box models and verification status

| Model | Available evidence | Integration hardware test |
|---|---|---|
| **6850 LTE** | FRITZ!OS 8.25, SMS function verified | **Performed** (Raspberry Pi 4, HA Core 2026.12.4) |
| 6890 LTE | [SMS function documented by FRITZ!](https://fritz.com/apps/knowledge-base/FRITZ-Box-6890-LTE/4142_SMS-mit-FRITZ-Box-empfangen-und-senden) | Not performed; API compatibility unverified |
| 6850 5G | [SMS function documented by FRITZ!](https://fritz.com/apps/knowledge-base/fritz-box-6850-5g/4142_sms-mit-fritz-box-empfangen-und-senden) | Not performed; API compatibility unverified |
| 6860 5G | [SMS function documented by FRITZ!](https://fritz.com/it-it/apps/knowledge-base/FRITZ-Box-6860-5G/4142_ricevere-e-inviare-sms-con-il-fritz-box) | Not performed; API compatibility unverified |
| 6820 LTE v2 | **Potential candidate**: [official firmware notes](https://download.avm.de/fritzbox/fritzbox-6820-lte-v2/other/fritz.os/info_en.txt) document SMS sending and journal from 7.27; available firmware 7.59 | Not performed; protocol and firmware unverified |
| 6820 LTE v3 | **Potential candidate**: [official firmware notes](https://download.avm.de/fritzbox/fritzbox-6820-lte-v3/other/fritz.os/info_en.txt) document SMS sending and journal from 7.27; available firmware 7.59 | Not performed; protocol and firmware unverified |
| 6820 LTE v4 | **Potential candidate requiring verification**: [official firmware 7.59](https://download.avm.de/fritzbox/fritzbox-6820-lte-v4/other/fritz.os/); SMS capability not confirmed by the notes consulted | Not performed; no compatibility claimed |

Router SMS functionality alone does not establish that the same endpoints, authentication and operations are compatible. Only the first model was tested on actual hardware.

![Synthetic illustration of the local HA–FRITZ!Box connection](docs/img/presentazione-sintetica.svg)

*Synthetic illustration, not a test screenshot.*

## Is VZ FRITZ SMS useful to you?

If you find the project useful, consider giving it a ⭐ on [GitHub](https://github.com/Victtor968/VZ-FRITZ-SMS). [Feedback in the issue tracker](https://github.com/Victtor968/VZ-FRITZ-SMS/issues) helps us verify more models: include the model, hardware revision, FRITZ!OS version, Home Assistant version and the features you tested, including successful results. Please do not include phone numbers, SMS contents, credentials, certificates or unredacted logs. Thank you!

- [Installation, upgrade and removal](docs/en/INSTALL.md)
- [Step-by-step user manual](docs/en/Manual.md)
- [FAQ and troubleshooting](docs/en/FAQ.md)
- [Security](docs/en/SECURITY.md)
- [Historical LAB results (Italian)](docs/RAPPORTO-LAB.md), [RC1 (Italian)](docs/COLLAUDO-0.5.1-RC1-RASPBERRY.md), [CI](docs/CI.md), [changelog](CHANGELOG.md)

Use a dedicated local router account and verified TLS certificate. On the tested firmware Settings permission also enables Telephony and Smart Home, so it is not SMS-only. Password and TOTP remain in local HA configuration; protect encrypted backups. SMS availability depends on the SIM and firmware, and outgoing text can be retained in HA automation traces or Recorder. Sending may incur SIM charges. Never automatically retry an uncertain outcome. Preserve the quota ledger. HA may silently skip unavailable Notify entities; ordinary quota exhaustion raises an error. Use an independent channel for critical alarms. No cloud SMS account is required.

Independent project by Vittorio Zacca, coordinated by Dot; not affiliated with FRITZ!, Home Assistant, OpenAI or Anthropic. Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [technical references](REFERENCES.md).
