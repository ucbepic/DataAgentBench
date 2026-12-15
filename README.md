# DAB: Data Agent Benchmark


[![Leaderboard][leaderboard-badge]][leaderboard]
[![Documentation][docs-badge]][docs]
[![Paper][paper-badge]][paper]


[Data Agent Benchmark (DAB)](https://github.com/ucbepic/DataAgentBench) is a benchmark designed to evaluate data agents on diverse, complex, realistic, high-quality data-oriented tasks. 
DAB welcomes [leaderboard submissions](#submit-to-the-leaderboard), and you can [open an issue](DOCUMENTATION.md#reporting-bugs) to report bugs in any task.


## News

- **2026-12-11:** Released DAB v2.0:
  - 50 new queries in 5 new datasets: civic_unstructured, cve, imdb, krama, and usaspending
  - DAB can run on [Harbor](#run-the-benchmark)
- **2026-03-02:** Released DAB v1.0, with 54 queries in 12 datasets.

## Datasets and Queries

DAB has 17 datasets and 104 queries from various domains.
Each dataset stores its data in 2-4 different database systems.
To answer a query, an agent has to combine data from multiple databases and use domain knowledge.

<p align="center"><img src="docs/dataset_treemap.svg" alt="DAB datasets grouped by domain. Tile area shows the number of queries; chips show the database systems each dataset uses." width="820"/></p>

Each dataset is deliberately messy in two ways to mirror the complexity of enterprise data:

**Mismatched join keys.** The same entity's key can be formatted differently in different tables. The agent must reconcile the formats before it can join the tables.

**Values hidden in text.** Some values a query needs appear only inside free text. The agent must extract them before it can use them.

## Run the Benchmark

DAB runs on [Harbor](https://docs.harborframework.com/): each query runs in its own Docker container with its databases already loaded, and the agent has up to one hour to answer it. A full run of DAB needs ~35 GB free disk space; each query requires at least 5 trials.
DAB currently supports running Harbor locally; it doesn't support [cloud sandboxes](https://docs.harborframework.com/sandboxes/pre-integrated-sandboxes#run-with-a-cloud-sandbox).

**1. Install** [Docker](https://docs.docker.com/get-started/get-docker/), [Harbor](https://docs.harborframework.com/getting-started/installation), and PyYAML:

```bash
$ uv tool install harbor    # or: pip install harbor
$ pip install pyyaml
```

**2. Clone** this benchmark:

```bash
$ git clone https://github.com/ucbepic/DataAgentBench.git
$ cd DataAgentBench
```

**3. Download** the data:

```bash
$ bash download.sh
```

**4. Choose** a local evaluation method:
When you [submit to the leaderboard](#submit-to-the-leaderboard), DAB v2.0 evaluates your answers with an ensemble of LLM judges (`gpt-6-luna` and `claude-sonnet-5-5`).
Locally, you can evaluate answers in one of two ways:

- **LLM as a judge.** You can set up any ensemble of LLM judges (see the [documentation](DOCUMENTATION.md#evaluate-the-answers)).
For example,
to use the leaderboard's ensemble, you need an OpenAI API key, and either a Claude Code subscription or Anthropic API credit. Judging a full run (104 queries, 5 trials each) costs about $0.10 of OpenAI usage and $3 of Claude usage. Set the keys before you run step 5:

  ```bash
  $ export OPENAI_API_KEY=<your OpenAI key>
  # then, for Claude, either a Claude Code subscription:
  $ claude setup-token                        # prints a token
  $ export CLAUDE_CODE_OAUTH_TOKEN=<token>
  # or Anthropic API credit:
  $ export ANTHROPIC_API_KEY=<your Anthropic key>
  ```

- **Non-LLM evaluation.** If you don't have the API credentials, or want a cheap evaluation while you debug your agent, you can add `--judge non-llm` to the command in step 5 to evaluate answers with code instead of LLMs. This method gives approximate scores.


**5. Run** all queries, 5 trials each:

Connect your agent to [Harbor](https://docs.harborframework.com/agents), then run every query 5 times:

```bash
$ python harbor/run.py --all --description --hints -- -a <agent> -m <provider/model> -k 5
```



<!-- below goes to docs -->
<!-- Results go to `harbor/jobs/`.  -->

<!-- To run a subset of queries, use `--tasks` instead of `--all`. For example:

```bash
$ python harbor/run.py --tasks cve yelp/3 agnews/1 --description --hints -- -a <agent> -m <provider/model> -k 5 # run all queries in the cve dataset, query 3 in yelp, and query 1 in agnews
```

To leave the database description or the hints out of the prompt, drop `--description` or `--hints`:

```bash
$ python harbor/run.py --all -- -a <agent> -m <provider/model> -k 5                 # query only
$ python harbor/run.py --all --description -- -a <agent> -m <provider/model> -k 5   # query and database description, without hints
``` -->

<!-- below goes to docs -->
<!-- 
**6. Read the results.** After the run, `harbor/run.py` prints a report of the job:

- the answers the judge could not decide, for you to check by hand;
- pass@1 per dataset (the average over its trials), and the overall pass@1, which is the average over datasets. An undecided answer and a failed trial both count as 0.

To print the report again, or as Markdown:

```bash
$ python harbor/report.py harbor/jobs/<job>               # for a terminal
$ python harbor/report.py harbor/jobs/<job> --markdown    # Markdown
```

To judge a finished job again, for example with a different ensemble, run `eval/eval.py` on the job folder or on one of its trial folders. It does not rerun the agent, and it writes `scores_<time>.json` in that folder:

```bash
$ python -m eval.eval harbor/jobs/<job>
$ python -m eval.eval harbor/jobs/<job> --ensemble decision/gpt-6-luna:3
```

To score answers with each query's original `validate.py` instead of the LLM judge, pass `--judge non-llm` to `harbor/run.py`. This needs no keys. -->


## Submit to the Leaderboard

To contribute your agent's results to the DAB leaderboard:

1. Collect results from **5 runs** on **all queries** across **all datasets**.
2. Organize all your run results into a *single* JSON file following this structure:

    ```json
    [
      {
        "dataset": "<dataset_name>",   // e.g., "bookreview"
        "query": "<query_id>",         // e.g., "1"
        "run": "<run_number>",         // 0–4 for 5 runs
        "answer": "<agent_generated_answer>"
      },
      ...
      // Include an entry for every run of every query across all datasets
    ]
    ```

3. Submit a **Pull Request** to this repository including:

   * The JSON results file
   * **Execution traces** for your runs (the agent's step-by-step logs/transcripts), so results can be independently verified
   * A brief description of your agent configuration, including:

      - The name of your agent

      - Backbone LLM model(s) name and version

      - Whether dataset hints were used

      - Any additional notes or special settings you want to highlight

**Important:** You must include all 5 runs for each query in your dataset, along with their execution traces. Missing runs or missing traces may result in your submission being rejected from the leaderboard.

We will validate each submission — see [SUBMISSION_RUBRIC.md](SUBMISSION_RUBRIC.md), which we recommend checking locally during your runs.


## Resources

Please refer to our [documentation](DOCUMENTATION.md) for more details, including:

- [How to set up the benchmark](DOCUMENTATION.md#prerequisites)
- [How to set up your own agents](DOCUMENTATION.md#create-your-customized-agents)


## Citation

If you use DAB in your research, please cite our paper:

```bibtex
@article{ma2026can,
  title={Can AI Agents Answer Your Data Questions? A Benchmark for Data Agents},
  author={Ma, Ruiying and Shankar, Shreya and Chen, Ruiqi and Lin, Yiming and Zeighami, Sepanta and Ghosh, Rajoshi and Gupta, Abhinav and Gupta, Anushrut and Gopal, Tanmai and Parameswaran, Aditya G},
  journal={arXiv preprint arXiv:2603.20576},
  year={2026}
}
```

<!-- Badge links. Leaderboard and Documentation icons: GitHub Octicons (MIT). -->
[paper]: https://arxiv.org/abs/2603.20576
[leaderboard]: https://ucbepic.github.io/DataAgentBench/
[docs]: DOCUMENTATION.md
[paper-badge]: https://img.shields.io/badge/Paper-black?style=for-the-badge&logo=arxiv&logoColor=white
[leaderboard-badge]: https://img.shields.io/badge/Leaderboard-black?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDE2IDE2Ij48cGF0aCBmaWxsPSJ3aGl0ZSIgZD0iTTMuMjE3IDYuOTYyQTMuNzUgMy43NSAwIDAgMSAwIDMuMjV2LS41QzAgMS43ODQuNzg0IDEgMS43NSAxaDEuMzU2Yy4yMjgtLjU4NS43OTYtMSAxLjQ2Mi0xaDYuODY0Yy42NDcgMCAxLjIyNy4zOTcgMS40NjIgMWgxLjM1NmMuOTY2IDAgMS43NS43ODQgMS43NSAxLjc1di41YTMuNzUgMy43NSAwIDAgMS0zLjIxNyAzLjcxMiA1LjAxNCA1LjAxNCAwIDAgMS0yLjc3MSAzLjExN2wuMTQ0IDEuNDQ2Yy4wMDUuMDUuMDMuMTIuMTE0LjIwNC4wODYuMDg3LjIxNy4xNy4zNzMuMjI3LjI4My4xMDMuNjE4LjI3NC44OS41NjguMjg1LjMxLjQ2Ny43MjMuNDY3IDEuMjI2di43NWgxLjI1YS43NS43NSAwIDAgMSAwIDEuNUgyLjc1YS43NS43NSAwIDAgMSAwLTEuNUg0di0uNzVjMC0uNTAzLjE4Mi0uOTE2LjQ2OC0xLjIyNi4yNy0uMjk0LjYwNi0uNDY1Ljg4OS0uNTY4LjEzOS0uMDQ4LjI2Ni0uMTI2LjM3My0uMjI3LjA4NC0uMDg1LjEwOS0uMTUzLjExNC0uMjA0bC4xNDQtMS40NDZhNS4wMTUgNS4wMTUgMCAwIDEtMi43Ny0zLjExN1pNNC41IDEuNTY4VjUuNWEzLjUgMy41IDAgMSAwIDcgMFYxLjU2OGEuMDY4LjA2OCAwIDAgMC0uMDY4LS4wNjhINC41NjhhLjA2OC4wNjggMCAwIDAtLjA2OC4wNjhabTIuOTU3IDguOTAyLS4xMiAxLjIwNGMtLjA5My45MjUtLjg1OCAxLjQ3LTEuNDY3IDEuNjkxYS43NjYuNzY2IDAgMCAwLS4zLjE3NmMtLjAzNy4wNC0uMDcuMDkzLS4wNy4yMXYuNzVoNXYtLjc1YzAtLjExNy0uMDMzLS4xNy0uMDctLjIxYS43NjYuNzY2IDAgMCAwLS4zLS4xNzZjLS42MDktLjIyMS0xLjM3NC0uNzY2LTEuNDY2LTEuNjlsLS4xMi0xLjIwNGE1LjA2NCA1LjA2NCAwIDAgMS0xLjA4NyAwWk0xMyAyLjV2Mi44NzJhMi4yNSAyLjI1IDAgMCAwIDEuNS0yLjEyMnYtLjVhLjI1LjI1IDAgMCAwLS4yNS0uMjVIMTNabS0xMCAwSDEuNzVhLjI1LjI1IDAgMCAwLS4yNS4yNXYuNWMwIC45OC42MjYgMS44MTMgMS41IDIuMTIyWiIvPjwvc3ZnPg%3D%3D&logoColor=white
[docs-badge]: https://img.shields.io/badge/Documentation-black?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDE2IDE2Ij48cGF0aCBmaWxsPSJ3aGl0ZSIgZD0iTTAgMS43NUEuNzUuNzUgMCAwIDEgLjc1IDFoNC4yNTNjMS4yMjcgMCAyLjMxNy41OSAzIDEuNTAxQTMuNzQzIDMuNzQzIDAgMCAxIDExLjAwNiAxaDQuMjQ1YS43NS43NSAwIDAgMSAuNzUuNzV2MTAuNWEuNzUuNzUgMCAwIDEtLjc1Ljc1aC00LjUwN2EyLjI1IDIuMjUgMCAwIDAtMS41OTEuNjU5bC0uNjIyLjYyMWEuNzUuNzUgMCAwIDEtMS4wNiAwbC0uNjIyLS42MjFBMi4yNSAyLjI1IDAgMCAwIDUuMjU4IDEzSC43NWEuNzUuNzUgMCAwIDEtLjc1LS43NVptNy4yNTEgMTAuMzI0LjAwNC01LjA3My0uMDAyLTIuMjUzQTIuMjUgMi4yNSAwIDAgMCA1LjAwMyAyLjVIMS41djloMy43NTdhMy43NSAzLjc1IDAgMCAxIDEuOTk0LjU3NFpNOC43NTUgNC43NWwtLjAwNCA3LjMyMmEzLjc1MiAzLjc1MiAwIDAgMSAxLjk5Mi0uNTcySDE0LjV2LTloLTMuNDk1YTIuMjUgMi4yNSAwIDAgMC0yLjI1IDIuMjVaIi8%2BPC9zdmc%2B&logoColor=white
