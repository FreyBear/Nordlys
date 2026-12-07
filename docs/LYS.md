# Lys, patch og DJ-knapper

Fase 3 kjører et lysshow fra tidslinjen. Standard er forhåndsvisning, ikke ekte lamper. sACN og Art-Net sender ikke noe før du ber om det, og da til `127.0.0.1` med mindre du oppgir en annen adresse.

## Starte et demoshow

Med miljøet aktivt, fra rotkatalogen:

```bash
python -m nordlys_engine --serve --demo --backend null --output preview
```

`--demo` analyserer en syntetisk WAV og laster den. Med `--play "<fil-eller-mappe>"` (og ekstra `audio` / `miniaudio`) kan du i stedet spille dine egne MP3/FLAC/WAV/OGG-filer med ekte stereo lyd i høyttalerne og lys i takt. `--output preview` legger DMX-rammene på WebSocket som `preview/0.1`, etter sikkerhetsporten, og laster automatisk demoriggen hvis verken `--rig` eller `--patch` er oppgitt. I `app/`:

```bash
npm run dev
```

Skallet er en DJ-konsoll med bryter mellom **Autopilot** og **Manuell DJ**, avtakbar 3D-visning (`Av` / `Dokket` / `Eget vindu ↗`), og de tolv DJ-lyskontrollene (Røyk skjules automatisk hvis riggen mangler røykmaskin).

## Sesjonslogg og bokmerker under testing

`--serve` skriver automatisk en kortfattet Markdown-sesjonslogg (`session-ÅÅÅÅ-MM-DD_TTMMSS.md`) i lokal `logs/`-mappe (utenfor git), med låtanalyse (BPM, toneart, funnede drops), fraser, scenebytter med årsak, DJ-knapper og feil – uten 40 Hz DMX-støy. Trykk **Mark / Merk** (eller hurtigtast `M`) i statuslinja for å sette et tidsstemplet bokmerke med valgfri kommentar rett inn i loggen. Bruk `--log-file <sti>` for egen fil eller `--no-log` for å slå av logging.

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

Lamper kan leses fra Open Fixture Library-JSON og fra GDTF, inkludert 16-bit `pan_fine`/`tilt_fine` (ADR-037). OFL-korpuset følger ikke med. Ukjente kanaltyper hoppes over og nevnes som advarsel.

## Scener og roller

Regissøren har 12 automatiske scener pluss build-up, drop-smell og blackout, og kompilerer lagvis per rolle (`front`, `wash`/`floor`, `side`/`back`, `effect`, `strobe`/`blinder`, `audience`) med romlig venstre/høyre-symmetri og seks bevegelsesfigurer for moving heads (`still`, `sweep`, `figure8`, `circle`, `fan`, `tilt_wave`). Se ADR-037.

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

## 3D-planlegger og dansegulv

Show (DJ-konsollen) er startsiden, med bryter mellom **Autopilot** og **Manuell DJ** og kompakt 12-kontrolls lyslinje. 3D-visningen er av som standard under live DJ-ing, men kan dokkes inn (`Dokket`) eller åpnes i et eget vindu (`Eget vindu ↗` / `?window=stage`) for planlegging eller sekundærskjerm/projektor (ADR-036). Rigg-fanen har alltid hele 3D-planleggeren med lampebibliotek, patch, roller, advarsler og ett-klikks **Plasser automatisk**.

3D-rommet viser et fritt, mørkt **dansegulv** og et **DJ-bord** uten påtvungne stativer eller trosser. Lysstrålene tegnes med volumetriske shadere, myke lysflekker på gulvet, glødende linser og røyktåke når røykmaskinen er aktiv. Når du drar en lampe i 3D, orienteres den automatisk (lamper nær gulvet blir stående gulv-uplights pekende oppover; høye lamper vinkles inn mot dansegulvet), og du kan overstyre rotasjon manuelt under *Flere valg*. Mangler WebGL, vises en tekst i stedet for et tomt felt.

Før motoren har sendt en ramme, er strålene et rolig demobilde uten blink. Med `--output preview` følger farge, dimmer, røyk og pan/tilt `preview/0.1`, etter sikkerhetsporten. `--rig fil.mvr` åpner et lagret oppsett. Oppsett (`.mvr`) åpnes og lagres fra Rigg-fanen når motoren kjører.

Vinduet sier fra hvordan motoren startes når den ikke er tilkoblet.

Noen små Nordlys-profiler i OFL-JSON og GDTF følger med. Hele Open Fixture Library gjør ikke det. En OFL-JSON eller en GDTF kan legges til fra fanen.

## Hva som ikke er med

Pan/tilt-hastighet kan settes per lampe, men har ingen standardverdi ennå. At Blender eller et annet helt program åpner MVR-fila, er ikke kjørt. `pymvr` leser den.
