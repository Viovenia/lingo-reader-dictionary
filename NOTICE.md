# Notice

## Source

The definitions, parts of speech and pronunciations in `lingo-dictionary.sqlite` come from the English-language
**Wiktionary** (https://en.wiktionary.org/), written by its contributors. The authors of each entry are listed
in the revision history of its page, for example https://en.wiktionary.org/wiki/run for the word "run".

Wiktionary text is available under the Creative Commons Attribution-ShareAlike 4.0 International licence
(CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/) and the GNU Free Documentation License.

The data were read from the machine-readable extract of kaikki.org:

| | |
| --- | --- |
| File | `kaikki.org-dictionary-English.jsonl.gz` from https://kaikki.org/dictionary/English/ |
| Size | 534,186,395 bytes |
| SHA-256 | `4d03b6cba283744756c57ff661c2c6cbfe34fcf8ff513a966576cf7d97e91a99` |
| Extracted by kaikki.org | 30 October 2026, from the enwiktionary dump dated 1 October 2026 |
| Tools named by kaikki.org | wiktextract `19f9a30`, wikitextprocessor `6f96ddf` |

kaikki.org asks for a link and, in academic work, for this citation: Tatu Ylonen: Wiktextract: Wiktionary as
Machine-Readable Structured Data, Proceedings of the 13th Conference on Language Resources and Evaluation
(LREC), pp. 1317-1325, Marseille, 20-25 June 2022.

## Changes

This database is an adaptation. `build_dictionary.py` made these changes (cut `v4+old-keep`):

- Only English entries whose headword has no space are kept. Entries with the part of speech "name" (proper names) and multi-word expressions are left out.
- Per entry only the headword, the part of speech and the first IPA transcription are kept.
- Per sense only the last gloss and a few labels are kept (`slang`, `informal`, `formal`, `vulgar`, `transitive`,
  `intransitive`, `countable`, `uncountable`, `dialectal`, `obsolete`, `archaic`, `rare`, `dated`).
- Example sentences, quotations, etymologies, translations, descendants and inflection tables are left out.
- Senses that only say "form of another word" are not stored as senses. They become rows of the table `form`
  (word form → base form). One step of a chain through a variant without its own entry is resolved, and links
  whose base form has no entry are dropped.
- Senses labelled obsolete, archaic, rare or dated are kept and keep their label, so that an app can mark them
  and list them after current senses.
- The result is stored as an SQLite database with the schema described in `README.md`.

The counts of each release are in `lingo-dictionary.sqlite.provenance.json`.

## Licence of this database

This database and the build script are licensed under CC BY-SA 4.0. The full text is in `LICENSE`.

## Disclaimer

The data are provided as is, without warranties of any kind, as set out in Section 5 of the licence. Dictionary
entries can be incomplete or wrong.

Not endorsed by or affiliated with the Wikimedia Foundation, the Wiktionary contributors or kaikki.org.
