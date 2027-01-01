# Product

Historical product brief for the 0.4.0 development phase. Current documented evidence: [0.5.0 LAB report](docs/RAPPORTO-LAB.md), [RC1](docs/COLLAUDO-0.5.1-RC1-RASPBERRY.md), and [development changelog](CHANGELOG.md).

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Home Assistant administrators using the existing VZ FRITZ SMS integration; Vittorio uses primarily iPhone, but wants excellent Mac, tablet and desktop behavior. Other household users are not authorized to read/manage the journal merely by accessing HA; an HA user with control permission on the Notify entity can send to the fixed configured recipient and consume quota.

## Product Purpose
A dedicated HA workspace to consult, search and manage SMS from a compatible FRITZ!Box mobile router, without repeatedly navigating integration configuration. Simple composition, reply and selective deletion with unambiguous confirmations and observed outcomes.

## Operating Context
Home Assistant Core 2026.12.3 isolated Docker laboratory, production 2026.12.4 on Raspberry. Real router tested for reading and previous authorized send, deletion still not validated physically. Develop with synthetic messages only. The existing native OptionsFlow remains the safety boundary and fallback; never expose or persist SMS through general-purpose services, state, logs, localStorage or analytics.

## Capabilities and Constraints
Optional LAB-only demonstration with a fake siren switch and a native automation invoking the fixed Notify recipient; no real alarm or SIM. Read separate received/sent/unknown lists; search/filter locally only; compose international recipient/text, reply to validated sender; delete 1–10 selected with one-shot explicit confirmation, no delete-all. Read-only default, independent send and deletion flags; prior automatic Notify fixed recipient remains unchanged. Do not retry ambiguous operations; show last verified/uncertain/not-attempted result. No production router or real SMS tests or installation until authorized. No new paid AI sessions. No external fonts or visual dependencies. Labels in Italian with English localization where implemented.

## Brand Commitments
VZ FRITZ SMS original icon and Home Assistant native theme. Preserve the established Home 2.0 visual identity with compact hierarchy and restrained colors; operate-oriented design.

## Evidence on Hand
Historical 0.4.0 screenshots (synthetic only, retained in the LAB archive), exact source commit 11f3cd5 and 83 unit / 31 Core test scenarios, successful Raspberry read-only consultation. No physical deletion result yet.

## Product Principles
- Function first; primary tools immediately visible, never hidden behind confusing menus.
- Security by default, action confirmations transparent; visual distinction between unavailable, uncertain and confirmed.
- Privacy by design; SMS are untrusted data and never interpreted as instructions or inserted as HTML.
- Mobile-first and adaptable to tablet/desktop; keyboard, touch and screen-reader access.

## Accessibility & Inclusion
Native controls, clear focus indicators, contrast ≥ 4.5:1 for normal text, large touch targets, responsive at 320–1440 CSS pixels without horizontal overflow. Respect reduced motion, theme and text sizing. Actual iPhone physical test remains distinct from emulation.
