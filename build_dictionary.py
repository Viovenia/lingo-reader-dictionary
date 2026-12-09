#!/usr/bin/env python3
"""Builds the read-only dictionary database of Lingo Reader from Wiktionary data (P0-01).

Input: the English JSONL file from kaikki.org (wiktextract output), gzip-compressed.
Output: one SQLite file plus a provenance file (JSON) next to it.

Standard library only. Run with `python3 -I`. The source is read as a stream, never unpacked to disk.

    python3 -I script/build_dictionary.py <kaikki.org-dictionary-English.jsonl.gz> [--cut v4] [--old keep] [--out Dictionary/lingo-dictionary.sqlite]

Cuts (decisions.md): every cut drops proper names and stores pure form-of senses as a slim table word -> lemma.
    v2, v3  multi-word headwords kept
    v4      single-word headwords only (default)
Old senses (tagged obsolete, archaic, rare or dated) are a separate switch:
    --old keep    keep them, tagged so the app can mark and sort them (default since 08.12.2026, decisions.md)
    --old drop    leave them out
    --old rescue  leave them out unless the headword would then vanish completely ("caucus", "thither")
The R1 cuts as measured: V3 = --cut v3 --old drop, V4 = --cut v4 --old drop.
Further switches: --keep-multiword, --keep-names.

Kept per entry: headword, part of speech, first IPA. Per sense: last gloss and a few tags.
Never kept: examples and quotations, etymology, translations, descendants, inflection tables.

Schema version is PRAGMA user_version; the Swift reader (DictionaryDatabase) refuses other versions.
The build is deterministic: same input and cut give the same bytes (no timestamps in the database).

Licence of the data: Wiktionary text under CC BY-SA 4.0 (and GFDL); see legal/dictionary-attribution.md.
This script: CC BY-SA 4.0, like the data it shapes.
"""
import argparse
import gzip
import hashlib
import json
import os
import sqlite3
import sys
import time

SCHEMA_VERSION = 1
OLD_TAGS = {"obsolete", "archaic", "rare", "dated"}
# Tags kept per sense: register and valency, plus the old tags and "dialectal", so the app can mark such senses
# and rank them after current ones.
KEPT_TAGS = {"slang", "informal", "formal", "vulgar", "transitive", "intransitive", "countable", "uncountable",
             "dialectal"} | OLD_TAGS
CUTS = {
    "v2": dict(names=False, multiword=True),
    "v3": dict(names=False, multiword=True),
    "v4": dict(names=False, multiword=False),
}
# Words that must resolve after every build (R1 probe list plus the 11 function words from R0).
PROBE_WORDS = ["although", "because", "could", "despite", "into", "of", "she", "the", "which", "whose", "would",
               "ran", "went", "children", "better", "been", "run"]
SOURCE_URL = "https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl.gz"
# Facts about a source file that the file itself does not carry, as kaikki.org states them (page read 08.12.2026).
# They are only filled in for exactly this file; any other file needs them on the command line.
KNOWN_SOURCES = {
    "4d03b6cba283744756c57ff661c2c6cbfe34fcf8ff513a966576cf7d97e91a99": dict(
        extracted="2026-10-30", wiktionary_dump="2026-10-01", wiktextract="19f9a30", wikitextprocessor="6f96ddf"),
}

SCHEMA = """
PRAGMA journal_mode=OFF;
PRAGMA synchronous=OFF;
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE entry(id INTEGER PRIMARY KEY, word TEXT NOT NULL COLLATE NOCASE, pos TEXT NOT NULL, ipa TEXT);
CREATE TABLE sense(entry_id INTEGER NOT NULL, n INTEGER NOT NULL, gloss TEXT NOT NULL, tags TEXT,
                   PRIMARY KEY(entry_id, n)) WITHOUT ROWID;
CREATE TABLE form(word TEXT NOT NULL COLLATE NOCASE, lemma TEXT NOT NULL COLLATE NOCASE, pos TEXT NOT NULL,
                  PRIMARY KEY(word, lemma, pos)) WITHOUT ROWID;
"""


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def first_ipa(entry):
    for sound in entry.get("sounds") or []:
        if "ipa" in sound:
            return sound["ipa"]
    return None


def senses_of(entry):
    """(gloss, tags, form_of lemma or None) for every sense with a gloss."""
    result = []
    for sense in entry.get("senses") or []:
        glosses = sense.get("glosses") or []
        if not glosses or not glosses[-1]:
            continue
        link = sense.get("form_of") or sense.get("alt_of")
        lemma = link[0].get("word") if link else None
        result.append((glosses[-1], set(sense.get("tags") or []), lemma))
    return result


