# Dual-run cross-validation prompt template

Reproduce every file hash, needle count, byte offset, and route extraction
result from the primary run before a verdict goes public. Pair the primary run
with an unscaffolded flash-tier session. Give the reproducer the commands and
report format below. Do not share attributions, the audit skill, or expected
results.

Fill in the placeholders before pasting. Single-quote every path and needle
so the shell preserves spaces and `$`. Use nonempty, single-line needles.

- `<APP_RESOURCES>`: the app's `Resources` directory, used as the working
  directory for every command
- `<PRIMARY_FILE>`: the file used for route extraction, relative to
  `<APP_RESOURCES>`
- `<SWEEP_FILES>`: `<PRIMARY_FILE>` and every other file the primary sweep relied
  on, listed once each and separated by spaces. Include nested native modules
  and loose or unpacked executable code. Use paths relative to `<APP_RESOURCES>`,
  such as `../Frameworks/Helper.app/Contents/Resources/addon.node` for a file
  outside `Resources`.
- `<NEEDLES>`: the literal needles used in the primary sweep, separated by
  spaces. For a regression round, this includes the signature needles from
  the app's recipe in `apps/<app>/guide.md` under the data home.

---

Run the commands exactly as given, in order, and report their output verbatim.
Do not read documentation or draw conclusions. Work read-only. Do not commit
anything or write files.

Use `<APP_RESOURCES>` as the working directory for every command. Use `rg`
instead of plain `grep`, which can time out on bundles this size. Needle
searches are fixed-string and case-sensitive. Count positions, not lines.
The `-c` flag counts matching lines, and a minified bundle can hold several
matches on one line. Every `rg` call uses `--no-config` so personal settings
such as `--smart-case` cannot change the results.
Use `--encoding none` on file searches so a byte-order mark does not change
the offsets.

1. Hash every sweep file. If a file is missing or unreadable, print a
   `MISSING` line instead:

       for f in <SWEEP_FILES>; do
         if [ -f "$f" ] && [ -r "$f" ]; then
           shasum -a 256 -- "$f"
         else
           printf 'MISSING %s\n' "$f"
         fi
       done

2. Needle counts, one line per needle and file:

       for s in <NEEDLES>; do for f in <SWEEP_FILES>; do
         printf "%-22s %-16s %s\n" "$s" "$f" \
           "$(rg --no-config --encoding none -a -o -F -- "$s" "$f" | wc -l | tr -d ' ')"
       done; done

3. Byte offsets, one line per position, for every needle in every file. A
   needle with no hits in a file prints nothing. Do not cap or truncate
   this output:

       for s in <NEEDLES>; do for f in <SWEEP_FILES>; do
         rg --no-config --encoding none -a -b -o -F -- "$s" "$f" |
           while IFS= read -r o; do printf '%s:%s@%s\n' "$f" "$s" "$o"; done
       done; done

4. Route extraction, count and filtered:

       rg --no-config --encoding none -a -o -- "/api/v[0-9]/[a-zA-Z0-9/_-]+" <PRIMARY_FILE> | sort -u | wc -l | tr -d ' '
       rg --no-config --encoding none -a -o -- "/api/v[0-9]/[a-zA-Z0-9/_-]+" <PRIMARY_FILE> | sort -u | rg --no-config -i "upload|ingest|snapshot" || echo "no matching routes"

Report format: every line steps 1 to 4 print, verbatim and in step order.
If a command errors, report the error text verbatim and continue with the
rest. Do not commit anything, do not write files.

---

Accept the reproduction only if all file hashes, needle counts, offsets, and
route results match the primary run. Any divergence, `MISSING` line, or error
blocks the public verdict until explained. For an asar archive, compare the
raw count and unique raw offsets for each needle. Include unattributed offsets
and count each shared payload offset only once. For each needle and sweep
file, the number of offset lines in step 3 must also equal the count in step 2.
A mismatch can mean a command was altered or its output was cut short.
The reproducer can report mechanical observations. Attribution stays with
the primary run.
