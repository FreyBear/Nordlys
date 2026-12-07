# Kravspesifikasjon (SPEC)

Sist oppdatert: 3. desember 2026. Status: **utkast v0.1**, basert på samtalen med Ingve og to forundersøkelser (se "Kilder").

Konvensjon: **MÅ** = krav, **BØR** = sterkt ønske, **KAN** = valgfritt/senere. `[?]` = ubekreftet eller åpent. Tall merket **(mål, skal måles)** er ønsker, ikke målte verdier.

## 0. Formål og avgrensning

Et selvstendig program for smart DMX-lysstyring der en egen, adaptiv musikkspiller mater en lysregissør med forhåndsanalysert musikkinformasjon. Brukes til fest/DJ-situasjoner og undervisning (Ingve underviser i elektro/automatisering; forhåndsvisning uten tilkoblede lamper er verdifullt).

Utenfor omfang (nå): streaming-tjenester som kilde (Spotify dropped, se DECISIONS), laser/gobo/video-styring, full lysbordfunksjonalitet som i et profesjonelt lysbord.

### 0.1 Bakgrunn fra undersøkelsene
- Ingen eksisterende løsning dekker alt: egen spiller med arkiv, analyse fremover i tid, neste-låt-forslag, automiks og et utstyrsuavhengig regissørlag. Nærmeste åpne prosjekt er AmadeusDMX (MIT, startet okt. 2026, beta), men det følger bare eksterne DJ-programmer og er ungt; brukes som idébank, ikke grunnmur.
- Hull ingen fyller: automatisk rolle/gruppe-tildeling med tilbakemelding på riggens kvalitet for effekter; en standard hendelsestidslinje mellom spiller og lys ("drop om N takter"); fraseriktig automiks i åpen kildekode.
- Det eneste programmet som kombinerer fraseriktig automiks og lys i ett økosystem er lukket (djay Pro 6 / SoundSwitch o.l.).

## 1. Modul 1: 3D-lysplanlegger

### 1.1 Plassering
- M1.1 MÅ la brukeren plassere lamper i et 3D-rom (scene, klasserom, sal) enkelt og standardisert: dra og slipp, numerisk XYZ, rotasjon, siktepunkt for moving heads.
- M1.2 MÅ la hver lampe ha DMX-univers, startadresse og lampetype (modus) fra et bibliotek. Programmet MÅ varsle om adresseoverlapp og adresser utenfor universet (512 kanaler).
- M1.3 BØR støtte grupper, truss/rigger som hengepunkter og kopiering/array av lamper.
- M1.4 MÅ ha enkelt romoppsett (mål og noen få primitive former). Import av romgeometri er KAN.

### 1.2 Automatiske roller
- M1.5 MÅ foreslå rolle per lampe automatisk ut fra posisjon og evner: `front`, `back`, `side`, `effect`, `wash`, `audience`, `floor` (liste utvides). Brukeren MÅ kunne overstyre.
- M1.6 Rolletildelingen MÅ være deterministisk og forklarbar ("satt til front fordi z > …, retning mot scenen").

### 1.3 Tilbakemelding på rigg
Programmet MÅ gi lesbare advarsler/forslag, minst:
- **Symmetri:** f.eks. "alle fargelampene står på venstre side, så symmetriske effekter blir svake".
- **Dekning:** områder uten lys; publikum/scene uten front.
- **Frontlys:** "ingen frontlys, så publikum ser ikke artisten".
- **Manglende evner:** f.eks. "legg til en strobe for å få full effekt av drops"; ingen bevegelige lamper for sweeps.
- **Overlapp:** "to moving heads peker mot samme punkt"; overlappende DMX-adresser.
- **Sikkerhet:** lamper som peker mot publikums øyehøyde der det er relevant `[?]` (regelverk ikke undersøkt).
Hver tilbakemelding BØR ha alvorlighet (info/advarsel/feil) og en foreslått handling. Poengsum for rigg er KAN.

### 1.4 Forhåndsvisning
- M1.7 MÅ ha 3D-forhåndsvisning av lysshowet uten koblede lamper (simulert stråle/farge/intensitet), drevet av samme DMX-data som sendes ut. Under live avspilling MÅ 3D-visningen kunne slås av, dokkes i hovedvinduet eller åpnes i et eget vindu (f.eks. på sekundærskjerm eller projektor), jf. ADR-036.
- M1.8 BØR kunne kjøre forhåndsvisning mot en testlåt/analysert låt uten lydutgang til lamper.

