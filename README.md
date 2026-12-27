# Room Heating – Heizungspläne für Home Assistant

[English documentation](README.en.md) · **Deutsch**

<p align="center">
  <img src="https://raw.githubusercontent.com/TobOb95/home-assistant-room-heating/main/assets/room-heating-logo.svg" alt="Room Heating Logo" width="180">
</p>

Room Heating ergänzt Home Assistant um eine Integration mit Wochenplänen und einer Dashboard-Karte. Du kannst vorhandene Thermostate aus Home Assistant verwenden, zum Beispiel Climate-Entitäten von Better Thermostat. Room Heating steuert das ausgewählte vorhandene Thermostat und stellt zusätzlich eine virtuelle Klima-Entität pro Raum bereit. Diese repräsentiert den Room-Heating-Sollwert und ermöglicht externe Sollwertänderungen, beispielsweise über eine kompatible Sprachsteuerung.

**Aktuelle Testversion: 1.0.6-beta.7** · [Alle Releases ansehen](https://github.com/TobOb95/home-assistant-room-heating/releases)

## Was die Integration bietet

- Wochenpläne mit mehreren Heizphasen pro Tag
- Komfort-, Eco- und Urlaubstemperatur pro Raum
- Manueller Urlaubsmodus und automatische Schulferien je Raum und Bundesland
- Ist-Temperatur, Thermostat-Sollwert, Heizbetrieb und aktive Zeitplanphase auf der Karte
- Solltemperatur direkt auf der Karte mit Plus/Minus anpassen (temporär bis zum nächsten Zeitplanwechsel)
- Fensterstatus und Heizsperren aus Better Thermostat anzeigen
- Diagnose der Raumtemperatur und auffälliger Soll-Ist-Abweichungen
- Optionaler Batteriestand-Sensor für Zigbee2MQTT-TRVs mit Warnung ab 20 %
- Virtuelle Klima-Entität pro Raum zur externen Sollwertsteuerung
- Mehrere Räume und Thermostate in einem Dashboard

Für jeden Raum richtest du einen eigenen Room-Heating-Eintrag ein und fügst eine eigene Karte hinzu. Der Raum verwendet die von dir ausgewählte Climate-Entität.

## Voraussetzungen

- Home Assistant 2024.11 oder neuer
- [HACS](https://www.hacs.xyz/)
- Eine vorhandene Climate-Entität für jeden Raum, den du einrichten möchtest (Better Thermostat wird für zusätzliche Fenster- und Heizsperrendiagnosen unterstützt)

Zusätzliche Home-Assistant-Funktionen: Lokale Markenbilder werden ab Home Assistant 2026.3 unterstützt. Automatische Raumvorschläge im Karteneditor gibt es ab Home Assistant 2026.6. Die Integration und Karte lassen sich auch ohne diese Komfortfunktionen verwenden.

## Installation über HACS

Room Heating ist ein öffentliches GitHub-Repository. Es ist derzeit nicht Teil der standardmäßig durchsuchbaren HACS-Auswahl. Füge es einmal als benutzerdefiniertes Repository hinzu:

1. Öffne **HACS**.
2. Öffne das Menü **⋮** und wähle **Benutzerdefinierte Repositories**.
3. Füge `TobOb95/home-assistant-room-heating` hinzu und wähle als Kategorie **Integration**.
4. Öffne Room Heating in HACS und wähle **Herunterladen**.
5. Starte Home Assistant neu.
6. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**, suche nach **Room Heating** und wähle die Integration aus.
7. Vergib einen Raumnamen, wähle das passende Thermostat und lege Komfort- und Eco-Temperatur fest. Optional kannst du automatische Schulferien aktivieren und dein Bundesland auswählen.

Wiederhole die Einrichtung für jeden Raum, den du verwalten möchtest. Wähle dabei jeweils die Climate-Entität, die diesen Raum steuert.

## Karte zum Dashboard hinzufügen

1. Öffne das gewünschte Dashboard und wähle **Bearbeiten → Karte hinzufügen**.
2. Suche nach **Room Heating Wochenplan**.
3. Wähle den Raum aus und speichere die Karte. Bei Better Thermostat wird ein dort eingerichteter Fensterkontakt automatisch angezeigt. Für andere Climate-Entitäten kannst du im Karteneditor optional Fensterkontakte auswählen.

Wenn die Karte nicht in der Auswahl erscheint, prüfe **Einstellungen → Dashboards → Ressourcen**. Die JavaScript-Ressource soll einmal als **JavaScript-Modul** eingetragen sein:

```text
/api/room_heating/room-heating-card.js
```

Wenn bereits eine ältere Room-Heating-Ressource mit einem Versionszusatz wie `?v=1.0.5` eingetragen ist, bearbeite sie und entferne den gesamten Zusatz ab `?`. Lege keinen doppelten Ressourceneintrag an. Die feste Adresse bleibt auch nach künftigen Updates gleich. Lade danach das Dashboard neu.

Eine YAML-Karte ist ebenfalls möglich. Ersetze die Beispiel-Entity durch den Heiz-Solltemperatursensor des gewünschten Room-Heating-Raums:

```yaml
type: custom:room-heating-scheduler-card
entity: sensor.wohnzimmer_heiz_solltemperatur
window_entities:
  - binary_sensor.wohnzimmer_fenster
```

Ab Home Assistant 2026.6 kann der Karteneditor außerdem einen passenden Raum vorschlagen, wenn du zuerst dessen Heiz-Solltemperatursensor auswählst.

## Diagnose und TRV-Batterie

In den Room-Heating-Einstellungen kannst du jede Climate-Entität in Home Assistant auswählen. Room Heating übergibt den Zeitplan-Sollwert an diese Entität. Better-Thermostat-spezifische Angaben wie `heating_blocked_by` werden zusätzlich ausgewertet, wenn die ausgewählte Entität sie bereitstellt. Die Diagnose verwendet die von Better Thermostat gemeldete Raumtemperatur und berücksichtigt dessen `heating_blocked_by`-Attribut, beispielsweise bei geöffnetem Fenster oder einer Tür. Bei einer Soll-Ist-Abweichung von mindestens 1,5 °C erhält der Raum nach einer Sollwertänderung zunächst 15 Minuten Aufheizzeit. Bleibt die Abweichung danach weitere 15 Minuten bestehen, wird sie als auffällig gemeldet. Der Beobachtungszeitraum wird in den Optionen des Raumeintrags gespeichert und nach einem Home-Assistant-Neustart fortgesetzt. Dabei werden beide Richtungen unterschieden: ein Raum, der deutlich wärmer als gewünscht ist, und ein Raum, der die Solltemperatur nicht erreicht. Bei einem Richtungswechsel oder einer weiteren Sollwertänderung beginnt die Aufheiz- und Beobachtungszeit erneut. Die Diagnose erscheint als Sensor und als Warn-Binärsensor; zusätzlich werden Raum-Isttemperatur und Temperaturabweichung bereitgestellt.

Optional kannst du in den Einstellungen einen als Batterie-Sensor klassifizierten Batteriestand-Sensor des TRV auswählen. Bei höchstens 20 % wird eine Warnung angezeigt. Zigbee2MQTT kann Batteriewerte verzögert melden; der Wert ist deshalb eine Orientierung und nicht zwingend eine Live-Messung.

Wenn du ein Zigbee2MQTT-TRVZB verwendest und es eine externe Temperaturquelle nutzen soll, kannst du unter **TRVZB-Auswahl externer Temperaturquelle überwachen** die `select`-Entität **Temperature sensor** des TRVZB auswählen. Room Heating überwacht deren Zustand und meldet eine ausgefallene externe Quelle (`remote_source_offline`), den Rückfall auf die interne Messung (`local_temperature`) oder einen nicht verfügbaren Auswahlstatus. Das Feld wählt keinen Raumtemperatursensor aus und ändert die Quelle nicht. Die externe Temperatur muss separat an das TRVZB übermittelt werden. Wähle die Entität nur aus, wenn eine externe Quelle erwartet wird; andernfalls lass das Feld leer. Andere `select`-Entitäten wie **Screen orientation** oder **Source 1 temperature state** gehören nicht hierher.

## Virtuelles Raumthermostat und Alexa

Room Heating stellt zusätzlich zur ausgewählten Geräte-Climate-Entität eine eigene Klima-Entität pro Raum bereit. Temperaturänderungen an dieser virtuellen Entität werden als temporärer Sollwert an Room Heating übergeben und gelten bis zum nächsten Wechsel der aktiven Zeitplanphase. Das physische Thermostat bleibt die ausgewählte Climate-Entität; die virtuelle Entität ersetzt es nicht.

Für die Sprachsteuerung kann die virtuelle Klima-Entität über die Home-Assistant-Alexa-Smart-Home-Integration freigegeben werden. In Alexa muss anschließend die Gerätesuche ausgeführt werden. Unterstützt werden Sollwertänderungen über die Thermostat-Funktion, sofern die Entität freigegeben und von Alexa erkannt wurde. Die tatsächliche Alexa-Erkennung und Sprachsteuerung muss in der jeweiligen Installation geprüft werden.

## Automatische Schulferien

In den Einstellungen jedes Raums kannst du **Automatische Schulferien berücksichtigen** aktivieren und eines der 16 deutschen Bundesländer auswählen. Während eines gemeldeten Schulferienzeitraums verwendet dieser Raum automatisch seinen separaten Ferien-Heizplan. Den Ferienplan bearbeitest du mit dem Planwähler **Ferienplan (automatische Schulferien)** auf der Karte. Er ist unabhängig vom normalen Wochenplan. Der manuelle Urlaubsmodus bleibt separat und verwendet weiterhin die Urlaubstemperatur. Nach dem letzten Ferientag kehrt Room Heating zum normalen Wochenplan zurück.

Die Ferien werden über die öffentliche JSON-API von [schulferiendaten.de](https://schulferiendaten.de/) abgerufen und während der Laufzeit zwischengespeichert. Room Heating fragt die Daten höchstens einmal täglich ab; nach einem Abruffehler wird frühestens nach sechs Stunden erneut versucht. Der Zwischenspeicher wird in den Optionen des Raumeintrags gespeichert und nach einem Home-Assistant-Neustart wiederhergestellt. Stimmen gespeicherter Bundesland-Code und aktuelle Auswahl nicht überein, wird der alte Cache nicht verwendet. Bei einem vorübergehenden API-Ausfall bleiben zuvor gespeicherte gültige Ferientermine nutzbar. Während derselben Laufzeit wird nach einem Abruffehler frühestens nach sechs Stunden erneut versucht. Ein ungültiger oder nicht zeitzonenbezogener Abrufzeitpunkt erzwingt einen neuen Abruf, ohne die validierten Ferientermine vorschnell zu verwerfen. Die API deckt veröffentlichte Termine für 2025 bis 2030 ab; noch nicht festgelegte Ferien sind nicht enthalten. Einzelne bewegliche Ferientage einer Schule können fehlen.

**Datenquelle:** [Schulferien-Daten von schulferiendaten.de](https://schulferiendaten.de/). Die API erlaubt private und kommerzielle Nutzung mit sichtbarer Quellenangabe. Die Termine erfolgen ohne Gewähr; maßgeblich sind die Veröffentlichungen der jeweiligen Kultusministerien.

## Benachrichtigungen

In der Einrichtung und in den Raumeinstellungen kannst du Aktionsfolgen für Home-Assistant-Benachrichtigungen und mobile Push-Nachrichten konfigurieren. Verwende den Aktionseditor, um die in deiner Installation verfügbaren Dienste oder Geräte auszuwählen. Nicht konfigurierte Kanäle bleiben deaktiviert. `{{ message }}` enthält eine lesbare, raumbezogene Meldung; `{{ diagnostic }}` behält den technischen Diagnosezustand. `{{ notification_title }}` stellt einen passenden Titel bereit. Ein mobiler Push wird nur bei einem bestätigten Fehler ausgelöst, etwa bei anhaltender Temperaturabweichung, nicht erreichbarem Thermostat oder ausgefallenem Sensor. Eine aktive Fenstersperre bleibt als Diagnose und Home-Assistant-Meldung sichtbar, löst allein aber keinen mobilen Push aus. Alexa-Sprachbenachrichtigungen sind derzeit in der Oberfläche ausgeblendet; eventuell bereits gespeicherte Aktionen bleiben erhalten.

## Zeitplan und Temperaturen

- Während einer aktivierten Heizphase verwendet Room Heating die zugehörige Solltemperatur.
- Außerhalb der aktivierten Heizphasen gilt die Eco-Temperatur.
- Bei aktivem Urlaubsmodus gilt die Urlaubstemperatur.
- Room Heating übergibt den Sollwert an die ausgewählte Climate-Entität. Diese Entität beziehungsweise ihre Thermostat-Integration übernimmt die eigentliche Regelung.
- Mit Plus/Minus gesetzte manuelle Sollwerte gelten bis zum nächsten Wechsel der aktiven Zeitplanphase. Bei aktivem Urlaubsmodus gelten sie bis der Urlaubsmodus beendet wird. Danach übernimmt wieder der Zeitplan. Ein Home-Assistant-Neustart beendet eine aktive manuelle Sollwertänderung; anschließend gilt wieder der Zeitplan.
- Bei Better Thermostat zeigt die Karte dessen Fensterstatus an. Better Thermostat muss dafür selbst mit einem Fensterkontakt konfiguriert sein; es schaltet das Thermostat bei offenem Fenster ab und nach dem Schließen wieder ein. Bei anderen Climate-Entitäten zeigt Room Heating ausgewählte Fensterkontakte nur an und pausiert die Heizung nicht.

Du kannst Zeitpläne, Temperaturen und den Urlaubsmodus auf der Karte bearbeiten. Änderungen werden erst übernommen, wenn du sie speicherst. Vermeide eine zusätzliche Automation, die gleichzeitig den Sollwert derselben Climate-Entität verändert.

## Aktualisierung

1. Öffne **HACS → Integrationen → Room Heating** und installiere das angebotene Update.
2. Warte, bis HACS den Download abgeschlossen hat, und starte Home Assistant neu.
3. Lade das Dashboard neu. Die Resource-Adresse bleibt bei der festen URL unverändert; sie muss nach einem Update nicht angepasst werden.
4. Wird noch die alte Kartenversion angezeigt oder erscheint „Custom element doesn't exist“, schließe zuerst alle Home-Assistant-Tabs und App-Fenster und öffne Home Assistant erneut. Falls nötig, erzwinge einen harten Reload: im Browser unter Windows/Linux **Strg+F5** oder **Strg+Umschalt+R**, unter macOS **Cmd+Umschalt+R**. In der Companion App kannst du unter **Einstellungen** den **Frontend-Cache zurücksetzen**. [Weitere Hinweise zur Cache-Aktualisierung](https://www.home-assistant.io/faq/browser/).

Du musst die Integration oder Räume für ein normales Update nicht entfernen und erneut einrichten. Die gespeicherten Zeitpläne und Einstellungen bleiben erhalten.

## Version und Lizenz

HACS zeigt die neueste veröffentlichte GitHub-Version anhand des Release-Tags an, zum Beispiel `v1.0.5`. Die Versionsnummer in der Integrationsdatei allein veröffentlicht kein HACS-Update.

Die [individuelle Nutzungslizenz](LICENSE) erlaubt die private, nicht kommerzielle Nutzung der unveränderten Originalversion. Änderungen, die Nutzung veränderter Versionen und Weitergabe außerhalb der GitHub-Repository- und Fork-Funktionen sind nicht erlaubt. GitHub-Forks bleiben im Rahmen der GitHub-Nutzungsbedingungen möglich.
