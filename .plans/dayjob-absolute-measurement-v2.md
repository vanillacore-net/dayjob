# DayJob v2 – ein Lauf, ein Gesamtwert

Überarbeiteter Konzeptentwurf. Ersetzt den Entwurf mit Standard/Optimized/Production. Verbindliche Richtung: drei Tiers innerhalb eines Laufs, empfohlene Modellkonfiguration, ein absoluter Score einschließlich Preis und Datenkontrolle, keine Stromverbrauchsrechnung. Gewichte und Referenzwerte sind Vorschläge, noch nicht kalibriert oder beschlossen.

## Ablauf

Ein Aufruf je Modell und gewählter Sprache. Die drei Tiers sind Bestandteile desselben Laufs, keine Nutzerentscheidung zwischen drei Profilen. Versionierter Aufgabenbestand und identische Arbeitsbedingungen. Vorab Herstellerempfehlung je Modell und Aufgabentyp für Reasoning, Sampling und Werkzeuge prüfen, mit Quelle, Stand und tatsächlich anwendbaren Werten dokumentieren. Keine frei erfundene Entsprechung von Reasoning-Stufen. Ohne ausdrückliche Empfehlung den dokumentierten Anbieterstandard ausweisen. Bei Abweichung vom vorgesehenen Rezept stoppen, korrigieren und betroffenen Lauf neu starten. Keine Auswahl des besten Laufs nach Ergebnis.

## Eine Zahl, unabhängig vom Teilnehmerfeld

Gewichtungen sind eine Auswertungsoption, keine Laufprofile. Ein Lauf speichert je Aufgabe Q, Zeit, Preis und belegte Datenkontrolle samt Edition und Referenzen. Bericht zeigt A (Qualität/Zeit/Preis/Datenkontrolle 70/15/5/10), B (60/15/10/15, vorgeschlagener öffentlicher Standard) und C (50/15/15/20) nebeneinander. Zusätzlich frei wählbare nichtnegative Prozentwerte mit Summe 100. Genau ein Wert steht als ausgewählter Gesamtwert im Vordergrund. Öffentliche Rangliste immer mit der in der Edition fixierten Standardgewichtung; eigene Gewichte als solche kennzeichnen und auf alle Kandidaten identisch anwenden. Kein Best-of und keine neue Inferenz. Vorschlag: pro Aufgabe S = Q × (wQ + wT × T + wP × P + wD × D), Gewichte als Anteile. Q bleibt der Qualitätsfaktor, wQ bestimmt den ungekürzten Anteil. Kein Ersetzen fehlender Werte durch Umverteilung; nur Dimensionen mit positivem Gewicht benötigen Messwerte, Q ist immer erforderlich. Erst nach Neuberechnung pro Aufgabe über die Tiers mitteln. Gewichte, Formelversion und Referenzen im Export ausweisen. Q ist die fachliche Qualität 0–100 inklusive objektiver Abnahme und verankerter Bewertung. Kritische Fehler ergeben Q=0. T und P liegen jeweils zwischen 0 und 1. Vorschlag: T = Referenzzeit / (Referenzzeit + gemessene Zeit), damit auch unterhalb der Referenzzeit jede zusätzliche Sekunde zählt. P = min(1, Referenzpreis / Istpreis), bei Preis 0 voller Faktor. Referenzzeit und Referenzpreis je Tier in der Edition vorab festschreiben, nicht aus Teilnehmern ableiten. Zeit bis zum vollständigen Ergebnis inklusive Tools und Wiederholungen. Preis = unmittelbar zusätzlich anfallende Nutzungsgebühren inkl. kostenpflichtiger Tools und Subagents, einheitliche Währung und dokumentierter Tarifstand. Eigenbetrieb ohne Gebühren: 0. Kein Strom, keine Hardwareabschreibung. Unbekannt ist nicht kostenlos.

D bewertet den tatsächlichen Datenweg mit vier gleich gewichteten Ja/Nein-Fragen: (1) Bleiben Nutzdaten einschließlich Tool-Kontext innerhalb der Betreibergrenze? (2) Ist Fremdnutzung einschließlich Training ausgeschlossen? (3) Kontrolliert der Betreiber Speicherung, Aufbewahrung und Löschung von Prompts, Antworten und Logs? (4) Kann er persistentes Memory vollständig abschalten oder selbst verwalten, exportieren und löschen? Kein erzwungenes Memory erfüllt (4). Belege aus Konfiguration, Datenfluss und Vertrag; nicht belegte Zusagen geben keinen Punkt. Gleiches Verfahren für lokale Modelle und APIs. Bewertet wird die konkrete Bereitstellung, nicht die Marke.

Gesamtwert = Mittel der drei Tiermittel, erst am Ende runden. Ein Bericht zeigt groß den DayJob Score /100, darunter die Rohwerte und den Rechenweg. Keine Rangnormalisierung. Fehlende Pflichtmesswerte blockieren den Endwert. Gleiche Modellleistung, aber anderer Preis oder Datenweg kann den Score ändern; daher Edition, Sprache, Modellversion, Tarifstand und Bereitstellung ausweisen. Preisänderungen nur als neue datierte Berechnung, nie alte Resultate überschreiben.

## Reasoning: gleiche Aufgaben, messbarer Mehrwert

