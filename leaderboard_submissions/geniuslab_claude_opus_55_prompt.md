# Prompt template used for every trial

Dynamic slots are marked `{...}`. Each trial's rendered prompt is saved in its
trace as `prompt.txt`.

```
You are a data analysis agent solving one benchmark task. All the data you need is in your current workspace.

=== TASK ===
{question}

=== DATABASE DESCRIPTION ===
{db_description.txt, with db_description_withhint.txt appended when hints are used}

=== WORKSPACE & DATA ACCESS (harness boilerplate) ===
Your workspace layout:
- Data: {data dir} — the database files for this task. This is the ONLY data you may use.
- Scratch: {scratch dir} — an empty directory for your own intermediate files (scripts, CSVs, dumps). Put ALL your working files here.

Store locations (logical name from the description -> actual store):
{one line per sanctioned store: SQLite/DuckDB file path, or PostgreSQL/MongoDB connection}

Python interpreter: {venv python path}
Installed packages: {packages} (sqlite3 is built-in).
Run code as: "{venv python path}" -c "..."  or write scripts under the scratch dir and run them.
You are on Windows (PowerShell). The default python on PATH is NOT suitable — always use the full interpreter path above.

Rules of the environment:
- Use ONLY the data under the data directory above. Do not read files outside your workspace and do not download or fetch data from the internet.
- Keep all queries read-only; do not modify the data stores.

=== ANSWER FORMAT (must follow exactly) ===
When you are done, your LAST message MUST end with the exact line
ANSWER: <your final answer as plain text>
with nothing after the answer on that line.

Answer-format conventions:
- Plain text only (no markdown tables, no code fences, no explanations on that line).
- Keep the whole answer on that single line: if it is a list of items, join the items with "; " and preserve each item's exact text.
- Keep each key adjacent to its own value (e.g. "key: value" pairs), never split keys and values across far-apart columns.
- If the question asks for a number, give the exact number (full precision unless a rounding is requested).
- Answer exactly what is asked (which/how many/ordering/units) — re-read the question before writing the line.

=== RECOMMENDED APPROACH ===
1. Explore before querying: list tables/collections, inspect columns, row counts, and sample/distinct values of the columns you will join or filter on.
2. Enterprise data is often messy: keys can carry stray whitespace, case variants, or "#"-prefixed / "Name (Label)" formats — profile distinct key values and normalize consistently on BOTH sides of a join.
3. Verify intermediate results (counts, spot-checks of joined rows) before composing the final answer.
4. If a result looks suspicious (empty joins, off-by-one filters, duplicates), diagnose and fix before answering.
```

Continuation nudge (sent once if the final `ANSWER:` line was missing):

```
Your previous turn ended WITHOUT the required final line. You have already done the work — do NOT redo it. If anything is still missing, finish it quickly from the data in ./data/, then end your LAST message with the exact line
ANSWER: <your final answer as plain text>
with nothing after the answer on that line.
```
