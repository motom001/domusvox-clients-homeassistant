# DomusVox für Home Assistant

[English](README.md)

Die Home-Assistant-Integration von [DomusVox](https://github.com/motom001/domusvox). Sie zeigt, was DomusVox über das Zuhause herausfindet: den Hausstatus, ob etwas offen ist, offene und gekippte Fenster, offene Türen und Tore, Lichter an, nicht erreichbare Geräte, fällige Wartungen, Lüftungsempfehlung und Schimmelrisiko je Raum sowie die Wandtablets. Jeder Raum wird ein Gerät im passenden Bereich.

Die Integration liest nur DomusVox' eigene Ergebnisse. Sie schickt nichts zurück außer drei Aktionen, die du selbst auslöst: eine Wartung als erledigt abhaken, einen Tablet-Befehl und die Startansicht eines Tablets.

## Mit HACS installieren

1. Öffne in HACS das Menü (⋮) → **Benutzerdefinierte Repositories**.
2. Füge `https://github.com/motom001/domusvox-clients-homeassistant` mit dem Typ **Integration** hinzu.
3. Suche in HACS nach **DomusVox**, lade es herunter und starte Home Assistant neu.

Nötig ist Home Assistant 2025.1 oder neuer.

## Koppeln

1. In Home Assistant zeigt **Einstellungen → Geräte & Dienste** **DomusVox gefunden**. Wähle **Hinzufügen**, dann **Absenden**.
2. Öffne in DomusVox die **Werkbank → Tablets → An die Hausautomation weitergeben**. Wähl unter **Wartet auf Verbindung** *Lesen* oder *Lesen und handeln* und dann **Einlassen**. Home Assistant macht von selbst weiter und bekommt einen eigenen Schlüssel.

Das Finden braucht mDNS: In Docker läuft DomusVox mit `network_mode: host`. Sonst fügst du die Integration von Hand hinzu: Adresse eingeben und den Code leer lassen, um genauso eingelassen zu werden, oder einen Code aus **Code anzeigen** in der Werkbank eingeben (auch für ein älteres DomusVox). Bei mehreren Häusern auf einem DomusVox-Server gibst du dort auch die ID des Hauses ein.

Wird der Hub in der Werkbank entfernt, bittet Home Assistant um eine **erneute Authentifizierung**: Lass den Code leer und lass Home Assistant wieder ein, oder gib einen neuen Code ein.

### Die Rolle des Hubs

Der Hub bekommt in der Werkbank eine Rolle, wie ein Tablet:

| Rolle | Erlaubt |
| --- | --- |
| Ansehen | nur lesen |
| Schalten | auch Wartungen abhaken und die Tablet-Knöpfe |
| Einrichten | auch die Startansicht eines Tablets ändern |

Nutze für Home Assistant **entweder** diese Integration **oder** die MQTT-Ausgabe von DomusVox, nicht beides, sonst erscheint jeder Wert doppelt.

## Was du bekommst

Die Integration hält eine Verbindung zu DomusVox offen (kein Abfragen im Takt). Solange DomusVox nicht erreichbar ist, sind alle Entitäten nicht verfügbar; sie versucht es nach 1 s erneut und wartet höchstens 60 s zwischen zwei Versuchen. Räume, Wartungen und Tablets, die später dazukommen, erscheinen von selbst; entfernte verschwinden.

**Haus** (Gerät „DomusVox &lt;Haus&gt;“)

| Entität | Art |
| --- | --- |
| Status | Sensor: In Ordnung, Achtung |
| Etwas offen | Binärsensor (Öffnung) |
| Offene Fenster, gekippte Fenster, offene Türen, offene Tore, Lichter an, nicht erreichbare Geräte | Sensoren mit den Geräte-IDs als Attribute |
| Fällige Wartungen, nächste Wartung | Sensoren; die nächste Wartung ist ein Datum mit dem Namen des Eintrags als Attribut |
| Zu lüftende Räume, Räume mit Schimmelrisiko | Sensoren mit den Raum-IDs als Attribute |
| Hauswartung | To-do-Liste: ein Eintrag je Wartung, mit ihrem nächsten Termin |
| Spannungsfall, Leitungsverlust, Leitung zu dünn je Stromkreis | Diagnose-Sensoren (Planwerte, nur wenn „Elektrik“ weitergegeben wird) |

Hakst du einen Eintrag der **Hauswartung** ab, erfährt DomusVox, dass die Wartung heute erledigt wurde, und berechnet den nächsten Termin. Einträge lassen sich in Home Assistant nicht anlegen, umbenennen oder löschen.

**Jeder Raum** (im Bereich mit dem Namen des Raums)

| Entität | Art |
| --- | --- |
| Offen, Lichter an | Sensoren |
| Lüften | Sensor: Nicht nötig, Jetzt lüften, Lüfter läuft, Lüfter hilft |
| Lüften empfohlen | Binärsensor, an, solange DomusVox jetzt zum Lüften rät |
| Schimmelrisiko | Sensor: Keins, Beobachten, Risiko |

**Jedes Tablet**

| Entität | Art |
| --- | --- |
| Online | Binärsensor (Verbindung) |
| Akku | Sensor in %, wenn das Tablet einen meldet |
| Startansicht | Auswahl: Grundriss, 3D, Liste |
| Neu laden, Zurück zum Start, Aufwecken | Knöpfe |

Die Namen von Räumen, Tablets und Wartungen folgen der Sprache von Home Assistant (Deutsch oder Englisch).

## Datenschutz

Home Assistant bewahrt Werte lange auf. Offene Fenster, Lichter und Lüften verraten, wann jemand zu Hause ist. Wähle deshalb in der Werkbank, was hinausgeht.

## Entwicklung

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check .
pytest
```

Lizenz: Apache-2.0.
