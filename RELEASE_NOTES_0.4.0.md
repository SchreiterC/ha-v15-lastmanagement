# V15 Lastmanagement 0.4.0 – Dynamische Abschaltauswahl

## Deutsch

Reguläres Release auf Basis von 0.3.9b1. V15 kann nun optional die aktuelle Wirkleistung ausgewählter Verbraucher berücksichtigen, statt allein anhand statischer Schalterprioritäten abzuschalten.

- Herstellerunabhängige Einbindung verbrauchsmessender Schalter, etwa Shelly oder Tasmota, über vorhandene Home-Assistant-Entitäten.
- Explizite Zuordnung eines Wirkleistungssensors zum freigegebenen Schalter. Eindeutige Zuordnungen anhand desselben Geräts werden vorgeschlagen; mehrkanalige Geräte manuell zuordnen.
- Einstellbare Standby-Schwelle (Standard 10 W): Bei gültiger aktueller Leistung bis einschließlich dieser Schwelle wird der betreffende Schalter übersprungen.
- Automatische Normalisierung von W und kW. Bei fehlenden, ungültigen oder veralteten Messwerten gilt die bisherige statische Auswahl.
- Abschaltprioritäten, konservativ konfigurierte maximale Leistung für die Wiedereinschaltung und bestehende Sicherheitsregeln bleiben unverändert.

**Die neue dynamische Abschaltauswahl ist optional und experimentell.** Für 0.3.9b1 waren die automatisierten Prüfungen erfolgreich. Eine dokumentierte Erprobung mit realen verbrauchsmessenden Schaltern liegt noch nicht vor. Zunächst im Probelauf und danach nur mit ausdrücklich freigegebenen unkritischen Lasten testen. Keine garantierte oder geeichte Lastspitzenbegrenzung.

**Update:** V15 im Home Assistant Marketplace regulär auf 0.4.0 aktualisieren (keine Pre-release-Option nötig), Home Assistant neu starten, bestehende Einstellungen prüfen und die neue Option bei Bedarf bewusst konfigurieren. Die bestehende Integration nicht löschen. Direkte go-e- und Victron-Anbindung sind nicht Bestandteil dieses Releases.

## English

Regular release based on 0.3.9b1, adding optional vendor-independent dynamic selection of explicitly approved metered switches.

- Explicit mapping to active-power sensors, with suggestions for unambiguous same-device matches; manually map multi-channel devices.
- Adjustable standby threshold (default 10 W): a switch is skipped when its fresh valid reading is at or below the threshold.
- W/kW normalization and conservative fallback to static selection when readings are missing, invalid or stale.
- Existing shedding priorities, conservative configured restoration power estimates and safety policies remain unchanged.

**The new opt-in feature remains experimental pending documented physical validation.** Automated checks passed for the beta; start in simulation and use approved non-critical loads only. V15 cannot guarantee or certify peak limitation.

Update to 0.4.0 via the Home Assistant Marketplace, restart Home Assistant, retain the existing integration and verify the options. No prerelease setting required. Direct go-e and Victron integrations are not included.