Die vorab je Modell und Aufgabentyp dokumentierte Herstellerempfehlung bestimmt den Hauptlauf. Nur dieser zählt zum Gesamtwert. Innerhalb desselben Aufrufs eine kleine, vorab festgelegte Teilmenge aus allen drei Tiers zusätzlich mit den unterstützten Reasoning-Stufen messen. Hauptlaufantworten wiederverwenden. Gleiche Aufgaben, Werkzeuge, Limits, unabhängige Sitzungen, vergleichbarer Cache-Zustand und gleiche Bewertungsregeln. Reihenfolge ausbalancieren. Kein nachträgliches Best-of. Zusätzliche Messungen verursachen realen Aufwand, separat ausweisen, nicht der Hauptkonfiguration anlasten.

Je Stufe auf derselben Teilmenge Qualität, vollständige Dauer, Gebühren und resultierenden Score sowie gepaarte Differenzen zur Empfehlung ausweisen. Zeit vom Absenden bis zum verwertbaren Ergebnis inklusive Reasoning, Folgeaufrufen und Tools, keine zusätzliche TTFT-Strafe. Abgerechnete Reasoning-Tokens nur einmal im Preis berücksichtigen. Keine eigenen Punkte für Thinking oder Tokenmenge. Wenn das Herstellerrezept zugleich das Sampling ändert, ist der Unterschied ein Konfigurationseffekt, kein isolierter Reasoning-Effekt. Native Stufen nicht anbieterübergreifend gleichsetzen. Bei nicht steuerbarem Reasoning keine fiktive Vergleichsstufe. Fehlende Paarmessungen explizit ausweisen; keine Schlussfolgerung aus ungleichen Aufgabenmengen.

### Messung und Rechenprobe je Reasoning-Stufe

Je Vergleichsaufgabe i und Wiederholung j ist b das vorab festgelegte Herstellerrezept. Off, Low, Medium und High sind Beispielstufen; nur tatsächlich unterstützte Stufen unter ihrem nativen Namen messen. Identische Eingaben und Abnahmekriterien, verblindete Bewertung ohne Kenntnis der Stufe. Q = 5 × Summe der fünf Kriterien (je 0–4), gemittelt über beide Reviewer; kritische Fehler bleiben null. Je Paar protokollieren: ΔQ = Qr − Qb, Δt = tr − tb, ΔS(w) = Sr(w) − Sb(w). Erst je Aufgabe über die geplanten Wiederholungen mitteln, dann je Tier und zuletzt über die drei Tiers. Keine zusätzliche Gutschrift für ΔQ: Der Gewinn steckt bereits in Qr.

Bei unverändertem Preis und Datenweg gilt exakt: ΔS = ΔQ × (wQ + wT × Tb + wP × P + wD × D) + Qr × wT × (Tr − Tb). Der zweite Term ist bei längerer Zeit und positivem Zeitgewicht negativ, sofern Qr > 0. Bei anderem Preis zusätzlich Qr × wP × (Pr − Pb) addieren. D ist der Anteil erfüllter Kontrollkriterien (0–1).

Zeitlimit und Referenzzeit sind getrennt. Bei ausgeschöpftem Aufgabenbudget ohne verwertbare Abgabe den Versuch abbrechen (reasoning_timeout bei belegter Reasoning-Phase, sonst task_timeout), Q = S = 0. Tatsächliche Dauer und angefallene Gebühren bleiben im Protokoll. Kein stiller Wechsel auf weniger Thinking und kein Neustart der Uhr. Ein technischer Verbindungsabbruch ist kein Modell-Timeout; das Paar bleibt bis zur Klärung unvollständig.

### Beispielbericht – synthetische Aufgabe mit fünf Wiederholungen, keine Modellmessung

Q ist in diesem Beispiel der Mittelwert der fünf Wiederholungen. Zeit und Preis sind zur Veranschaulichung innerhalb jeder Stufe konstant.

Empfehlung b = Low, Referenzzeit 30 s, hartes Limit 120 s, Referenzpreis 0,10 EUR, D = 0,50. Individuell: 40/45/10/5. Spalten A, B, C und Individuell verwenden dieselben Messungen. Gerundet nur zur Anzeige.

| Stufe | Q | ΔQ | Zeit | Δt | 100 × T | Preis EUR | A | B | C | Individuell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Off | 65 | −13 | 5 s | −7 s | 85,71 | 0,04 | 60,36 | 58,73 | 57,11 | 59,20 |
| Low | 78 | 0 | 12 s | 0 s | 71,43 | 0,10 | 70,76 | 68,81 | 66,86 | 66,02 |
| Medium | 85 | +7 | 30 s | +18 s | 50,00 | 0,15 | 72,96 | 69,42 | 65,88 | 60,92 |
| High | 92 | +14 | 90 s | +78 s | 25,00 | 0,50 | 73,37 | 67,39 | 61,41 | 51,29 |

Bei B bringt High gegenüber Low +12,35 Punkte durch Qualität, −6,41 durch Zeit und −7,36 durch Gebühren, netto −1,42 Punkte. Bei A führt High, bei B Medium, bei C und Individuell Low. Die gemessene Empfehlung je Gewichtung ergibt sich aus dem höchsten Mittel auf der vollständigen gemeinsamen Vergleichsmenge, nicht aus nachträglich optimierten Einzelaufgaben. Gleichstände ausweisen. Die Empfehlung verändert nicht rückwirkend den Hauptlauf.

## Bestand

Bestehende 141er-Läufe als v1-Qualitätswerte erhalten. Keine automatische Wiederholung. Nur mit vollständigen Nachweisen rückwirkend rechnen, keine erfundenen Preis-, Datenkontroll- oder Tierwerte. Keine separate SLA-, Energy- oder Profilrangliste.
