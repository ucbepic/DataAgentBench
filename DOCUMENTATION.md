# DAB v1.0 Documentation

This document explains how to set up and run the Data Agent Benchmark (DAB), how its datasets and queries are organized, and how to build your own agent. For the paper, the leaderboard, and how to submit results, see the [README](README.md).

## Table of Contents

* [Benchmark Overview](#benchmark-overview)
* [Prerequisites](#prerequisites)
  * [Clone the Repository](#clone-the-repository)
  * [Install Dependencies](#install-dependencies)
  * [Setup Docker](#setup-docker)
  * [Setup Databases](#setup-databases)
  * [Set Database Configurations](#set-database-configurations)
  * [Add API Credentials](#add-api-credentials)
* [Run the Benchmark](#run-the-benchmark)
  * [Run the Built-in Agent](#run-the-built-in-agent-on-a-single-query)
  * [Execution Logs](#execution-logs)
  * [Validate Agent Answer](#validate-agent-answer)
* [Evaluate the Answers](#evaluate-the-answers)
  * [LLM Judge Ensemble](#llm-judge-ensemble)
  * [Non-LLM Judge](#non-llm-judge)
  * [Judge a Job Again](#judge-a-job-again)
* [Datasets and Queries](#datasets-and-queries)
  * [Dataset](#dataset)
  * [Query](#query)
* [Create Your Customized Agents](#create-your-customized-agents)
* [Reporting Bugs](#reporting-bugs)


## Benchmark Overview


This benchmark contains **17** datasets and **104** queries across various domains and **4** DBMSes:

| Dataset          | #DBs | DBMSes                     | #Tbls | #Queries |
| ---------------- | ---- | -------------------------- | ----- | -------- |
| agnews           | 2    | MongoDB, SQLite            | 3    | 4        |
| bookreview       | 2    | PostgreSQL, SQLite         | 2    | 3        |
| civic_unstructured | 2  | MongoDB, SQLite            | 2    | 10       |
| crmarenapro      | 6    | DuckDB, PostgreSQL, SQLite | 27   | 13       |
| cve              | 4    | DuckDB, MongoDB, PostgreSQL, SQLite | 8 | 10    |
| deps_dev_v1      | 2    | DuckDB, SQLite             | 3    | 2        |
| github_repos     | 2    | DuckDB, SQLite             | 6    | 4        |
| googlelocal      | 2    | PostgreSQL, SQLite         | 2    | 4        |
| imdb             | 2    | PostgreSQL, SQLite         | 21   | 10       |
| krama            | 3    | MongoDB, SQLite            | 5    | 10       |
| music_brainz_20k | 2    | DuckDB, SQLite             | 2    | 3        |
| pancancer_atlas  | 2    | DuckDB, PostgreSQL         | 3    | 3        |
| patents          | 2    | PostgreSQL, SQLite         | 2    | 3        |
| stockindex       | 2    | DuckDB, SQLite             | 2    | 3        |
| stockmarket      | 2    | DuckDB, SQLite             | 2754 | 5        |
| usaspending      | 4    | DuckDB, MongoDB, PostgreSQL, SQLite | 7 | 10    |
| yelp             | 2    | DuckDB, MongoDB            | 5    | 7        |





## Prerequisites

Before running DAB, please complete the following setup steps.

### Clone the Repository

Many datasets in DAB contain large database files exceeding 50MB and are tracked with Git LFS. If you want those files to come down during the clone itself, enable Git LFS **before** cloning:
```bash
git lfs install
```
Then clone and run the downloader:
```bash
git clone https://github.com/ucbepic/DataAgentBench.git
cd DataAgentBench
bash download.sh
```

`download.sh` serves two purposes:

- **Downloads large datasets that aren't on GitHub.** The ~5GB `PATENTS` database (`patent_publication.db`) is too large for the repo, so it's fetched from the Hugging Face mirror.
- **Repairs failed Git LFS pulls.** If Git LFS wasn't enabled before cloning or hit an error, some tracked files end up missing or as pointer stubs. The script checks each file in [`dataset_manifest.tsv`](./dataset_manifest.tsv) against its sha256 and (re)downloads any mismatch from the [Hugging Face Hub](https://huggingface.co/datasets/ruiyingm/DataAgentBench-data) mirror.

Files that already match are left untouched.


### Install Dependencies

We recommend using a dedicated virtual environment to ensure reproducibility.

**Using Conda (recommended):**

```bash
sudo apt-get install libpq-dev
conda env create -f environment.yaml
conda activate dabench
```

This will install all required dependencies specified in [environment.yaml](./environment.yaml).


### Setup Docker

- **Install Docker**
   Follow the [official guide](https://www.docker.com/get-started/).

    Version used in our experiments: **28.4.0**

- **Build the Docker image**:
  The image includes **Python 3.12**, **pandas**, and **PyArrow** pre-installed:

    ```bash
    docker build -t python-data:3.12 .
    ```

### Setup Databases

DAB evaluates agents across multiple database systems, so you must install and configure the following databases locally.
- **PostgreSQL**: 
  Install PostgreSQL from the [official website](https://www.postgresql.org/) and start the server.
  - **Minimum required version**: 17.5
  - Version used in our experiments: 17.7 (Ubuntu 17.7-3.pgdg24.04+1)
- **MongoDB**:
  Install MongoDB Community Edition from the [official website](https://www.mongodb.com/) and start the server.
  - Version used in our experiments: v8.2.1
- **SQLite & DuckDB**: 
  They operate directly on database files and do not require running a server.

### Set Database Configurations

After installing all databases, you need to configure connection parameters to match your local setup.

Default configuration values (defined in [db_config.py](./common_scaffold/tools/db_utils/)):

|**Parameter**|**Default value**|
|:-:|:-:|
|PG_CLIENT | "psql" |
| PG_HOST | "127.0.0.1" |
| PG_PORT | 5432 |
| PG_USER | "postgres" |
| PG_PASSWORD | "" |
| PG_DB | "test" |
| MONGO_URI | "mongodb://localhost:27017/" |
| SQLITE_PATH | "data/mydb.sqlite" |
| DUCKDB_PATH | "data/mydb.duckdb" |

**Option 1**:
Create a `.env` file in the project root. E.g.,

```
# PostgreSQL
PG_PASSWORD=your_password
PG_DB=mydb
# MongoDB (if authentication is required)
MONGO_URI=mongodb://username:password@localhost:27017/?authSource=admin
```

**Option 2**: 
Modify the defaults in [db_config.py](./common_scaffold/tools/db_utils/).




### Add API Credentials
Create a `.env` file in the project root and add your API keys:

```
AZURE_API_BASE=
AZURE_API_KEY=
AZURE_API_VERSION=
GEMINI_API_KEY=
TOGETHER_API_KEY=
```

Currently, we support 
- Microsoft Azure API (for GPT models)
- Google Gemini API (for Gemini models)
- Together.AI API (for Kimi models)

If you want to use a model not yet supported by default, you may register it in [DataAgent.py](./common_scaffold/DataAgent.py):
```python
# DataAgent.py (from line 76)
if "gpt" in deployment_name.lower():
      self.client = AzureOpenAI(
          api_key=os.getenv("AZURE_API_KEY"),
          api_version=os.getenv("AZURE_API_VERSION"),
          azure_endpoint=os.getenv("AZURE_API_BASE")
      )
  # add a new model here as an `elif` branch
  else:
      raise ValueError(f"Unsupported deployment name: {deployment_name}")
```
and a customized prompt to adapt to the format of your model's tool call ID in [prompt_builder.py](./common_scaffold/prompts/prompt_builder.py).

## Run the Benchmark

### Run the Built-in Agent on a Single Query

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
```


### Execution Logs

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
```

### Validate Agent Answer


DAB provides utilities to compute both **aggregated Pass@1 accuracy of a dataset** and **single-run correctness**.

#### Compute Pass@1 (50 Runs)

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


#### Validate a Single Run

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
```


## Evaluate the Answers

When you run DAB with `harbor/run.py`, Harbor judges each answer right after the agent finishes. There are two judges:

* the **LLM judge ensemble** (the default), which the leaderboard uses;
* the **non-LLM judge** (`--judge non-llm`), which uses each query's `validate.py` to check answers with code and need no API keys.

Each trial's `verifier/` folder holds two files:

* `reward.json`: `{"reward": 1 or 0, "unsure": 1 or 0}`;
* `result.json`: the verdict, the answer, and each judge's votes (or the validator's reason).

### LLM Judge Ensemble

Each LLM judge reads the question, the agent's answer and the query's criteria for a correct answer, and votes 1 (correct) or 0 (incorrect). An ensemble runs several judges, several times each. Its verdict is:

* **correct** if more than half of all votes are 1;
* **incorrect** if more than half of all votes are 0;
* **unsure** otherwise, for example after a 2-2 split. An unsure answer scores 0, and the report lists it for a person to check.

A judge call that fails after retries casts no vote.

Choose the ensemble with `--ensemble`, as a comma-separated list of `judge/model:trials`. The default, which the leaderboard uses, is `decision/gpt-6-luna:2,generation/claude-sonnet-5-5:2`: two trials of each model, so four votes. Put `--ensemble` before `--`, since it is an option of `run.py`, not of Harbor:

```bash
$ python harbor/run.py --all --ensemble decision/gpt-6-luna:3 -- -a <agent> -m <provider/model> -k 5
```

There are two kinds of judges:

* **decision** models return the probability that the answer is correct. A trial votes 1 when that probability is above 0.7.
* **generation** models are chat models that reply 1 or 0.

Each model needs a key in your shell:

| Judge | Model | Key |
| --- | --- | --- |
| `decision` | `gpt-6-luna` | `OPENAI_API_KEY` |
| `decision` | `typesafe/jev-*` | `OPENROUTER_API_KEY` |
| `generation` | `claude-*` | `CLAUDE_CODE_OAUTH_TOKEN` (Claude Code subscription) or `ANTHROPIC_API_KEY` (API credit) |
| `generation` | `gpt-*` | `OPENAI_API_KEY` |
| `generation` | any other model, by its OpenRouter name | `OPENROUTER_API_KEY` |

For Claude models, the judge uses the subscription when `CLAUDE_CODE_OAUTH_TOKEN` is set, and API credit when only `ANTHROPIC_API_KEY` is set. Get the token once with `claude setup-token`. With the subscription, the task's image also installs Claude Code, which the judge runs as `claude -p`.

`run.py` checks that the keys are set before it builds anything. Harbor asks you to confirm before it passes them into the container; add `-y` after `--` to skip the question.

### Non-LLM Judge

Add `--judge non-llm` to use each query's original `validate.py`, which checks whether the ground truth appears in the answer. It needs no keys, so it is a cheap way to debug an agent. Its scores are only approximate: it can miss a correct answer that is worded differently, so it never returns unsure.

### Judge a Job Again

To judge a finished job again, for example with a different ensemble, run `eval/eval.py` on the job folder or on one of its trial folders. It does not rerun the agent:

```bash
$ python -m eval.eval harbor/jobs/<job>
$ python -m eval.eval harbor/jobs/<job> --ensemble decision/gpt-6-luna:3
$ python -m eval.eval harbor/jobs/<job>/<trial>
```

It writes `scores_<time>.json` in that folder, with every setting of the run (defaults included) under `"args"`. Other options:

* `--dry-run` prints each judge's request and makes no calls;
* `--workers N` sets the number of parallel calls per judge model (default 10);
* `--temperature T` sets the temperature of generation models (not for Claude on the subscription).

To print a job's report again (undecided answers and pass@1 per dataset):

```bash
$ python harbor/report.py harbor/jobs/<job>               # for a terminal
$ python harbor/report.py harbor/jobs/<job> --markdown    # Markdown
```

## Datasets and Queries

<!-- To add a new dataset to DAB, you **must strictly follow the prescribed dataset and query folder structures** described above. This ensures that the benchmark can automatically locate databases, queries, and validation scripts. -->

<!-- After creating your dataset:

1. Verify that it runs correctly with the built-in agent.
2. Ensure all queries include `query.json`, `ground_truth.csv`, and `validate.py`.
3. Confirm database configurations are properly defined in `db_config.yaml`.

Once ready, please submit a **pull request** to our GitHub repository for review.

We welcome high-quality, realistic datasets that reflect complex enterprise data scenarios. -->


### Dataset

A dataset in DAB is organized as a folder under the project root. For example, for dataset `bookreview`:

```
query_bookreview/
├─ query_dataset/                  <- All database files
│  ├─ books_info.sql
│  └─ review_query.db
├─ query1/                         <- Each query stored in a separate folder
├─ db_config.yaml                   <- Database connection configuration
├─ db_description.txt               <- Description of the database schemas
└─ db_description_with_hint.txt     <- Optional hints for queries
```

<!-- Make sure you use the supported database formats: **PostgreSQL**， **MongoDB**, **SQLite**, or **DuckDB**.  -->

### Query

Each query is stored within its corresponding dataset folder:

```
query_1/
├─ query.json           <- The query as a double-quoted string
├─ ground_truth.csv     <- The ground-truth answer in plain text
└─ validate.py          <- Python script to validate an agent's output
```

`validate.py` defines a `validate` function with the following signature:

```python
def validate(llm_output: str):
    """
    Validate if the ground truth is present in the agent's answer.

    Returns:
        (True, "OK")   – if the answer matches the ground-truth
        (False, reason) – if it does not match
    """
```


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
