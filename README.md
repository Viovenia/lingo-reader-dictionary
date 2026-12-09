# Lingo Reader dictionary

The English dictionary database that ships inside the iOS app **Lingo Reader**, together with the script that builds it.

The database is a shortened, converted selection of the English entries of the English-language
[Wiktionary](https://en.wiktionary.org/), taken from the machine-readable extract published by
[kaikki.org](https://kaikki.org/dictionary/English/) (made with wiktextract). It is licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See [NOTICE.md](NOTICE.md) for the source,
the authors, and the list of changes.

## Files

| File | What it is |
| --- | --- |
| `lingo-dictionary.sqlite` | The database, attached to each [release](../../releases) (not stored in the git history) |
| `lingo-dictionary.sqlite.provenance.json` | Source file, its checksum, the cut, the counts and the SHA-256 of the database |
| `build_dictionary.py` | The script that builds the database from the kaikki.org file (Python 3, standard library only) |
| `NOTICE.md` | Source, authors, licence, changes, disclaimer |
| `LICENSE` | Full text of CC BY-SA 4.0 |

## Release 1

| | |
| --- | --- |
| Cut | `v4+old-keep` |
| Entries | 520,070 |
| Senses | 690,551 |
| Word form → base form links | 444,167 |
| Size | 85,651,456 bytes |
| SHA-256 | `4049141b56a0ff353d7cff9896f28743a8584201675b2f2e6b567514d596cde5` |
| Wiktionary dump | 1 October 2026, extracted by kaikki.org on 30 October 2026 |

Check a download:

```sh
shasum -a 256 lingo-dictionary.sqlite
```

## Schema

SQLite, `PRAGMA user_version` = 1.

```sql
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE entry(id INTEGER PRIMARY KEY, word TEXT NOT NULL COLLATE NOCASE, pos TEXT NOT NULL, ipa TEXT);
CREATE TABLE sense(entry_id INTEGER NOT NULL, n INTEGER NOT NULL, gloss TEXT NOT NULL, tags TEXT,
                   PRIMARY KEY(entry_id, n)) WITHOUT ROWID;
CREATE TABLE form(word TEXT NOT NULL COLLATE NOCASE, lemma TEXT NOT NULL COLLATE NOCASE, pos TEXT NOT NULL,
                  PRIMARY KEY(word, lemma, pos)) WITHOUT ROWID;
CREATE INDEX entry_word ON entry(word);
```

- `entry`: one row per headword and part of speech, with the first IPA transcription if Wiktionary gives one.
- `sense`: the meanings of an entry in order; `tags` holds a few labels such as `informal`, `transitive`,
  `obsolete`, `archaic`, `rare`, `dated`.
- `form`: inflected or variant word forms and the base form they point to (for example "ran" → "run").
- `meta`: cut, licence, schema version and source address.

## Build it yourself

Download `kaikki.org-dictionary-English.jsonl.gz` from kaikki.org, then:

```sh
python3 -I build_dictionary.py kaikki.org-dictionary-English.jsonl.gz --cut v4 --old keep --out lingo-dictionary.sqlite
```

The script reads the source as a stream and writes the database and its provenance file. The build has no
timestamps: the same input file and the same switches give the same bytes. kaikki.org replaces its extract
regularly, so a newer download gives a different database; the provenance file names the exact source file
of each release by size and SHA-256.

The comments in the script refer to planning documents of the app (`decisions.md`, step numbers such as
`P0-01`); those are not part of this repository.

## Licence

The database and the build script are licensed under CC BY-SA 4.0 (see `LICENSE`). The data are provided as is,
without warranties; see the licence.

The app Lingo Reader itself is not licensed under CC BY-SA. It ships the database as a separate file.

Wiktionary is a trademark of the Wikimedia Foundation. This project is not endorsed by or affiliated with the
Wikimedia Foundation or kaikki.org.
