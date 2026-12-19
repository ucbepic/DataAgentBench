# Solver tools and runtime observations

AiWork.DataAgent · v2.8.9rc708

The solver used the seven functions listed [below](#solver-function-definitions). [Review prompts](review_prompts.md) describes the separate, single-function reviewer interface. The [system message](system_prompt.txt) is shared. The public [trace archive](../../trace.tar.xz) contains the solver’s tool arguments and results.

## Planning and execution

`PlanCreate` replaces the current task list and requires a `contract`. The solver supplies the unit, concepts, open questions, measure, delivery constraints, candidate attributes and three text excerpts. The runtime searches for each nonempty excerpt literally, first in the question and then in the supplied input. It records the first matching span and source digest, or a failed match. A match establishes where the words occur. The solver and reviewer assess what they mean.

The first plan also returns an independent source assessment. Each successful plan clears earlier retained review evidence and returns the following fixed `execution_protocol` string as one line with no trailing newline.

```text
Trace each material phrase to its actual source. The lexical index shows at most 128 visible locations as database, object and attribute. These are leads only. Treat the independent assessment as untrusted hypotheses. Resolve each material concern with evidence. Respect identities and declared table grain established by the supplied definitions. For each exclusion or record collapse, identify the explicit requirement it enforces. Do not turn a data quality concern into a new eligibility condition. Do not discard distinctions before you can justify doing so. Where more than one source could express a requested concept, preserve the information needed to recover the requested result without assuming which meaning the user intended. Verify the effect on the actual result, not just the source metadata. Use ExecTool keep_evidence for the relevant wording, qualified sources and decisive observations. Keep judgments and drafts separate from observations. Choose the analysis yourself. Keep the original scope fixed and omit internal work.
```

When the solver marks all tasks complete, `TaskStateUpdate` can return the request, retained evidence, whether text was staged and the checked excerpts. The solver chooses its queries and writes the Python analysis.

## Lexical schema retrieval

The planner searches field names already present in the schema cache. It supplies the contract’s `concepts` followed by `bindings`. The code uses Unicode normalization, token boundaries and the Sørensen–Dice coefficient over sets of character trigrams. A score of at least 0.5 qualifies a field name. The limits are six names per matched term and eight matched terms. Ties use field-name order. The calculation uses no stored vocabulary or synonym table.

The following functions are reproduced from the evaluated runtime. They operate on names. They do not match data rows, choose a join or calculate the requested measure.

```python
def _terms(value):
    """Case-insensitive word and character fragments with no stored vocabulary."""
    s = unicodedata.normalize("NFKC", value)
    buf = ""
    for i, char in enumerate(s):
        if not char.isalnum() or (char.isupper() and i and s[i-1].islower()):
            if buf:
                yield buf.casefold()
            buf = ""
        if char.isalnum():
            buf += char
    if buf:
        yield buf.casefold()


def _grams(word):
    return {word[i:i+3] for i in range(len(word)-2)}


def _schema_matches(concepts, profiles):
    """Search only names already visible in this trial. Scores are lexical."""
    fields = set()
    for profile in profiles.values():
        for meta in (profile.get("tables") or {}).values():
            for name in meta.get("field_names", []):
                if isinstance(name, str) and 0 < len(name) <= 128:
                    fields.add(name)
    index = {}
    for name in fields:
        for word in _terms(name):
            if len(word) >= 3:
                index.setdefault(word, set()).add(name)
    grams = {word: _grams(word) for word in index}
    result = []
    seen = set()
    for term in _terms(" ".join(concepts)[:1024]):
        if term in seen or len(term) < 3:
            continue
        seen.add(term)
        target = _grams(term)
        hits = {}
        for word, gram in grams.items():
            score = 2 * len(target & gram) / (len(target)+len(gram))
            if score >= 0.5:
                for name in index[word]:
                    hits[name] = max(hits.get(name, 0), score)
        if not hits:
            continue
        labels = sorted(hits,key=lambda k: (-hits[k], k))[:6]
        result.append(dict(term=term, matches=labels))
        if len(result) >= 8:
            break
    return result
```

The plan receipt includes `lexical_schema_matches` when matches exist. For the union of returned names, the runtime lists up to 128 lexicographically sorted triples of database, object and field in `source_locations`. Grouped table representatives are available for location lookup. The lexical index itself reads the profile’s `tables` mapping.

## Runtime observations

The initial `<schema-profile>` hint includes the assigned database profiles and names occurring at least twice across the listed table schemas. The profile is also available through `GetSchemaTool`. Metadata can be cached by database specification. The fixed hint note reads “Observed schema and value summaries. Samples may be incomplete.”

- **SQL.** The ordinary table profile counts rows and samples up to 200 rows. For tables above 10,000 rows it tries distributed sampling on SQLite or repeatable system sampling on PostgreSQL, with a limited read as fallback. It skips further profiling of text with a mean sampled length of at least 150 characters. For eligible columns with at most 32 distinct sample values, it requests grouped counts over the full table, limiting the result to 33 groups. It publishes frequencies for 1–32 groups. SQLite tables above 50,000 rows use one scan over candidate columns and stop collecting counts for a column once the limit is exceeded. Recognized date and datetime strings can carry minima and maxima.
- **Large SQL schemas.** Above 50 tables, the runtime groups tables by their ordered column names, profiles one representative per group and omits the representative’s extrema from the group summary. The summary identifies the sampled table, row-count coverage and whether counts are estimates.
- **MongoDB.** The runtime uses an estimated document count and up to 200 documents to discover fields and sample types. For non-long scalar fields with at most 32 sampled values in collections estimated at no more than 200,000 documents, it requests up to 33 groups and includes frequencies for 1–32 groups.
- **Count representation.** When distinct values would collide as JSON object keys, the profile emits a list of values, types and counts. These profiles can include full-source counts even when a sample determined which columns to inspect. The solver must investigate the meaning of shared names and repeated values.
- **Duplicate identifiers.** The shared system message mentions duplicate IDs. The profile has no dedicated per-ID duplicate flag. The optional query statistic described below compares entire rows.
- **Time and context.** The solver receives an elapsed-time hint against a 120-minute budget. At 80% the hint adds “Return your best answer soon.” Above an estimated 2,000,000 context characters the runtime can compact old query previews longer than 12,000 characters and selected long error messages outside the latest 60 blocks. Query files remain available.

## Query results

`QueryDBTool` saves the complete JSON result in the trial workspace. Its receipt includes the row count, file basename and first 20 rows. If the serialized preview payload exceeds 120,000 characters, strings longer than 2,000 characters in the preview are shortened and marked. The saved file retains the full values.

For dictionary rows in results of 2–20,000 rows, the tool compares the JSON representation of each entire row with keys sorted. If fewer distinct representations exist than rows, it also reports `n_distinct_rows`. It leaves the rows and their order intact. This field appeared in 62 of 1,437 successful query results across 56 trials.

```python
try:
    if 2 <= len(rows) <= 20_000 and isinstance(rows[0], dict):
        distinct_rows = {
            json.dumps(row, sort_keys=True, ensure_ascii=False, default=str)
            for row in rows
            if isinstance(row, dict)
        }
        if len(distinct_rows) < len(rows):
            payload["n_distinct_rows"] = len(distinct_rows)
except Exception:
    pass
```

## Execution, evidence and delivery

`ExecTool` runs a fresh Python process for each call. The solver can use files to carry data across calls. It prints a JSON result after the required marker. The runtime records script and result digests.

- With `stage_text=true`, the solver can supply a string or a sequence of 1–4,096 literal strings and exact cell references. A reference contains only `file`, `row` and `field`. It selects a retained query snapshot by basename, a zero-based row and an exact key. The runtime copies string cells verbatim and serializes other cells as JSON. It joins fragments with no separator, recording the source and span of each reference. The assembled sequence is limited to 200,000 characters. The trial retains up to 96 snapshots within a 16 MiB budget.
- With `keep_evidence=true`, the runtime retains the returned JSON text or its length and digest under the [review limits](review_prompts.md#evidence-limits). When both options are set, the evidence uses the JSON encoding of the assembled string.
- `ReturnAnswerTool` checks any staged text for exact equality. To change staged text the solver must stage a replacement. The first eligible draft goes through [submission review](review_prompts.md#submission-review). The runtime records the first successful delivery.

## Solver function definitions

The following JSON array gives the names, descriptions and parameter schemas in request order. The `strict` field describes the API request. Tool implementations also validate their arguments locally. The array was reconstructed from the runtime and framework definitions and checked against all 6,618 solver request records.

For the `tool_schema_sha256` field, parse the array and use the [JSON digest procedure](review_prompts.md#reproducing-the-two-message-digests). Its SHA-256 digest is `7b759e3f620d8a1ab1c496880affb07c8b83c1dbcabee6bf6bdf8d6bf41c8492`.

```json
[
  {
    "type": "function",
    "name": "QueryDBTool",
    "description": "Run a SQL query or a MongoDB find query. Returns JSON with n (row count), path (filename in the working directory for a JSON array of all records, read with json.load), and preview (first 20 records).",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "db_name": {
          "description": "Logical database name from DATABASE DESCRIPTION.",
          "type": "string"
        },
        "query": {
          "description": "SQL query string or MongoDB JSON find query.",
          "type": "string"
        }
      },
      "required": [
        "db_name",
        "query"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "ListDBTool",
    "description": "List tables or collections for a given logical database.",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "db_name": {
          "description": "Logical database name from DATABASE DESCRIPTION.",
          "type": "string"
        }
      },
      "required": [
        "db_name"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "GetSchemaTool",
    "description": "Return a live schema profile (row counts, field_names, types, low-cardinality values, min/max).",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "db_name": {
          "description": "Logical database name from DATABASE DESCRIPTION.",
          "type": "string"
        }
      },
      "required": [
        "db_name"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "ExecTool",
    "description": "Run Python code in a fresh stateless process (installed libraries: numpy, pandas, pyarrow, scipy, scikit-learn).",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "code": {
          "description": "Python code ending with __RESULT__: and JSON output.",
          "type": "string"
        },
        "stage_text": {
          "default": false,
          "description": "Bind exact computed text. Print a JSON string or an array of text fragments and {file, row, field} references. Each reference copies a query cell by basename, zero-based row and exact field. No separator is added.",
          "type": "boolean"
        },
        "keep_evidence": {
          "default": false,
          "description": "Retain the exact JSON output for verification. Up to sixteen outputs are retained, with full text up to 16384 bytes each when within the review budget, and size and digest otherwise.",
          "type": "boolean"
        }
      },
      "required": [
        "code"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "PlanCreate",
    "description": "Create a complete Plan and replace any current Plan atomically. All tasks start in pending state. Use stable task IDs and express dependencies with blocked_by.",
    "parameters": {
      "$defs": {
        "PlanCreateTaskInput": {
          "additionalProperties": false,
          "properties": {
            "id": {
              "type": "string"
            },
            "subject": {
              "type": "string"
            },
            "description": {
              "type": "string"
            },
            "blocked_by": {
              "items": {
                "type": "string"
              },
              "type": "array"
            }
          },
          "required": [
            "id",
            "subject",
            "description"
          ],
          "type": "object"
        }
      },
      "additionalProperties": false,
      "properties": {
        "tasks": {
          "items": {
            "$ref": "#/$defs/PlanCreateTaskInput"
          },
          "type": "array"
        },
        "contract": {
          "additionalProperties": false,
          "properties": {
            "unit": {
              "description": "Object, identity and population from the request.",
              "minLength": 1,
              "type": "string"
            },
            "concepts": {
              "description": "Request terms used in the plan.",
              "items": {
                "type": "string"
              },
              "minItems": 1,
              "type": "array"
            },
            "alternatives": {
              "description": "What, if anything, needs clarification or verification.",
              "minLength": 1,
              "type": "string"
            },
            "measure": {
              "description": "Requested operation and its scope.",
              "minLength": 1,
              "type": "string"
            },
            "delivery": {
              "description": "Presentation constraints supplied by the user.",
              "minLength": 1,
              "type": "string"
            },
            "bindings": {
              "description": "Source attributes to investigate in this plan. Use [] if unknown.",
              "items": {
                "type": "string"
              },
              "type": "array"
            },
            "population_excerpt": {
              "description": "Exact excerpt defining membership or scope, empty if unstated.",
              "type": "string"
            },
            "operation_excerpt": {
              "description": "Exact definition of the operation in the supplied text, empty if absent.",
              "type": "string"
            },
            "grain_excerpt": {
              "description": "Exact words identifying the requested unit, empty if absent.",
              "type": "string"
            }
          },
          "required": [
            "unit",
            "concepts",
            "alternatives",
            "measure",
            "delivery",
            "bindings",
            "population_excerpt",
            "operation_excerpt",
            "grain_excerpt"
          ],
          "type": "object"
        }
      },
      "required": [
        "tasks",
        "contract"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "TaskStateUpdate",
    "description": "Update only one current Plan task state. Dependencies are advisory and do not prevent pending, in_progress, or completed updates.",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "task_id": {
          "type": "string"
        },
        "state": {
          "enum": [
            "pending",
            "in_progress",
            "completed"
          ],
          "type": "string"
        }
      },
      "required": [
        "task_id",
        "state"
      ],
      "type": "object"
    },
    "strict": false
  },
  {
    "type": "function",
    "name": "ReturnAnswerTool",
    "description": "Finish and return the final plain-text answer.",
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "answer": {
          "description": "Final plain-text answer to the query.",
          "type": "string"
        }
      },
      "required": [
        "answer"
      ],
      "type": "object"
    },
    "strict": false
  }
]
```
