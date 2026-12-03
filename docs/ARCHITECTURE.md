# Arkitektur

Sist oppdatert: 3. desember 2026. Status: **utkast**. Identifikatorer og kodenavn er på engelsk. Se [SPEC.md](SPEC.md) for krav og [DECISIONS.md](DECISIONS.md) for begrunnelser.

## 1. Oversikt

Ett installerbart program består av to prosesser som brukeren oppfatter som én:

- **Shell (Tauri, Rust + web-UI):** vindu, UI (TypeScript, Three.js for 3D), starter og stopper motoren.
- **Engine (Python-sidecar, pakket med PyInstaller):** eier all logikk: analyse, lydmotor, tidslinje, regissør, DMX.

Kommunikasjon: **WebSocket med JSON** mellom UI og engine på localhost (tilfeldig port + engangstoken som shell sender ved oppstart `[?]`). Samme API brukes av web-remoten for nettbrett/mobil (egen, begrenset rolle).

```mermaid
flowchart LR
  subgraph Shell["Tauri shell"]
    UI["Web UI (TypeScript, Three.js)"]
    Core["Tauri core (Rust): start/stop sidecar"]
  end
  subgraph Engine["Python engine (PyInstaller sidecar)"]
    API["API server (WebSocket/JSON)"]
    Lib["library + analysis"]
    Audio["audio engine"]
    Plan["transition planner"]
    Sel["track selector"]
    Bus["event timeline / bus"]
    Dir["light director"]
    Fix["fixture model"]
    Out["DMX output"]
    Ctl["control surface"]
  end
  UI <-->|WebSocket JSON| API
  Core -->|spawn / stop| Engine
  Ctl --> API
  Lib --> Sel --> Plan --> Audio
  Plan --> Bus
  Audio --> Bus
  Bus --> Dir --> Fix --> Out
  Out -->|sACN / Art-Net| Lamps[(Fixtures)]
  Out --> UI
  Remote["Tablet/phone web remote"] <--> API
  MIDI["MIDI controller"] --> Ctl
```

## 2. Engine-komponenter

Python-prosjektet ligger i `engine/` med src-layout. Importpakken heter `nordlys_engine` (distribusjonsnavn `nordlys-engine`). Komponentene under er moduler i den pakken (ADR-013):

| Komponent (pakke) | Ansvar | Hovedavhengigheter |
|---|---|---|
| `library` | Indeksere arkiv, lese tagger, lagre analyse i SQLite | `mutagen`, `sqlite3` |
| `analysis` | Beats/downbeats, energi, toneart, stems, struktur (egen logikk) | Beat This!, librosa, Demucs, PyTorch, NumPy |
| `audio` | Dekk, miksing, EQ, time-stretch, utgang | miniaudio eller sounddevice, Rubber Band |
| `transitions` | Planlegge overgangstype og tidspunkt | egen kode |
| `selector` | Neste-låt-valg (Safe/Steered/Exploratory/Manual) | egen kode |
| `timeline` | Hendelsesbuss, planer, versjonering, OSC/WS-ut | `python-osc` `[?]` |
| `director` | Scenebibliotek, antigjentakelse, planlegging mot drops | egen kode |
| `fixtures` | Evner, klasser, roller, sikkerhetsgrenser, profiler | OFL-data, `pygdtf`, `pymvr` |
| `dmx` | Universer, rammer, sACN/Art-Net, senere USB | `sacn`, egen Art-Net, `pyftdi` (senere) |
| `control` | MIDI og web-remote til kommandoer | `mido`/`python-rtmidi` `[?]` |
| `api` | WebSocket-server for UI/remote | `websockets` eller FastAPI `[?]` |
| `platform` | **Alle** OS-spesifikke adaptere | `platformdirs` |

Valg merket `[?]` er ikke endelige; avklares i implementasjon og logges i DECISIONS.md.

