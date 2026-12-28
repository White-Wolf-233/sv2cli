# sv2cli

[简体中文](README.zh-CN.md) · [Commands](docs/features.md) · [Edit recipes](docs/recipes.md) · [Agent skill](https://github.com/White-Wolf-233/sv2cli-skill)

Inspect and edit Synthesizer V Studio 2 projects from the command line. Render vocal tracks with your installed VST3 instrument. Every command returns JSON for scripts and agents.

Suppose the tenor sings 重逢 and you want to check the first syllable. Find 重 and include the neighboring notes.

```sh
sv2cli notes song.svp --track T --lyric 重 --context 1 --pronunciation
```

For a two-note phrase at the start of the track, the result might look like this.

```json
{"columns":["track","group","note","bar","beat","lyrics","phonemes","reading","readingSource","match"],"rows":[[1,0,0,1,1.0,"重","","chong","estimate",true],[1,0,1,1,2.0,"逢","","feng","estimate",false]],"total":2}
```

The first row matched the search. Both `phonemes` fields are empty, so Studio chooses the pronunciation. The Mandarin dictionary suggests `chong` in this phrase. To check what the engine computed, [query Studio](#query-studio).

## Install

[Download v1.0.0](https://github.com/White-Wolf-233/sv2cli/releases/tag/v1.0.0) for the Python wheel, source package and Windows x64 host. If you install the wheel, extract the host separately for rendering and set `SV2CLI_NATIVE_HOST` to the full path of `sv2cli_transport.dll`.

Python 3.10 or newer is enough to read and write SVP files. Run `python -m pip install .` in the checkout for just those tools. To include rendering, MIDI and Mandarin readings, run the following commands.

```sh
git clone https://github.com/White-Wolf-233/sv2cli.git
cd sv2cli
python -m pip install -e ".[render,midi,reading]"
sv2cli doctor --select packagePath,pluginExists,nativeHost,renderReadyToAttempt
```

The repository includes a [Windows x64 host](native/README.md). Rendering requires the SynthV instrument plugin and an activated voice. See [environment setup](docs/environments.md) for custom paths and other platforms.

## Ask for a smaller result

```sh
sv2cli inspect song.svp --select tracks.name,tracks.notes
sv2cli notes song.svp --track T --group 0 --note 12 --pronunciation
sv2cli notes song.svp --track "#1" --start bar:8 --end bar:10 --fields bar,beat,lyrics,phonemes,attr.dF0VbrMod --table
sv2cli recipe-schema --op notes.update --compact
```

- `--select` picks JSON fields, including fields on each item in an array. It only changes stdout. Reports written to disk keep their full contents.
- `--fields` chooses note columns in order. `--table` prints column names once. Page through longer results with `--limit 20 --offset 20`.
- Tracks start at `#1`. Offline groups and notes within a group start at 0. Request `referenceID,uuid` to locate one occurrence of a repeated phrase.
- Positions accept bars and beats (`bar:8:2`), quarter notes (`q:12.5`) and seconds (`s:10`). The third command includes notes overlapping bars 8 and 9.

See [queries and fields](docs/queries.md) for pronunciation sources, language, singer and saved note attributes.

## Change a voice

Save this recipe as `voice.json`, substituting your track name for `T`.

```json
[{"op":"voice.set","tracks":["T"],"values":{"paramGender":0.05}}]
```

```sh
sv2cli edit song.svp --recipe voice.json --score-lock --dry-run -o take.svp
sv2cli edit song.svp --recipe voice.json --score-lock -o take.svp --select output
sv2cli diff song.svp take.svp --summary
```

`--score-lock` protects pitch, timing, lyrics, phonemes and the tempo map. To change lyrics or split notes, use `--allow-score-changes` and check the result against a [syllable plan](docs/lyrics.md). Use `--in-place` to overwrite the source and get a backup path.

## Render vocals

For one mix, run `sv2cli render take.svp -o mix.wav --summary`. For several takes or stems, keep a worker running between commands.

```sh
sv2cli worker start
sv2cli render take.svp --track T -o tenor.wav --summary
sv2cli render take.svp --stems -o stems --sample-rate 48000 --bit-depth 24 --summary
sv2cli worker stop
```

Each job gets a fresh processor and playhead. Check `sv2cli worker status` or bypass the session with `render --cold`. Stems share a time origin. The track names, paths and checks are in `stems/manifest.json`. After an interruption, check `sv2cli job-status stems` and repeat the original command with the same worker mode and `--resume`.

## Query Studio

Open a project in Studio. Run `sv2cli live install --session studio`, rescan scripts and start **sv2cli bridge**. This command reads the first note of the first group on the first track.

```sh
sv2cli live call --session studio --method notes.pronunciation --note 1 --pronunciation
```

Live track, group and note indices start at 1. The `computed` column contains Studio's phonemes. If `ready` is false, wait for Studio to finish computing the group before querying again.

[Rendering and recovery](docs/rendering.md) · [Timing](docs/timing.md) · [Stem alignment](docs/wave-align.md) · [Live API](docs/live.md) · [Validation](docs/validation.md)
