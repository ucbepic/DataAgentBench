# TSM (DLR) Core + DSH (tuned) — every per-question L3 note in the prompt

This tuned submission uses the same static L1 (`L1/*.yaml`, 12 files), L2
(`L2/*.jsonl`, 12 files, 45 entries), generic base rulebook (`sop_base.md`) and
agent operating prompt (`AGENTS.md`) as the base submission, **plus** the L3
per-question notes in `sop.md` (included verbatim in
`knowledge_l1_l2_sop_base_sop/sop.md`).

- `sop.md` SHA256: `14cb9caceb68117aac8dde551398124e653003b13ac75be0e3181d5310d9e23c`
- `sop.md` contains **54** per-question sections, one per query (all 54
  queries across the 12 datasets). Section heading is the question text verbatim
  (whitespace-normalized; crmarenapro questions include the policy/date/entity
  context appended in `query.json`).
- Delivery: each trial calls `dlr_search_sop(question)`; the TSM service returns
  a section as `match: exact` only when the normalized question equals the
  section title, or is a unique prefix/suffix extension of it (tolerating that
  the model passes only the question's first paragraph or the full question with
  its appended context). No section is written for another query. On top of any
  result the generic `sop_base` rulebook is attached as `base`.
- No other per-question notes, prompt addenda, or hidden rules are supplied.
- Format-only edit disclosure: before the tuned runs, `sources/sop.md` was
  normalized so every `## <dataset>` and `### When asked:` heading parses
  correctly (crmarenapro heading indentation removed) and the 13 crmarenapro
  headings were rewritten to the whitespace-normalized verbatim `query.json`
  question text; section bodies were not edited.
- All 270 trials follow the same knowledge configuration; no trial was selected
  by outcome.

## Section list (dataset, line, heading, section SHA256)