### 2.1 Analyse (`analysis`)
Pipeline per fil (idempotent, versjonert). Kommandoen er `nordlys-analyze`. Se [ANALYSE.md](ANALYSE.md).
1. Dekode til mono float. PCM WAV leses med standardbiblioteket. Andre formater går via librosa (analysetillegget). Felles samplerate er 22 050 Hz. Dette velger ikke avspillingsbackend.
2. Beats og downbeats med **Beat This!** (`final0`, `dbn=False`, slik at madmom ikke lastes). Uten pakken: autokorrelasjon på onset-styrke. Den fallbacken antar 4/4 når den skal gjette downbeats ut fra aksenter.
3. Spektrogram med **librosa** når den er installert, ellers NumPy (samme FFT-størrelse, hopp og Hann-vindu). Energikurve og bånd (lav 20–150 Hz, midt 150–2000 Hz, høy 2000–10 000 Hz) og onset-tetthet regnes av Nordlys på det spektrogrammet.
4. Stems med **Demucs** bare når `--stems` er satt. Modellen er `htdemucs` (ikke kvantisert; `diffq` er CC BY-NC og brukes ikke). `shifts=0` så kjøringen er deterministisk. Bass-energi og tromme-onset erstatter da miksens lavbånd og onset-tetthet.
5. **Strukturlogikk (egen):** fraser fra downbeats, vanligvis 8 takter, 16 når takt-energien gjentar seg tydeligere der. `buildup` er stigende høybånd eller onset-tetthet som ender i et drop. `drop` er et hopp i lavbånd og totalenergi som holder seg, etter en slik stigning eller etter at bassen har vært borte. `breakdown` er et strekk midt i låta med lav bass og lav onset-tetthet. Ingen modell merker "drop". Vers og refreng merkes ikke.
6. Toneart og Camelot-kode med Krumhansl–Kessler-profiler på et kroma (ADR-018). Essentia brukes ikke. Metoden er foreløpig.
7. Lagre i SQLite med analyseversjon `phase1-1` og skjema `analysis/0.1`. Samme hash og samme versjon hoppes over, så en mappejobb kan tas opp igjen. `--force` analyserer på nytt.

### 2.2 Lydmotor (`audio`)
- To+ dekk, felles masterklokke i samples; all hendelsestid avledes fra denne.
- Time-stretch med **Rubber Band**; EQ per dekk (for bass-swap); effektkjede for echo-out.
- Valg mellom `miniaudio` og `sounddevice` tas i fase 2 etter latenstest (ADR kommer).
- Lyd-I/O er isolert bak `AudioBackend`-grensesnitt (adapter).

### 2.3 Overgangsplanlegger og valg av neste låt
- `TransitionPlanner.plan(current, next, now, mode)` returnerer en `TransitionPlan` (type, startpunkt i takter/sekunder, varighet, tempojustering, EQ-automatisering). Kandidatpunkter er fraseskifter/seksjonsgrenser.
- `TrackSelector` bruker BPM-avstand, Camelot-nærhet, energiforskjell og (valgfritt) sjanger; nivå styrer vekter og tilfeldighet.
- "Gå videre nå" kaller planleggeren på nytt og publiserer **ny planversjon**.

### 2.4 Hendelsesbuss og tidslinje (`timeline`)
Se pkt. 4. In-process pub/sub (asyncio) + brokere til OSC og WebSocket.

### 2.5 Lysregissør og lampemodell
- `Fixture` har `capabilities: set[Capability]`, `role`, `position`, `groups`, `limits`.
- Scener uttrykkes som `SceneSpec(palette, movement, intensity_pattern, reactions)` og **kompileres** til `CapabilityFrame` per rolle/gruppe; `fixtures` oversetter til kanaler per lampeprofil og håndhever `SafetyLimits` før DMX.
- Kilder til profiler: Open Fixture Library (JSON), GDTF (via `pygdtf`). Rigg: MVR (via `pymvr`).

### 2.6 DMX (`dmx`)
- `DmxOutput`-grensesnitt: `send_frame(universe: int, data: bytes)`. Implementasjoner: `SacnOutput`, `ArtNetOutput`, `NullOutput`, `PreviewOutput` (til 3D), senere `FtdiOutput`.
- Rammegenerator med fast takt (mål 40 Hz, `[skal måles]`).

### 2.7 Kontrollflater (`control`)
- Alle DJ-knapper er **kommandoer** (`master`, `black`, `punch`, `blitz`, `energy`, `hold`, `next_scene`, `buildup`, `tap_tempo`, `color_preset`, `smoke`, `house_light`) uavhengig av inngang (UI, MIDI, web).
- Prioritet: safety > black/hold > DJ > director.