def build(source, out, options):
    """Streams the source into staging tables that remember which senses and links are old, then applies the
    `--old` choice in SQL and writes the final tables in a fixed order (deterministic bytes)."""
    if os.path.exists(out):
        os.remove(out)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    db.executescript("""
    CREATE TABLE stage_sense(entry_id INTEGER NOT NULL, n INTEGER NOT NULL, gloss TEXT NOT NULL, tags TEXT,
                             old INTEGER NOT NULL, PRIMARY KEY(entry_id, n)) WITHOUT ROWID;
    CREATE TABLE stage_form(word TEXT NOT NULL, lemma TEXT NOT NULL, pos TEXT NOT NULL, old INTEGER NOT NULL,
                            PRIMARY KEY(word, lemma, pos, old)) WITHOUT ROWID;
    """)
    entries, senses, forms = [], [], set()
    counts = dict(lines=0)
    next_id = 0

    def flush():
        db.executemany("INSERT INTO entry VALUES(?,?,?,?)", entries)
        db.executemany("INSERT INTO stage_sense VALUES(?,?,?,?,?)", senses)
        entries.clear()
        senses.clear()

    with gzip.open(source, "rt", encoding="utf-8") as f:
        for line in f:
            counts["lines"] += 1
            record = json.loads(line)
            if record.get("lang_code") != "en":
                continue
            word, pos = record.get("word"), record.get("pos")
            if not word or not pos:
                continue
            if pos == "name" and not options["names"]:
                continue
            if " " in word and not options["multiword"]:
                continue
            kept = senses_of(record)
            for _, tags, lemma in kept:
                if lemma and lemma != word:
                    forms.add((word, lemma, pos, int(bool(tags & OLD_TAGS))))
            real = [s for s in kept if not s[2]]
            if not real:
                continue
            next_id += 1
            entries.append((next_id, word, pos, first_ipa(record)))
            for n, (gloss, tags, _) in enumerate(real):
                senses.append((next_id, n, gloss, ",".join(sorted(tags & KEPT_TAGS)) or None,
                               int(bool(tags & OLD_TAGS))))
            if len(entries) >= 20000:
                flush()
    flush()
    db.executemany("INSERT INTO stage_form VALUES(?,?,?,?)", sorted(forms))

    # --old: keep (all senses), drop (no old sense, no link from an old sense), rescue (drop, except for
    # headwords that would then vanish completely: those keep their old senses and links).
    if options["old"] != "keep":
        db.execute("""CREATE TEMP TABLE current_word(word TEXT PRIMARY KEY) WITHOUT ROWID""")
        db.execute("""INSERT OR IGNORE INTO current_word
            SELECT e.word FROM entry e JOIN stage_sense s ON s.entry_id = e.id WHERE s.old = 0
            UNION SELECT word FROM stage_form WHERE old = 0""")
        spare = "" if options["old"] == "drop" else " AND {col} IN (SELECT word FROM current_word)"
        counts["old_senses_dropped"] = db.execute(
            "DELETE FROM stage_sense WHERE old = 1" + spare.format(
                col="(SELECT word FROM entry WHERE entry.id = stage_sense.entry_id)")).rowcount
        db.execute("DELETE FROM stage_form WHERE old = 1" + spare.format(col="word"))
        db.execute("DELETE FROM entry WHERE NOT EXISTS (SELECT 1 FROM stage_sense WHERE entry_id = entry.id)")
    counts["old_senses_kept"] = db.execute("SELECT count(*) FROM stage_sense WHERE old = 1").fetchone()[0]
    db.execute("INSERT INTO sense SELECT entry_id, n, gloss, tags FROM stage_sense ORDER BY entry_id, n")
    db.execute("INSERT OR IGNORE INTO form SELECT DISTINCT word, lemma, pos FROM stage_form ORDER BY word, lemma, pos")
    db.executescript("DROP TABLE stage_sense; DROP TABLE stage_form;")
    counts["entries"] = db.execute("SELECT count(*) FROM entry").fetchone()[0]
    counts["senses"] = db.execute("SELECT count(*) FROM sense").fetchone()[0]
    db.execute("CREATE INDEX entry_word ON entry(word)")
    # Chains: a form can point to a variant without an entry that points on to the lemma
    # (a spelling variant that is itself only a form). One step is resolved: A -> B -> C becomes A -> C.
    counts["forms_chained"] = db.execute("""
        INSERT OR IGNORE INTO form(word, lemma, pos)
        SELECT a.word, b.lemma, a.pos FROM form a JOIN form b ON b.word = a.lemma
        WHERE NOT EXISTS (SELECT 1 FROM entry WHERE entry.word = a.lemma)
          AND EXISTS (SELECT 1 FROM entry WHERE entry.word = b.lemma)
          AND b.lemma <> a.word
        ORDER BY a.word, b.lemma, a.pos""").rowcount
    # A link to a lemma without an entry leads nowhere (abbreviation expansions such as
    # "ran -> radio access network", joined targets such as "better -> good and well").
    counts["forms_dangling"] = db.execute(
        "DELETE FROM form WHERE NOT EXISTS (SELECT 1 FROM entry WHERE entry.word = form.lemma)").rowcount
    counts["forms"] = db.execute("SELECT count(*) FROM form").fetchone()[0]
    db.executemany("INSERT INTO meta VALUES(?,?)", [
        ("schema", str(SCHEMA_VERSION)),
        ("source", SOURCE_URL),
        ("cut", options["name"]),
        ("licence", "CC BY-SA 4.0, Wiktionary contributors"),
    ])
    db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    db.commit()
    db.execute("VACUUM")
    db.close()
    return counts


