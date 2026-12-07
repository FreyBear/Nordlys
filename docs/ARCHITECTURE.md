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
| `audio` | Dekk, miksing, EQ, time-stretch, utgang | miniaudio (ADR-023), pedalboard/Rubber Band (ADR-030) |
| `transitions` | Planlegge overgangstype og tidspunkt | egen kode |
| `selector` | Neste-låt-valg (Safe/Steered/Exploratory/Manual) | egen kode |
| `timeline` | Hendelsesbuss, planer, versjonering, OSC-ut | `python-osc` (ADR-022 for WebSocket) |
| `director` | Scenebibliotek, antigjentakelse, planlegging mot drops | egen kode |
| `fixtures` | Evner, klasser, roller, sikkerhetsgrenser, profiler | OFL-JSON (egen leser), `pygdtf` |
| `dmx` | Universer, rammer, sACN/Art-Net, senere USB | `sacn`, `stupidartnet`, senere `pyftdi` |
| `control` | MIDI og web-remote til kommandoer | `mido`; `python-rtmidi` valgfritt |
| `api` | WebSocket-server for UI/remote | `websockets` (ADR-022). FastAPI kan komme senere |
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
- To eller flere dekk. Masterklokken er det utgående dekkets rammeteller til miksen er ferdig, og deretter det inngående dekkets posisjon. Planversjonen øker ved byttet.
- Time-stretch med Rubber Band via `pedalboard` når ekstra `mix` er installert (ADR-030). Uten ekstra: overlap-add. Maks avvik er 8 % (ADR-031). Halv- og dobbelttempo strekkes ikke.
- EQ er tre bånd (lavpass 150 Hz, høypass 4 kHz, midt er resten) med biquad fra Audio EQ Cookbook. Bass-swap bruker båndene. Echo-out er et punkt-åttendedels delay.
- Lydbackend er **miniaudio** (ADR-023), valgfritt ekstra `audio`. CI og maskiner uten enhet bruker `NullBackend`.
- Lyd-I/O er isolert bak `AudioBackend`. OS-enheten åpnes fra `nordlys_engine.platform.miniaudio_output`.

### 2.3 Overgangsplanlegger og valg av neste låt
- `plan_transition(current, next, now)` returnerer en `TransitionPlan`: type, start på en frasegrense, varighet, inngang på neste låt og tempo-forhold. Typen følger seksjonen på den grensen (ADR-031).
- `choose` bruker BPM-avstand (halv- og dobbelttempo foldet inn), Camelot-avstand, energiforskjell og seksjon. Nivået styrer portene og vektene. Manual returnerer valgt `track_id`.
- "Gå videre nå" planlegger neste frase, øker `plan_version` og publiserer `transition_in`. Valget logges i `transitions_log`.

### 2.4 Hendelsesbuss og tidslinje (`timeline`)
Se pkt. 4 og [TIDSLINJE.md](TIDSLINJE.md). In-process pub/sub, pluss OSC (`python-osc`) og WebSocket (`websockets`). Bussen kalles på den tråden som publiserer. Abonnenter skal ikke blokkere.

### 2.5 Lysregissør og lampemodell
- `Fixture` har evner, klasse, rolle og grenser. Posisjon, rotasjon og om lampen henger, ligger på riggen (ADR-032) og følger med inn i regissøren for romlig symmetri (ADR-037).
- Tolv vanlige scener pluss build-up, drop-smell og blackout. En scene kompileres lagvis per rolle (`front`, `wash`/`floor`, `side`/`back`, `effect`, `strobe`/`blinder`, `audience`), med seks bevegelsesfigurer (`still`, `sweep`, `figure8`, `circle`, `fan`, `tilt_wave`) og speiling over midtlinjen (ADR-037). `fixtures` oversetter til kanaler, inkludert 16-bit `pan_fine`/`tilt_fine` når lampeprofilen har dem. Manglende farge blir intensitet, manglende strobe blir blink, manglende pan/tilt blir stående.
- `SafetyGate` ligger etter kompileringen og før enhver `DmxOutput`. Strobe-taket er 10 Hz, med 3 Hz som følsom innstilling (ADR-025).
- Profiler: Open Fixture Library (JSON, egen leser) og GDTF (`pygdtf`). Patchen er rader i `patch.sqlite` (ADR-027). Rigg med plassering lagres som MVR via `pymvr` (ADR-032). OFL-korpuset følger ikke med. Noen små egenproduserte profiler gjør det.

