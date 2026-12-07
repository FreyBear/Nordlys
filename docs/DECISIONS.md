# Beslutningslogg (ADR)

Format: kontekst, beslutning, begrunnelse, konsekvenser. Nye beslutninger legges til nederst med neste nummer. ADR-001 til ADR-011 er tatt **2. desember 2026** sammen med Ingve (status: akseptert, med mindre annet er sagt).

## ADR-001: Spotify droppes; eget musikkarkiv
- **Kontekst:** Ønske om BPM, drops og stemning fra Spotify.
- **Beslutning:** Bruke eget arkiv med lokale filer og egen analyse.
- **Begrunnelse:** Spotify stengte Audio Analysis/Audio Features for nye apper 27. november 2024; vilkårene forbyr videresalg/deling av data og analyse av strømmet lyd. Eget arkiv gir framtidsblikk, eierskap og ingen API som kan stenges.
- **Konsekvenser:** Mister Spotifys katalog/streaming. Arkivet må være lovlig anskaffet. Spotify/loopback kan bli en valgfri, senere modus uten forhåndsanalyse.

## ADR-002: Egen spiller i stedet for Mixxx
- **Beslutning:** Egen lydmotor i Python-engine.
- **Begrunnelse:** Krav om én pakke og ett program; full kontroll over overganger på fraseskifter; Mixxx har bare enkel AutoDJ-crossfade, ikke OSC/Link i stabil versjon, og er GPL og et eget vindu.
- **Konsekvenser:** Mer arbeid (lydmotor er tyngste delen). Mixxx kan likevel brukes til tidlig eksperimentering.

## ADR-003: BlenderDMX og Mixxx droppes som komponenter
- **Begrunnelse:** Begge er store, egne programmer (Blender-tillegg/eget vindu) og passer dårlig i én pakke med låst UI. 3D-visning lages i Three.js; rigg lagres som MVR slik at Blender/andre kan åpne den ved behov.

## ADR-004: Tauri-skall + Python-engine som sidecar
- **Begrunnelse:** Tauri er lite og raskt; web-UI gir Three.js; Python gir tilgang til analyse-økosystemet (PyTorch, librosa). Sidecar startes/stoppes av shell, slik at brukeren ser ett program. Kommunikasjon via WebSocket/JSON.
- **Alternativ:** Electron (akseptabelt, større).
- **Konsekvenser:** Stor pakke pga. PyTorch (1–3 GB, ikke målt).

## ADR-005: Nettverks-DMX først (sACN/Art-Net)
- **Begrunnelse:** Virker likt på alle OS; USB-DMX krever ulike drivere. USB (pyftdi) senere.

## ADR-006: Linux som utviklingsplattform, flerplattform som mål
- **Begrunnelse:** Ingve kan bare teste på Linux eller Windows. Linux er utviklingsplattform; valg skal virke på Windows, macOS og Linux. GitHub Actions bygger og tester alle tre.
- **Konsekvenser:** Strenge flerplattformregler (pathlib, platformdirs, adaptere).

## ADR-007: Ikke Docker for selve programmet
- **Begrunnelse:** Programmet trenger direkte lyd (lav latens), USB, nettverk, GPU og vindu; Docker er upålitelig for dette, særlig på Windows/Mac, og strider mot "én installasjonsfil".
- **Bruk:** Docker kun til batch-analyse og CI/bygg.

## ADR-008: DJ-knapper (12)
- **Beslutning:** master fade, instant black, punch, blitz, energi, hold, neste scene, build-up, tap tempo/resync, fargevalg, røyk, husly. Ingve valgte AI-forslaget fremfor sin opprinnelige liste på fem (fade down/up, black, punch, blitz).
- **Detaljer:** punch og blitz virker kun mens holdt; black har tydelig tilbakemelding; fade up/down slås sammen til én master-fader.

## ADR-009: Kun åpen kildekode og gratis verktøy
- **Begrunnelse:** Ingves krav. Ikke-kommersielle modeller/biblioteker (Essentia-modeller, madmom-modeller, Show Designer Pro) unngås.
- **Merk:** Rubber Band er GPL (kommersiell lisens kan kjøpes) og påvirker programlisens.

## ADR-010: Spilleren er hjernen; hendelsestidslinje er kjernen
- **Begrunnelse:** Kartleggingen viser at ingen standard sender "drop om N takter"/"overgang om N sekunder". Tidslinjen med planversjonering er det unike limet mellom spiller og lys.

## ADR-011: Ett program, tekniker-modus
- **Beslutning:** Operator-UI har svært få innstillinger; avansert ligger bak passord (tekniker-modus).

## ADR-012: Programlisens GPL-3.0-or-later
- **Kontekst:** Programlisensen var ikke valgt. Rubber Band er GPL og skal følge med programmet.
- **Beslutning:** Nordlys lisensieres under GPL-3.0-or-later. Tatt 2026-12-03.
- **Begrunnelse:** Prosjektet skal forbli åpent for alltid, og lisensen er forenlig med Rubber Band (GPL), som følger med.
- **Konsekvenser:** Full lisensetekst ligger i `LICENSE` i rota. Rubber Band kan distribueres sammen med programmet.