### 1.5 Formater og bibliotek
- M1.9 MÅ importere og eksportere rigg i **MVR** (via `pymvr`). Lampeprofiler leses som **GDTF** (`pygdtf`).
- M1.10 MÅ kunne bruke **Open Fixture Library** (OFL) som lampebibliotek, med lokal offline-kopi pakket med programmet `[?]` (lisens for pakking av OFL-data må sjekkes).
- M1.11 KAN støtte MVR-xchange og GDTF Share senere.

### 1.6 Live simulator
- M1.12 MÅ la 3D-planleggeren fungere som en live lyssimulator. Stråler, farger, bevegelse og strobe MÅ rendres fra nøyaktig samme DMX-utgang som sendes til lampene, slik at hele show kan prøvekjøres med musikk uten fysisk utstyr, også i undervisning.

## 2. Modul 2: Lampeabstraksjon

- M2.1 Regissøren MÅ aldri snakke om kanaler, bare om **evner (capabilities)**: `intensity`, `color` (RGB, RGBW, fargehjul, CMY), `position` (pan/tilt), `beam` (zoom, fokus, gobo er utenfor omfang nå), `strobe/shutter`, `pixels` (segmenter/piksler).
- M2.2 Hver lampe har en **klasse** (f.eks. par, wash, moving head, strobe, bar, pixel-bar), **rolle**, **posisjon** og **gruppe(r)**.
- M2.3 **Fallbacks:** manglende evne MÅ gi en graciøs erstatning, f.eks. fargehjul ⇒ nærmeste hjulfarge; dimmer-only ⇒ intensitet i stedet for farge; strobe mangler ⇒ rask intensitetsblink innenfor grensene; pan/tilt mangler ⇒ ingen bevegelse (ikke feil).
- M2.4 **Sikkerhetsgrenser** (konfigurerbare per lampe/rolle/rigg, håndheves i DMX-laget, ikke bare i scenene):
  - maks intensitet (globalt og per lampe),
  - pan/tilt-grenser og forbudte soner (f.eks. ikke mot publikums øyehøyde),
  - **strobe-frekvensgrense** av hensyn til fotosensitiv epilepsi. Standard maks er **10 blink i sekundet**. Innstillingen kan senkes, og **3 Hz** er verdien for et følsomt publikum. Grensen kan ikke settes over 10. Den gjelder alle veier til strobe (scener, blitz-knapp, fallback-blink). Se ADR-025. Juridiske krav ut over denne produktinnstillingen er fortsatt `[?]`,
  - maks pan/tilt-hastighet og slew-rate for dimmere (skåner lamper og øyne).
- M2.5 Alle DJ-knapper MÅ passere gjennom sikkerhetslaget.
- M2.6 Lampeprofiler MÅ valideres ved import; ukjente kanaltyper ignoreres med advarsel. Hver ny lampe BØR testes manuelt (dårlige profiler gir feil oppførsel).

## 3. Modul 3: Musikkbibliotek og analyse

- M3.1 MÅ indeksere et eget lokalt arkiv (mapper, vanlige lydformater). Kilden er brukerens lovlig anskaffede filer. Lydfiler kopieres ikke inn i repoet eller dataene; kun analysen lagres.
- M3.2 **Offline analyse med framtidsblikk** per låt, minst:
  - BPM og tempokurve, beats, **downbeats**, takter (bars),
  - **fraser** (typisk 4/8/16 takter) og **seksjoner** (intro, vers, refreng, break, build-up, drop, breakdown, outro),
  - **build-up / drop / breakdown** detektert med **egen energilogikk** (ingen ferdig modell gjenkjenner "drop"),
  - **energikurve** over tid og i frekvensbånd (lav/mid/høy),
  - **toneart** og **Camelot**-kode,
  - **stems** via Demucs (trommer/bass/vokal/annet) for presisjon og vokal-/trommeinfo,
  - intro/outro-punkter egnet for miksing.
- M3.3 Analyse lagres **per fil**. Primærnøkkelen er SHA-256 av filbytene (tagger inngår). ISRC lagres og indekseres når taggen finnes, men erstatter ikke hashen: samme ISRC med annen hash (ny master, annet klipp) er en egen rad. Analyseversjon lagres slik at låter kan omanalyseres når algoritmen endres. Se ADR-017.
- M3.4 MÅ støtte **batch-analyse** av store arkiv (titusener av filer): gjenopptakbar, parallell, kjørbar i bakgrunnen og i Docker uten lyd/skjerm. Kjøretid er `[?]` (tidligere anslag: sekunder per låt med GPU; ikke målt).
- M3.5 Manuell korrigering BØR være mulig i tekniker-modus (flytte beatgrid, markere drop).
- M3.6 Metadata (tittel, artist, sjanger, år) leses fra filtagger; ekstern berikelse (MusicBrainz, Last.fm m.fl.) er KAN og kun valgfri og offline-fallback MÅ finnes.
- M3.7 Lisenshensyn: bruk modeller/biblioteker med tillatende lisens; unngå ikke-kommersielle modeller (se ARCHITECTURE, lisenser).

