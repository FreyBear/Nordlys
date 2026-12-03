# Hendelsestidslinje `timeline/0.1`

Sist oppdatert: 3. desember 2026. Maskinlesbart skjema: [schemas/timeline-0.1.schema.json](schemas/timeline-0.1.schema.json). Valgene er logget i ADR-022, ADR-023 og ADR-024.

Tidslinjen er limet mellom spilleren og lyset. Motoren leser en ferdig analyse fra SQLite og publiserer hendelser **fremover i tid** på en intern buss. Samme hendelser går ut som JSON over WebSocket og som OSC. Fase 1-detektoren er ikke med i denne leveransen. Lageret er kontrakten den skal skrive til. Tester og `--demo` fyller lageret med et syntetisk rutenett, ikke med opphavsrettsbelagt lyd.

## Klokke og horisont

`t_ms` er spillerens masterklokke i hele millisekunder. Klokken er dekkets rammeteller: den flytter seg bare når lydbackend ber om flere rammer, slik at lyd og hendelser ikke driver fra hverandre.

Vinduet som publiseres er `[posisjon, posisjon + horizon_ms]`. Standardhorisonten er **16 takter** (ADR-024). `horizon_ms` på hver hendelse er lengden på det vinduet, ikke avstanden frem til hendelsen. `drop_in` er unntaket der konsumenten skal planlegge mot `data.at_ms`: `t_ms` der er klokkeslettet nedtellingssteget gjelder fra. `bars` er antall downbeats fra lageret som fortsatt ligger foran droppet.

`plan_version` starter på 1. `revise` øker den og setter `revises` til forrige versjon, slik at en ny plan kan erstatte den gamle. Spoling publiserer vinduet på nytt med samme versjon.

## Hendelser

| `type` | Når | `data` |
|---|---|---|
| `beat` | hvert lagret taktslag | `bpm`, `beat_in_bar` (1-basert), `bar`, `phrase_bar` |
| `bar` | hvert nedslag (`beat_in_bar == 1`) | `bar`, `bpm`, `beats_per_bar` |
| `phrase` | første takt i frasen | `phrase`, `bar`, `bars`, `bpm` |
| `section` | start på en lagret seksjon | `name`, `end_ms`, `confidence` |
| `drop_in` | nedtelling mens et drop ligger i horisonten | `bars`, `at_ms`, `confidence` |
| `energy` | hvert energipunkt i horisonten | `now`, `horizon` (liste med `in_ms` og `level`, høyst 32 punkt) |
| `transition_in` | når «gå videre nå» har lagt en plan | `kind` (`crossfade`, `bass_swap`, `echo_out`, `cut`), `seconds` (tid til start), `at_ms` (frasegrensen), `duration_ms`, `to_track`, valgfritt `to_energy` |
| `track_change` | når det inngående dekket overtar klokken | `from_track`, `to_track` |
| `state` | avspillingstilstand | `transport` (`playing`, `paused`, `stopped`), `position_ms` |
| `status` | første melding til en ny WebSocket-klient | motorversjon, transport, varighet, backend |
| `error` | bare til klienten som sendte en ugyldig kommando | `message` |

`beat_in_bar` og `bar` er 1-basert. `phrase_bar` er taktnummeret inne i frasen. Fraselengden ligger på analyseraden (`phrase_bars`, syntetisk standard 8).

Energi på tidslinjen er den brede `level`-verdien. Valgfrie bånd (`low`, `mid`, `high`) kan ligge i SQLite, men sendes ikke i `timeline/0.1`.

Eksempel, taktslag:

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

Eksempel, nedtelling til drop:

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

## SQLite

Tidslinjen leser fase 1-lageret (ADR-017 og ADR-024). Tabellene er `tracks`, `analyses`, `beats`, `energy`, `sections` og `phrases`. Slag og energikurver ligger som JSON i sekunder (`analysis/0.1`). Tidslinjen regner om til millisekunder. `track_id` på hendelsen er `isrc:<kode>` når analysen har ISRC, ellers `hash:<sha256>`. En tett energikurve (ett hopp per FFT) publiseres på downbeats. En kurve som allerede er omtrent ett punkt per takt sendes som den er lagret.

## WebSocket

Motoren lytter bare på `127.0.0.1` (standard port 8765). Protokollen er JSON i tekstmeldinger.

Når en klient kobler til, kommer:

1. én `status`-melding (motorens hallo, det fase 0 manglet),
2. et øyeblikksbilde: `state` pluss hendelsene i vinduet,
3. nye hendelser etter hvert som klokken går.

Kommandoer fra klienten:

```json
{"command": "play"}
{"command": "pause"}
{"command": "seek", "position_ms": 1500}
{"command": "load", "track_id": "synthetic:grid"}
{"command": "level", "level": "safe", "direction": "up"}
{"command": "go_next"}
```

`level` er `safe`, `steered`, `exploratory` eller `manual`. `steered` bruker `direction` `up` eller `down`. `manual` trenger `track_id`. `go_next` planlegger neste frasegrense og sender `transition_in` med ny `plan_version`.

Engangstoken for API-et er fortsatt åpent. Bindingen er localhost.

## OSC

UDP, standard `127.0.0.1:9000`. Adressen er `/timeline/<type>`.

| Adresse | Argumenter |
|---|---|
| `/timeline/beat` | `t_ms`, `bpm`, `beat_in_bar`, `bar`, `phrase_bar` |
| `/timeline/bar` | `t_ms`, `bar`, `bpm`, `beats_per_bar` |
| `/timeline/phrase` | `t_ms`, `phrase`, `bar`, `bars`, `bpm` |
| `/timeline/drop_in` | `bars`, `at_ms`, `t_ms`, `confidence` |
| `/timeline/section` | `t_ms`, `name`, `end_ms`, `confidence` |
| `/timeline/energy` | `t_ms`, `now`, JSON-streng for `horizon` |
| `/timeline/transition_in` | `t_ms`, `kind`, `seconds`, `at_ms`, `duration_ms`, `to_track` |
| `/timeline/track_change` | `t_ms`, `from_track`, `to_track` |
| `/timeline/state` | `t_ms`, `transport`, `position_ms` |
| `/timeline/status` | `version`, `transport`, `position_ms` |

`drop_in` beholder utkastets rekkefølge `bars`, `at_ms`, og legger til `t_ms` og `confidence`.

Samme WebSocket bærer også `preview/0.1` (DMX etter sikkerhetsporten) og `rig/0.1` (rom, lamper, bibliotek og advarsler). De er ikke tidslinjehendelser og går ikke ut som OSC.
