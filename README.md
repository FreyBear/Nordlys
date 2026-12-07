# Nordlys Smart DMX-lysshow

> Status: **fase 1–5** (7. desember 2026). Offline-analyse kan kjøres med `nordlys-analyze`, og `--play` analyserer og spiller egne låter/mapper i stereo med lyd og lys i takt. Spilleren publiserer en hendelsestidslinje og kan mikse to eller flere dekk. Lysregissøren kompilerer 12 rollebaserte, romlig symmetriske scener med 6 bevegelsesfigurer og 16-bit pan/tilt mot forhåndsvisning, sACN eller Art-Net, med krasj-failsafe via egen keeper-prosess. Skallet er en mørk DJ-konsoll («Aurora Booth») med **Autopilot** og **Manuell DJ-modus**, avtakbar 3D-dansegulv-simulator (av / dokket / eget vindu) med volumetriske stråler, gulv-lysflekker og automatisk lampeorientering, samt MVR/GDTF/OFL. Språket er engelsk, med norsk bokmål i innstillingene.

## Visjon

Ett installerbart program for Windows, macOS og Linux som kombinerer:

1. en enkel **3D-lysplanlegger** der lamper med DMX-adresser plasseres i et rom, får roller automatisk, og der riggen vurderes,
2. en **adaptiv musikkspiller** med eget arkiv, forhåndsanalyse og profesjonelle overganger uten fast spilleliste,
3. en **lysregissør** som får en tidslinje med hendelser fra spilleren ("drop om 8 takter", "overgang om 20 sekunder") og planlegger lysshowet fremover i tid.

Spilleren er hjernen: den analyserer musikken og mater lyset. DJ-en har bare noen få knapper for å påvirke lyset. Alt skal fremstå som én pakke og ett program, og fungere offline.

## Moduler (kort)

| # | Modul | Kort |
|---|-------|------|
| 1 | 3D-lysplanlegger | Plassering, patch, roller, tilbakemelding på rigg, MVR/GDTF |
| 2 | Lampeabstraksjon | Evner (capabilities), fallbacks, sikkerhetsgrenser |
| 3 | Bibliotek og analyse | Eget arkiv, beats, seksjoner, drops, energi, toneart |
| 4 | Adaptiv spiller | Egen lydmotor, overganger, valg av neste låt |
| 5 | Hendelsestidslinje | Limet mellom spiller og lys |
| 6 | Lysregissør | Parametriske scener, variasjon, planlegging mot drops |
| 7 | DJ-knapper | 12 knapper/faders, UI + web + MIDI |
| 8 | DMX-utgang | sACN/Art-Net først, USB-DMX senere |

## Dokumentasjon

- [docs/SPEC.md](docs/SPEC.md): kravspesifikasjon
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): arkitektur
- [docs/ROADMAP.md](docs/ROADMAP.md): faser og akseptkriterier
- [docs/DECISIONS.md](docs/DECISIONS.md): beslutningslogg (ADR)
- [docs/ANALYSE.md](docs/ANALYSE.md): kjøre analysen på en musikmappe
- [docs/TIDSLINJE.md](docs/TIDSLINJE.md): skjema `timeline/0.1`
- [docs/LATENS.md](docs/LATENS.md): målte tider fra fase 2
- [docs/LYS.md](docs/LYS.md): DMX, scener og DJ-knapper
- [AGENTS.md](AGENTS.md): instrukser til AI-kodeagenter (engelsk)

## Utvikling

Utviklingsplattform er Linux; koden skal være flerplattform fra dag én. Agentinstrukser står i [AGENTS.md](AGENTS.md).

Monitoren og motoren startes hver for seg. For et raskt demoshow uten lydkort, kjør i ett terminalvindu med miljøet aktivt:

```bash
python -m nordlys_engine --serve --demo --backend null --output preview
```

For å spille **din egen musikk** (`.mp3`, `.flac`, `.wav`, `.ogg`) med ekte lyd i høyttalerne og live 3D-lysshow i takt, installer ekstra `audio` (`miniaudio`) og bruk `--play` på én låt eller en hel mappe:

```bash
python -m pip install -e "./engine[dev,audio]"
python -m nordlys_engine --serve --play "/sti/til/musikk" --output preview
```

