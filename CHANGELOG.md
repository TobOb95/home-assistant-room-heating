# Changelog

## 1.0.7-beta.2 (HACS-Testversion)

- Uhrzeitfenster in Wochen- und Ferienplan bleiben bei Home-Assistant-Statusaktualisierungen offen. Ungespeicherte Eingaben bleiben erhalten, während die Heizungswerte weiter aktualisiert werden.
- Fünf Minuten Anlaufzeit für anfangs noch nicht verfügbare Thermostate und ausgewählte Sensoren. Sobald eine Entität verfügbar war, wird ein späterer Ausfall sofort gemeldet. Weiterhin fehlende Entitäten lösen nach der Anlaufzeit eine Warnung aus; bestätigte Störungen und niedrige Batteriestände werden nicht verzögert.
- Regressionstests für die Kartenaktualisierung und Verfügbarkeitsmeldungen ergänzt.

## 1.0.7-beta.1 (HACS-Testversion)

- Temperaturverlauf in beide Richtungen berücksichtigen: natürliche Abkühlung nach einer Sollwertsenkung unterdrückt voreilige Warnungen; steigende Temperatur bei zu niedrigem Sollwert und fehlender Anstieg bei Heizbedarf bleiben erkennbare Fehler.

## 1.0.6

- Automatische Schulferien mit separat bearbeitbarem Ferienplan je Raum.
- Raumdiagnosen und Warnungen bei anhaltenden Temperaturabweichungen, nicht erreichbaren Thermostaten sowie Problemen mit TRVZB-Temperaturquellen und Batteriesensoren.
- Virtuelles Raumthermostat und konfigurierbare Home-Assistant- sowie Smartphone-Push-Benachrichtigungen.
- Lesbare, raumbezogene Warnmeldungen mit korrekt ausgewerteten Vorlagen.

## 1.0.6-beta.8 (HACS-Testversion)

- Benachrichtigungsaktionen werden vor der Prüfung mit dem Home-Assistant-Scriptschema verarbeitet. Dadurch werden Vorlagen in den gespeicherten Aktionsdaten zuverlässig ausgewertet.
- Regressionstest für Titel und Nachricht mit `{{ room_name }}` und `{{ message }}` ergänzt.

## 1.0.6-beta.7 (HACS-Testversion)

- Benachrichtigungen enthalten verständliche, raumbezogene Texte; der technische Diagnosewert bleibt als Vorlage verfügbar.
- Smartphone-Push wird nur bei bestätigten Fehlern ausgelöst. Eine Fenstersperre allein bleibt eine Diagnose und Home-Assistant-Meldung.
- Ein neu auftretender Fehler wird auch dann per Push gemeldet, wenn bereits eine andere Warnung aktiv ist.

## 1.0.6-beta.6 (HACS-Testversion)

- Benachrichtigungsaktionen werden zuerst durch das Home-Assistant-Scriptschema verarbeitet. Dadurch werden Vorlagen in den gespeicherten Aktionsdaten vor der Ausführung korrekt ausgewertet.
- Ursache des Fehlers in Beta 5: Die Aktionen wurden validiert, aber nicht vorher durch das Scriptschema in echte Vorlagen umgewandelt.

## 1.0.6-beta.5 (HACS-Testversion)

- Benachrichtigungsaktionen werden vor dem Start durch Home Assistant validiert, damit Vorlagen wie `{{ room_name }}` und `{{ message }}` ausgewertet werden.
- Bestehende Benachrichtigungsvariablen und der Ausführungskontext bleiben für Home-Assistant- und Push-Aktionen verfügbar.

## 1.0.6-beta.4 (HACS-Testversion)

- Home-Assistant-, Push- und Alexa-Benachrichtigungsaktionen erhalten ihre Vorlagenvariablen und den Ausführungskontext jetzt korrekt. Dadurch werden konfigurierte Aktionen bei Beginn einer Heizungswarnung ausgeführt.
- Regressionstest für Variablen und Kontext der Benachrichtigungsaktionen ergänzt.

## 1.0.6-beta.3 (HACS-Testversion)

- Ferienplan-Zeitfelder aus den Raumeinstellungen entfernt; der Ferienplan wird über den Planwähler in der Karte bearbeitet. Gespeicherte Zeitpläne bleiben erhalten.
- Alexa-Sprachbenachrichtigung aus der Einrichtungs- und Optionsoberfläche ausgeblendet. Gespeicherte Aktionen und die interne Verarbeitung bleiben erhalten.
- TRVZB-Temperaturquellen in der Dokumentation als optionale Zustandsüberwachung erklärt.