## 4. Modul 4: Adaptiv spiller

- M4.1 MÅ ha **egen lydmotor** (ikke Mixxx), med lav latens og to eller flere dekk samtidig for overganger.
- M4.2 **Ingen fast spilleliste.** Spilleren velger neste låt underveis og tilpasser seg endringer. En kort planlagt "kø" (neste 1–2 låter) vises, men kan endres når som helst.
- M4.3 **Overganger** (planlagt fra analysen, fraseriktig):
  - beatmatchet crossfade,
  - EQ-/bass-swap,
  - echo-out,
  - cut on drop.
  Tempojustering via time-stretch (Rubber Band) innenfor et konfigurerbart maks-avvik.
- M4.4 **"Gå videre nå":** DJ-en kan be om å gli over før låta er ferdig. Overgangsplanleggeren MÅ finne **beste neste mulighet** (fraseskifte, før refreng, break) og planlegge overgangen derfra, og vise hvor lenge det er til.
- M4.5 **Valg av neste låt, fire nivåer:**
  1. **Trygg (Safe):** lik BPM, passende toneart (Camelot), lik energi.
  2. **Styrt (Steered):** DJ velger retning ("mer energi", "roligere", sjanger).
  3. **Utforskende (Exploratory):** litt overraskende valg, men musikalsk overgang.
  4. **Manuell (Manual):** DJ velger låt; spilleren tar bare overgangen.
- M4.6 Spilleren MÅ publisere hendelser til tidslinjen (modul 5), også for **neste** låt og under overganger.
- M4.7 MÅ støtte to arbeidsmoduser i DJ-grensesnittet (ADR-036): **Autopilot** (motoren håndterer valg av neste låt, overganger og lys automatisk) og **Manuell DJ-modus** (to klassiske dekk med jogghjul, tempofader, 3-bånds EQ-mikser, crossfader, parallelle bølgeformer og hot cues fra analysen). BØR også ha enkel kø- og prelyttvisning.
- M4.8 Støttet kilde er egne filer. **Valgfri senere modus:** Spotify/loopback med live-analyse (uten framtidsblikk). Spotifys Audio Analysis er stengt for nye apper siden 27. nov. 2024.

## 5. Modul 5: Hendelsestidslinje (kjernen)

- M5.1 Spilleren publiserer **framtidshendelser** på en intern buss, og til eksterne via **OSC** og **WebSocket**.
- M5.2 Hendelsestyper (minimum): `beat`, `bar`, `phrase`, `section_change`, `buildup_start`, `drop_in` (N takter), `breakdown`, `transition_in` (N sekunder + type), `energy` (nåværende + forventet), `track_change`, `tempo_change`, `state` (play/pause).
- M5.3 Hver hendelse har tidsstempel på spillerens klokke og et **horisont**-felt (hvor langt frem planen gjelder). Se utkast til skjema i ARCHITECTURE.md.
- M5.4 Planen MÅ kunne revideres (f.eks. ved "gå videre nå"); hendelser kan da **trekkes tilbake/erstattes** med versjonsnummer.
- M5.5 Én felles klokke for lyd og lys (ingen drift). Latensmål er under pkt. 10.
- M5.6 Skjemaet BØR dokumenteres slik at andre verktøy kan lytte (åpen standard-kandidat; det finnes ingen eksisterende standard for "drop om N takter" ifølge kartleggingen).

## 6. Modul 6: Lysregissør

