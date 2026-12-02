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

## ADR-015: Fase 0-skall er vanilla TypeScript
- **Kontekst:** Skallet skal være Tauri v2 og TypeScript med `strict`. UI-rammeverk (React, Svelte eller Solid) er en åpen beslutning og skal ikke tas uten eieren.
- **Beslutning:** `app/` er den offisielle `vanilla-ts`-malen fra create-tauri-app (Tauri 2), uten UI-rammeverk. Vinduet viser bare at skallet finnes. Ingen WebSocket mot motoren i denne fasen. Bundle-id er `app.nordlys.desktop` inntil eieren velger en ekte.
- **Begrunnelse:** Malen bygger likt på Windows, macOS og Linux og låser ikke rammeverk. API-bibliotek for WebSocket (`websockets` eller FastAPI) er også åpent, så status fra motoren er ikke koblet på.
- **Konsekvenser:** UI-rammeverk står fortsatt åpent. Når det velges, byttes frontenden i `app/` ut. CI kjører `tauri build --no-bundle`, ikke installasjonspakker (fase 6) og ikke PyInstaller-sidecar.

## Åpne beslutninger (ikke tatt)
- Lydbackend: miniaudio vs. sounddevice.
- UI-rammeverk (React/Svelte/Solid). Fase 0-skallet er vanilla TypeScript og tar ikke valget (ADR-015).
- API-server-bibliotek (`websockets` eller FastAPI).
- Tonearts-algoritme uten Essentia.
- Strobe-grense (verdi) og failsafe-oppførsel.
- Maskinvare: hvilke lamper/DMX-grensesnitt Ingve har; GPU.
