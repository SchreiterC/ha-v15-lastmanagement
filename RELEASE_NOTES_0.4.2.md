# V15 Lastmanagement 0.4.2

## Deutsch

- PR #16: Korrektur der Zustandsklasse der EUR-Netzentgelt-Sensoren durch @aut0mat3d. Bestehende Langzeitstatistiken dieser beiden Sensoren werden nicht fortgeführt.
- PR #18: Neuer Sensor für die letzte abgeschlossene Viertelstunde mit Messabdeckung und Energie. Mindestens 95 % Messabdeckung, keine Rekonstruktion nach Neustart.
- PR #19: Drei Informationssensoren für benötigte Leistungsreduktion, gemessenes Abwurfpotenzial konfigurierter Schalter und rechnerische Abwurfreserve. Unbekannte Lasten und konfigurierte Maximalleistungen werden separat ausgewiesen. evcc, Home Connect und Speicher sind nicht Teil dieser Summe.

Die neuen Sensoren ändern die Regelungslogik nicht. Sie stellen keine garantierte Netzbezugsreduktion dar. Danke an @aut0mat3d für die Korrektur und die Entwicklungsvorschläge.

## English

- PR #16: Correct monetary sensor state classes, contributed by @aut0mat3d. Existing long-term statistics for the two EUR sensors are discontinued.
- PR #18: Last completed quarter-hour sensor with energy and coverage attributes. Requires 95% coverage; no reconstruction after restart.
- PR #19: Read-only required reduction, measured switch shedding potential and balance sensors. Unknown loads and configured maximum power are disclosed separately. evcc, Home Connect and batteries are excluded from the sum.

No changes to control decisions. The new sensors do not guarantee grid-import reduction. Thanks to @aut0mat3d for the fix and suggestions.

Requires Home Assistant 2026.11 or later.