def probe(out):
    """Probe words without an entry and without a form link (must be empty)."""
    db = sqlite3.connect(f"file:{out}?mode=ro", uri=True)
    missing = []
    for word in PROBE_WORDS:
        hit = db.execute("SELECT 1 FROM entry WHERE word = ? LIMIT 1", (word,)).fetchone() or \
            db.execute("SELECT 1 FROM form WHERE word = ? LIMIT 1", (word,)).fetchone()
        if not hit:
            missing.append(word)
    db.close()
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="kaikki.org-dictionary-English.jsonl.gz")
    parser.add_argument("--cut", choices=sorted(CUTS), default="v4")
    parser.add_argument("--old", choices=["keep", "drop", "rescue"], default="keep",
                        help="obsolete, archaic, rare and dated senses (default keep)")
    parser.add_argument("--keep-multiword", action="store_true", help="keep headwords with a space")
    parser.add_argument("--keep-names", action="store_true", help="keep proper names (pos 'name')")
    parser.add_argument("--extracted", help="extraction date stated by kaikki.org (known for the 30.10.2026 file)")
    parser.add_argument("--wiktionary-dump", help="date of the Wiktionary dump stated by kaikki.org")
    parser.add_argument("--wiktextract", help="wiktextract commit stated by kaikki.org")
    parser.add_argument("--wikitextprocessor", help="wikitextprocessor commit stated by kaikki.org")
    # Default: where the app build takes it from (app/Dictionary/, the database ignored by git, its provenance file
    # checked in; the "Bundle Dictionary" build phase checks the SHA-256 against it).
    parser.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                      "..", "Dictionary", "lingo-dictionary.sqlite"))
    args = parser.parse_args()

    options = dict(CUTS[args.cut])
    options["old"] = args.old
    options["multiword"] |= args.keep_multiword
    options["names"] |= args.keep_names
    switches = [s for s, on in (("keep-multiword", args.keep_multiword), ("keep-names", args.keep_names)) if on]
    options["name"] = "+".join([args.cut, "old-" + args.old] + switches)

    source_sha = sha256(args.source)
    facts = dict(KNOWN_SOURCES.get(source_sha, {}))
    for key in ("extracted", "wiktionary_dump", "wiktextract", "wikitextprocessor"):
        if getattr(args, key):
            facts[key] = getattr(args, key)
    missing_facts = [k for k in ("extracted", "wiktionary_dump", "wiktextract", "wikitextprocessor") if k not in facts]
    if missing_facts:
        parser.error(f"unknown source file {source_sha[:12]}: pass --{' --'.join(k.replace('_', '-') for k in missing_facts)}")

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    started = time.time()
    counts = build(args.source, out, options)
    missing = probe(out)
    provenance = {
        "source_url": SOURCE_URL,
        "source_file": os.path.basename(args.source),
        "source_bytes": os.path.getsize(args.source),
        "source_sha256": source_sha,
        "extracted_by_kaikki": facts["extracted"],
        "wiktionary_dump": facts["wiktionary_dump"],
        "wiktextract_commit": facts["wiktextract"],
        "wikitextprocessor_commit": facts["wikitextprocessor"],
        "cut": options["name"],
        "options": {k: v for k, v in options.items() if k != "name"},
        "schema_version": SCHEMA_VERSION,
        "source_lines": counts["lines"],
        "entries": counts["entries"],
        "senses": counts["senses"],
        "old_senses_kept": counts["old_senses_kept"],
        "old_senses_dropped": counts.get("old_senses_dropped", 0),
        "form_links": counts["forms"],
        "form_links_added_through_chains": counts["forms_chained"],
        "form_links_dropped_without_entry": counts["forms_dangling"],
        "database_file": os.path.basename(out),
        "database_bytes": os.path.getsize(out),
        "database_sha256": sha256(out),
        "probe_words_missing": missing,
        "licence": "Wiktionary text CC BY-SA 4.0 and GFDL; database CC BY-SA 4.0",
    }
    with open(out + ".provenance.json", "w", encoding="utf-8") as f:
        json.dump(provenance, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(provenance, indent=2, ensure_ascii=False))
    print(f"seconds {time.time() - started:.0f}", file=sys.stderr)
    if missing:
        print(f"probe words missing: {missing}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