## ADR-013: Pakkelayout for motoren
- **Kontekst:** Arkitekturen foreslo en Python-pakke `engine/` med komponentene som undermoduler, men navnet var merket som forslag. Veikartet lister `engine/`, `app/`, `docs/` og `tests/`. Fase 0 skal være et installerbart Python 3.12-prosjekt.
- **Beslutning:** Python-prosjektet ligger i `engine/` med src-layout. Distribusjonsnavnet er `nordlys-engine`, importpakken er `nordlys_engine`. Komponentene er undermoduler der. Tester ligger i `engine/tests/`, slik at pytest, ruff og mypy deler prosjektroten. OS-spesifikk kode skal bare ligge i `nordlys_engine.platform`. Tauri-skallet ligger i `app/`, som i veikartet.
- **Begrunnelse:** Src-layout unngår at katalognavnet `engine` blir importnavn. Ett prosjektrot gjør verktøykonfigurasjonen entydig på Windows, macOS og Linux.
- **Konsekvenser:** Installasjon er `pip install -e "./engine[dev]"`. Import er `import nordlys_engine`. Veikartets toppnivå-`tests/` er ikke brukt.

## ADR-014: pip, npm og mypy i fase 0
- **Kontekst:** AGENTS.md planla `pip install -e .[dev]`. uv er et mulig alternativ. Pakkebehandler for skallet var ikke valgt. Typekontroll kan være mypy eller pyright.
- **Beslutning:** Motoren installeres med pip i et Python 3.12-venv, ikke uv. Skallet bruker npm. Typekontroll er mypy med grunninnstillinger (ikke `--strict`), i CI sammen med ruff og pytest. Tungt analysetillegg (`torch`, `demucs`, `beat-this`) er valgfritt ekstra `analysis` og installeres ikke i CI i fase 0.
- **Begrunnelse:** pip og npm finnes på GitHub-runnerne for alle tre OS uten ekstra bootstrap. mypy installeres med samme pip-kall som pytest og ruff. Pyright ville trukket Node inn i motoren uten gevinst i et tomt skjelett.
- **Konsekvenser:** Kommandoene i README og AGENTS.md bruker pip og npm. uv kan vurderes senere. `analysis`-ekstraet er ikke prøvekjørt; om `demucs` og `beat-this` lar seg installere sammen, avklares i fase 1.

## ADR-015: UI-rammeverk er Svelte 5
- **Kontekst:** Skallet er Tauri v2 med TypeScript `strict`. Rammeverk (React, Svelte eller Solid) var åpent. Fase 0 startet med vanilla TypeScript som plassholder.
- **Beslutning:** UI-et skrives i Svelte 5 med TypeScript (`strict`) og Vite. Tatt 2026-12-03. Ingve valgte Svelte. Frontend-tester kjøres med Vitest.
- **Begrunnelse:** Svelte er lett, raskt og enkelt å lære, også for studenter. Det fungerer godt med Tauri og Three.js.
- **Konsekvenser:** `app/` er et Svelte 5 + Vite-prosjekt. UI-rammeverk er ikke lenger et åpent spørsmål. Ingen WebSocket mot motoren i fase 0. Bundle-id er fortsatt `app.nordlys.desktop` inntil eieren velger en ekte. CI kjører Vitest, `svelte-check` og `tauri build --no-bundle`, ikke installasjonspakker (fase 6) og ikke PyInstaller-sidecar.

## ADR-016: Analysestakk i fase 1, CPU som standard
- **Kontekst:** Fase 1 skal finne slag, energi og drops offline. CI skal fortsette å være lett (uten torch). madmom-modeller og diffq er ikke-kommersielle (ADR-009).
- **Beslutning:** Tatt 2026-12-03. `numpy` og `mutagen` installeres alltid. Ekstra `analysis` er `torch`, `beat-this`, `demucs`, `librosa` og `matplotlib` (matplotlib ligger også i `dev`, så CI kan skrive PNG). Standard enhet er CPU. `--device auto` velger CUDA, deretter Apple MPS, ellers CPU. Beat This! bruker checkpoint `final0` med `dbn=False`. Demucs kjører bare med `--stems`, modellen er `htdemucs`, `shifts=0`. Kvantiserte Demucs-modeller brukes ikke. Librosa lager spektrogrammet når den er installert; ellers brukes en NumPy-STFT med samme FFT-størrelse og hopp. Uten Beat This! kommer slag fra autokorrelasjon.
- **Begrunnelse:** Drop-reglene skal kunne testes i CI uten nedlasting. Beat This! sin DBN-postprosess importerer madmom. diffq (CC BY-NC 4.0) følger bare kvantiserte Demucs-sjekkpunkter. CPU gir samme resultat hver gang; GPU kan avvike litt.
- **Konsekvenser:** `pip install -e "./engine[dev]"` installerer ikke torch, demucs, beat-this eller librosa. Ekte musikk trenger analysetillegget. Et tørrkjør av pip på Linux 2026-12-03 løste torch 2.15, demucs 4.1.0, beat-this 1.1.0 og librosa 1.0.1 sammen. Pakkene ble ikke installert og ikke kjørt. Intel macOS er ikke sjekket: der krever demucs `numpy<2`, mens librosa 1.0.1 krever `numpy>=2.1`. Første kjøring laster ned Beat This!-vekter (og Demucs-vekter hvis `--stems`). Etter det kan analysen kjøre uten nett. Avspillingsbackend er fortsatt ikke valgt.

