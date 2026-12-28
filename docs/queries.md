# Queries and output fields

## Finding a note

```sh
sv2cli notes song.svp --track T --lyric 重 --lyric 行 --context 1 --pronunciation
sv2cli notes song.svp --track T --group 0 --note 12 --fields referenceID,uuid,lyrics,phonemes
sv2cli notes song.svp --fields track,group,note,lyrics,language,phoneset,singer,detune,accent,attr.dF0VbrMod --table --limit 12
```

`--lyric` matches a whole note's stored text exactly. Repeat it for alternatives. A note written as `chong` matches `--lyric chong`. A syllable stretched across several notes can have `-` continuation rows. Use `--context N` with `--lyric` or `--note` for neighboring notes within the selected group and time window. Overlapping windows merge. `match` marks the original hits. Add it to a custom field list when you want to see it.

Offline `--note` counts from zero within each group. To address one note, also give the track and group. The default output follows project storage order. Sort by `onset` for performance order across groups. The note window uses interval overlap with the half-open time range. `total` in table output includes context rows before pagination.

## Which sound does a note use?

To check 重 in 重逢 on track T, include the neighboring note.

```sh
sv2cli notes song.svp --track T --lyric 重 --context 1 --pronunciation
```

If the track starts with 重逢 and neither note has a phoneme override, these columns show the dictionary estimate for each character.

| lyrics | phonemes | reading | readingSource | match |
|---|---|---|---|---|
| 重 | | chong | estimate | true |
| 逢 | | feng | estimate | false |

Only 重 matched the search. The next row gives the context. Use a live query to check Studio's pronunciation.

### Pronunciation fields

| Field | Meaning |
|---|---|
| `lyrics` | Text stored on the note, including typed pinyin or continuation markers |
| `phonemes` | Stored phoneme override. An empty string leaves pronunciation to the engine |
| `reading` | Offline reading with its source described below |
| `readingSource` | `override` for explicit phonemes, `literal` for written text, `continuation` for `-`, `estimate` for dictionary pinyin, `unknown` otherwise |
| `computed` | Phonemes returned by Studio in a live `notes.pronunciation` query |

The optional `reading` extra estimates Mandarin for single Han characters in a contiguous phrase, even if the query returns one note. Gaps and group boundaries break the phrase. It does not consult a singer's dictionary. For other languages read `lyrics,phonemes` or query Studio. `singer`, `language` and `phoneset` describe saved settings, with note overrides first, then the group reference and inherited track defaults. `attr.NAME` reads one saved attribute. An absent attribute returns `null`.

```sh
sv2cli live call --session studio --method notes.pronunciation --args '{"track":2,"group":1}' --lyric 重 --pronunciation
```

Live track, group and note indices start at 1. With `ready: false` the bridge has no reliable note-to-phoneme mapping yet. See the [live API](live.md) for setup.

## Choosing JSON fields

```sh
sv2cli inspect song.svp --select noteCount,tracks.name,tracks.mixer.mute
sv2cli preflight song.svp --select valid,shortNotes,overlapCount
sv2cli render song.svp -o take.wav --select status,audio.path,audio.peakDBFS
sv2cli recipe-schema --op voice.set --op notes.update --compact
```

`--select` takes comma-separated paths, preserves array structure and implies single-line JSON. Missing keys yield `null`. Select a parent or its children once. Use `recipe-schema --op` for operation names containing dots. The projection runs on the command result, including individual batch jobs. It leaves files and error responses intact. A failed validation returns its full report and exits with code 2.

`--fields` shapes note rows before saving or printing. `--table` returns `columns`, `rows` and `total`. With `notes -o`, stdout describes the saved file, so choose note columns with `--fields`. For compact full JSON use `--compact`.