`--play` analyserer nye filer (og cacher dem i `library.sqlite`), laster demoriggen automatisk ved `--output preview` når ingen `--rig`/`--patch` er oppgitt, og spiller ekte stereo lyd via `miniaudio`. `--demo` lager en syntetisk WAV i stedet. Hver `--serve`-kjøring skriver automatisk en lesbar Markdown-sesjonslogg i appens lokale `logs/`-mappe (stien skrives ut ved oppstart; bruk `--log-file` eller `--no-log` ved behov). Under testing kan du trykke **Mark / Merk** (hurtigtast `M`) i skallet for å bokmerke øyeblikk med låttid, takt, aktiv scene og en valgfri kommentar. sACN og Art-Net skrus på med `--output sacn` eller `--output artnet`, og peker på `127.0.0.1` til du ber om noe annet. DJ-knappene og strobe-grensen står i [docs/LYS.md](docs/LYS.md). Deretter, i `app/`:

```bash
npm run dev
```

Skallet åpner på `http://localhost:1420` og kobler til `ws://127.0.0.1:8765`. Et annet WebSocket-endepunkt kan settes med `?ws=` i adressen, og `?window=stage` åpner ren 3D-scenevisning for ekstra skjerm eller projektor.

### Motor (Python 3.12)

```bash
python3.12 -m venv .venv
```

På Windows: `py -3.12 -m venv .venv`.

Aktiver miljøet med `source .venv/bin/activate` på Linux og macOS, eller `.venv\Scripts\activate` i Windows cmd. Deretter, fra rotkatalogen:

```bash
python -m pip install -e "./engine[dev]"
```

CI installerer ikke ekstra `analysis`, `audio` eller `mix`. `audio` er `miniaudio` for lydkort-avspilling og innebygd dekoding av MP3/FLAC/WAV/OGG uten ffmpeg. `mix` er pedalboard (Rubber Band) for time-stretch. Uten det brukes overlap-add. `analysis` trengs for Beat This!, librosa, matplotlib og valgfri Demucs-stems. Uten `analysis` brukes den innebygde autokorrelasjons-slagfølgeren. Slik du kjører batch-analyse på en mappe, står i [docs/ANALYSE.md](docs/ANALYSE.md). CI spiller gjennom null-backend.

```bash
python -m pip install -e "./engine[analysis]"
nordlys-analyze "/sti/til/musikkmappa" --export "$HOME/nordlys-analyse"
```

Fra katalogen `engine/`, med miljøet aktivt:

```bash
ruff check .
ruff format --check .
mypy
pytest
```

`ruff format .` skriver om formateringen. Linjelengde er 100 (fortsatt ubekreftet, se AGENTS.md).

### Skall (Tauri 2, Svelte 5)

Svelte 5, TypeScript `strict` og Vite (ADR-015). Forutsetninger (Rust, og på Linux WebKitGTK) står i [Tauri sine prerequisites](https://v2.tauri.app/start/prerequisites/).

```bash
cd app
npm install
npm run check
npm test
npm run tauri dev
```

Hello-bygg uten installasjonspakke:

```bash
npm run tauri build -- --no-bundle
```

### Testbygg uten signering

Python-motoren følger ikke med i disse filene. Det er fase 6. Filen er bare skallet: DJ-konsollen og 3D-dansegulvet med demoriggen. Når motoren ikke kjører, sier vinduet fra og viser kommandoen som starter den.

1. Åpne fanen **Actions** på GitHub.
2. Velg arbeidsflyten **Desktop build**.
3. Åpne et grønt kjøring på `main`, eller start et med **Run workflow**.
4. Last ned artefakten `nordlys-windows-unsigned`.
5. Pakk ut. `Nordlys_*_x64-setup.exe` installerer. `nordlys.exe` kan kjøres uten installasjon.

Windows SmartScreen og bedriftens programkontroll (AppLocker eller WDAC) kan advare eller blokkere filen, fordi den ikke er signert. Det er forventet for dette testbygget. SmartScreen viser «Mer info» og «Kjør likevel» for usignerte filer. En låst kontor-PC kan nekte uansett.

Linux-artefakten heter `nordlys-linux-unsigned` (en `.deb`). macOS-artefakten heter `nordlys-macos-unsigned` (en `.app`). De er heller ikke signert.

## Lisens

Nordlys er lisensiert under GPL-3.0-or-later. Se [LICENSE](LICENSE).

## Åpne spørsmål

Se slutten av [docs/SPEC.md](docs/SPEC.md).
