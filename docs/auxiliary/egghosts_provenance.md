# Auxiliary data provenance: GCP's egg-host table (snapshot 2026-11-20)

The record of the egg-host snapshot §6.9.1, §6.9.2, §6.9.7, §6.9.8 and §6.9.9 read, and §11's
table names ("GCP egghosts table; retrieval URL + date recorded; SHA-256 committed"). The
snapshot lives out of tree under the gitignored `data/auxiliary/`; this committed file is its
anchor. It was fetched on the owner's word of 2026-11-20, before lock-in, so that the parser and
the device mapping can be written against the page's real format.

## What was fetched

GCP's page `https://global-mind.org/egghosts.html` builds its table in the browser from a data
file its script reads. The page, the script and the data file were fetched, one request each,
with no other page and no archive file.

| file | URL | retrieved (UTC) | bytes | SHA-256 |
|---|---|---|---|---|
| `egghosts.html` | `https://global-mind.org/egghosts.html` | 2026-11-20 08:38:43 | 17,881 | `15c6a5deb4c74b24ee99cf0f7177f5eab8640102e4064dd84dba03fa4f5e0cf7` |
| `egghosts.js` | `https://global-mind.org/scripts/egghosts.js` | 2026-11-20 08:39 | 1,327 | `2c71db734f6c4f2486d3d37669271b0059e70af1ac867caa82f4dcebe31e5b83` |
| `markers.xml` | `https://global-mind.org/markers.xml` | 2026-11-20 08:39:08 | 40,425 | `55518bd2ef21f73f729c51816c8e32ddaacedd07063bc87e7ceb2e684c835235` |

All three are in `data/auxiliary/egghosts_raw_2026-11-20/`, unmodified. `markers.xml` is the
table: the script reads each `<marker>`'s `number`, `id`, `device`, `lat`, `lng`, `state`,
`contact`, `start`, `end` and `comments` and writes one row of each.

## What it holds

- **145 markers**, one per egg-site row, in the order the eggs came online, 1998-08-02 to
  2014-12-19. Every row has a device string and coordinates; 144 have a start date and 19 an end.
- **Device** is free text: 58 distinct strings, naming the device and often the host's operating
  system (`ORION Win XP`, `MINDSONG Debian`). The families are PEAR, Mindsong and Orion, with
  Araneus Alea (seven eggs, from 2011) and TrueRNG (from 2013) beside them.
- **`contact`** is the host's name. It is public on GCP's page and is not copied into the
  repository; the locked file keeps the fields §6.9.1 names.
- **No trial value, no event and no result.** The comments record outages and transfers
  ("OFF 2007?", "No data", "Bad RNG (3102) from 0205-0212 replaced 0223"): data availability,
  the same class of note as GCP's error list (`docs/freeze_provenance.md` §3).

## What a parser will meet, recorded before any is written

These are facts about the snapshot, for the owner. The first three are met by the period file the owner chose (amendment 2026-11-20, third entry), and the mapping's reading of each was reviewed by the owner on 2026-12-08 and 2026-12-09.

1. **Devices changed within the main set, and only the comments say so.** The `device` field is
   the current device. The comments record, among others: egg 1 PEAR to 2001-08-10, then
   Mindsong; egg 1245 PEAR to 2002-08-22, Mindsong to 2009-07-17, then Orion; egg 230 Mindsong to
   2003-06-20, then Orion ("becomes 2230, Different physical REGs"); egg 2221 "MINDSONG-Orion",
   device replaced 2004-08-05; egg 2234 renumbered 4234 with a TrueRNG in July 2014; egg 4251 to a
   TrueRNG on 2015-02-15; egg 3066 "TrueRNG, was Orion", with no date. §6.9.1's schema holds one
   `device_family` per egg and cannot carry these. (`gcpsig.alternatives.device_family` reads a
   family through a callable of the egg and the time, so the code can.)
2. **Some eggs moved.** Rows carry earlier coordinates in the comments (eggs 1027, 142, 2002,
   2165, 2040), egg 2222 lists three cities, and egg 108 moved 500 m. §6.9.2 reads one coordinate
   per egg.