### 2.6 DMX (`dmx`)
- `DmxOutput`: `send_frame(universe, data)`. `SacnOutput` (`sacn`), `ArtNetOutput` (`stupidartnet`), `NullOutput`, `PreviewOutput`. USB senere.
- Standard utgang er null. Nettverk er opt-in og peker på `127.0.0.1` til operatøren ber om noe annet (ADR-026).
- `--serve` renderer med mål 40 Hz. Tallet er ikke målt.
- `PreviewOutput` speiles som `preview/0.1` på WebSocket etter sikkerhetsporten. 3D-visningen leser de bytene. Riggdokumentet er `rig/0.1` på samme socket.

### 2.7 Kontrollflater (`control`)
- Alle DJ-knapper er kommandoer (`master`, `black`, `punch`, `blitz`, `energy`, `hold`, `next_scene`, `buildup`, `tap_tempo`, `color_preset`, `smoke`, `house_light`) uavhengig av inngang (UI, MIDI, web).
- Punch, blitz, black og build-up er momentary og slippes når klienten kobles fra (ADR-028).
- Prioritet: safety > black/hold > DJ > director.
- MIDI-kart med `mido`. Fysisk port bare via `nordlys_engine.platform` og ekstra `midi`.
- Web-remote: HTML og WebSocket på egen port, PIN, av som standard.

## 3. Frontend (shell)

- Tauri (Rust) + web-UI i Svelte 5 og TypeScript (strict), med Vite og et gjennomgående mørkt designspråk («Aurora Booth», `app/src/theme.css`). Se ADR-015 og ADR-036.
- DJ-konsollen (hovedfanen) har bryter mellom **Autopilot** og **Manuell DJ-modus** (to dekk med jogghjul, 3-bånds EQ-mikser, crossfader og parallelle bølgeformer) samt en kompakt 12-kontrolls DJ-lyslinje. Røyk-knappen vises bare når riggen har en røykmaskin.
- 3D-planlegger og live simulator med **Three.js** 0.187 (ADR-032). `OrbitControls` og `TransformControls` fra samme pakke styrer blikk og flytting. Simulatoren tegner stråler, farger, bevegelse og strobe fra samme DMX-utgang som sendes til lampene, slik at et show kan prøves med musikk uten maskinvare (SPEC M1.12). I DJ-visningen er 3D-forhåndsvisningen av som standard, og kan dokkes inn eller åpnes i et eget vindu (`?window=stage`) som speiler rigg og DMX-rammer (ADR-036). Uten motor tegnes demoriggen med et rolig bilde (ADR-035). Mangler WebGL, vises en tekst. Tekstene er engelsk som standard og norsk bokmål via `svelte-i18n` (ADR-033). Skallet har fanene Show, Rigg, Bibliotek og Innstillinger.
- To UI-moduser: **Operator** (få kontroller) og **Technician** (bak passord).
- Web-remote: lettvekts side servert av engine for nettbrett/mobil.

## 4. Hendelsestidslinje: `timeline/0.1`

Skjemaet er fastlagt for fase 2 (ADR-024). JSON Schema ligger i [schemas/timeline-0.1.schema.json](schemas/timeline-0.1.schema.json). Felt, OSC-argumenter og SQLite-tabellene er forklart i [TIDSLINJE.md](TIDSLINJE.md).

Alle meldinger er JSON. `t_ms` er masterklokken i hele millisekunder. `horizon_ms` er hvor langt frem planen gjelder (standard 16 takter). Konsumenter planlegger et drop mot `at_ms`.

```json
{
  "schema": "timeline/0.1",
  "type": "drop_in",
  "t_ms": 16000,
  "plan_version": 1,
  "track_id": "synthetic:grid",
  "horizon_ms": 16000,
  "data": { "bars": 8, "at_ms": 32000, "confidence": 1.0 }
}
```

