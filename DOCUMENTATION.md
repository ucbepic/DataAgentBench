# DAB Documentation

This document explains how the Data Agent Benchmark (DAB) organizes its datasets and queries, how to run your agent on DAB with Harbor, how DAB evaluates the answers, and how to build your own agent and report bugs. 

## Table of Contents

* [Overview](#overview)
  * [Datasets and Queries](#datasets-and-queries)
  * [Repository Structure](#repository-structure)
* [Run the Benchmark](#run-the-benchmark)
  * [Run the Full Benchmark](#run-the-full-benchmark)
  * [Run a Subset of Queries](#run-a-subset-of-queries)
  * [Run the Benchmark without Database Description or Hints](#run-the-benchmark-without-database-description-or-hints)
  * [Run DAB's Built-in Agent](#run-dabs-built-in-agent)
* [Evaluation](#evaluation)
  * [LLM Judge Ensemble](#llm-judge-ensemble)
  * [Non-LLM Evaluation](#non-llm-evaluation)
  * [Re-Evaluation without Rerunning the Agent](#re-evaluation-without-rerunning-the-agent)
* [Create Your Customized Agents](#create-your-customized-agents)
* [Reporting Bugs](#reporting-bugs)


## Overview



### Datasets and Queries

DAB (v2.0) contains **17** datasets and **104** queries across various domains and **4** DBMSes:

<p align="center"><img src="docs/dataset_treemap.svg" alt="DAB datasets grouped by domain. Tile area shows the number of queries; chips show the database systems each dataset uses." width="820"/></p>

The number of tables in each dataset:

| Dataset            | #Tables | Dataset            | #Tables |
| ------------------ | ------- | ------------------ | ------- |
| agnews             | 3       | krama              | 5       |
| bookreview         | 2       | music_brainz_20k   | 2       |
| civic_unstructured | 2       | pancancer_atlas    | 3       |
| crmarenapro        | 27      | patents            | 2       |
| cve                | 8       | stockindex         | 2       |
| deps_dev_v1        | 3       | stockmarket        | 2754    |
| github_repos       | 6       | usaspending        | 7       |
| googlelocal        | 2       | yelp               | 5       |
| imdb               | 21      |                    |         |

### Repository Structure

Each dataset in DAB is a folder under the project root. It contains the databases, the queries, and other metadata used in an agent's prompt:

```
query_<dataset_name>/
├─ query_dataset/                  <- All database files
│  ├─ <database_1>
│  └─ <database_2>
├─ db_config.yaml                  <- Database connection configuration
├─ db_description.txt              <- Optional description of the schemas
├─ db_description_withhint.txt     <- Optional hints for the queries
├─ query1/                         <- Each query in its own folder
├─ query2/
└─ ...
```

Each query folder, inside its dataset folder, contains the query itself, its ground-truth answer, and a code snippet for the [non-LLM evaluation](#non-llm-evaluation):

```
query<N>/
├─ query.json           <- The natural-language question
├─ ground_truth.csv     <- The ground-truth answer
└─ validate.py          <- Non-LLM evaluation of the agent's answer
```

## Run the Benchmark

You can run your agent on DAB with [Harbor](https://docs.harborframework.com/), on [all queries](#run-the-full-benchmark) or on [a subset of queries](#run-a-subset-of-queries). You can also run your agent with one of the [three types of prompts](#run-the-benchmark-without-database-description-or-hints): (1) the query only; (2) the query and a description of its dataset's schema; (3) the query, the dataset description, and hints for answering the query.

### Run the Full Benchmark

To run your agent on all 104 queries, with `k` ($\ge$ 5) trials each, first connect your agent to [Harbor](https://docs.harborframework.com/agents). Then, in the root folder of the DAB repository, run:

```bash
$ python harbor/run.py --all --description --hints -- -a <agent> -m <provider/model> -k <k>
```

The results go to `harbor/jobs/`.

### Run a Subset of Queries

To run a subset of queries, use `--tasks` instead of `--all`. For example, `--tasks agnews/1` runs query 1 of agnews, and `--tasks agnews` runs all queries of agnews. You can also combine them:

```bash
$ python harbor/run.py --tasks cve yelp/3 agnews/1 --description --hints -- -a <agent> -m <provider/model> -k 5 # run all queries in the cve dataset, query 3 in yelp, and query 1 in agnews
```

### Run the Benchmark without Database Description or Hints

In the commands above, the prompt of each query includes not only the query, but also the database description (e.g., [agnews's description](query_agnews/db_description.txt)) and the hints (e.g., [agnews's hints](query_agnews/db_description_withhint.txt)). To leave the database description or the hints out of the prompt, drop `--description` or `--hints`:

```bash
$ python harbor/run.py --all -- -a <agent> -m <provider/model> -k 5                 # query only
$ python harbor/run.py --all --description -- -a <agent> -m <provider/model> -k 5   # query and database description, without hints
```


### Run DAB's Built-in Agent

TODO: intergrate into harbor later.
<!-- 
DAB comes with a built-in agent. You can run the agent on a specific query as follows:

**Example:** Run a single trial of GPT-5-mini on `query1` of the `bookreview` dataset, with up to 100 agent iterations and dataset hints enabled:

```bash
python run_agent.py \
    --dataset bookreview \
    --query_id 1 \
    --llm gpt-5-mini \
    --iterations 100 \
    --use_hints \
    --root_name run_0
``` -->


<!-- ### Execution Logs

Logs for this run will be saved under:

```
query_bookreview/query1/logs/data_agent/run_0
```

The log directory has the following structure:

```
run_0/
├─ exec_tool_work_dir/     <- Working directory for the `execute_python` tool (Docker)
├─ final_agent.json        <- Full agent trajectory and execution statistics
├─ llm_calls.jsonl         <- All LLM API calls made by the agent
└─ tool_calls.jsonl        <- All tool calls made by the agent
``` -->

<!-- ### Validate Agent Answer


DAB provides utilities to compute both **aggregated Pass@1 accuracy of a dataset** and **single-run correctness**.

### Compute Pass@1 (50 Runs)

We provide a script [`avg_accuracy.py`](./python_script/) to compute **Pass@1 accuracy** across **50 runs per query** of a dataset.

Before running the script, make sure your run logs are organized under the following directory structure (you may need to first move them from the dataset folder to the `results-<model_name>/` directory):

```
results-gpt-5-mini/
└─ query_bookreview/
   └─ query1/
      └─ data_agent/
         ├─ run_0/
         ├─ run_1/
         ├─ ...
         └─ run_49/
```

Then compute Pass@1 as follows:

```python
from python_script.avg_accuracy import avg_acc

print(avg_acc("bookreview", "gpt-5-mini"))
```

This will aggregate validation results across runs and queries and report the final Pass@1 accuracy for the dataset.


### Validate a Single Run

After an agent run completes, you can validate its final answer against the ground truth:

```python
from pathlib import Path
import json

run_dir = Path("query_bookreview/query1/logs/data_agent/run_0")

with open(run_dir / "final_agent.json", encoding="utf-8") as f:
    llm_json = json.load(f)

llm_answer = llm_json["final_result"]
term_reason = llm_json["terminate_reason"]

if term_reason == "no_tool_call":
    validation_result = {"is_valid": False}
else:
    validation_result = validate(query_dir, llm_answer, term_reason)
```

The validation result follows this structure:

```python
{
  "timestamp": "YYYYMMDD_HHMMSS",
  "query_name": "query1",
  "is_valid": True/False,   # Whether the agent’s answer matches the ground truth
  "reason": "...",          # Explanation for success or failure
  "ground_truth": "...",    # The ground-truth answer
  "llm_answer": "...",      # The agent's final answer
}
``` -->


## Evaluation

DAB evaluates the *pass@1* score of each query.
When you run DAB locally with `harbor/run.py`, each answer is evaluated right after the agent finishes. There are two evaluation methods:

* the [**LLM judge ensemble**](#llm-judge-ensemble) (the default), which uses one or more LLMs to judge whether each answer is correct;
* the [**non-LLM evaluation**](#non-llm-evaluation), which uses code instead of LLMs and gives approximate scores.

Both methods evaluate only the *first L + 200 characters* of an answer, where *L* is the length of the query's ground truth. This stops an agent from padding its answer with many candidates so that one of them matches the ground truth.

The evaluation result of each answer is stored in its trial's `verifier/` folder. For a finished run, you can also [**re-evaluate the answers without rerunning your agent**](#re-evaluation-without-rerunning-the-agent).

### LLM Judge Ensemble

An ensemble consists of one or more LLM judges $J_1, \ldots, J_n$ ($n \ge 1$). Each judge $J_i$ checks each answer for $k_i \ge 1$ times, and each time outputs a vote: 1 (correct) or 0 (incorrect). The final result is:

* **correct** if more than half of all votes are 1;
* **incorrect** if more than half of all votes are 0;
* **unsure** otherwise. An unsure answer scores 0, and is reported for a human expert to audit.


#### Two Types of LLM Judges

DAB supports two types of LLM judges:

* **decision** models (e.g., `gpt-6-luna` and `typesafe/jev-1.13`) return the probability that the answer is correct. A check votes 1 when this probability is above 0.7.
* **generation** models (e.g., `claude-sonnet-5-5`, OpenAI `gpt-*` models, and any model on OpenRouter) are chat models that reply 1 (correct) or 0 (wrong).


#### Set Up a Customized Ensemble

To [run the benchmark](README.md#run-the-benchmark) with a customized LLM ensemble, first set the API keys that your ensemble needs in your shell:

```bash
$ export <KEY>=<your-api-key> # E.g., OPENAI_API_KEY=<your OpenAI key>
```

Each judge model needs one of these keys:

| Judge | Model | Key |
| --- | --- | --- |
| `decision` | `gpt-6-luna` | `OPENAI_API_KEY` |
| `decision` | `typesafe/jev-*` | `OPENROUTER_API_KEY` |
| `generation` | `claude-*` | `CLAUDE_CODE_OAUTH_TOKEN` (Claude Code subscription) or `ANTHROPIC_API_KEY` (API credit) |
| `generation` | `gpt-*` | `OPENAI_API_KEY` |
| `generation` | any other model, by its OpenRouter name | `OPENROUTER_API_KEY` |

DAB checks that all the keys your ensemble needs are set before it builds and runs anything.

Then, when you run the benchmark, add `--ensemble` followed by a comma-separated list of judges, each written as $J_i$:$k_i$, where $J_i$ is `judge-type/model-name`. For example, an ensemble with one decision model that checks each answer 3 times:

```bash
$ python harbor/run.py --all --ensemble decision/gpt-6-luna:3 -- -a <agent> -m <provider/model> -k 5
```

If you omit `--ensemble`, Harbor uses the default ensemble, `decision/gpt-6-luna:2,generation/claude-sonnet-5-5:2`, used by DAB's leaderboard.




### Non-LLM Evaluation


To use the non-LLM evaluation, add `--judge non-llm`:

```bash
$ python harbor/run.py --all --judge non-llm -- -a <agent> -m <provider/model> -k 5
```

This method is a cheap way to debug your agent. Its scores are only approximate.

### Re-Evaluation without Rerunning the Agent

To evaluate a finished job again (e.g., with an LLM judge ensemble after you ran the benchmark with the non-LLM evaluation), run `eval/eval.py`. It does not rerun your agent.


#### Re-evaluate the Full Benchmark

```bash
$ python -m eval.eval harbor/jobs/<job> # use the default ensemble
$ python -m eval.eval harbor/jobs/<job> --ensemble decision/gpt-6-luna:3
```

#### Re-evaluate a Single Answer

```bash
$ python -m eval.eval harbor/jobs/<job>/<trial>
```

#### Evaluation Results

The results are written to `scores_<time>.json` in the folder that you re-evaluate (a job folder or a trial folder).

`harbor/report.py` prints the results, including the unsure answers (see [LLM Judge Ensemble](#llm-judge-ensemble)) and pass@1 per dataset. It reports results from either of two sources:

* a **job folder**: the results of the original harbor run;
* a **scores file**: the results of a re-evaluation.

Each can be printed for the terminal, or as Markdown with `--markdown`, e.g.,

```bash
$ python harbor/report.py harbor/jobs/<job>                                  # original run, in the terminal
$ python harbor/report.py harbor/jobs/<job>/scores_<time>.json --markdown    # re-evaluation, as Markdown
```

When you upload a job (see [Submit to the Leaderboard](README.md#submit-to-the-leaderboard)), you can upload re-evaluation results with `--scores` to replace the original run's (the default) in `result.json`; your local job folder is not changed. 

```bash
$ python harbor/upload.py harbor/jobs/<job> --scores harbor/jobs/<job>/scores_<time>.json harbor/jobs/<job>/<trial>/scores_<time>.json    # one or more scores files; later scores overwrite earlier ones
```



<!-- To add a new dataset to DAB, you **must strictly follow the prescribed dataset and query folder structures** described above. This ensures that the benchmark can automatically locate databases, queries, and validation scripts. -->

<!-- After creating your dataset:

1. Verify that it runs correctly with the built-in agent.
2. Ensure all queries include `query.json`, `ground_truth.csv`, and `validate.py`.
3. Confirm database configurations are properly defined in `db_config.yaml`.

Once ready, please submit a **pull request** to our GitHub repository for review.

We welcome high-quality, realistic datasets that reflect complex enterprise data scenarios. -->




## Create Your Customized Agents

DAB allows you to **implement and run your own agents** while leveraging built-in tools for database querying and Python execution. These utilities, located under [`tools/`](./common_scaffold/tools/), provide:

* **Automatic Database Connection**

  * Loads database configurations from `db_config.yaml` for each dataset.
  * No need to manually connect to PostgreSQL, MySQL, MongoDB, SQLite, or DuckDB — all connections are handled automatically via [`db_utils`](./common_scaffold/tools/db_utils/).

* **Read-only Database Querying**

  * Ensures queries are read-only, preventing accidental writes that could pollute the data.

* **Safe Python Execution Environment**

  * Executes Python code with a 600-second timeout in a Docker environment with Python 3.12, `pandas`, and `pyarrow` pre-installed.
  * Protects your local machine from unsafe operations by the agent.

* **Agent Reference Implementation**

  * [`DataAgent.py`](./common_scaffold/DataAgent.py) is a fully functional built-in agent.
  * Use it as a template to implement and test your own agent.


## Reporting Bugs

If you find a bug in a task, please [open an issue](https://github.com/ucbepic/DataAgentBench/issues/new).

**Title.** The place of the bug, in the form `dataset/query/place`. The place is one of:

- the question in `query.json`
- the expected answer in `ground_truth.csv`
- the answer checker in `validate.py`

For example: `query_cve/query3/ground_truth.csv`.

**Description.** In the issue, explain:

1. **The bug.** Describe what is wrong in one to three short sentences.
2. **Details (optional).** Add anything that shows or explains the bug, such as a code snippet, or the data involved.
3. **Your fix (optional).** If you have one, propose it in one to three short sentences, followed by any details (e.g., a code snippet to fix it).

A made-up example, for the title above:

> **Bug:** The ground truth counts CVE-2023-1234 twice. The correct count is 41, not 42.
>
> **Details:** This query shows that CVE-2023-1234 appears twice in the KEV table:
>
> ```sql
> SELECT cve_id, COUNT(*) FROM kev_entries GROUP BY cve_id HAVING COUNT(*) > 1;
> ```
>
> **Fix:** Remove the duplicate row from `ground_truth.csv`.
