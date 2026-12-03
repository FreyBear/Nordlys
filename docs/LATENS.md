# Latensmålinger, fase 2

Sist oppdatert: 3. desember 2026. Tallene er målt med `python -m nordlys_engine.audio.latency_probe` (tre kjøringer rett etter hverandre). De er avrundet til to desimaler. Målene i [SPEC.md](SPEC.md) pkt. 10 er fortsatt mål. Denne siden sier hva som faktisk ble målt, og hva som ikke ble det.

Miljø: Linux 6.12.113+, Python 3.12.3, uten lydkort. Pakker: miniaudio 1.73, websockets 17.4, python-osc 1.10.3. sounddevice 0.5.6 var installert for sammenligningen. NumPy var ikke installert da proben under kjørte.

## Hva klokken betyr

Masterklokken er antall rammer dekket har levert, ikke veggklokken. Et taktslag får tidsstempelet fra den lagrede analysen. Feilen mot det lagrede rutenettet er derfor 0 ms: testen sammenligner publisert `t_ms` med raden i SQLite. For et rutenett på 126 BPM er avstanden fra det ideelle tidspunktet `index * 60_000 / 126` til nærmeste hele millisekund høyst 0,5 ms. Begge deler ligger under målet på 10 ms for feil mot analysert grid.

Hendelser publiseres når de kommer inn i horisonten (standard 16 takter), ikke i det øyeblikket taktslaget høres. Lyset kan dermed planlegge fremover. Publiseringskornet følger lydblokkens lengde, som er 10 ms i backendene under.

## Tre probe-kjøringer

| Kjøring | Buss, snitt | Null-backend, median (p95) | miniaudio NULL, median (p95) | WebSocket, median |
|---|---|---|---|---|
| 1 | 0,28 µs | 10,00 ms (10,01) | 10,14 ms (10,15) | 0,08 ms |
| 2 | 0,26 µs | 10,00 ms (10,07) | 10,14 ms (10,26) | 0,06 ms |
| 3 | 0,29 µs | 10,00 ms (10,11) | 10,13 ms (10,15) | 0,06 ms |

Største intervall i de tre kjøringene var 10,20 ms for null-backend og 10,34 ms for miniaudio. Begge ba om 10 ms ved 48 kHz stereo, og fikk 480 rammer per kall (10,00 ms lyd). Null-backend er en Python-tråd som sover ut blokken. miniaudio-tallet er bibliotekets egen `Backend.NULL`, som er klokket. Det er forsinkelsen til den programvare-enheten, ikke til en høyttaler.

WebSocket-tallet er medianen av 20 hopp på localhost, fra `EventBus.publish` til at klienten har lest meldingen. Det er ikke lyd-til-lys. DMX finnes ikke ennå.

CI sjekker grovere grenser, så en travel runner ikke faller på hundredeler: buss-snitt under 10 ms, null-median mellom 2 og 80 ms, WebSocket-median under 30 ms. Når `audio`-ekstraet er installert, sjekkes også at miniaudio NULL ligger mellom 5 og 30 ms.

## miniaudio og sounddevice

Begge ble prøvd 3. desember 2026. Valget er miniaudio (ADR-017).

**miniaudio 1.73** har wheel for Windows, macOS og Linux (cp312: win_amd64, win_arm64, win32, macosx x86_64 og arm64, manylinux). Wheel-en inneholder C-biblioteket. API-et tar `array.array` og trenger ikke NumPy. `Backend.NULL` lot seg måle uten lydkort, og perioden fulgte de forespurte 10 ms. Det ligger under SPEC-målet for lydutgang på 20–30 ms for denne enheten. Et fysisk lydkort kan legge på mer; det er ikke målt her. Uten enhet faller spilleren tilbake til null-backend, så tidslinjen fortsatt går.

**sounddevice 0.5.6** kunne ikke åpne en strøm i målingen over: `OutputStream` krever NumPy (`ModuleNotFoundError: No module named 'numpy'`). PyPI-utgaven har wheel for macOS og Windows, men ikke en manylinux-wheel. Linux-pakken er ren Python og trenger systembiblioteket libportaudio (her installert som `libportaudio2`). Før en ALSA-null-plugin ble lagt inn, var `query_devices()` tom, og miniaudio mot ALSA feilet med «failed to init device» (-401).

Med NumPy og en ALSA-`null`-plugin (ikke et lydkort, og pluginen blokkerer ikke) rapporterte PortAudio 10 ms for `latency='low'` og `blocksize=480` (8,7 ms da blokkstørrelsen ble overlatt til biblioteket). Callback-intervallet var likevel rundt 0,004 ms, fordi pluginen tar imot data med en gang. miniaudio mot samme plugin hadde median rundt 0,013 ms. De tallene er ikke utgangslatens, og de ble ikke brukt som grunn til å velge den ene foran den andre. Plugin-oppsettet er fjernet igjen.

## Ikke målt

- Lydutgang mot et fysisk lydkort, høyttaler eller loopback.
- Lyd-til-lys til DMX-ut (fase 3). Målet er under 30 ms.
- DMX-bilderate. Målet er 40 Hz.
