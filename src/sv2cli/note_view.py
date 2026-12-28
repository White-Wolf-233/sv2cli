"""Small, opt-in note views for offline scores and Studio's live bridge."""
from itertools import groupby
import re
from .errors import SVError
from .project import QUARTER

OFFLINE = "track trackName group groupID referenceID note uuid onset duration pitch lyrics phonemes musicalType muted".split()
LIVE = "index onset duration pitch lyrics phonemes computed".split()
TIME = ["q", "durQ"]
READING = ["reading", "readingSource"]
DETAIL = ["singer", "language", "phoneset", "detune", "accent"]
POSITION = ["seconds", "bar", "beat"]


def _columns(live):
    return (LIVE if live else OFFLINE + READING + POSITION + DETAIL) + TIME + ["match"]


def _readings(rows, wanted):
    """Resolve phrase context per reference, before any output slicing."""
    def flush(buf):
        if not any(id(n) in wanted and not n["phonemes"].strip() for n in buf):
            buf.clear()
            return
        try:
            from pypinyin import lazy_pinyin, Style
        except ImportError as exc:
            raise SVError("Install sv2cli[reading] for Mandarin estimates. Use --fields lyrics,phonemes to read saved values.", "missing_dependency") from exc
        words = lazy_pinyin("".join(n["lyrics"].strip() for n in buf), style=Style.NORMAL)
        if len(words) == len(buf):
            for n, word in zip(buf, words):
                if not n["phonemes"].strip() and word != n["lyrics"].strip():
                    n.update(reading=word, readingSource="estimate")
        buf.clear()

    for _, group in groupby(rows, key=lambda n: (n["track"], n["group"])):
        buf = []
        last_end = None
        for row in group:
            if last_end is not None and row["onset"] != last_end:
                flush(buf)
            last_end = row["onset"] + row["duration"]
            lyric = row["lyrics"].strip()
            row.update(reading=None, readingSource="unknown")
            if row["phonemes"].strip():
                row.update(reading=row["phonemes"], readingSource="override")
                if re.fullmatch(r"[\u3400-\u9fff]", lyric):
                    buf.append(row)
                else:
                    flush(buf)
            elif lyric == "-":
                row.update(reading="-", readingSource="continuation")
            elif re.fullmatch(r"[\u3400-\u9fff]", lyric):
                buf.append(row)
            else:
                flush(buf)
                if lyric:
                    row.update(reading=lyric, readingSource="literal")
        flush(buf)


def options(parser, live=False):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fields", help="Comma-separated columns: " + ", ".join(_columns(live))
                       + ("" if live else ", attr.NAME (saved note attribute)"))
    group.add_argument("--pronunciation", action="store_true",
                       help="Compact table of " + ("saved and computed phonemes" if live else "lyrics, saved phonemes, Mandarin reading and source"))
    parser.add_argument("--lyric", action="append", help="Exact lyric text on one note. Repeat for alternatives.")
    parser.add_argument("--note", type=int, help=("One" if live else "Zero") + "-based note index within each selected group")
    parser.add_argument("--context", type=int, default=0, metavar="N", help="Include N neighbors on each side of a lyric or note match")
    if not live:
        parser.add_argument("--group", type=int, help="Zero-based group index on each selected track, main group is 0")
    parser.add_argument("--table", action="store_true", help="Return columns once and positional rows")
    parser.add_argument("--limit", type=int, help="Maximum notes returned")
    parser.add_argument("--offset", type=int, default=0, help="Skip N matching notes")