| # | dataset | line | heading | sha256 (section) |
|---:|---|---:|---|---|
| 1 | agnews | 9 | What is the title of the sports article whose description has the greatest number of characters? | `278da6124eee2cea` |
| 2 | agnews | 77 | What fraction of all articles authored by Amy Jones belong to the Science/Technology category? | `528a2213ff5f82fd` |
| 3 | agnews | 160 | What is the average number of business articles published per year in Europe from 2010 to 2020, inclusive? | `83c95b8633880939` |
| 4 | agnews | 328 | In 2015, which region published the largest number of articles in the World category? | `3236688034e98ce2` |
| 5 | bookreview | 414 | Which decade of publication (e.g., 1980s) has the highest average rating among decades with at least 10 distinct books that have been rat... | `1345919064e362f6` |
| 6 | bookreview | 462 | Which English-language books in the 'Literature & Fiction' category have a perfect average rating of 5.0? Return all matching books. | `1bf631cd074683c9` |
| 7 | bookreview | 510 | Which books categorized as 'Children's Books' have received an average rating of at least 4.5 based on reviews from 2020 onwards? | `e240193bbc121162` |
| 8 | crmarenapro | 557 | Can this lead be qualified based on the latest discussions? If the answer is no, which factors—'Budget', 'Authority', 'Need', or 'Timelin... | `bae800e8240af716` |
| 9 | crmarenapro | 606 | Does the cost and setup of this quote comply with our company policy? If it doesn't, which knowledge article is it in conflict with? Retu... | `bbac08e24eee8ab2` |
| 10 | crmarenapro | 684 | Is the stage name accurately representing the tasks for this opportunity? If it is not, what should the appropriate stage name be? Return... | `c6a1d0560651e2b9` |
| 11 | crmarenapro | 739 | Is there a particular month in the past 10 months where the number of SecureAnalytics Pro cases significantly exceeds those of other mont... | `c7d21020e7c8872b` |
| 12 | crmarenapro | 787 | What has been the most frequent problem AI Cirku-Tech encountered over the past five months? The associated product Id is 01tWt000006hV8L... | `02c1c6e1955292b5` |
| 13 | crmarenapro | 835 | Is the product setup in this quotation, including elements like quantity and price, against company regulations? Return only the Id of th... | `cfa4bad402d7be16` |
| 14 | crmarenapro | 890 | Did the agent breach the policy, and if so, which knowledge article was breached? Return only the Id of the knowledge article or None if ... | `77704ac8d0553cf1` |
| 15 | crmarenapro | 955 | Identify the agent with the fewest transfer counts in the last 4 quarters among those who handled more than 0 cases. Return only the Id o... | `be3253e5a011491e` |
| 16 | crmarenapro | 997 | Which states have the quickest case closure time in the past 6 quarters? Return only the two-letter abbreviation of the most matching sta... | `2f9afe951c0fd454` |
| 17 | crmarenapro | 1033 | In the past four months, which agent had the lowest average handle time for those processing more than one case? Return only the Id of th... | `af8d93376e7a852b` |
| 18 | crmarenapro | 1065 | Can you show me the AI processing unit I purchased last month? Return only the Id of the product from the contact's relevant past transac... | `9424fd54691200a7` |
| 19 | crmarenapro | 1098 | Who had the quickest average turnaround from opening to closing opportunities among agents in April 2023? Return only the Id of the agent... | `b91c6391a0b08d1d` |
| 20 | crmarenapro | 1130 | Identify the agent who achieved the top sales figures for orders made in the past five months. Return only the Id of the agent. ## Sales ... | `aa6708961331fbd6` |
| 21 | deps_dev_v1 | 1164 | Considering only the latest release versions for each distinct NPM package, which packages are the top 5 most popular based on the Github... | `a89c76d1a41808b8` |
| 22 | deps_dev_v1 | 1252 | Among all NPM packages with project license 'MIT' and marked as release, which 5 projects have the highest GitHub fork count? | `9c4b43a8bea18e30` |
| 23 | github_repos | 1301 | Among repositories that do not use Python, what proportion of their README.md files include copyright information? | `db740fda7b517719` |
| 24 | github_repos | 1376 | Identify the repository that contains Swift code and the most frequently copied non-binary Swift (.swift) file in the dataset, ensuring t... | `78a0920d61f93c84` |
| 25 | github_repos | 1417 | How many commit messages are found in repositories that use the Shell programming language and are licensed under Apache-2.0, where each ... | `cbac7472935a442a` |
| 26 | github_repos | 1460 | List the repository names for the top five GitHub repositories whose main language is not Python, ordered by the highest number of commits. | `e2a6c055a69e788b` |
| 27 | googlelocal | 1510 | What are the top 5 businesses located in Los Angeles, California, ranked by highest average rating in descending order? | `63acaff5acb78a26` |
| 28 | googlelocal | 1544 | Which massage therapy businesses have an average rating of at least 4.0, and what are their respective average ratings? | `de94c54e371b5caf` |
| 29 | googlelocal | 1574 | What are the top 5 businesses that remain open after 6:00 PM on at least one weekday, ranked by highest average rating? Include their nam... | `e7a2bea15602ea4d` |
| 30 | googlelocal | 1611 | Which 3 businesses received the highest number of reviews with ratings of 4.5 or higher during 2019? Include their names and the count of... | `c3a9a83042ce79bf` |
| 31 | music_brainz_20k | 1642 | How much revenue in USD did Apple Music make from Beyoncé's song 'Get Me Bodied' in Canada? | `f35cf6f53e4647df` |
| 32 | music_brainz_20k | 1676 | Which store earned the most revenue in USD from Brucqe Maginnis' song 'Street Hype' across all countries? | `32151d434acb6261` |
| 33 | music_brainz_20k | 1710 | Which song generated the highest total revenue in USD across all stores and countries? | `49c10c382df49889` |
| 34 | pancancer_atlas | 1757 | For LGG patients, compute the average log10-transformed expression of the IGF2 gene across different histology types. Only include patien... | `af71d5a01ec7d9a9` |
| 35 | pancancer_atlas | 1823 | Among BRCA patients in the PanCancer Atlas who are alive, which top three histological types show the highest percentage of CDH1 gene mut... | `769517f706b46c68` |
| 36 | pancancer_atlas | 1878 | Calculate the chi-square statistic to assess the association between histological types and the presence of CDH1 gene mutations in female... | `74cd57eafeaca765` |
| 37 | patents | 1944 | Identify the CPC technology areas with the highest exponential moving average of patent filings each year (smoothing factor 0.2), and ret... | `3a936a1cc5f5e252` |
| 38 | patents | 1982 | Find the CPC technology areas in Germany with the highest exponential moving average of patent filings each year (smoothing factor 0.1) f... | `5f70c79a36740a47` |
| 39 | patents | 2021 | Which assignees, excluding UNIV CALIFORNIA itself, have cited patents assigned to UNIV CALIFORNIA, and what are the titles of the primary... | `fb41907ca43a7e88` |
| 40 | stockindex | 2065 | Which stock index in the Asia region has exhibited the highest average intraday volatility since 2020? | `a6817184f645de64` |
| 41 | stockindex | 2110 | Among North American stock indices, which indices had more up days than down days in 2018? | `b14521420722693e` |
| 42 | stockindex | 2157 | If an investor had made regular monthly investments in all indices since 2000, which 5 indices would have produced the highest overall re... | `1931d6136633cdff` |
| 43 | stockmarket | 2205 | What was the maximum adjusted closing price in 2020 for The RealReal, Inc.? | `d00cd429ba328388` |
| 44 | stockmarket | 2235 | List all ETF securities listed on NYSE Arca that reached an adjusted closing price above $200 at any point during 2015, and also report t... | `d7c2ed9ca209c91a` |
| 45 | stockmarket | 2284 | List all company names on the NASDAQ-listed Market that were financially troubled (delinquent, deficient, or both) and have trading volum... | `f208cf315ca6e18e` |
| 46 | stockmarket | 2319 | What are the names (not symbol) of the top 5 non-ETF stocks listed on the New York Stock Exchange (NYSE) that had more up days than down ... | `f2750fb36150ba0a` |
| 47 | stockmarket | 2357 | Which 5 companies listed on the NASDAQ Capital Market had the highest number of days in 2019 where the intraday price range exceeded 20% ... | `c3d7e0e2f04b0aed` |
| 48 | yelp | 2400 | What is the average rating of all businesses located in Indianapolis, Indiana? | `c7aeea3e9c46bff3` |
| 49 | yelp | 2439 | Which U.S. state has the highest number of reviews, and what is the average rating of businesses in that state? | `7b65eb3e4670a9ab` |
| 50 | yelp | 2477 | During 2018, how many businesses that received reviews offered either business parking or bike parking? | `d47074a508c41f40` |
| 51 | yelp | 2513 | Which business category has the largest number of businesses that accept credit card payments, and what is its average rating? | `ab118a2ad39519fa` |
| 52 | yelp | 2563 | Which U.S. state has the highest number of businesses that offer WiFi, and what is the average rating for those businesses? | `9ccc8db1008b7e93` |
| 53 | yelp | 2605 | Which business received the highest average rating between January 1, 2016 and June 30, 2016, and what category does it belong to? Consid... | `5047193a32253904` |
| 54 | yelp | 2645 | Among users who registered on Yelp in 2016, which 5 business categories have received the most total reviews from those users since 2016? | `f7871f0f04cd5861` |