## ADR-017: Analyse lagres på fil-hash, med ISRC som indeks
- **Kontekst:** SPEC M3.3 sa at nøkkelen er ISRC hvis den finnes, ellers filhash. Lagringsformatet for slag og energi var åpent (BLOB eller ikke).
- **Beslutning:** Tatt 2026-12-03. Primærnøkkelen er SHA-256 av filbytene, tagger inkludert. ISRC lagres og indekseres når taggen er en gyldig ISRC, men to filer med samme ISRC og ulik hash er to rader. Slag, downbeats og energikurver lagres som JSON-tekst i SQLite. Skjemaversjon ligger i `schema_meta`. Analyseversjonen er `phase1-1`. Filen er `library.sqlite` fra `platformdirs`. En mappejobb hopper over en hash som allerede har gjeldende versjon.
- **Begrunnelse:** En ny master med samme ISRC skal ikke arve analysen til en annen fil. Hash av dekodet PCM avhenger av dekoderen. JSON er lite nok for én låt og kan leses uten et binærformat. Samme bytes og samme versjon gir samme musikalske felt.
- **Konsekvenser:** SPEC M3.3 er oppdatert. Å flytte en fil oppdaterer stien, ikke analysen. Å endre tagger endrer hashen, så fila analyseres på nytt.