- M6.1 **Parametrisk scenebibliotek:** en scene = palett × bevegelse × intensitetsmønster × hendelsesreaksjoner. Scener er data (ikke kode) og skrevet mot evner/roller, ikke konkrete lamper.
- M6.2 **Hendelsesdrevet:** reagerer på beat/takt/fraser; **bytter scene på fraseskifter**.
- M6.3 **Planlegger frem mot drops:** build-up trapper opp, evt. blackout rett før drop, smell på drop.
- M6.4 **Låtovergang = lysovergang:** under overganger mikses/blendes scener i stedet for brudd; kan bruke neste låts energi/palett.
- M6.5 **Antigjentakelsesminne:** unngår samme scene/palett for ofte; vekter etter energi og sjanger.
- M6.6 **Fallbacks:** bruker modul 2; riggen uten moving heads gir fortsatt et godt show.
- M6.7 MÅ ha minst ~10 scener ved første brukbare versjon (se ROADMAP fase 3).
- M6.8 Regelbasert regissør først. Bruk av språkmodell (slik AmadeusDMX tilbyr) er `[?]` og ikke planlagt; programmet MÅ virke uten nettverk.
- M6.9 Regissøren MÅ respektere DJ-overstyringer (modul 7) med klar prioritet: sikkerhet > black/hold > DJ-knapper > regissør.

## 7. Modul 7: DJ-kontroller

Valgt liste (12 funksjoner; beslutning 2. des. 2026):

| # | Kontroll | Type | Oppførsel |
|---|----------|------|-----------|
| 1 | Master fade | fader | Én fader for total lysstyrke (erstatter fade up/down-knapper) |
| 2 | Instant black | knapp (momentary) | Umiddelbar blackout mens den holdes; tydelig merking. Slippes ved slipp og hvis klienten kobles fra (ADR-028) |
| 3 | Punch | flash (kun mens holdt) | Kort kraftig fullt utslag; kan aldri bli stående på |
| 4 | Blitz/strobe | flash (kun mens holdt) | Strobe innenfor sikkerhetsgrensen; kan aldri bli stående på |
| 5 | Energi | fader (eller +/−) | Ber regissøren om mer/roligere, styrer ikke direkte |
| 6 | Hold/frys | knapp | Låser nåværende scene til slipp |
| 7 | Neste scene | knapp | Ber om annen look med samme energi |
| 8 | Build-up | hold og slipp | Lyset bygger mens holdt og smeller ved slipp (manuell "drop") |
| 9 | Tap tempo / resync | knapp | Retter beat om det kommer i utakt (live-musikk, mikrofon) |
| 10 | Fargevalg | knapper | Noen faste farger/paletter (bursdag, sponsor, tema) |
| 11 | Røyk | knapp | Kun hvis riggen har røykmaskin; tidsbegrenset |
| 12 | Husly/publikumslys | knapp | Nøytralt, fullt lys på salen (taler, premier, slutt) |

- M7.1 Tilgjengelig via (a) skjerm-UI, (b) **web-side for nettbrett/mobil** på lokalt nett, (c) **MIDI-kontroller** (kartlegging konfigurerbar).
- M7.2 Det vanlige UI-et eksponerer **svært få innstillinger**. Avansert oppsett ligger i **tekniker-modus bak passord**.
- M7.3 Tilbakemelding (LED/visning) for tilstander som black, hold og husly.
- M7.4 Røyk MÅ ha maks-varighet og nedkjøling (sikkerhet).
- M7.5 Web-remoten MÅ ha enkel autentisering (PIN) fordi den kan styre lys på lokalt nett `[?]` (detaljer åpne).

## 8. Modul 8: DMX-utgang

- M8.1 MÅ støtte **sACN (E1.31)** og **Art-Net** over nettverk først; flere univers; konfigurerbar bildefrekvens (mål ca. 40 Hz, `[?]` skal avgjøres).
- M8.2 USB-DMX (Enttec Open DMX/DMX USB Pro e.l., via `pyftdi`) er **senere**; krever ulike drivere per OS.
- M8.3 Utgangen eier siste ord: begrensning av intensitet, strobe, pan/tilt (modul 2).
- M8.4 Rolig "failsafe": ved krasj/stopp av motoren MÅ lysene holde siste look et par sekunder og så tone til et dempet, statisk arbeidslys. Aldri bråsvart, og aldri en strobe eller bevegelse som blir stående. Standard er 2,5 s hold, 4 s fade og 18 % varmhvit (ADR-029). Tidene og nivået kan settes. Det MÅ virke selv om motorprosessen er død. Lampens egen DMX-loss-innstilling er et tillegg, ikke erstatningen.
- M8.5 En virtuell utgang MÅ mate 3D-forhåndsvisningen.

## 9. Overordnede ikke-funksjonelle krav

