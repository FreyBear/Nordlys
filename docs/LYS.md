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

## Failsafe når motoren dør

sACN og Art-Net fra `--serve` går til en egen prosess, `nordlys-dmx-keeper`, som eier nettverkssokkelen. Motoren sender rammer til den på `127.0.0.1`. Stopper rammene, holder keeperen siste look i 2,5 sekunder og toner så til et dempet varmhvitt arbeidslys (18 %) på 4 sekunder. Strobe tvinges av med en gang strømmen er dømt død (100 ms uten ramme). Pan og tilt fryses, så hodene ikke fortsetter å sveipe. Det blir aldri bråsvart.

`--no-keeper` sender rett fra motoren. Da dør lyset sammen med prosessen.

Keeperen hjelper ikke hvis den også dør, eller hvis lampen aldri fikk en strøm. Sett derfor lampens egen DMX-loss (noen menyer sier «DMX fail», «hold», «blackout» eller «preset»):

- Velg et dempet, statisk scenevalg på lampen når den har et. Varmhvit og lav intensitet passer til arbeidslyset.
- Ikke velg blackout ved signaltap. Det er det bråsvartet failsafe skal unngå.
- «Hold last look» er bare et tillegg. Hvis både motor og keeper dør mens siste ramme var en strobe, kan lampen fortsette å blinke. Keeperen er den som skrur av stroben.
- sACN-mottakere slipper en kilde som har stilnet. Hva lampen gjør da, er lampens innstilling, ikke Nordlys.
- Art-Net har ingen felles oppførsel ved signaltap. Node og lampe bestemmer. Samme råd: dempet scene, ikke svart.

Forhåndsvisningen i skallet følger motoren og forsvinner med den. Nettverkslyset gjør ikke det.

## 3D-planlegger

Show er startsiden. Der står rommet, avspillingen og DJ-knappene. Rigg har lampebibliotek, patch, roller og advarsler. Bibliotek sier fra at musikken ligger på disk til motoren er tilkoblet. Innstillinger har språk og motoradresse.

Rommet tegnes med en gang, også når motoren ikke kjører. Det er demoriggen: scenegulv, fronttruss med wash, par og strobe, moving heads, sider, huslys og røyk. Dra for å se deg rundt, rull for å zoome, og dra med høyre knapp for å panorere. Klikk en lampe og dra pilene, eller skriv meter. Mangler WebGL, står det en tekst i stedet for et tomt felt.

Før motoren har sendt en ramme, er strålene et rolig demobilde uten blink. Med `--output preview` følger farge, dimmer og pan/tilt `preview/0.1`, etter sikkerhetsporten. `--demo` legger den samme riggen i motoren. `--rig fil.mvr` åpner en lagret rigg. MVR lagres fra fanen Rigg når motoren kjører.

Vinduet sier fra hvordan motoren startes når den ikke er tilkoblet.

Noen små Nordlys-profiler i OFL-JSON og GDTF følger med. Hele Open Fixture Library gjør ikke det. En OFL-JSON eller en GDTF kan legges til fra fanen.

## Hva som ikke er med

Pan/tilt-hastighet kan settes per lampe, men har ingen standardverdi ennå. At Blender eller et annet helt program åpner MVR-fila, er ikke kjørt. `pymvr` leser den.