## ADR-018: Foreløpig toneart med Krumhansl–Kessler
- **Kontekst:** SPEC ber om toneart og Camelot. Essentia er utelukket. Spørsmålet var åpent.
- **Beslutning:** Tatt 2026-12-03, som fase 1-metode, ikke som endelig valg. Kroma fra lokale topper i spektrogrammet korreleres med Krumhansl–Kessler-profilene (dur og moll). Resultatet får en Camelot-kode med kryss-navn (F# dur er 2B). Svak korrelasjon gir ingen toneart.
- **Begrunnelse:** Metoden er liten, deterministisk og uten modellnedlasting. Den kan testes på syntetiske akkorder.
- **Konsekvenser:** Nøyaktighet på ekte musikk er ikke målt. En bedre metode kan erstatte denne uten å endre SQLite-nøklene. Essentia er fortsatt ute.

## ADR-019: Drop, build-up og breakdown er en heuristikk
- **Kontekst:** Ingen av modellene merker "drop". Fase 1 skal likevel levere build-up, drop og breakdown.
- **Beslutning:** Tatt 2026-12-03. Reglene står i `nordlys_engine.analysis.structure`. Et drop er et hopp i lavbånd (20–150 Hz) og totalenergi som holder seg, og som kommer etter stigende høybånd, stigende onset-tetthet, stigende spektralsentroid, eller et strekk der bassen har vært borte. Build-up er den stigningen, og starter der den siste av høybånd og onset-tetthet forlater bunnen, slik at et stille breakdown foran ikke spises. Breakdown er et strekk midt i låta med lav bass og lav onset-tetthet, roligere enn resten. Fraser er 8 takter, eller 16 når takt-energien gjentar seg tydeligere på 16. Vers og refreng merkes ikke. Poengene er ikke kalibrerte sannsynligheter.
- **Begrunnelse:** Det er det som kan sjekkes på syntetisk lyd (klikk på kjent BPM, filtersveip og energihopp) uten å laste ned musikk eller modeller. Demucs er ikke nødvendig for regelen.
- **Konsekvenser:** Et drop uten hopp i bassen blir ikke funnet. Terskelen for "godt nok" er ikke avtalt (veikartet). Analyseversjonen må økes når regelen endres.

## ADR-020: Tagger leses med mutagen
- **Kontekst:** Arkitekturen hadde `mutagen` merket `[?]`. ISRC må leses fra filtagger.
- **Beslutning:** Tatt 2026-12-03. Tagger leses med mutagen. ISRC normaliseres til 12 tegn. Ugyldig eller manglende ISRC lagres som tom.
- **Begrunnelse:** mutagen leser ID3, Vorbis og MP4, er ren Python, og er GPL-2.0-or-later, som er forenlig med GPL-3.0-or-later.
- **Konsekvenser:** `mutagen` er en vanlig avhengighet, ikke en del av analysetillegget. Én uleselig tagg stopper ikke en mappe.

## ADR-021: Dekoding til analyse, ikke valg av lydbackend
- **Kontekst:** Analyse må lese WAV, og Ingves mappe vil ha flere formater. Valget mellom miniaudio og sounddevice gjelder avspilling og er fortsatt åpent.
- **Beslutning:** Tatt 2026-12-03. PCM WAV (8, 16, 24 og 32 bit heltall) leses med `wave` i standardbiblioteket. Andre formater leses med librosa fra analysetillegget. MP3 og M4A kan i tillegg trenge ffmpeg. Dette gjelder bare analyse.
- **Begrunnelse:** CI kan lese WAV uten et innebygd kodekbibliotek. librosa følger med når Beat This! likevel skal installeres.
- **Konsekvenser:** Uten analysetillegget kan bare PCM WAV analyseres, og da med autokorrelasjon, ikke Beat This!. Avspillingsbackend er fortsatt et åpent spørsmål.

## ADR-022: WebSocket-biblioteket er websockets
- **Kontekst:** Arkitekturen lot API-serveren stå åpen mellom `websockets` og FastAPI. Fase 2 skal sende tidslinjen ut, og fase 0 manglet motorstatus over WebSocket. Ingve har sagt at FastAPI ikke skal inn nå, og at den kan legges til senere.
- **Beslutning:** Motorens API i fase 2 er et localhost-WebSocket servert med `websockets` (målt mot 17.4, BSD-3-Clause). Ingen FastAPI. Tatt 2026-12-03.
- **Begrunnelse:** Tidslinjen er en strøm av JSON-hendelser, ikke et REST-API. `websockets` er rent Python med wheel for Windows, macOS og Linux. Nettbrett-remoten kan senere få HTTP ved siden av, uten å bytte ut tidslinjestrømmen.
- **Konsekvenser:** `nordlys_engine.api` starter `websockets`. Serveren binder bare `127.0.0.1`. Engangstoken er fortsatt åpen. FastAPI er ikke utelukket for alltid.

## ADR-023: Lydbackend er miniaudio, med null-utgang i CI
- **Kontekst:** SPEC ber om valg mellom miniaudio og sounddevice etter en latenstest. ADR-021 lot avspillingsbackend stå åpen. Lyd-I/O skal ligge bak `AudioBackend`. CI skal være grønn på tre OS uten lydkort.
- **Beslutning:** Avspilling går gjennom miniaudio når ekstra `audio` er installert. Ellers, og når enheten ikke lar seg åpne, brukes en ren Python-null-backend som klokker i 10 ms-blokker. sounddevice tas ikke inn. Tatt 2026-12-03 etter målingen i `docs/LATENS.md`.
- **Begrunnelse:** På en Linux-maskin uten lydkort holdt miniaudio 1.73 sin `Backend.NULL` en forespurt 10 ms-periode (median 10,13–10,14 ms over tre kjøringer, 480 rammer ved 48 kHz). Det er under SPEC-målet på 20–30 ms for den enheten. Wheel finnes for Windows, macOS og Linux og bunter C-biblioteket. API-et bruker `array.array`. sounddevice 0.5.6 feilet uten NumPy, har ingen manylinux-wheel (Linux trenger systemets libportaudio), og hadde ingen klokket enhet å måle mot.
- **Konsekvenser:** `pip install -e "./engine[audio]"` legger inn miniaudio. CI installerer det ikke. `--backend null` tvinger null-utgang. `--backend auto` prøver miniaudio og faller tilbake. Lydutgang mot et fysisk lydkort er ikke målt. OS-kallet ligger i `nordlys_engine.platform.miniaudio_output`.

## ADR-024: Tidslinjen leser fase 1-lageret
- **Kontekst:** Fase 2 trenger et skjema for hendelsene, og må lese analysen fase 1 allerede lagrer. Et utkast på tidslinjegrenen foreslo egne tabeller med ett taktslag per rad. Det skjemaet er ikke det fase 1 skriver.
- **Beslutning:** Tatt 2026-12-03. Tidslinjen leser `LibraryStore.get_document` og tabellene fra ADR-017 (`tracks`, `analyses`, `beats`, `energy`, `sections`, `phrases`). Dokumentet er `analysis/0.1`. Det finnes ikke et andre SQLite-skjema. Hendelsesskjemaet ut mot lys og UI er `timeline/0.1` (JSON Schema i `docs/schemas/timeline-0.1.schema.json`, forklart i `docs/TIDSLINJE.md`). Standardhorisonten er 16 takter. `drop_in` teller downbeats fra lageret frem til droppet. Tett energikurve samples på downbeats; en kurve som allerede er omtrent ett punkt per takt beholdes som den er.
- **Begrunnelse:** Fase 1 eier lageret. Tidslinjen skal publisere det som faktisk ble analysert, ikke en antatt tabell.
- **Konsekvenser:** Utkastet med egne beat-rader er trukket. `track_id` på hendelsen er `isrc:<kode>` når ISRC finnes, ellers `hash:<sha256>`. 16 takter er et startvalg, ikke en tunet verdi.

## ADR-025: Strobe-tak 10 Hz, følsom innstilling 3 Hz
- **Kontekst:** SPEC M2.4 og veikartet krevde en strobe-grense av hensyn til fotosensitiv epilepsi. Rapportene nevnte ca. 3 Hz. Tallet var åpent.
- **Beslutning:** Tatt 2026-12-03 av Ingve for fase 3. Standard maks er 10 blink i sekundet. Innstillingen kan senkes, og 3 Hz er verdien for et følsomt publikum. Grensen kan ikke settes over 10. Den håndheves i sikkerhetsporten på vei ut til DMX, for scener, DJ-knapper og lampeprofiler, også når en lampe uten strobe-kanal blinker med dimmeren.
- **Begrunnelse:** Showet skal kunne strobe, og det skal finnes en lavere grense for følsomt publikum. Én port gjør at ingen scene, knapp eller profil kan gå utenom.
- **Konsekvenser:** `ShowSafety` starter på 10 Hz. UI-et har valget 10 Hz / 3 Hz. Intensitetstak og pan/tilt-grenser håndheves i samme port. Pan/tilt-hastighet og dimmer-slew håndheves når de er satt per lampe. Standard er usatt, fordi Ingve ikke har valgt et tall, og et dimmer-slew ville ellers kvele fallback-blinket. Røyk har startverdiene 5 sekunder på og 20 sekunder nedkjøling. De er konfigurerbare og ikke et målt krav for en bestemt maskin. Failsafe når motoren dør, er fortsatt åpen.

## ADR-026: DMX-bibliotek, null og forhåndsvisning
- **Kontekst:** Arkitekturen foreslo biblioteket `sacn` og en egen Art-Net-implementasjon. Ingve vil bruke etablerte åpne biblioteker der de finnes, med lisens som tåler GPL-3.0 og hjul for Windows, macOS og Linux.
- **Beslutning:** Tatt 2026-12-03. sACN (E1.31) sendes med `sacn` 1.11.0 (MIT). Art-Net sendes med `stupidartnet` 1.6.0 (MIT). `NullOutput` og `PreviewOutput` er små og egne: det finnes ikke et bibliotek som er Nordlys sin forhåndsvisning. Forhåndsvisningen er JSON med skjema `preview/0.1` på motorens WebSocket, og den er kopien som har passert sikkerhetsporten. Standard utgang er null. sACN og Art-Net er opt-in. Standard adresse er unicast `127.0.0.1`, og sACN-multicast er av. Art-Net-univers i patchen er 1–256. sACN-univers er 1–63999. Sendetakten i `--serve` er 40 Hz. Det er SPEC-målet, ikke en målt takt.
- **Begrunnelse:** Begge bibliotekene er ren Python. `pyartnet` er også GPL-3, men det er et fade-rammeverk, og Nordlys lager rammene selv. En default som multicaster, kan treffe ekte lamper på nettverket.
- **Konsekvenser:** Motorens vanlige avhengigheter inkluderer `sacn` og `stupidartnet`. Automatiske tester sender bare til `127.0.0.1` eller til `NullOutput`/`PreviewOutput`. USB-DMX er fortsatt senere.

## ADR-027: OFL-JSON, pygdtf og patch i egen SQLite
- **Kontekst:** Fase 3 skal lese lamper fra Open Fixture Library og GDTF, og lagre en manuell patch uten 3D.
- **Beslutning:** Tatt 2026-12-03. GDTF leses med `pygdtf` 1.4.5 (MIT, Open Stage). OFL leses som JSON av Nordlys. PyPI hadde 2026-12-03 ikke et vedlikeholdt Python-bibliotek for OFL-skjemaet. Ukjente kanaltyper hoppes over med en advarsel. 16-bit fine-kanaler hoppes over i fase 3. Patchen (adresse, univers, lampetype, rolle) ligger i `patch.sqlite` fra `platformdirs`, ikke i analysefila. OFL-korpuset følger ikke med. LICENSE-filen i OFL-repoet er MIT, sjekket 2026-12-03.
- **Begrunnelse:** `pygdtf` brukes av BlenderDMX og leser `description.xml`. Å skrive den parseren selv ville duplisere et MIT-bibliotek. OFL-delen vi trenger, er en liten delmengde av ett JSON-dokument. Egen SQLite-fil lar analyseskjemaet fra ADR-017 være i fred.
- **Konsekvenser:** `pygdtf` er en vanlig avhengighet. Showet kan kjøre med de innebygde Nordlys-profilene uten nedlasting. Om OFL-korpuset skal pakkes med programmet, er fortsatt åpent (størrelse, ikke lisens). MVR er fase 5.

## ADR-028: Momentary black, MIDI med mido, web-remote med PIN
- **Kontekst:** Alle 12 DJ-kontrollene skal finnes i UI-et, på en webside og via MIDI. Veikartet sier at black, punch og blitz ikke kan bli stående på. ADR-008 og SPEC-tabellen beskrev instant black som en toggle med tydelig tilbakemelding.
- **Beslutning:** Tatt 2026-12-03. Punch, blitz, black og build-up er momentary. De er på bare mens klienten fornyer dem, med maks ett sekund per melding, og de slippes når WebSocket-en lukkes. Hold og huslys er moduser og blir stående til de slås av. MIDI tolkes med `mido` 1.3.3 (MIT). Åpning av en fysisk port ligger i `nordlys_engine.platform.midi` og krever valgfritt ekstra `midi` (`python-rtmidi`, MIT). Web-remoten er én port med HTML-side og WebSocket, PIN-beskyttet, av til `--remote-pin` er satt, og bundet til `127.0.0.1` med mindre noe annet er bedt om. Ingen FastAPI. UI-språket er fortsatt engelsk.
- **Begrunnelse:** En tapt nettbrett-forbindelse skal ikke etterlate blackout, blitz eller punch. `mido` kan lese meldinger uten maskinvare, så CI ikke trenger et MIDI-grensesnitt. Motor-API-et forblir på localhost (ADR-022). Remoten er den som kan nå et nettbrett, og bare når PIN er satt.
- **Konsekvenser:** SPEC-raden for instant black er momentary, med tydelig merking mens den holdes. En låsbar blackout kan legges til senere hvis Ingve vil ha den. Engangstoken for localhost-API-et er fortsatt åpen.

## ADR-029: Failsafe holder, så dempet arbeidslys
- **Kontekst:** SPEC M8.4 lot failsafe stå åpen. Ingve har bestemt at lysene skal holde siste look et par sekunder og så tone rolig til et dempet, statisk arbeidslys. Aldri bråsvart, og aldri en strobe eller en bevegelse som blir stående. Det må virke selv om Python-prosessen til motoren har krasjet.
- **Beslutning:** Tatt 2026-12-03. Standard er hold i 2,5 sekunder, fade i 4 sekunder, arbeidslys på 18 % i varmhvit (fargekanaler 255, 176, 69, dimmer på 18 %). En egen prosess, `nordlys-dmx-keeper`, eier sACN- eller Art-Net-sokkelen. Motoren sender rammer til den på UDP `127.0.0.1`. Når rammene har vært borte i 100 ms, tvinges strobe-kanaler til åpen shutter og pan/tilt fryses. Resten av looket holdes ut de 2,5 sekundene regnet fra siste ramme, og intensitet og farge tones til arbeidslyset. Keeperen startes i egen økt, så den lever videre når motoren dør. `--no-keeper` sender rett fra motoren og overlever ikke et krasj. Lampens egen DMX-loss-innstilling er et tillegg, beskrevet i [LYS.md](LYS.md).
- **Begrunnelse:** En krasjet motor kan ikke tone ned selv. sACN og Art-Net toner ikke ned når avsenderen blir borte; strømmen stopper. Å holde en strobe-kanal ville latt lampen blinke videre.
- **Konsekvenser:** `--output sacn` og `--output artnet` går gjennom keeperen. Forhåndsvisningen blir i motorprosessen. Tester bruker `NullOutput` eller keeper mot `127.0.0.1`. Skallet viser de samme tidene og sender ikke DMX selv.

## ADR-030: Time-stretch med pedalboard, overlap-add uten ekstra
- **Kontekst:** SPEC ber om Rubber Band. `pyrubberband` 0.4.0 (ISC, sjekket mot PyPI 2026-12-03) er bare et sdist som kaller `rubberband`-programmet. Det programmet er ikke et pip-hjul og er ikke med på CI for alle tre OS. Pakken `rubberband` 1.0.2 er et sdist uten hjul, og egen README sier macOS og Linux, Windows uprøvd, og krever systemets librubberband. `pedalboard` 0.9.26 (GPL-3.0, Spotify) har hjul for Linux, macOS og Windows. `time_stretch` bruker Rubber Band (GPL-2.0-or-later) og FFTW (GPL-2.0-or-later). Sjekket mot PyPI og pedalboards lisensside 2026-12-03.
- **Beslutning:** Tatt 2026-12-03. Time-stretch går gjennom `pedalboard.time_stretch` når ekstra `mix` er installert. `stretch_factor` er avspillingstakt: 2.0 halverer lengden og beholder tonehøyden. CI installerer ikke pedalboard. Uten ekstra brukes et vindu-basert overlap-add, så tester og maskiner uten native bibliotek fortsatt kan beatmatche. Det er ikke Rubber Bands kvalitet. EQ i mikseren er biquad-filtre fra Audio EQ Cookbook (offentlig eiendom), så klikk-testen og live-miksen er samme kode med og uten ekstra. Maks tempoendring er 8 % (ADR-031).
- **Begrunnelse:** Ingve vil ha et etablert bibliotek, lisens som tåler GPL-3.0, og hjul på tre OS. CI skal være grønn uten native tillegg.
- **Konsekvenser:** `pip install -e "./engine[mix]"` legger inn pedalboard. Lyttetesten bør kjøres med det ekstra. Overlap-add er bare fallback.

## ADR-031: Overgang på neste frase, og nivåenes vekter
- **Kontekst:** Fase 4 skal legge overganger på fraseskifter og gi fire nivåer som velger målbart ulikt. Lengder, tempo-tak og vekter var ikke tallfestet.
- **Beslutning:** Tatt 2026-12-03 som startverdier, ikke et tunet show. Overgangen starter på neste frasegrense etter nå. Et drop på den grensen blir cut: 8 ms equal-power i lyden, og lyset blander over ett taktslag. Outro, breakdown og break blir echo-out over 4 takter. Camelot-avstand 0 eller 1 blir bass-swap over 4 takter. Ellers equal-power crossfade over 8 takter. «Gå videre nå» øker `plan_version`, setter `revises`, og publiserer `transition_in` på `timeline/0.1`. Safe holder seg innen 3 % BPM (halv- og dobbelttempo brettes inn), Camelot-avstand høyst 1, og energiforskjell høyst 0,15, og foretrekker intro, outro eller break. Steered åpner til 8 % BPM og Camelot høyst 2, og vekter energien i den retningen DJ-en ba om. Exploratory maksimerer overraskelse innen 12 % BPM og Camelot høyst 2. Manual returnerer den valgte låten uten poeng.
- **Begrunnelse:** Frasegrensen er kravet. Tallene er små nok til at Safe og Exploratory ikke velger det samme sporet i testsettet, og store nok til at en vanlig house-låt kan møtes.
- **Konsekvenser:** `transitions_log` ligger i bibliotekets SQLite (skjemaversjon 2). Lysblandingen kjører i overgangsvinduet og viker for momentary DJ-knapper og for hold. Et planlagt drop viker for en pågående låtovergang. Ingve kan endre tallene senere.

## ADR-032: 3D-rigg med pymvr, automatiske roller og samme DMX som lampene
- **Kontekst:** Fase 5 skal plassere lamper, lese GDTF og OFL, lagre riggen som MVR, foreslå roller og tegne showet fra `PreviewOutput`. OFL-korpuset skal ikke pakkes med. Pan/tilt-området til en ekte lampe er ikke målt.
- **Beslutning:** Tatt 2026-12-03. Rigg er en MVR-fil, ikke rader i `patch.sqlite`. Lesing og skriving går gjennom `pymvr` 1.0.7 (MIT, sjekket mot LICENSE i den installerte pakken). Koordinatene er meter i MVR-aksene: +X mot høyre, +Y oppover scenen, bort fra publikum, +Z opp. Rotasjon er grader, yaw (Z), så pitch (Y), så roll (X). En hengende lampe peker ned i hvile. En stående lampe peker mot publikum (−Y). I simulatoren er pan 0,5 og tilt 0,5 hvile. Pan går ±180° rundt Z, tilt ±90° og løfter strålen. Det er tegnekonvensjonen, ikke lampens fysiske område. Roller settes deterministisk fra evner og plassering (`front`, `wash`, `back`, `side`, `effect` for beam/effekter, `strobe`, `blinder`, `audience`, `floor`). Brukeren kan overstyre. Advarsler har kode, alvorlighet og et forslag. Skallet tegner med Three.js 0.187.0 (MIT, `license`-feltet i pakken). Noen små, selvskrevne profiler i OFL-JSON og GDTF følger med. De er ikke kopiert fra Open Fixture Library.
- **Begrunnelse:** `pymvr` er biblioteket BlenderDMX bruker, så en rundtur der er den MVR-en andre verktøy i samme familie leser. Å skrive MVR-XML selv ville duplisere det. Three.js er allerede valgt i arkitekturen (ADR-003, ADR-015). Egen forhåndsvisningsmatte finnes ikke; bytene kommer fra porten som allerede finnes.
- **Konsekvenser:** `pymvr` er en vanlig avhengighet. `--rig` laster en MVR. `--demo` uten `--patch` og uten `--rig` bruker en ferdig klasseromsrigg. WebSocket får `rig/0.1` ved siden av `timeline/0.1` og `preview/0.1`. At et helt annet program, for eksempel Blender, åpner fila, er ikke kjørt og står som `[?]` i veikartet. Fysisk pan/tilt-hastighet er fortsatt uten standardtall.

## ADR-033: UI-språk engelsk som standard, norsk med svelte-i18n
- **Kontekst:** SPEC lot UI-språket stå åpent. Skallet var engelsk. Fase 5 skal kunne vises på norsk uten å finne opp et eget tekstsystem.
- **Beslutning:** Tatt 2026-12-03. Tekstene ligger i `en` og `nb`. Biblioteket er `svelte-i18n` 4.0.1 (MIT, `license`-feltet i pakken). Standard er engelsk. Norsk bokmål velges under Innstillinger og huskes i `localStorage`. Mangler en nøkkel, vises den engelske teksten.
- **Begrunnelse:** `svelte-i18n` er lite, MIT og brukes med Svelte-stores, som Svelte 5 fortsatt støtter. To språkfiler er nok. Flere språk kan legges til som en ny fil.
- **Konsekvenser:** Synlige strenger i skallet går gjennom katalogene. Motorens feiltekster er fortsatt engelsk. Valget lukker det åpne punktet om UI-språk.

## ADR-034: Usignert testbygg av skallet i GitHub Actions
- **Kontekst:** `npm run tauri dev` kan stoppes av programkontroll på Windows (AppLocker/WDAC nekter build-script-binærer fra Rust, os error 5). Skallet skal likevel kunne prøves. Fase 6, med Python-motoren pakket inn, er ikke denne endringen.
- **Beslutning:** Tatt 2026-12-03. Arbeidsflyten `.github/workflows/desktop.yml` kjører på `workflow_dispatch` og push til `main`. Den bygger Tauri-pakken og laster opp artefakter. Windows er `nordlys-windows-unsigned`: NSIS-installasjon (`.exe`) og `nordlys.exe` som kan kjøres uten installasjon. Linux er `.deb` (`nordlys-linux-unsigned`). macOS er en usignert `.app` (`nordlys-macos-unsigned`), med `signingIdentity` `-` (ad-hoc) i `tauri.conf.json`. Ingen av filene er kodetegnet for SmartScreen eller Gatekeeper. Python-motoren er ikke med.
- **Begrunnelse:** NSIS følger med Tauri og trenger ikke WiX. Den løse exe-filen er nyttig når en installasjon også blir stoppet. Artefaktene er et testbygg, ikke en utgivelse.
- **Konsekvenser:** SmartScreen og bedriftens programkontroll kan advare eller blokkere filen. Det står i README. Hello-bygget uten pakke i `ci.yml` blir stående. Vinduet starter med demoriggen og sier fra når motoren ikke kjører (ADR-035).

## ADR-035: Demorigg i skallet før motoren er tilkoblet
- **Kontekst:** 3D-visningen lå bare på fanen Rigg, og rommet var tomt til motoren sendte `rig/0.1`. Uten DMX-ramme var strålene slukket, så et nyåpnet vindu så ut som en tekstside. Et testbygg uten motor (ADR-034) må fortsatt kunne vises.
- **Beslutning:** Tatt 2026-12-03. Skallet har fire faner: Show, Rigg, Bibliotek og Innstillinger. Show er startsiden og har demorommet, avspilling og DJ-knappene. Demoriggen er den samme plasseringen som `demo_rig()`: fronttruss med wash, par og strobe, moving heads, sider, huslys og røyk, pluss scenegulv. Three.js `OrbitControls` styrer blikk, pan og zoom. Valgt lampe flyttes med `TransformControls` og med tall i meter. Begge kontrollene følger med Three.js 0.187 (MIT, ADR-032). Før en `preview/0.1`-ramme finnes, tegnes et rolig demobilde uten blink. Når rammen kommer, følger farge, dimmer og pan/tilt bytene. Strobe i bildet er taket på 10 Hz. Mangler WebGL, vises en tekst i stedet for et tomt felt. Bibliotek-fanen sier at musikken ligger på disk til motoren er tilkoblet. En kort forklaring kan lukkes og huskes i `localStorage`.
- **Begrunnelse:** Rommet må være synlig ved første åpning, også i nettleseren og i et skall uten sidecar. `TransformControls` er Three.js sin egen flytte-widget. Tomt lerret uten forklaring var det som ble rapportert.
- **Konsekvenser:** Posisjonene i `app/src/planner/demoRig.ts` og `demo_rig()` må holdes like. Et `rig/0.1`-snapshot fra motoren erstatter demoriggen. MVR leses og skrives fortsatt av motoren. Automatisk rolle på en lampe som bare finnes i vinduet, regnes ut når motoren er tilkoblet.

## ADR-036: DJ-konsoll (Autopilot/Manuell), avtakbar 3D-visning og «Aurora Booth»-designspråk
- **Kontekst:** SPEC M4.7 utelot opprinnelig jogghjul og klassisk DJ-grensesnitt, og ADR-035 la 3D-rommet fast på startsiden. Ingve har 4. desember 2026 avklart at programmet skal se ut og kjennes ut som et moderne DJ-program, med valg mellom Autopilot og manuell to-dekks DJ-modus, og at DJ-en ikke trenger å se 3D-lysshowet på hovedskjermen under avspilling (men trenger det ved planlegging eller i et eget vindu).
- **Beslutning:** Tatt 2026-12-04 av Ingve. Skallet bruker et gjennomgående mørkt designspråk («Aurora Booth», `app/src/theme.css`) der farger er semantiske: Deck A = cyan, Deck B / drop = fiolett, Autopilot / sync = grønn, build-up / tekniker = amber, blackout / feil = signalrød. Hovedfanen har to moduser: **Autopilot** (adaptiv spiller + overgangsbro) og **Manuell DJ** (to klassiske dekk med jogghjul, ±8 % tempofader, hot cues, 3-bånds EQ-mikser, crossfader og parallelle bølgeformer). Alle 12 DJ-lyskontrollene ligger samlet i en kompakt lyslinje; Røyk vises kun når riggen har røykmaskin. 3D-forhåndsvisningen i DJ-fanen har tre tilstander: **Av** (standard under live DJ-ing), **Dokket** (under planlegging) og **Eget vindu** (`?window=stage`, synkronisert over WebSocket og `BroadcastChannel` for sekundærskjerm/projektor). 3D-rigg-fanen viser alltid hele 3D-planleggeren.
- **Begrunnelse:** Under spilling trenger DJ-en skjermplass til bølgeformer, dekk og lyskontroller, ikke konstant 3D-rendering; ved undervisning og planlegging er dokket 3D eller et eget 3D-vindu på projektor svært praktisk. Eget `?window=stage`-spor krever ingen ekstra avhengigheter og fungerer likt i Tauri og nettleser.
- **Konsekvenser:** SPEC M1.7 og M4.7 er oppdatert. Manuell dekk-B-avspilling, live EQ-ratt og crossfader-styring mot motoren krever utvidede WebSocket-kommandoer i en egen motor-endring; foreløpig styrer Deck A motorens `play`/`pause`/`seek`, mens manuelle dekk-kontroller er klare i UI-et. Passordbeskyttelse for tekniker-modus forblir Fase 6.

## ADR-037: Rollebasert, romlig symmetrisk lysregissør og 16-bit pan/tilt
- **Kontekst:** I fase 3 kompilerte `director/compile.py` scener nesten likt til alle lamper uavhengig av rolle og posisjon, hadde kun én bevegelse (`sweep`), og OFL/GDTF-leserne hoppet over 16-bit fine-kanaler (ADR-027). Ekte moving heads hakker ved rolige bevegelser på 8-bit, og et profesjonelt DJ-lysshow krever at roller (front, wash/gulv, side/bak, moving heads, strobe, publikum) utfyller hverandre symmetrisk i rommet.
- **Beslutning:** Tatt 2026-12-07. `compile_looks` skiller nå per rolle: `front` holder rolig synlighet, `wash`/`floor` gir jevn fargebase, `side`/`back` gir romlige venstre/høyre-vekslinger og bølger etter faktisk X-koordinat, `effect` (moving heads) får seks bevegelsesfigurer (`still`, `sweep`, `figure8`, `circle`, `fan`, `tilt_wave`) med automatisk venstre/høyre-speiling, `strobe`/`blinder` fyrer målrettet på build-up, drops og aksenter, og `audience` dempes under høyt energinivå. `PatchedFixture` bærer frivillige `x/y/z`-koordinater fra `RigFixture.patched()`. `ChannelKind` utvides med `pan_fine` og `tilt_fine`, som leses fra både OFL (`fineChannelAliases`) og GDTF (16-bit `offset`), skrives som big-endian 16-bit DMX i `render.py`, og nulles av `SafetyGate` dersom grovkanalen må klemmes mot en grense eller forbudt sone.
- **Begrunnelse:** Utnytter rollesystemet og 3D-posisjonene Nordlys allerede har uten å kreve nye knapper i UI-et. Å nulle fine-byten når `SafetyGate` klemmer grovkanalen sikrer at 16-bit aldri kan dytte en lampe inn i en forbudt sone.
- **Konsekvenser:** ADR-027 sin begrensning om at 16-bit pan/tilt hoppes over er opphevet (dimmer-fine hoppes fortsatt over). Alle eksisterende sikkerhetsregler og fallback-rigger fungerer uendret.

## Åpne beslutninger (ikke tatt)
- Om toneartsmetoden i ADR-018 skal byttes ut.
- Pan/tilt-hastighet og dimmer-slew som standardtall (porten finnes, standard er usatt). Simulatorens pan/tilt er tegnekonvensjonen i ADR-032, ikke et lampemål.
- Om instant black også skal kunne låses med vilje.
- Maskinvare: hvilke lamper/DMX-grensesnitt Ingve har; GPU.
- Terskel for hvor stor andel drops og build-ups som er "godt nok" (veikartet, etter første måling på ekte låter).
- Engangstoken for localhost-API-et.
- Om OFL-korpuset skal pakkes med programmet. Lisensen er MIT (ADR-027). Noen små egenproduserte profiler følger med (ADR-032).
- Om en MVR fra Nordlys åpnes rent i Blender eller et annet helt program. `pymvr` leser den (ADR-032).
- Om 8 %-taket og lengdene i ADR-031 skal endres etter lyttetest.

