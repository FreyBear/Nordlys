# Nordlys Smart DMX-lysshow

> Status: **fase 2** (3. desember 2026). Motoren publiserer en hendelsestidslinje fra lagret analyse og spiller ett dekk. Skallet viser transport og hendelser over WebSocket. Detektor, DMX og 3D-planlegger er ikke med ennå.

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
- [docs/TIDSLINJE.md](docs/TIDSLINJE.md): skjema `timeline/0.1`
- [docs/LATENS.md](docs/LATENS.md): målte tider fra fase 2
- [AGENTS.md](AGENTS.md): instrukser til AI-kodeagenter (engelsk)

## Utvikling

Utviklingsplattform er Linux; koden skal være flerplattform fra dag én. Agentinstrukser står i [AGENTS.md](AGENTS.md).

Monitoren og motoren startes hver for seg. I ett terminalvindu, med miljøet aktivt:

```bash
python -m nordlys_engine --serve --demo --backend null
```

`--demo` laster et syntetisk rutenett (ingen lydfil). `--backend null` spiller uten lydkort. Deretter, i `app/`:

```bash
npm run dev
```

Skallet kobler til `ws://127.0.0.1:8765`. Et annet WebSocket-endepunkt kan settes med `?ws=` i adressen.

### Motor (Python 3.12)

```bash
python3.12 -m venv .venv
```

På Windows: `py -3.12 -m venv .venv`.

Aktiver miljøet med `source .venv/bin/activate` på Linux og macOS, eller `.venv\Scripts\activate` i Windows cmd. Deretter, fra rotkatalogen:

```bash
python -m pip install -e "./engine[dev]"
```

Ikke installer ekstra `analysis` i CI. Det lister bare de tunge pakkene `torch`, `demucs` og `beat-this`. Ekstra `audio` (`miniaudio`) er valgfritt og brukes ikke i CI. CI spiller gjennom null-backend.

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

Installasjonsfiler er ikke satt opp ennå.

## Lisens

Nordlys er lisensiert under GPL-3.0-or-later. Se [LICENSE](LICENSE).

## Åpne spørsmål

Se slutten av [docs/SPEC.md](docs/SPEC.md).
