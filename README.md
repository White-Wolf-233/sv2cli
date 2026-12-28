# sv2cli

[简体中文](README.zh-CN.md) · [Download](https://github.com/White-Wolf-233/sv2cli/releases/latest) · [Commands](docs/features.md) · [Edit recipes](docs/recipes.md) · [Agent skill](https://github.com/White-Wolf-233/sv2cli-skill)

Inspect and edit Synthesizer V Studio 2 projects from the command line. Render vocal tracks with your installed VST3 instrument. Every command returns JSON for scripts and agents.

## Download and install

[sv2cli 1.0.0 release](https://github.com/White-Wolf-233/sv2cli/releases/tag/v1.0.0) · [Python wheel](https://github.com/White-Wolf-233/sv2cli/releases/download/v1.0.0/sv2cli-1.0.0-py3-none-any.whl) · [Windows x64 render host](https://github.com/White-Wolf-233/sv2cli/releases/download/v1.0.0/sv2cli-host-1.0.0-windows-x64.zip)

Use Python 3.10 or newer. Download the `.whl` file and run this command in the download directory.

```sh
python -m pip install "./sv2cli-1.0.0-py3-none-any.whl[render,midi,reading]"
```

For project inspection and editing alone, omit `[render,midi,reading]`. To render on Windows, extract the host and set `SV2CLI_NATIVE_HOST` to the full path of `sv2cli_transport.dll`. Install the SynthV VST3 instrument, activate a voice and run `sv2cli doctor` to check your [environment](docs/environments.md).

<details>
<summary>Install from source</summary>

```sh
git clone https://github.com/White-Wolf-233/sv2cli.git
cd sv2cli
python -m pip install -e ".[render,midi,reading]"
```

The repository includes the [Windows x64 render host](native/README.md).

</details>

## Basic usage

Replace `song.svp` with your project path. The first two commands inspect and validate the project. The third renders a mix.

```sh
sv2cli inspect song.svp
sv2cli validate song.svp
sv2cli render song.svp -o mix.wav --summary
```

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

## Ask for a smaller result

```sh
sv2cli inspect song.svp --select tracks.name,tracks.notes
sv2cli notes song.svp --track "#1" --start bar:8 --end bar:10 --fields bar,beat,lyrics,phonemes,attr.dF0VbrMod --table
```

- `--select` picks JSON fields, including fields on each item in an array. It only changes stdout. Reports written to disk keep their full contents.
- `--fields` chooses note columns in order. `--table` prints column names once. Page through longer results with `--limit 20 --offset 20`.
- Tracks start at `#1`. Offline groups and notes within a group start at 0. Request `referenceID,uuid` to locate one occurrence of a repeated phrase.
- Positions accept bars and beats (`bar:8:2`), quarter notes (`q:12.5`) and seconds (`s:10`). The second command includes notes overlapping bars 8 and 9.

See [queries and fields](docs/queries.md) for pronunciation sources, language, singer and saved note attributes.

[Rendering and recovery](docs/rendering.md) · [Timing](docs/timing.md) · [Stem alignment](docs/wave-align.md) · [Live API](docs/live.md) · [Validation](docs/validation.md)
