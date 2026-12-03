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

## ADR-016: WebSocket-biblioteket er websockets
- **Kontekst:** Arkitekturen lot API-serveren stå åpen mellom `websockets` og FastAPI. Fase 2 skal sende tidslinjen ut, og fase 0 manglet motorstatus over WebSocket. Ingve har sagt at FastAPI ikke skal inn nå, og at den kan legges til senere.
- **Beslutning:** Motorens API i fase 2 er et localhost-WebSocket servert med `websockets` (målt mot 17.4, BSD-3-Clause). Ingen FastAPI. Tatt 2026-12-03.
- **Begrunnelse:** Tidslinjen er en strøm av JSON-hendelser, ikke et REST-API. `websockets` er rent Python med wheel for Windows, macOS og Linux, og holder CI fri for et HTTP-rammeverk. Nettbrett-remoten kan senere få HTTP ved siden av, uten å bytte ut tidslinjestrømmen.
- **Konsekvenser:** `nordlys_engine.api` starter `websockets`. Serveren binder bare `127.0.0.1`. Engangstoken er fortsatt åpen. FastAPI er ikke utelukket for alltid.

## ADR-017: Lydbackend er miniaudio, med null-utgang i CI
- **Kontekst:** SPEC ber om valg mellom miniaudio og sounddevice etter en latenstest. Lyd-I/O skal ligge bak `AudioBackend`. CI skal være grønn på tre OS uten lydkort, og tunge eller native avhengigheter skal være valgfrie.
- **Beslutning:** Avspilling går gjennom miniaudio når ekstra `audio` er installert. Ellers, og når enheten ikke lar seg åpne, brukes en ren Python-null-backend som klokker i 10 ms-blokker. sounddevice tas ikke inn. Tatt 2026-12-03 etter målingen i `docs/LATENS.md`.
- **Begrunnelse:** På en Linux-maskin uten lydkort holdt miniaudio 1.73 sin `Backend.NULL` en forespurt 10 ms-periode (median 10,13–10,14 ms over tre kjøringer, 480 rammer ved 48 kHz). Det er under SPEC-målet på 20–30 ms for den enheten. Wheel finnes for Windows, macOS og Linux og bunter C-biblioteket. API-et bruker `array.array` og krever ikke NumPy. sounddevice 0.5.6 feilet uten NumPy, har ingen manylinux-wheel (Linux trenger systemets libportaudio), og hadde ingen klokket enhet å måle mot. En ALSA-null-plugin blokkerer ikke, så callback-intervallet der er ikke utgangslatens.
- **Konsekvenser:** `pip install -e "./engine[audio]"` legger inn miniaudio. CI installerer det ikke. `--backend null` tvinger null-utgang. `--backend auto` prøver miniaudio og faller tilbake. Lydutgang mot et fysisk lydkort er ikke målt. OS-kallet ligger i `nordlys_engine.platform.miniaudio_output` og velger ikke OS selv; miniaudio gjør det.

## ADR-018: Analyse lagres som rader i SQLite
- **Kontekst:** Arkitekturen lot lagringsformatet for taktslag og energi stå åpent, med BLOB som ett forslag. Fase 2 skal bygge tidslinjen fra analysen fase 1 lagrer. Detektoren er ikke skrevet ennå.
- **Beslutning:** Bibliotekskjema versjon 1 har tabellene `tracks`, `analysis`, `beats`, `sections` og `energy`. Taktslag, seksjoner og energipunkt er rader med heltalls-millisekunder, ikke en komprimert BLOB. Tatt 2026-12-03.
- **Begrunnelse:** Rader kan leses og testes uten et eget pakkeformat. Et spor på noen minutter er noen tusen rader. BLOB kan vurderes på nytt hvis store arkiv krever det.
- **Konsekvenser:** Fase 1 skal skrive dette skjemaet. Tidslinjen leser det. Båndkolonnene `low`, `mid` og `high` kan være tomme. `timeline/0.1` sender bare den brede `level`-verdien.

## ADR-019: Tidslinjeskjema timeline/0.1 og 16 takters horisont
- **Kontekst:** Arkitekturen hadde et utkast. SPEC krever et horisontfelt. Forslaget for horisonten var 16–32 takter, uten valgt verdi. Fase 2 skal publisere `beat`, `bar`, `phrase`, `drop_in`, `section`, `energy` og avspillingstilstand.
- **Beslutning:** Skjemaet er `timeline/0.1`, med JSON Schema i `docs/schemas/timeline-0.1.schema.json` og forklaring i `docs/TIDSLINJE.md`. Hver hendelse har `horizon_ms`. Standardhorisonten er 16 takter, regnet fra BPM og taktslag per takt, og kan settes med `--horizon-bars`. `section` er seksjonsstart (SPEC-utkastet sa `section_change`). `state` er transport. `status` er motorens hallo på WebSocket. `drop_in` teller ned i hele takter mens droppet ligger i horisonten, med `at_ms` som dropptid. Energien har høyst 32 punkt i `horizon`. Tatt 2026-12-03.
- **Begrunnelse:** 16 takter er den lave enden av forslaget og er nok til at et lysshow kan se et drop komme, uten å sende hele låta ved hver spoling. Feltnavnene følger utkastet der det var entydig, og SPEC der utkastet manglet horisont og transport.
- **Konsekvenser:** OSC-adressene er `/timeline/<type>`, med argumentene i `docs/TIDSLINJE.md`. En senere uforenlig endring får et nytt skjemanavn. 16 takter er et startvalg, ikke en tunet verdi.

## Åpne beslutninger (ikke tatt)
- Tonearts-algoritme uten Essentia.
- Strobe-grense (verdi) og failsafe-oppførsel.
- Maskinvare: hvilke lamper/DMX-grensesnitt Ingve har; GPU.
- UI-språk. Skallet er fortsatt engelsk, som i fase 0.