```json
{
  "schema": "timeline/0.1",
  "type": "beat",
  "t_ms": 1500,
  "plan_version": 1,
  "track_id": "synthetic:grid",
  "horizon_ms": 32000,
  "data": { "bpm": 120.0, "beat_in_bar": 4, "bar": 1, "phrase_bar": 1 }
}
```

```json
{
  "schema": "timeline/0.1",
  "type": "energy",
  "t_ms": 0,
  "plan_version": 1,
  "track_id": "synthetic:grid",
  "horizon_ms": 32000,
  "data": { "now": 0.2, "horizon": [{ "in_ms": 2000, "level": 0.2 }, { "in_ms": 4000, "level": 0.2 }] }
}
```

`transition_in` og `track_change` er med i `timeline/0.1` fra fase 4. `transition_in` annonseres når planen lages: `t_ms` er klokken da, `data.at_ms` er frasegrensen, `data.seconds` er hvor lenge det er dit, `data.kind` er typen. `track_change` sendes når det inngående dekket overtar klokken. Begge øker `plan_version` og setter `revises`.

Regler:
- `t_ms` er spillerens masterklokke i millisekunder. For `drop_in` planlegger konsumenten mot `at_ms`.
- `plan_version` øker når planen endres. Feltet `revises` peker på versjonen som erstattes.
- OSC-adresser speiler `type`. `drop_in` sendes som `/timeline/drop_in <bars> <at_ms> <t_ms> <confidence>`.
- Standardhorisonten er 16 takter (ADR-024). Tidslinjen leser `analysis/0.1` fra fase 1-lageret.

## 5. Datalagring

- **SQLite** for bibliotek og analyse (tabeller: `tracks`, `analyses`, `beats`, `energy`, `sections`, `phrases`, `schema_meta`, `transitions_log`). Slag og energikurver ligger som JSON-tekst, ikke komprimert BLOB (ADR-017). Tidslinjen leser samme dokument (ADR-024). `transitions_log` skrives når «gå videre nå» planlegger en overgang (skjemaversjon 2). Filen er `library.sqlite` i `user_data_dir`.
- **MVR-filer** for rigger (lagres som filer, ikke i DB). `pymvr` skriver og leser dem (ADR-032).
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
- **GitHub Actions** (`.github/workflows/ci.yml`): matrise `ubuntu-latest`, `windows-latest` og `macos-latest`. CI kjører ruff, mypy og pytest for motoren, og for skallet Vitest, `svelte-check` og et hello-bygg uten installasjonspakke (`tauri build --no-bundle`). Ekstra `analysis` (`torch`, `demucs`, `beat-this`, `librosa`) installeres ikke. Tester merket `heavy` hoppes over. `.github/workflows/desktop.yml` bygger usignerte testpakker og laster dem opp som artefakter (ADR-034). Python-sidecar og en signert installasjon er fortsatt fase 6.
- **Docker:** kun for (a) **batch-analyse** av store arkiv uten lyd/skjerm og (b) **CI/bygg-miljø**. Ikke for selve programmet, fordi det trenger direkte tilgang til lyd, USB, nettverk, GPU og vindu, og må installeres med én fil.
- Lyd/DMX-tester kjøres mot `NullOutput`/virtuelle backends i CI.

## 8. Sikkerhet og robusthet

