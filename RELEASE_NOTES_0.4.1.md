# V15 Lastmanagement 0.4.1 – Home Connect

## Deutsch

Reguläres Release mit Verbesserungen am optionalen Home-Connect-Programmstart.

- Home-Connect-Pause/Fortsetzung, PV-Start und Programmzeiten sind reguläre optionale Funktionen; ausdrückliche Freigaben bleiben notwendig.
- Nach dem gewünschten spätesten Start entfällt die PV-Mindestprognose für den freigegebenen Spülgang. Bei ausreichender Reserve bleibt ein Start am Abend und über Mitternacht innerhalb derselben HA-Sitzung möglich.
- Bei eindeutig zugeordnetem Einschalter kann V15 einen fernstartbereiten Geschirrspüler einmal aus dem Standby einschalten. Erst nach Bestätigung und erneuter stabiler Last- und Bereitschaftsprüfung wird gestartet.
- Manuelle Starts verbrauchen eine aktive Freigabe. Die Vorschau verschiebt den Start nicht automatisch auf morgen; der Status liefert den Wartegrund. Bei laufendem Programm wird weiterhin die gemeldete Endzeit verwendet.
- Neustartschutz, Probelauf, Einmalfreigabe und Lastprüfungen bleiben erhalten. Keine garantierte Lastspitzenbegrenzung.

Die neue Standby- und Ersatzstartlogik ist in der privaten Siemens-Automation erprobt, in V15 mit automatisierten Tests abgedeckt; ein Hardware-Praxistest der neuen V15-Version steht noch aus. Dynamische Abschaltauswahl und evcc bleiben experimentell.

Update regulär im Marketplace auf 0.4.1, Home Assistant neu starten und Einstellungen kontrollieren. Keine Neuinstallation erforderlich.

## English

Regular release improving optional Home Connect control.

- Home Connect pause/resume, PV start and timing are regular optional features requiring explicit enablement.
- Authorized cycles remain eligible after the desired deadline, including across midnight within the same HA runtime, subject to all safety and budget checks.
- A uniquely resolved power switch can wake a remote-ready dishwasher once, followed by confirmed power-on and renewed stable headroom and readiness checks.
- Manual starts consume active consent. Timing no longer rolls over to tomorrow; status explains the reason for waiting. Actual Home Connect finish time remains preferred while running.
- Restart safety, dry run and one-shot authorization remain intact. No guaranteed peak limiting.

The underlying approach was exercised in a private Siemens automation. New V15 hardware validation is outstanding; automated regression tests cover the changes. Dynamic load selection and evcc remain experimental.

Update normally via Marketplace and restart Home Assistant. No prerelease setting required.