3. **Identifiers were renumbered and reused.** Eight IDs have two rows (1025, 2006, 226, 227,
   2026, 2046, 3045, 1096), and comments record renumberings ("was 2043", "Was 1095",
   "was 1003"). IDs carry a connection suffix (`-ETH`, `-DD`) that the archive's egg columns do
   not.
4. **The table is not complete.** Egg 28 reports in the one disclosed archive file
   (`tests/fixtures/basketdata-1998-08-21.csv`) and has no row. How many main-set eggs have none
   cannot be known before the main set is read.
5. **End dates are mostly absent** (126 of 145), and some dates are free text ("2009-??-??",
   "2014-05-? nominal", "2005-02-28, was 2000-09-25"). The table cannot give the active roster;
   the archive does.

## What the mapping gives (2026-11-20; reviewed 2026-12-09)

`configs/device_family_mapping.yaml`, drafted on 2026-11-20 and reviewed by the owner row by row on
2026-12-08 and 2026-12-09, reads 29 rows otherwise than
by default (23 for histories, six more for coordinates, below), each with the text it rests on; `gcpsig.alternatives.egghosts` builds the
periods. On this snapshot it gives **165 periods over 142 egg IDs**, none of one ID overlapping:
93 Orion, 54 Mindsong, 6 PEAR and 12 `other`. Eight earlier rows are ended by a later row for the
same ID (succession), and four eggs' sites are uncertain over part or all of their span (103, 108,
1027, 2222).

**PEAR is thin.** After 2002 the table lists four PEAR egg IDs in all (37, 33, 34 and 1113), and
two of those rows read "OFF". Since end dates are mostly absent, the periods are an upper bound on
the network, so a window will rarely hold the four active PEAR eggs §6.9.1's rule asks. If the
archive agrees, PEAR leaves most main-set events and every pair with PEAR in it is underpowered,
which §7.7's rule 4 now leaves out (amendment 2026-11-20, second entry). Periods open on 1 July of
each year, as an upper bound:

| year | Orion | Mindsong | PEAR | other |
|---|---|---|---|---|
| 1999 | 7 | 13 | 4 | 3 |
| 2002 | 19 | 40 | 4 | 3 |
| 2005 | 49 | 41 | 4 | 3 |
| 2008 | 61 | 41 | 4 | 3 |
| 2011 | 78 | 40 | 4 | 6 |
| 2014 | 83 | 39 | 4 | 9 |

**The owner's review (2026-12-08 and 2026-12-09).** All 29 entries were judged on the review page;
no default row was flagged. 23 were approved as written. Three changed at the owner's word, each
ending an earlier number's period where its successor's begins: egg 223 at 1223's start
(2001-05-20, row 42), egg 2234 at 4234's (2014-07-01, row 72) and egg 119 at 224's (2012-03-01,
row 101). Before them those three periods were open, and the table above read one more Mindsong
in 2002 to 2011 and three more in 2014; the counts above are after. Two flags were questions,
answered in the entries' `basis` with no change to a period: whether 112 and 1003 are one egg or
two (row 4; the 1998-08-21 fixture holds 1003 and not 112), and egg 1096's move from Singapore to
Thanedhar in 2012 (row 138, which succession already gives). The third question, row 24, asked
whether egg 1027 sat at State College, its comment's coordinates, throughout. That holds only if
1070's replacement came with the move to Cincinnati, which the table does not say, and the owner
kept the draft's reading (2026-12-09): 1027's site is uncertain and it leaves §6.9.2.

**Coordinates that disagree with the row's own location text,** corrected to the named place
from GeoNames, the owner's decision of 2026-11-20, each mapping entry citing its record. The
GeoNames search pages were fetched on 2026-11-20 for these seven place names alone, and are kept
out of tree in `data/auxiliary/geonames_2026-11-20/` (SHA-256 below). Before the correction two of
the units counted nobody within 100 km (eggs 2093 and 4101), and the measurement of 2026-11-20
(`docs/alternatives_diagnostics.md`, second entry) ran without them.

