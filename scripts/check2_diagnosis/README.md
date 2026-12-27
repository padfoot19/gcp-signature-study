# The diagnosis of check 2's failure

The programs §11 calls for since amendment 2026-12-27. They are not the registered pipeline, no later step imports them, and they stay on this branch.

| file | what it does |
|---|---|
| `second_program.py` | test 1's second program, by an author who did not see the pipeline's code; `test_second_program.py` and `break_program.py` are the author's |
| `archive_sums.py` | the cleaned archive's side of test 1: each egg's count and sum in each window |
| `readings.py` | each event's Z and egg numbers as registered and under every change causes 1 to 7 try |
| `tables.py` | GCP's daily tables against the daily files, in 15-minute blocks |
| `form.py` | GCP's request form |
| `first_values.py` | GCP's first value of each event |
| `decide.py` | matches, chance, causes, the three tests, the record |
| `test_diagnosis.py`, `break_diagnosis.py`, `try_all.sh` | the tests on made-up files and events, 29 deliberate breaks, and the whole chain from the command line |

`whole_archive.py` is no part of the diagnosis. It is the comparison that §11's first condition for going on asks for (amendment 2026-12-27, second entry): every value of the main set's two cleaned archives against the daily files, by the second program's own reading. `test_whole_archive.py` tests it on made-up files, and `whole_archive.pbs` runs it on both archives, once that amendment is filed.

Order: `read_files.pbs` on the cluster; `tables.py`; `form.py` for the first event of each year that does not match as registered, and for all 445 if any row differs; `decide.py`; cause 4's readers for the events left, then `read_files.pbs` and `decide.py` again with what they return.

The author's tests read the made-up files beside the author's own folder (`~/gcpsig-work/s1_second_program/stage2/given`) and run from there; the three files here are byte-equal copies.

## What the programs fix where the rules leave a small choice

Written before any daily file, daily table or answer of the form was read, and before any first value was compared with ours.

1. **Which change an event is read by.** If several changes of one cause match, the first tried is taken: fewest eggs or rows first, by number.
2. **A table's first value is its Z.** Its p is not used. All 317 Z the two tables give are printed to three decimals.
3. **The width of a match**, by which first values are moved, is the whole width: 0.001 for a third decimal.
4. **Cause 1 is tried egg by egg**: every listed row of an egg that covers a value in the window is lifted together.
5. **Cause 5's rows** are those that cover at least one value in the window.
6. **Cause 6's divisors are tried one at a time.** Whether the recipe's own formula is accepted by itself is counted on the same events.
7. **Cause 3** puts the form's rows in the place of the file's for the whole event.
8. **A change that needs a file the archive does not hold**, or gives a Z too far out to be computed, has no Z and matches nothing.
9. **An event for which GCP prints no number of eggs** shows no difference in the eggs.
10. **The daily table** prints "ones / trials" in one cell; trials are bits, 200 a sample. A table that ends early has no samples in its missing blocks. One of another shape stops the program.
11. **Cause 4 on events 176 to 316** is fixed from the two readers' quotations before anything was compared: seven events (183, 202, 254, 263, 267, 282, 309). For 241 the page's one-tailed reading is what the pipeline does; 182 has no first value; on 194 only one reader returned words.
12. **Cause 4 on the events of other pages** that match under no earlier cause (218, of which 200 have a page) is fixed from two readers' quotations in the same way, before anything is computed from them: 23 events. A change that the words do not fix, such as eggs that are not named or a number of seconds that fits several windows, is not tried. #45 is averaged over the 36 minutes of the table on GCP's page, kept by the Internet Archive; #88's one egg, "egg.beersheva.il", is 2225 on GCP's status page.
