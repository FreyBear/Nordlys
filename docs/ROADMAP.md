# Veikart

Sist oppdatert: 7. desember 2026. Mål: brukbar MVP raskt, og bygge det unike først. Anbefaling fra planleggingen: start med hendelsestidslinjen og analysen, fordi alt annet bygger på dem. Tidsanslag er bevisst utelatt (ikke avklart).

## Fase 0: Repo og CI-skjelett
**Mål:** tomt, men byggbart prosjekt på alle tre OS.
- Mappestruktur (`engine/`, `app/` (Tauri), `docs/`, `tests/`), Python 3.12-prosjekt, ruff, pytest, TypeScript strict.
- GitHub Actions-matrise (Windows/macOS/Linux): lint + tester + "hello"-bygg av Tauri med sidecar.
**Akseptkriterier:** CI grønn på alle tre OS; `pytest` kjører; Tauri-app starter og viser status fra engine over WebSocket.

## Fase 1: Analyseprototype (20–30 låter)
**Mål:** bevise at beats, seksjoner og drops kan finnes pålitelig.
- Pipeline: Beat This!, librosa, valgfri Demucs; egen struktur- og droplogikk; lagring i SQLite.
- Enkel CLI + visualisering (plott av energi og markører).
- Testsett på 20–30 låter (lagres utenfor repoet) med manuelt merkede fasitpunkter.
**Akseptkriterier:** BPM/downbeats stemmer på manuelt kontrollert testsett; andel korrekt detekterte drops og build-ups måles og rapporteres (terskel avtales med Ingve etter første måling `[?]`); analyse gjenopptakbar; resultat reproduserbart.

**Status:** pipelinen, CLI-en, SQLite og PNG-plottet er implementert. CI sjekker BPM og drop på syntetisk lyd, uten modellnedlasting. Et manuelt merket sett på 20–30 låter er ikke målt. Terskelen er fortsatt åpen. Hvordan Ingve kjører det, står i [ANALYSE.md](ANALYSE.md).

## Fase 2: Hendelsestidslinje + enkel spiller
**Mål:** kjernen: spiller publiserer framtidshendelser.
- Skjema `timeline/0.1`, intern buss, OSC + WebSocket ut.
- Enkel egen spiller (ett dekk, spill/pause/seek) med masterklokke; valg av lydbackend etter latenstest.
- Monitor-UI som viser hendelser.
**Akseptkriterier:** `beat`, `bar`, `phrase`, `drop_in`, `energy` publiseres korrekt mot analysen; timing og latens **måles og dokumenteres** (mål i SPEC pkt. 10); dokumentert skjema.

**Status 3. desember 2026:** Skjema `timeline/0.1`, intern buss, OSC, WebSocket, ett dekk (spill/pause/spol) og monitor-UI er implementert. Tidslinjen leser fase 1-lageret (`analysis/0.1`). Målingene står i [LATENS.md](LATENS.md). Lyd mot et fysisk lydkort og lyd-til-lys via DMX er ikke målt.

## Fase 3: DMX-ut, lampemodell, ~10 scener og DJ-knapper
**Mål:** et første fungerende lysshow.
- sACN/Art-Net, `NullOutput`/`PreviewOutput`, fixture-modell med evner, fallbacks og **sikkerhetsgrenser** (inkl. strobe).
- Lamper fra OFL/GDTF; enkel manuell patch (uten 3D ennå).
- Ca. 10 parametriske scener, regissør med fraseskifter, planlegging mot drop, antigjentakelse.
- DJ-knapper (alle 12) i UI, web-remote og MIDI-mapping (minst grunnfunksjon).
**Akseptkriterier:** show kjører mot ekte lamper eller simulator; strobe aldri over grensen (automatisk test); black/punch/blitz kan ikke bli stående på; scener fungerer på rigger med ulike evner (fallbacks testet); drop gir planlagt build-up og smell.

**Status 3. desember 2026:** sACN, Art-Net, `NullOutput` og `PreviewOutput` er med. Sikkerhetsporten har strobe-tak 10 Hz og følsom innstilling 3 Hz. OFL-JSON og GDTF kan leses. Patchen ligger i SQLite. Ti scener pluss build-up, blackout og drop-smell. Regissøren bytter på fraser, planlegger build-up og smell mot `drop_in`, og unngår nylig brukte scener. Alle 12 DJ-kontrollene finnes i Svelte-UI, på web-remoten og i et MIDI-kart. Black, punch og blitz er momentary. 3D og ekte lamper er ikke kjørt; showet går mot forhåndsvisningen. Se [LYS.md](LYS.md).