## 3. Frontend (shell)

- Tauri (Rust) + web-UI i Svelte 5 og TypeScript (strict), med Vite. Se ADR-015.
- 3D-planlegger og live simulator med **Three.js**. Simulatoren tegner stråler, farger, bevegelse og strobe fra samme DMX-utgang som sendes til lampene, slik at et show kan prøves med musikk uten maskinvare (SPEC M1.12).
- To UI-moduser: **Operator** (få kontroller) og **Technician** (bak passord).
- Web-remote: lettvekts side servert av engine for nettbrett/mobil.

## 4. Hendelsestidslinje: skjemautkast

Alle meldinger er JSON. Felter er et **utkast** og kan endres (versjonér med `schema`).

```json
{
  "schema": "timeline/0.1",
  "type": "drop_in",
  "t_ms": 123456,
  "plan_version": 17,
  "track_id": "isrc:NOXXX2600001",
  "data": { "bars": 8, "at_ms": 139200, "confidence": 0.82 }
}
```

```json
{
  "schema": "timeline/0.1",
  "type": "beat",
  "t_ms": 123456,
  "plan_version": 17,
  "data": { "bpm": 126.0, "beat_in_bar": 3, "bar": 41, "phrase_bar": 9 }
}
```

```json
{
  "schema": "timeline/0.1",
  "type": "transition_in",
  "t_ms": 123456,
  "plan_version": 18,
  "data": {
    "seconds": 20.0,
    "kind": "eq_swap",
    "from_track": "sha256:ab12…",
    "to_track": "sha256:cd34…",
    "revises": 17
  }
}
```

```json
{
  "schema": "timeline/0.1",
  "type": "energy",
  "t_ms": 123456,
  "plan_version": 18,
  "data": { "now": 0.64, "horizon": [{ "in_ms": 4000, "level": 0.8 }, { "in_ms": 8000, "level": 1.0 }] }
}
```

Regler:
- `t_ms` er spillerens masterklokke i millisekunder; konsumenter planlegger mot `at_ms`.
- `plan_version` øker når planen endres; en hendelse med `revises` erstatter tidligere.
- OSC-adresser speiler `type`, f.eks. `/timeline/drop_in <bars> <at_ms>` (utkast).
- Horisont (hvor langt frem planen publiseres) er `[?]`; startforslag 16–32 takter.

## 5. Datalagring

- **SQLite** for bibliotek og analyse (tabeller: `tracks`, `analyses`, `beats`, `energy`, `sections`, `phrases`, `schema_meta`). Slag og energikurver ligger som JSON-tekst, ikke komprimert BLOB (ADR-017). `transitions_log` kommer med spilleren. Filen er `library.sqlite` i `user_data_dir`.
- **MVR-filer** for rigger (lagres som filer, ikke i DB).
- Innstillinger (TOML/JSON) og app-data i mapper fra `platformdirs` (`user_data_dir`, `user_config_dir`, `user_cache_dir`).
- Lydfiler ligger der brukeren har dem; de kopieres aldri inn i appens data.
- Migrasjoner: enkel versjonstabell; skjemaendringer krever migrasjonsskript.

## 6. Flerplattform-regler