| row | egg | location text | table coordinates | corrected to | GeoNames | note |
|---|---|---|---|---|---|---|
| 31 | 1026 | Bangalore, India | 13.8, 177.3 | 12.97194, 77.59369 | 1277333 | the comment says 100 was added to the longitude; latitude ~90 km off |
| 110 | 2093 | Saint John, NB, Canada | 41.447, −66.076 | 45.27076, −66.05616 | 6138517 | ~420 km south, at sea; comment "No data" |
| 117 | 1095 | Northcliff, South Africa | −28.072, 26.065 | −26.14619, 27.97068 | 969688 | ~280 km |
| 129 | 3103 | Al Hofuf, Saudi Arabia | 50.8, 49.5 | 25.36467, 49.58764 | 109571 | latitude ~25° off; end "Never succeeded" |
| 132 | 4101 | Kamuela, HI, USA | 20.183, −150.669 | 20.02323, −155.67288 | 5854571 | ~520 km, at sea (Waimea, whose post office is Kamuela) |
| 136 | 1295 | Capetown, South Africa | −34.583, 18.289 | −33.92584, 18.42322 | 3369157 | ~75 km, at sea |
| 141 | 3106 | Coronation, Alberta, CA | 52.091, 111.446 | 52.09311, −111.44621 | 5928107 | longitude's sign |

| GeoNames page | SHA-256 |
|---|---|
| `Al_Hufuf.html` | `29fdfc12ea481e3e322abe1ffa1125fd086a7f1fc8146958ffc42f34a14f532d` |
| `Bengaluru.html` | `203e14e5ef96f33810272c3a070d4bfd97583e2c39357d2afed87df27e98875c` |
| `Cape_Town.html` | `79a60dbe5627fec01ceb9e67d9f04a107cf769906fca8c1c95c350008e7bee67` |
| `Coronation.html` | `d574afe8076d0db8bca9ece2d3f4e4972baeca3ce62ee6fe57c3bbb8955a374b` |
| `Kamuela.html` | `2d86f694f0d797667cdbe2d9943f0214ea27288c2a7c0f7737d548c4a320f500` |
| `Northcliff.html` | `2bded7ec03dc1cef3f9593903609a55d26987d22153bff6271ad1fdee3d157dd` |
| `Saint_John.html` | `2d0a5b62a09c69bdd8976da0ab6910ab7bbb93c487c835339ffb2afd6e9380dd` |

## The locked file (frozen 2026-12-09)

`data/auxiliary/egghosts_locked.csv` was built on 2026-12-09, at the owner's word, by
`scripts/study1_egghosts_lock.py` from `markers.xml` above and `configs/device_family_mapping.yaml`
as the owner reviewed it (blob `46e9b206`, integration branch `s1-integrate-split` at `765de95a`).
It holds 165 periods over 142 egg IDs and read back as built. Its SHA-256 is pinned in
`configs/auxiliary_manifest.yaml`, and the battery's archive run checks the file against it before
reading it:

| file | SHA-256 |
|---|---|
| `egghosts_locked.csv` | `1c180fd07c18616c9de8757fc2d9c40fc88c3f017b4684c40fdbfcfcd01249fb` |

A preview build to a scratch path, made before the owner's word, gave the same SHA-256. The file
is kept read-only beside the snapshot and out of tree (data/ is not committed), with a second copy
at `~/gcpsig-sealed/auxiliary/` on the workstation. Each period's `basis` text is part of the file,
so the mapping cannot change, even in a word, without changing the hash. Frozen means never
rebuilt: `scripts/study1_egghosts_lock.py` refuses a file already at its path.

## Re-verification

`sha256sum data/auxiliary/egghosts_raw_2026-11-20/*` against the table above, and
`sha256sum data/auxiliary/egghosts_locked.csv` against the locked file's. The page is live
and may change; a later fetch is compared with this snapshot by hash, and this snapshot is the one
the locked file is parsed from.