## Fase 4: Overganger og neste-låt-nivåer
**Mål:** profesjonell automiks.
- To+ dekk, time-stretch, EQ; overgangstyper: beatmatchet crossfade, EQ/bass-swap, echo-out, cut on drop.
- "Gå videre nå" med planlegging av beste overgangspunkt; planversjonering.
- Nivåer: Safe, Steered, Exploratory, Manual.
- Lysovergang følger låtovergang.
**Akseptkriterier:** overganger ligger på fraseskifter; ingen hørbare klikk/feil (lyttetest av Ingve); "gå videre nå" gir overgang på neste gode punkt og oppdatert tidslinje; nivåene gir målbart ulike valg (enhetstester på selector).

**Status 3. desember 2026:** To eller flere dekk, time-stretch (pedalboard/Rubber Band når ekstra `mix` er med, ellers overlap-add) og EQ. Overgangstyper: beatmatchet crossfade, bass-swap, echo-out og cut on drop, alle på neste frasegrense. «Gå videre nå» øker `plan_version` og publiserer `transition_in`. Nivåene Safe, Steered, Exploratory og Manual er enhetstestet og velger ulike spor. Lyset blander under låtovergangen. Klikk sjekkes automatisk på syntetisk lyd. Lyttetesten er Ingves. Failsafe ved motorkrasj er med (ADR-029).

## Fase 5: 3D-planlegger og riggfeedback
**Mål:** plassering, roller, tilbakemelding og live simulator uten lamper.
- Three.js-scene, plassering/patch, MVR import/eksport (`pymvr`), GDTF/OFL-bibliotek.
- Automatiske roller, tilbakemelding (symmetri, dekning, front, manglende evner, overlapp).
- Live lyssimulator drevet av `PreviewOutput` (samme DMX-utgang som lampene): stråler, farger, bevegelse og strobe. Hele show kan prøves med musikk uten maskinvare (også til undervisning).
**Akseptkriterier:** rigg kan lagres/åpnes som MVR og leses av minst ett annet program `[?]`; kjente testrigger gir forventede advarsler; simulatoren følger DMX-data (stråle, farge, bevegelse, strobe) slik at et show kan kjøres med musikk uten fysisk utstyr.

**Status 7. desember 2026:** Skallet er en «Aurora Booth» DJ-konsoll med bryter mellom Autopilot og Manuell DJ-modus (to dekk med jogghjul, 3-bånds mikser og parallelle bølgeformer) og avtakbar 3D-visning (Av / Dokket / Eget vindu `?window=stage`, ADR-036). 3D-planleggeren viser et fritt DJ-dansegulv uten påtvungne trosser, med volumetriske stråle-shadere, gulv-lysflekker, linseglød, røyktåke, ett-klikks auto-plassering og automatisk gulv-/tak-orientering ved flytting. Lysregissøren kompilerer 12 rollebaserte, romlig symmetriske scener med 6 bevegelsesfigurer og 16-bit pan/tilt (ADR-037). `--play` spiller egne lydfiler i stereo via `miniaudio` sammen med 3D-forhåndsvisningen. Biblioteket er de innebygde profilene pluss noen små Nordlys-eksempler i OFL-JSON og GDTF (OFL-korpuset følger ikke med). Roller settes automatisk og kan overstyres; kjente testrigger gir de ventede advarslene. Rigg lagres og åpnes som MVR via `pymvr`; ekstern åpning i f.eks. Blender er fortsatt `[?]`. UI-språket er engelsk som standard, med norsk bokmål i innstillingene. Se [LYS.md](LYS.md).

## Fase 6: Pakking og installasjonsfiler
**Mål:** ett installerbart program per OS.
- PyInstaller-sidecar, Tauri-bundles (`.msi/.exe`, `.dmg`, `.AppImage/.deb`), tekniker-modus med passord.
- Offline lampebibliotek med; målt installasjonsstørrelse.
**Akseptkriterier:** ren maskin per OS (minst Linux og ett av Windows) installerer og kjører uten ekstra oppsett; fungerer offline; GPU-fallback til CPU verifisert.

## Senere
- USB-DMX (Enttec m.fl., `pyftdi`) per OS.
- Flere scener og stiler/sjangerprofiler.
- Valgfri **Spotify/loopback-modus** (live-analyse, uten framtidsblikk).
- Manuell korrigering av analyse, ekstern metadataberikelse.
- Eventuell åpen standard for tidslinjeskjemaet.

## Åpent
- Tidsplan og ressurser.
- Terskler for detekteringskvalitet.
