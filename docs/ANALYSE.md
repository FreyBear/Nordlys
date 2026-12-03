# Analyse (fase 1)

Slik kjører du offline-analysen på en musikmappe. Lydfilene blir liggende der de er. Bare analysen lagres.

Dette er en prototype. Den er sjekket på syntetisk lyd i CI. Den er ikke målt på et merket sett med ekte låter, og terskelen for "godt nok" er ikke avtalt.

## Installer

Fra rotkatalogen i repoet, med et Python 3.12-venv aktivt (se [README](../README.md)):

```bash
python -m pip install -e "./engine[analysis]"
```

Det henter PyTorch, Beat This!, librosa, matplotlib og Demucs. Demucs brukes ikke før du ber om det. PyPI-hjulet for PyTorch på Linux er CUDA-bygget, så installasjonen er stor også når du siden kjører på CPU. På Windows skriver du en mappe du eier i stedet for `$HOME`.

Første analyse med Beat This! laster ned sjekkpunktet `final0` (omtrent 80 MB) til Nordlys sin cache-mappe. Med `--stems` lastes også Demucs-vekter. Etter det kan samme maskin analysere uten nett. Selve programmet er ikke pakket med vektene ennå (det hører til fase 6).

Standard er CPU. Det er også den reproduserbare veien: samme fil og samme analyseversjon gir samme musikalske felt. GPU kan gi små tallavvik.

```bash
nordlys-analyze "/sti/til/musikkmappa" --device auto
```

`--device auto` velger CUDA, deretter Apple MPS, ellers CPU.

## Kjør på mappa di

```bash
nordlys-analyze "/sti/til/musikkmappa" --export "$HOME/nordlys-analyse"
```

- SQLite-fila er `library.sqlite` i datamappa til Nordlys (`platformdirs`, mappen heter Nordlys). Du kan peke et annet sted med `--db`.
- `--export` skriver én JSON-fil og ett PNG-plott per lydfil, med undermapper bevart.
- Én fil uten `--json` skriver JSON til stdout.
- Kjører du kommandoen på nytt, hoppes filer som allerede har analyseversjon `phase1-1` over. Avbrutt kjøring kan tas opp igjen. `--force` analyserer på nytt.
- `--no-recursive` ser bare i den ene mappa.
- WAV kan analyseres uten analysetillegget, men da brukes autokorrelasjon, ikke Beat This!, og mp3/flac/m4a åpnes ikke.
- Hvis en mp3 eller m4a ikke åpnes: installer ffmpeg og ha den på `PATH`.

PNG-plottet er tidslinjen: grå flate er total energi, blå/oransje/grønn er lav/midt/høy, tynne streker er slag, stiplede streker er frasestart, gult er build-up, lilla er breakdown, rødt er drop. Bruk plottet til å se om resultatet stemmer før du stoler på det.

## Hva som lagres

Per fil, i skjema `analysis/0.1`:

- BPM, slag og downbeats
- fraser (vanligvis 8 takter, 16 når det gjentar seg tydeligere)
- energi, lav/midt/høy, onset-tetthet (topper per sekund) og spektralsentroid
- seksjoner: `buildup`, `drop`, `breakdown`, `intro`, `outro` eller `section`
- hendelser på starten av build-up, drop og breakdown
- toneart og Camelot-kode når korrelasjonen er sterk nok, ellers `null`

Nøkkelen er SHA-256 av filbytene. ISRC fra taggene lagres ved siden av, når den er en gyldig kode. Samme ISRC og annen hash (ny master) blir en ny rad. Vers og refreng merkes ikke: energi skiller dem ikke.

## Hva drop-detektoren gjør

Ingen modell merker "drop". Reglene ligger i `nordlys_engine.analysis.structure`.

1. Spektrogram (librosa hvis den er installert, ellers NumPy), 2048 punkter, hopp 512, 22 050 Hz.
2. Lavbånd 20–150 Hz, midt 150–2000 Hz, høy 2000–10 000 Hz. Kurvene skaleres med 95-persentilen, så lydstyrken på fila ikke flytter tersklene.
3. Et **drop** er et hopp i lavbåndet over omtrent 0,35 sekunder som fortsatt er høyt ett sekund etterpå, sammen med et hopp i totalenergi. I de åtte sekundene før må høybåndet eller onset-tettheten ha steget, sentroiden ha steget, eller bassen ha vært nesten borte.
4. **Build-up** er den stigningen i høybånd eller onset-tetthet, og slutter på droppet. Starten er det seneste av de to, så et stille parti foran ikke blir med.
5. **Breakdown** er et strekk midt i låta der bass og onset-tetthet er lave, og lavere enn resten av låta.
6. **Fraser** bygges av downbeats. Beat This! sine downbeats brukes som de er. Uten modellen gjettes 4/4-fase ut fra hvilken hver fjerde slag som er sterkest.

Med `--stems` byttes lavbåndet ut med bass-stemmen og onset-tettheten med tromme-stemmen. Regelen er den samme.

## Grenser

- Et drop som bare er en høyere skarptromme, uten hopp i bassen, blir ikke funnet.
- Fallback-slagfølgeren antar 4/4. Beat This! gjør ikke det.
- Klipp kortere enn omtrent 4 sekunder får ikke BPM.
- Poengene er ikke sannsynligheter, og ingen terskel er avtalt.
- CI sjekker klikk på kjent BPM (innen 1 BPM) og ett syntetisk filtersveip med energihopp. Det sier ikke hvor stor andel ekte drops som treffes.
- Tonearten er Krumhansl–Kessler. Den er billig og kan ta feil på ekte mikser.

## Måle selv

Et lite sett Creative Commons-låter (kun Attribution) ligger i `engine/scripts/cc_tracks.json`, med lisens og kreditering. Lydfilene lastes ned lokalt og skal ikke committes:

```bash
python engine/scripts/download_cc_tracks.py --dest eval-audio
nordlys-analyze eval-audio/audio --export "$HOME/nordlys-cc"
```

`eval-audio/ATTRIBUTION.json` gjentar krediteringen. `publisher_bpm` i manifestet er opplasterens tagg, ikke en måling fra Nordlys.

For egne låter: kopier `engine/scripts/labels.example.csv`, fyll inn filnavn, BPM og tider, og kjør

```bash
python engine/scripts/score_labels.py \
  --json-dir "$HOME/nordlys-analyse" \
  --labels /sti/til/labels.csv
```

Skriptet skriver treff, recall og precision. Det avgjør ikke om resultatet er godt nok. Flere rader med samme filnavn legger til flere hendelser. Flere drop-tider i én celle skilles med semikolon.
