# VZ FRITZ SMS

[Italiano](README.md) · [English](README.en.md)

**Stable v0.5.0 · RC1 v0.5.1 · 0.5.2 candidate (release verification pending).**

Manage SMS on a supported mobile FRITZ!Box through Home Assistant. Read the journal on demand, search messages, send with explicit consent, selectively delete up to ten messages and use native Notify with a fixed authorized recipient.

The stable version was physically tested on FRITZ!Box 6850 LTE with FRITZ!OS 8.25 and Raspberry Pi 4 running Core 2026.12.4. Other combinations are unverified. The stable native menus support Italian and English; its panel is Italian. The development panel follows the HA user language with English fallback. Q01 durable quota v4 and Q02 optional polling are under development. Verified elapsed reservation age survives reboots; unknown downtime earns no quota credit. Hourly-only legacy ledgers use a 24-hour progressive transition at 5/hour and the daily ceiling on known reservations. Existing safety holds remain in force. Polling observes incoming SMS in the background and emits an event for automations; it does not refresh the visible journal. Use **Load messages / Reload** to view the current journal. The integrated gate and hardware tests for incoming/unread direction, read side effects and authentication BlockTime remain outstanding.

![Synthetic illustration of the local HA–FRITZ!Box connection](docs/img/presentazione-sintetica.svg)

*Synthetic illustration, not a test screenshot.*

- [Installation, upgrade and removal](docs/en/INSTALL.md)
- [Step-by-step user manual](docs/en/Manual.md)
- [FAQ and troubleshooting](docs/en/FAQ.md)
- [Security](docs/en/SECURITY.md)
- [Historical LAB results (Italian)](docs/RAPPORTO-LAB.md), [RC1 (Italian)](docs/COLLAUDO-0.5.1-RC1-RASPBERRY.md), [CI](docs/CI.md), [changelog](CHANGELOG.md)

Use a dedicated local router account and verified TLS certificate. Sending may incur SIM charges. Never automatically retry an uncertain outcome. Preserve the quota ledger and use an alternative channel for critical alarms. No cloud SMS account is required.

Independent project by Vittorio Zacca, coordinated by Dot. Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [technical references](REFERENCES.md).
