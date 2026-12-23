## Unreleased

- Better-Thermostat-Climate-Entität in der Einrichtung und in den Einstellungen gezielt auswählen.
- Raum-Isttemperatur, Soll-Ist-Abweichung und Diagnosemeldung als Sensoren ergänzen.
- Fenster-/Tür- und andere Heizsperren aus `heating_blocked_by` in der Diagnose berücksichtigen.
- Anhaltende Temperaturabweichungen in beide Richtungen (mindestens 1,5 °C über 15 Minuten) melden.
- Unerwarteten Rückfall auf den internen TRV-Temperaturfühler sowie ausgefallene externe Temperaturquellen erkennen.
- Better-Thermostat-Ausfälle und aktive Heizsperren diagnostizieren.
- Optionalen Zigbee2MQTT-Batteriesensor auswählen und bei höchstens 20 % warnen.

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
