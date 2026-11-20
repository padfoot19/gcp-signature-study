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

These are facts about the snapshot, for the owner. The first three are met by the period file the owner chose (amendment 2026-11-20, third entry), and the mapping's reading of each is a draft for their review.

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

## What the draft mapping gives (2026-11-20)

`configs/device_family_mapping.yaml`, a draft for the owner's review, reads 23 rows otherwise than
by default, each with the table text it rests on; `gcpsig.alternatives.egghosts` builds the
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
| 2014 | 83 | 42 | 4 | 9 |

**Coordinates that disagree with the row's own location text,** by a reading of the place names
(distances approximate). The draft leaves them as the table gives them, except egg 1026's
longitude, whose comment states the correction. They matter to §6.9.2 only for eggs that
contribute 30 events.

| row | egg | location text | table coordinates | the place, roughly | note |
|---|---|---|---|---|---|
| 31 | 1026 | Bangalore, India | 13.8, 177.3 | 12.97, 77.59 | longitude corrected to 77.3 by the comment "add 100 lng"; latitude ~90 km off |
| 110 | 2093 | Saint John, NB, Canada | 41.447, −66.076 | 45.27, −66.06 | ~420 km south; comment "No data" |
| 117 | 1095 | Northcliff, South Africa | −28.072, 26.065 | −26.14, 27.97 | ~280 km |
| 129 | 3103 | Al Hofuf, Saudi Arabia | 50.8, 49.5 | 25.38, 49.59 | latitude ~25° off; end "Never succeeded" |
| 132 | 4101 | Kamuela, HI, USA | 20.183, −150.669 | 20.02, −155.67 | ~520 km, at sea |
| 136 | 1295 | Capetown, South Africa | −34.583, 18.289 | −33.92, 18.42 | ~75 km, at sea |
| 141 | 3106 | Coronation, Alberta, CA | 52.091, 111.446 | 52.09, −111.45 | longitude's sign |

## Re-verification

`sha256sum data/auxiliary/egghosts_raw_2026-11-20/*` against the table above. The page is live
and may change; a later fetch is compared with this snapshot by hash, and this snapshot is the one
the locked file is parsed from.
