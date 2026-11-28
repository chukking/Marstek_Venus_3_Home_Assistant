# Marstek Venus 3 – Home Assistant Integration

Custom Integration (HACS-kompatibel) für Marstek-Batteriespeicher der Venus-Serie
(z. B. Venus E 3.0, Venus C/D/E, Venus A/D, Venus E mini), basierend auf der offiziellen
**Marstek Device Local API (Rev 3.1.2)** – JSON-RPC über UDP, komplett lokal ohne Cloud.

## Voraussetzungen

1. Gerät ist mit dem gleichen Netzwerk wie Home Assistant verbunden (LAN/WLAN).
2. **Local API in der Marstek-App aktivieren** (Einstellungen am Gerät) und den UDP-Port
   notieren (Standard: **30000**, empfohlen 49152–65535).
3. Feste IP-Adresse für das Gerät empfohlen (Doku, Kap. 2.2.2).

Hinweis der Doku: Je nach Modell werden nur Teile der API unterstützt (Kap. 4):
Venus C/E: Marstek, WiFi, BLE, Battery, ES, EM, SYS (FW ≥ 150) · Venus A/D zusätzlich PV ·
Venus E mini ohne SYS. Das Aktivieren der Local API kann einzelne eingebaute Funktionen
des Geräts deaktivieren.

## Installation

### Über HACS

1. HACS → Integrations → drei Punkte → **Custom repositories**
2. `https://github.com/chukking/Marstek_Venus_3_Home_Assistant` als **Integration** hinzufügen
3. „Marstek Venus" installieren und Home Assistant neu starten

### Manuell

`custom_components/marstek_venus/` in das `custom_components`-Verzeichnis der
Home-Assistant-Konfiguration kopieren und neu starten.

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → „Marstek Venus"**

- **Suchen**: sendet den dokumentierten UDP-Broadcast
  `{"id":0,"method":"Marstek.GetDevice","params":{"ble_mac":"0"}}` und listet alle
  gefundenen Geräte.
- **Manuell**: Host/IP und UDP-Port eingeben; die Verbindung wird per
  `Marstek.GetDevice` geprüft.

Danach stehen unter **Optionen** Aktualisierungsintervall (Standard 30 s) und
Antwort-Timeout (Standard 5 s) zur Verfügung.

## Entitäten

Alle Statusdaten werden zyklisch per Polling abgefragt (Bat/ES/EM/Wifi, Kap. 3):

| Entität | Quelle | Einheit |
| --- | --- | --- |
| Ladezustand (SOC) | `Bat.GetStatus.soc` | % |
| Batterieleistung / PV-Leistung / Netzleistung / Off-Grid-Leistung | `ES.GetStatus` | W |
| Batterietemperatur, Rest-/Nennkapazität | `Bat.GetStatus` | °C, Wh |
| PV-/Netz-/Verbrauchs-Gesamtenergie | `ES.GetStatus` (Umrechnung 0.01 kWh / Wh → kWh) | kWh |
| Zählerleistung Phase A/B/C, gesamt | `EM.GetStatus` | W |
| Zähler Bezugs-/Einspeiseenergie | `EM.GetStatus` (0.1 Wh → kWh) | kWh |
| WLAN-Signalstärke | `Wifi.GetStatus.rssi` | dBm |
| Betriebsmodus | `ES.GetMode.mode` | Auto/AI/Manual/Passive/UPS |
| Binary: Lädt / Entlädt / CT verbunden | `Bat.charg_flag`, `Bat.dischrg_flag`, `EM.ct_state` | – |
| Select: Betriebsmodus | `ES.SetMode` | – |
| Number: Passiv-Sollleistung / Passiv-Dauer / DOD | `ES.SetMode.passive_cfg`, `DOD.SET` (30–88) | W, s, % |

## Dienste

### `marstek_venus.set_passive_mode`

Passive-Modus mit fester Leistung (Doku 3.6.2, `passive_cfg`):

```yaml
action: marstek_venus.set_passive_mode
data:
  power: -800   # negativ = laden mit 800 W
  duration: 300 # Countdown in Sekunden (cd_time)
target:
  device_id: <device_id_der_batterie>
```

Konvention: **positiv = entladen/einspeisen, negativ = laden.**

### `marstek_venus.set_manual_schedule`

Manuellen Zeitraum setzen (Doku 3.6.2, `manual_cfg`):

```yaml
action: marstek_venus.set_manual_schedule
data:
  time_num: 1
  start_time: "08:30"
  end_time: "20:30"
  week_set: 127   # 1=Mo … 127=alle Tage
  power: 100
  enable: true
target:
  device_id: <device_id_der_batterie>
```

## Beispiel-Automation (günstige Stromstunden laden)

```yaml
automation:
  - alias: "Venus laden bei günstigem Strom"
    trigger:
      - platform: time
        at: "02:00:00"
    action:
      - action: marstek_venus.set_passive_mode
        data:
          power: -2000
          duration: 7200
        target:
          device_id: <device_id_der_batterie>
```

## Fehlerbehebung

**„Zeitüberschreitung bei …“ / Einrichtungsfehler wird erneut versucht:**

1. Local API in der **Marstek-App aktivieren** und UDP-Port prüfen (Standard 30000) —
   in den Optionen der Integration ggf. das Zeitlimit erhöhen (z. B. 10 s).
2. Home Assistant und Gerät müssen im **gleichen Netzwerk** sein; die Firewall des
   HA-Hosts muss **UDP-Antworten vom Gerät** erlaubassen (bei Docker: Port 30000
   nicht von einem anderen Dienst belegen, sonst bindet die Integration einen
   ephemeralen Port).
3. Feste IP für das Gerät einstellen (Doku §2.2.2) und in der Integration eintragen.
4. Einzelne Abfragen (`Bat`/`EM`/…) können je nach Modell/Firmware nicht unterstützt
   sein (Doku Kap. 4) — die Integration versucht dann maximal 3× pro Abfrage und
   meldet nur einen Fehler, wenn **gar keine** Komponente antwortet. Betroffene
   Sensoren bleiben „unbekannt“, SOC/CT haben Fallbacks über `ES.GetStatus`/`ES.GetMode`.

Debug-Logging aktivieren:

```yaml
logger:
  logs:
    custom_components.marstek_venus: debug
```

## Entwicklung

Der UDP-Client (`custom_components/marstek_venus/api.py`) ist bewusst ohne
Home-Assistant-Import gehalten und lässt sich isoliert testen:

```bash
python3 tests/test_api.py
```

## Haftungsausschluss

Die Local API wird von Marstek „as is" und nur für die lokale Nutzung bereitgestellt
(siehe Doku, Kap. I). Nutzung auf eigene Verantwortung.
