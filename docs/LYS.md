# Lys, patch og DJ-knapper

Fase 3 kjører et lysshow fra tidslinjen. Standard er forhåndsvisning, ikke ekte lamper. sACN og Art-Net sender ikke noe før du ber om det, og da til `127.0.0.1` med mindre du oppgir en annen adresse.

## Starte et demoshow

Med miljøet aktivt, fra rotkatalogen:

```bash
python -m nordlys_engine --serve --demo --backend null --output preview
```

`--demo` analyserer en syntetisk WAV og laster den. `--output preview` legger DMX-rammene på WebSocket som `preview/0.1`, etter sikkerhetsporten. I `app/`:

```bash
npm run dev
```

Skallet har transport, tidslinje og de tolv DJ-kontrollene.

Vil du ha nettbrett-siden, legg på en PIN. Den binder `127.0.0.1` til du sier noe annet:

```bash
python -m nordlys_engine --serve --demo --backend null --output preview --remote-pin 4242
```

Siden er `http://127.0.0.1:8770`. `--remote-host 0.0.0.0` åpner den på det lokale nettet. Motorens vanlige API blir på `127.0.0.1`.

## Utgang

| `--output` | Hva som skjer |
|---|---|
| `null` | Rammene kastes. Dette er standard. |
| `preview` | Bare forhåndsvisning. |
| `sacn` | E1.31 via biblioteket `sacn`, unicast til `--sacn-destination` (standard `127.0.0.1`). `--sacn-multicast` skrur på multicast. |
| `artnet` | Art-Net via `stupidartnet`, til `--artnet-host` (standard `127.0.0.1`). Univers 1–256. |

Forhåndsvisningen følger med også når utgangen er sACN eller Art-Net. Samme bytes går til begge, etter at strobe, intensitet og pan/tilt er begrenset.

## Strobe

Standard tak er 10 blink i sekundet. I UI-et kan du velge 3 Hz for et følsomt publikum. Grensen kan ikke settes høyere enn 10. Den gjelder scener, blitz-knappen og lamper som bare kan blinke med dimmeren.

## Patch

Uten `--patch` bruker `--demo` en liten innebygd rigg (RGB, moving heads, dimmer, røyk). En lagret patch er en SQLite-fil, `patch.sqlite`, med univers, startadresse, lampetype og rolle. Den leses med `--patch`.

Lamper kan leses fra Open Fixture Library-JSON og fra GDTF. OFL-korpuset følger ikke med. Ukjente kanaltyper hoppes over og nevnes som advarsel.

## DJ-kontrollene

Samme kommandoer fra skallet, web-remoten og MIDI:

master fade, blackout, punch, blitz, energi, hold, neste scene, build-up, tap tempo, fargevalg, røyk, huslys.

Blackout, punch, blitz og build-up virker bare mens de holdes. Mister forbindelsen, slippes de. Hold og huslys blir stående til de slås av. Røyk har maks-tid og nedkjøling (startverdier 5 sekunder og 20 sekunder).

Et enkelt MIDI-kart ligger i motoren (noter 36–49 og CC 1–3). Å åpne en fysisk port krever ekstra `midi` (`python-rtmidi`) og er ikke med i CI.

## Hva som ikke er med

3D-rom, MVR og simulator med stråler er fase 5. Failsafe når motoren krasjer, er ikke valgt. Pan/tilt-hastighet kan settes per lampe, men har ingen standardverdi ennå.
