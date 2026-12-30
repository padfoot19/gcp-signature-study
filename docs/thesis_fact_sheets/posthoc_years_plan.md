# Post hoc: the main analysis without the years 2008 to 2011

Written 2026-12-30, before any value of this analysis was computed. Asked for by the author on
2026-12-29, after the main set's results had been read. Not registered, not evidence, and it changes
no verdict. One version is run. Nothing below is changed after a result is seen; if a program fault
forces a change, the change is written here with its reason.

## Why
The registered analysis kept 168,011 out-of-bound trials (sums of 55 or less, or 145 or more), and
99.6% of them are in 2008 to 2011. Its arm without them rests on a cut-off, and an egg that sends
impossible values cannot be trusted for the possible ones it sends beside them. Leaving out the four
years needs no cut-off. It has a price: it also drops the good data of those years.

## What is run
The registered programs at F'' (`a9ae39b4`), unmodified, with the registered settings (floors, c, B = 10,000,
seeds, the era-augmented match), on an archive that holds 2000 to 2007 and 2012 to 2015 only.
Missing days are handled as the registered rules handle a day the archive lacks: an event, a baseline or
a shadow tile that needs one is not read.
- Phase 3: Tests A to D, the level pattern, the genuineness gate, and the arm without out-of-bound trials
  (603 of them are left in these years; the main reading keeps them, as registered). No error-list arm.
  Test C is run on the main reading's two contrasts, not on the arm.
- Phase 4: the scorer is fitted again and the scan run again on these years. The events are those outside
  2008 to 2011. The null is the registered one, every shift by whole weeks round the 2000 to 2015 calendar; an event
  shifted into the missing years has no window there and is left out at that shift, as registered.
- Phase 5: both readings and the arm without out-of-bound trials.
- The outcome: the registered outcome program on the result, with the registered cuts.
Not run: the battery, the supplementary analyses, and new controls or floors for 12 years. The floors
were set for the full set, so 80% power at the floor does not hold here.

## 1998 and 1999 are not added
They could add at most 41 events to about 285. They were the tuning set, which the null controls read. The
registered match needs epochs, and none was fixed before 2000. Few eggs were running. And they are the years
in which our values match GCP's published ones worst (2 of 26).

## What is known beforehand
- Counts: 411 events were read by the period reading, 285 of them outside these years.
- With the four years in and out-of-bound trials left out: Test A p' 0.0092 (period pair 0.0046, central
  0.681), scan 0.0024, network 0.0004. So the direction in which this choice may move p is partly known.
- If an effect of that size were spread evenly over the events, 285 events would give about 0.69 of the
  z-value: a period pair near 0.05 and a Test A p near 0.1. So a p of that order would be no surprise either way.

## How it is read
- Test A rejects cleanly: the change from 0.77 to 0.009 does not depend on 2008 to 2011. Still no evidence for the
  hypothesis, since the years were chosen with the results known.
- Test A marginal or indeterminate: what an even spread and fewer events would give, and what chance would give too.
- Test A null: the small p' of the arm rests partly on events of 2008 to 2011.
- The scan and the network test are read against their full-set values in the same way.