1. Filstier med `pathlib`; aldri hardkodede `/` eller `\`.
2. Standardmapper via `platformdirs`.
3. **Ingen OS-spesifikk kode utenfor `nordlys_engine.platform`** (katalog `engine/src/nordlys_engine/platform/`). Alle OS-avhengige ting (lydbackend-valg, USB-rettigheter, MIDI-backend, autostart) går bak et grensesnitt med implementasjon per OS.
4. Nettverk-DMX først; USB-DMX har ulike drivere og kommer senere.
5. Alle avhengigheter MÅ ha wheels/pakker for Windows, macOS og Linux, ellers kreves adapter og ADR.
6. Ingen antakelser om linjeskift, kodesider eller filsystem-skille mellom store/små bokstaver.
7. GPU-valg (CUDA/MPS/CPU) detekteres ved kjøring med CPU som fallback.

## 7. Bygg, test og CI

- **Utvikling:** Linux. 
- **GitHub Actions** (`.github/workflows/ci.yml`): matrise `ubuntu-latest`, `windows-latest` og `macos-latest`. CI kjører ruff, mypy og pytest for motoren, og for skallet Vitest, `svelte-check` og et hello-bygg uten installasjonspakke (`tauri build --no-bundle`). Ekstra `analysis` (`torch`, `demucs`, `beat-this`, `librosa`) installeres ikke. Tester merket `heavy` hoppes over. PyInstaller-sidecar og OS-installasjonspakker kommer i senere faser.
- **Docker:** kun for (a) **batch-analyse** av store arkiv uten lyd/skjerm og (b) **CI/bygg-miljø**. Ikke for selve programmet, fordi det trenger direkte tilgang til lyd, USB, nettverk, GPU og vindu, og må installeres med én fil.
- Lyd/DMX-tester kjøres mot `NullOutput`/virtuelle backends i CI.

## 8. Sikkerhet og robusthet

- Safety-laget (grenser, strobe) ligger **mellom regissør og DMX-ramme**; kan ikke omgås av scener eller knapper.
- Engine-API lytter kun på localhost; web-remote krever PIN `[?]`.
- Failsafe ved engine-død `[?]` (avklares; se SPEC M8.4).

## 9. Lisensnotater

| Komponent | Lisens (etter vår forundersøkelse) | Merknad |
|---|---|---|
| Beat This! | MIT | OK. Checkpoint `final0` lastes ned ved første kjøring. DBN/madmom brukes ikke |
| Demucs | MIT | OK. Bare `htdemucs`. Kvantiserte modeller trekker inn diffq (CC BY-NC) og brukes ikke |
| diffq | CC BY-NC 4.0 | **Unngås** |
| librosa | ISC | OK. Valgfritt analysetillegg; NumPy-STFT er fallback |
| NumPy | BSD-3-Clause | OK. Alltid installert |
| mutagen | GPL-2.0-or-later | OK sammen med GPL-3.0-or-later (ADR-020) |
| matplotlib | Matplotlib License (PSF-basert) | OK. PNG-eksport; med i analysetillegget og i `dev` |
| Rubber Band | **GPL** (kommersiell lisens kan kjøpes) | Forenlig med programmets GPL-3.0-or-later (ADR-012) |
| Essentia | AGPL / kommersiell, noen modeller ikke-kommersielle | **Unngås** (modellene har ikke-kommersielle vilkår) |
| madmom | Modeller under ikke-kommersiell lisens | **Unngås** |
| AmadeusDMX | MIT (valgfrie instrumentmodeller ikke-kommersielle) | Idébank; ikke avhengighet |
| Show Designer Pro | Prosperity (ikke-kommersiell) | Ikke gjenbrukt |
| Mixxx | GPL-2.0+ | **Droppet** som komponent (se under) |
| BlenderDMX | GPL-3.0 | **Droppet** som komponent |
| Open Fixture Library | MIT-data, se repoet `[?]` | Sjekk betingelser ved pakking |

Lisenser for Beat This!, Demucs, diffq, librosa, NumPy, mutagen og matplotlib er sjekket mot prosjektets egen lisensfil eller PyPI-metadata 3. desember 2026. De eldre radene er hentet fra rapportene og skal fortsatt verifiseres mot kilden før første release.

**Hvorfor Mixxx og BlenderDMX er droppet:** Begge er egne, store programmer med eget vindu. Målet er ett program, én installasjon, begrenset UI og full kontroll over overgangene. Mixxx kan heller ikke gi seksjons-/dropkontroll eller fraseriktige overganger, og mangler OSC/Link i stabil versjon. BlenderDMX er et Blender-tillegg; 3D-visningen lages i stedet med Three.js. Se ADR-003.

## 10. Åpne arkitekturspørsmål

- miniaudio vs. sounddevice (latenstest).
- API-server: `websockets` vs. FastAPI.
- Sikring av localhost-API og web-remote.
- Horisont og oppdateringsrate for hendelser.
- Om Krumhansl–Kessler (ADR-018) skal byttes ut med en bedre toneartsmetode. Essentia er fortsatt ute.