## 1.0.6-beta.2 (HACS-Testversion)

- Automatische Schulferien und Bundesland können bereits beim Anlegen eines Raums festgelegt werden.
- Die Schulferienerkennung bleibt standardmäßig deaktiviert; bei Aktivierung ist ein Bundesland erforderlich.
- Der Ferienplan startet mit dem Standard-Wochenplan und bleibt in der Karte separat bearbeitbar.

## 1.0.6-beta.1 (HACS-Testversion)

- Schulferien verwenden je Raum einen separat bearbeitbaren Ferien-Heizplan. Der manuelle Urlaubsmodus bleibt unabhängig.

- Raumdiagnosen: Isttemperatur, Soll-Ist-Abweichung und Warnstatus; anhaltende Abweichungen ab 1,5 °C nach 15 Minuten in beide Richtungen.
- Nach einer Sollwertänderung erhält die Diagnose 15 Minuten Aufheizzeit; erst danach beginnt die 15-minütige Prüfung auf eine anhaltende Abweichung.
- Zusätzliche Diagnosen für Better Thermostat, einschließlich Nichterreichbarkeit und gemeldeter Heizsperren.
- Optionale Überwachung ausgewählter TRVZB-Temperaturquellen und eines TRV-Batteriesensors; Warnung bei höchstens 20 % Batteriestand.
- Virtuelles Raumthermostat pro Raum für temporäre Sollwertänderungen über Home Assistant oder kompatible Sprachsteuerungen.
- Automatische Schulferien je Raum mit Bundesland-Auswahl, lokalem Cache und sicherem Verhalten bei API-Ausfällen.
- Automatische Schulferien aktivieren jetzt einen separat bearbeitbaren Ferien-Heizplan; der manuelle Urlaubsmodus bleibt unabhängig.
- Konfigurierbare Aktionsfolgen für Home-Assistant-Benachrichtigungen, mobile Push-Nachrichten und Alexa-Ansagen.
- Laufzeit- und Integrationsprüfungen in der CI ergänzt.

# Changelog

## 1.0.5

- Temperatur direkt auf der Karte mit Plus/Minus-Schaltflächen anpassen; manuelle Änderungen gelten bis zum nächsten Zeitplanwechsel.
- Better-Thermostat-Fensterstatus automatisch anzeigen; bei anderen Climate-Entitäten optional Fensterkontakte auswählen.

## 1.0.3

- Geöffnete Werktags- und Wochenendgruppen bleiben beim Bearbeiten des Zeitplans geöffnet.
- Eingaben werden bereits während der Bearbeitung übernommen, damit Aktualisierungen den gerade bearbeiteten Wert erhalten.
- HACS-README verwendet das funktionierende SVG-Logo statt des fehlerhaften PNG-Links.

## 1.0.2

- Heizstatus und Zeitplanphase in der Wochenkarte klarer darstellen.
- Wochenplan nach Werktagen und Wochenende gruppieren; einzelne Tage bleiben separat bearbeitbar.
- Ist-Temperatur und Thermostat-Sollwert eindeutig beschriften.
- Speichern-Schaltfläche nur bei Änderungen aktivieren.
- PNG-Logo für HACS-README und Markenbilder für Home Assistant ergänzen.
- README um Installations-, Update-, Cache- und Versionsschritte erweitern.

## 1.0.1

- Zeigt aktuellen Thermostatbetrieb und Zeitplanstatus getrennt an.
- Macht den Zustand des Urlaubsmodus sichtbar und benennt die Umschaltaktion eindeutig.
- Unterstützt mehrere Thermostate über getrennte Räume und Karteninstanzen.

## 1.0.0

- Erste eigenständige Veröffentlichung von Room Heating.
- Ergänzt die Konfiguration vorhandener Climate-Entitäten pro Raum.
- Stellt eine Dashboard-Karte zum Anzeigen und Bearbeiten von Wochenplänen bereit.
- Unterstützt mehrere Heizphasen pro Wochentag mit unabhängiger Freigabe.
- Ergänzt Komfort-, Eco- und Urlaubstemperaturen sowie einen Urlaubsmodus.