- Safety-laget (grenser, strobe) ligger **mellom regissør og DMX-ramme**; kan ikke omgås av scener eller knapper.
- Engine-API lytter kun på localhost; web-remote krever PIN `[?]`.
- Failsafe når motoren dør: keeper-prosessen holder siste look og toner til arbeidslys (ADR-029). Skallet sender ikke DMX. Lampens DMX-loss-innstilling er siste ledd hvis også keeperen dør.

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
| websockets | BSD-3-Clause | OK (ADR-022). Sjekket mot PyPI 17.4 |
| python-osc | Unlicense | OK. Sjekket mot PyPI 1.10.3 |
| miniaudio | MIT | Valgfritt `audio`-ekstra (ADR-023). Sjekket mot PyPI 1.73 |
| sacn | MIT | sACN/E1.31 (ADR-026). Sjekket mot PyPI 1.11.0 |
| stupidartnet | MIT | Art-Net (ADR-026). Sjekket mot PyPI 1.6.0 |
| pygdtf | MIT | GDTF-leser (ADR-027). Sjekket mot GitHub LICENSE 2026-12-03, utgivelse 1.4.5 |
| pymvr | MIT | MVR-leser og -skriver (ADR-032). Sjekket mot LICENSE i pymvr 1.0.7, 2026-12-03 |
| Three.js | MIT | 3D-visning i skallet (ADR-032). Sjekket mot `license`-feltet i three 0.187.0 |
| svelte-i18n | MIT | UI-tekst, engelsk og norsk (ADR-033). Sjekket mot `license`-feltet i 4.0.1 |
| mido | MIT | MIDI-meldinger (ADR-028). Sjekket mot PyPI 1.3.3 |
| python-rtmidi | MIT | Valgfritt `midi`-ekstra. Sjekket mot PyPI 1.5.8. Ikke i CI |
| sounddevice | MIT | Vurdert, ikke tatt inn. Sjekket mot PyPI 0.5.6 |
| jsonschema | MIT | Bare dev/test, for å sjekke tidslinjeskjemaet |
| Rubber Band | **GPL-2.0-or-later** (kommersiell lisens kan kjøpes) | Forenlig med programmets GPL-3.0-or-later (ADR-012). Brukes via pedalboard (ADR-030) |
| pedalboard | GPL-3.0 | Valgfritt `mix`-ekstra (ADR-030). Sjekket mot PyPI 0.9.26, 2026-12-03. Hjul for Linux, macOS og Windows. Inneholder Rubber Band og FFTW (GPL-2.0-or-later) |
| FFTW | GPL-2.0-or-later | Med i pedalboard-hjulet, ikke en egen avhengighet |
| Essentia | AGPL / kommersiell, noen modeller ikke-kommersielle | **Unngås** (modellene har ikke-kommersielle vilkår) |
| madmom | Modeller under ikke-kommersiell lisens | **Unngås** |
| AmadeusDMX | MIT (valgfrie instrumentmodeller ikke-kommersielle) | Idébank; ikke avhengighet |
| Show Designer Pro | Prosperity (ikke-kommersiell) | Ikke gjenbrukt |
| Mixxx | GPL-2.0+ | **Droppet** som komponent (se under) |
| BlenderDMX | GPL-3.0 | **Droppet** som komponent |
| Open Fixture Library | MIT | LICENSE-filen i repoet sjekket 2026-12-03. Korpuset er ikke pakket med (ADR-027) |

Lisenser for Beat This!, Demucs, diffq, librosa, NumPy, mutagen, matplotlib, sacn, stupidartnet, pygdtf, pymvr, mido, python-rtmidi, pedalboard, Three.js og svelte-i18n er sjekket mot prosjektets egen lisensfil, GitHub-LICENSE, pakkens `license`-felt eller PyPI-metadata 3. desember 2026. De eldre radene uten den datoen er hentet fra rapportene og skal fortsatt verifiseres mot kilden før første release.

**Hvorfor Mixxx og BlenderDMX er droppet:** Begge er egne, store programmer med eget vindu. Målet er ett program, én installasjon, begrenset UI og full kontroll over overgangene. Mixxx kan heller ikke gi seksjons-/dropkontroll eller fraseriktige overganger, og mangler OSC/Link i stabil versjon. BlenderDMX er et Blender-tillegg; 3D-visningen lages i stedet med Three.js. Se ADR-003.

## 10. Åpne arkitekturspørsmål

- Sikring av localhost-API (engangstoken). Web-remoten har PIN (ADR-028).
- Om Krumhansl–Kessler (ADR-018) skal byttes ut. Essentia er fortsatt ute.
- Om 8 % stretch og takt-lengdene i ADR-031 skal endres etter Ingves lyttetest.
- Om instant black også skal kunne låses.
- Om en MVR fra Nordlys åpnes rent i et annet helt program. `pymvr` leser fila (ADR-032).
