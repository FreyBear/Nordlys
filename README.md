# Nordlys Smart DMX-lysshow

> Status: **planleggingsfase** (dokumentasjon opprettet 2. desember 2026). Ingen kode ennå.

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
- [AGENTS.md](AGENTS.md): instrukser til AI-kodeagenter (engelsk)

## Utvikling

Utviklingsplattform er Linux; koden skal være flerplattform fra dag én. Se AGENTS.md for kommandoer (mange er foreløpig TODO).

## Lisens

> **TODO (Ingve): velg lisens.** Ingen lisens er valgt. Valget påvirker blant annet Rubber Band (GPL eller kommersiell lisens) og om programmet kan selges senere. Se DECISIONS.md, åpne spørsmål. Til du har valgt, er alle rettigheter forbeholdt, og det finnes ingen `LICENSE`-fil.

## Åpne spørsmål

Se slutten av [docs/SPEC.md](docs/SPEC.md).