| Krav | Beskrivelse |
|------|-------------|
| Én pakke | Ett installerbart program: `.msi/.exe` (Windows), `.dmg` (macOS), `.AppImage/.deb` (Linux). Motor og UI starter/stopper sammen; brukeren ser ikke at motoren finnes. |
| Flerplattform | Windows, macOS, Linux. Utvikles på Linux; CI bygger og tester alle tre. Test manuelt på ett av Windows/Linux. |
| Offline | Alt MÅ virke uten internett etter installasjon (inkl. lampebibliotek). |
| GPU valgfri | NVIDIA CUDA (Windows/Linux) og Apple MPS (M1+). Uten GPU går analysen tregere, men virker. |
| Størrelse | Installasjon kan bli stor pga. PyTorch (anslag 1–3 GB, `[?]` ikke målt). |
| Robusthet | Motorkrasj skal ikke gi uforutsigbart lys (se M8.4). |
| Språk i UI | Engelsk som standard, norsk bokmål i innstillingene (ADR-033). |
| Personvern | Ingen telemetri uten samtykke. |

## 10. Ytelsesmål (alle **mål, skal måles**)

Tallene i tabellen er mål, ikke en garanti. Fase 2 har målt programvarestien og en klokket null-enhet. Resultatene står i [LATENS.md](LATENS.md). Lyd-til-lys via DMX og lydutgang mot et fysisk lydkort er ikke målt.
- Lyd-til-lys-latens (hendelse til DMX ut): mål < 30 ms `[skal måles]`.
- Lydutgang-latens: mål < 20–30 ms `[skal måles, avhenger av OS/driver]`.
- DMX-bildefrekvens: mål 40 Hz `[skal måles]`.
- Beat-timing-feil mot analysert grid: mål < 10 ms (til sammenligning oppgir AmadeusDMX p95 10 ms fra playhead for Mixxx; ikke vår måling).
- Analysehastighet: mål "dager, ikke måneder" for 100 000 låter `[skal måles]`.

## 11. Juridisk og lisens

- Arkivet MÅ være lovlig anskaffet. Lagre analysedata, ikke lydfiler.
- Spotifys vilkår forbyr analyse av strømmet lyd og videresalg av API-data; derfor ikke brukt.
- Programmets egen lisens er **GPL-3.0-or-later** (se README og ADR-012 i DECISIONS).
- Rubber Band (GPL) er forenlig med programlisensen og kan følge med.

## 12. Åpne spørsmål

1. **Latensmål:** programvarestien er målt i fase 2 ([LATENS.md](LATENS.md)). Fysisk lydkort og DMX gjenstår (pkt. 10).
2. Maks strobe er besluttet som produktinnstilling: 10 Hz standard, 3 Hz for følsomt publikum (ADR-025). Juridiske krav ut over det er `[?]`.
3. Hvilke lamper og DMX-grensesnitt har Ingve (ikke avklart i samtalen)?
4. Kun privat/undervisning, eller salg senere?
5. Hvilke sjangre spilles mest (påvirker scener og analyse)?
6. Hvor stort er arkivet og i hvilket format?
7. GPU: har Ingves utviklingsmaskin NVIDIA? (spørsmålet ble stilt, ikke besvart.)
8. UI-språk er besluttet: engelsk som standard, norsk bokmål via innstillingene (ADR-033).
9. OFL-repoets LICENSE er MIT (sjekket 2026-12-03, ADR-027). Korpuset er ikke pakket med. Noen små egenproduserte OFL-JSON- og GDTF-profiler følger med (ADR-032). Om hele korpuset skal pakkes med, er fortsatt åpent.
10. Web-remoten bruker PIN og er av til PIN er satt (ADR-028). Engangstoken for localhost-API-et er fortsatt `[?]`.
11. Failsafe er besluttet (ADR-029): hold 2,5 s, fade 4 s, 18 % varmhvit, egen keeper-prosess. Hvilken DMX-loss-scene den enkelte lampen har, er fortsatt avhengig av lampen.
12. Spesifikke åpne punkter i kartleggingen merket `?` (f.eks. MVR-støtte i QLC+, enkelte funksjoner i lukkede programmer) er ikke bekreftet.
13. Hva er "sjangertilpasning" i detalj: skal regissøren velge palett/stil per sjanger?

## Kilder

- Forundersøkelse 1: *Smart DMX-lysshow: beste løsning* (cursor.com/canvas/…/07677315-ccdd-4ab2-8d10-1bdc5174b3e9), sjekket 2. des. 2026.
- Forundersøkelse 2: *Kart: funksjoner, hull og bindevev for lys + musikk* (cursor.com/canvas/…/14e78ae9-d4a8-4f41-a2a1-c8283d961eef), sjekket 2. des. 2026. Felt merket `?` i kartet er ikke bekreftet.
- Samtale med Ingve 2. des. 2026.