def _filter(rows, args, live, start, end):
    # Keep indices in the source group, including when a time window starts mid-group.
    index = "index" if live else "note"
    if args.note is not None and args.note < int(live):
        raise SVError(f"Note index starts at {int(live)}")
    if args.context < 0 or (args.context and args.note is None and not args.lyric):
        raise SVError("Use non-negative --context with --note or --lyric")
    group = getattr(args, "group", None)
    if group is not None and group < 0:
        raise SVError("Group index starts at 0")
    if start is not None and end is not None and start >= end:
        raise SVError("--start must precede --end")
    selected = []
    for (_, gi), items in groupby(rows, key=lambda r: (r.get("track"), r.get("group"))):
        if group is not None and group != gi:
            continue
        window = [r for r in items if (start is None or r["onset"] + r["duration"] > start)
                  and (end is None or r["onset"] < end)]
        hits = [i for i, r in enumerate(window) if (args.note is None or r[index] == args.note)
                and (not args.lyric or r["lyrics"] in args.lyric)]
        if not args.context:
            selected.extend(window[i] for i in hits)
            continue
        # Merge overlapping windows without letting one track leak into another.
        cursor = 0
        matches = set(hits)
        for i in hits:
            last = min(len(window), i + args.context + 1)
            for j in range(max(cursor, i - args.context), last):
                window[j]["match"] = j in matches
                selected.append(window[j])
            cursor = last
    return selected


def _details(project, rows, fields):
    refs = {}
    for row in rows:
        ti, gi = row['track'], row['group']
        track = project.data['tracks'][ti - 1]
        if ti not in refs:
            refs[ti] = list(project.references(track))
        ref, group = refs[ti][gi]
        raw = group['notes'][row['note']]
        db = ref.get('database', {})
        main = track.get('mainRef', {}).get('database', {})
        fallback = main if not db.get('name') else {}
        for key in ('language', 'phoneset'):
            override = key + 'Override'
            row[key] = (raw.get(override) or db.get(override) or fallback.get(override)
                        or db.get(key) or fallback.get(key) or None)
        row['singer'] = db.get('name') or main.get('name') or None
        row.update(detune=raw.get('detune'), accent=raw.get('accent'))
        for field in fields:
            if field.startswith("attr."):
                row[field] = raw.get("attributes", {}).get(field[5:])


def view(rows, args, project=None, start=None, end=None):
    live = project is None
    available = _columns(live)
    fields = None
    if args.fields is not None:
        fields = [f.strip() for f in args.fields.split(",")]
        unknown = set(fields) - set(available)
        if not live:
            unknown = {f for f in unknown if not re.fullmatch(r'attr\.[\w-]+', f)}
        if len(set(fields)) != len(fields) or unknown:
            raise SVError("Choose distinct fields from: " + ", ".join(available), "invalid_fields")
    elif args.pronunciation:
        fields = (["index", "lyrics", "phonemes", "computed"] if live else
                  ["track", "group", "note", "bar", "beat", "lyrics", "phonemes", "reading", "readingSource"])
    elif args.table:
        live_sound = "computed" if getattr(args, "method", None) == "notes.pronunciation" else "phonemes"
        fields = (["index", "q", "pitch", "lyrics", live_sound] if live else
                  ["track", "note", "q", "durQ", "pitch", "lyrics", "phonemes"])
    if fields and args.context and args.fields is None:
        fields.append("match")
    if args.offset < 0 or (args.limit is not None and args.limit < 0):
        raise SVError("Offset and limit must be non-negative")
    original = rows
    rows = _filter(rows, args, live, start, end)
    total = len(rows)
    rows = rows[args.offset:][:args.limit]
    if fields:
        if set(fields).intersection(READING):
            # Resolve a complete phrase even for a one-note query. Only load
            # the dictionary when a returned syllable actually needs it.
            _readings(original, {id(r) for r in rows})
        if not live and any(f in DETAIL or f.startswith("attr.") for f in fields):
            _details(project, rows, fields)
        for r in rows:
            if "match" in fields:
                r.setdefault("match", True)
            if "q" in fields:
                r["q"] = round(r["onset"] / QUARTER, 9)
            if "durQ" in fields:
                r["durQ"] = round(r["duration"] / QUARTER, 9)
            if "bar" in fields or "beat" in fields:
                from .timing import musical
                r.update(musical(project, r["onset"]))
            if "seconds" in fields:
                r["seconds"] = round(project.seconds(r["onset"]), 6)
        rows = [{f: r.get(f) for f in fields} for r in rows]
    if args.table or args.pronunciation:
        return {"columns": fields, "rows": [list(r.values()) for r in rows], "total": total}
    result = {"notes": rows}
    if args.offset or args.limit is not None:
        result["total"] = total
    return result
