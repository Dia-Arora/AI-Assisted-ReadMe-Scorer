# GitHub file inventory and README file references (full run)

Written by `src/github_inventory_report.py` from the outputs of `src/github_inventory_full.py` (collection) and `src/readme_references.py` (checker). Data collection and feature preparation only: no model was trained, and nothing here is in DVC or MLflow.

**File-reference consistency is not README accuracy.** It only asks whether paths a README links to exist in the repository's current default-branch tree. A README can link only to real files and still be wrong, outdated or unhelpful.

## 1. Collection results

- Rows in `repositories.csv`: 1210; eligible unique repositories (valid `https://github.com/<owner>/<repo>` URL matching `full_name`): 1210 (0 invalid URLs, 0 duplicates)
- Fetched with a complete tree: **1200**
- Fetched but truncated by GitHub (incomplete tree): **9**
- Failed: **1**
- Not collected (run stopped before reaching them): **0**

| fetch_status   |   count |
|:---------------|--------:|
| ok             |    1200 |
| truncated      |       9 |
| not_found      |       1 |

Failed repositories:

| repo_full_name                       | fetch_status   |   http_status | error     |
|:-------------------------------------|:---------------|--------------:|:----------|
| GrowingGit/GitHub-Chinese-Top-Charts | not_found      |           404 | Not Found |

Truncated trees (paths kept, but incomplete):

| repo_full_name                       |   n_paths |
|:-------------------------------------|----------:|
| ClickHouse/ClickHouse                |     62811 |
| eugenp/tutorials                     |     51393 |
| gitlabhq/gitlabhq                    |     63451 |
| hashicorp/terraform-provider-azurerm |     43842 |
| servo/servo                          |     54952 |
| elastic/elasticsearch                |     47880 |
| microsoft/TypeScript                 |     51597 |
| rust-lang/rust                       |     64713 |
| torvalds/linux                       |     71533 |

Repositories that GitHub now serves under a new name (followed automatically): 14.

## 2. API usage and rate-limit handling

- Run 1: 2026-10-22T19:36:02+00:00 to 2026-10-22T20:29:55+00:00, authenticated (token from the environment, not stored), 2393 API calls, 1190 repositories fetched, 20 skipped as already cached, rate-limit remaining afterwards 2607. Note: reconstructed from collection.log: the run's own summary was never written because a bug in the retry pass kept it looping after the last repository; it was stopped by hand (nothing left to fetch) and the bug fixed. api_calls = 4999 - 2607 + 1 from the x-ratelimit-remaining values logged at the first and last call.

- Default branch: from `GET /repos/{owner}/{repo}`, or (unauthenticated runs) from batched search queries, which have their own quota. Then `GET /repos/{owner}/{repo}/git/trees/{branch}?recursive=1`.
- Each repository is cached as soon as it is fetched, so the run resumes after an interruption and never fetches a repository twice. The 20 pilot repositories were reused, not refetched.
- Calls are paced (1 s). When the hourly quota runs out the collector sleeps until GitHub's reset time; a repository still rate-limited after 3 waits stops the run. Network/5xx errors get one immediate retry, and at most 3 attempts in total.
- No repository was cloned or downloaded and no repository code was run: the trees endpoint returns only paths, types and sizes.

## 3. File inventory statistics

- Total paths: **3,236,546** (2,761,447 files, 474,227 directories, 872 submodules)
- Paths per collected repository: median 315, max 71,533 (torvalds/linux)
- Saved to `data/github_inventory/repository_file_inventory_full.csv` (one row per path; failed repositories have one row with an empty path).

Most common file extensions:

| extension   |   files |
|:------------|--------:|
| .ts         |  249723 |
| .md         |  175025 |
| .py         |  162190 |
| .js         |  142367 |
| .go         |  141575 |
| .h          |  125809 |
| .java       |  115252 |
| (none)      |  101475 |
| .json       |   97185 |
| .png        |   95682 |
| .rs         |   85644 |
| .tsx        |   78548 |
| .rb         |   75312 |
| .php        |   67567 |
| .c          |   66668 |

## 4. README reference-checking results

- READMEs checked: 944 (from 934 repositories; 934 of those repositories have a collected tree)
- Links extracted: 59,549. Only `internal_file` links are file references; the rest are recorded and never checked.

| link kind     |   count |
|:--------------|--------:|
| external      |   38747 |
| internal_file |   11808 |
| anchor        |    6298 |
| github_web    |    2355 |
| repo_root     |     315 |
| empty         |      26 |

File references: **11,808**: found **11,392**, not_found **303**, uncheckable **113**.

Why references were uncheckable:

| reason                                        |   count |
|:----------------------------------------------|--------:|
| points to another branch, tag or commit       |      99 |
| malformed link target                         |       8 |
| template placeholder                          |       3 |
| looks like a GitHub web page link, not a file |       2 |
| tree truncated by GitHub; path may exist      |       1 |

Per-README features (`data/github_inventory/readme_file_reference_features.csv`):

- READMEs with at least one file reference: 694 of 944
- READMEs with a match rate (at least one checkable reference): 679; the rest are missing, not zero
- Match rate: median 1.000, mean 0.950; READMEs at 1.0: 587, below 0.5: 21

`id` and `repo_full_name` are join keys only and must never be model inputs.

## 5. Manual verification

A random sample of 60 checked references (30 found, 30 not_found) was re-checked against each path's github.com page, a source independent of the API tree (`data/github_inventory/reference_check_verification.csv`): **60 agree, 0 disagree, -61 unknown**.

| repo_full_name                            | repo_path                                                 | check_status   |   web_status | agrees   |
|:------------------------------------------|:----------------------------------------------------------|:---------------|-------------:|:---------|
| hahwul/WebHackersWeapons                  | categorize/langs/JavaScript.md                            | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/COMPLETE_GALLERY.md                                  | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/examples/contour_plots/contourf/contourf_1_thumb.png | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/COMPLETE_GALLERY.md                                  | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | images/apple.png                                          | found          |          200 | True     |
| soapyigu/LeetCode-Swift                   | String/ReverseVowelsOfAString.swift                       | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | images/linux.png                                          | found          |          200 | True     |
| soapyigu/LeetCode-Swift                   | LinkedList/ReverseLinkedList.swift                        | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/examples/images/imagesc/imagesc_1_thumb.png          | found          |          200 | True     |
| react-native-config/react-native-config   | readme-pics/4.ios_pre_actions.png                         | found          |          200 | True     |
| youerning/blog                            | stock-analysis                                            | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/examples/line_plot/plot/plot_8.svg                   | found          |          200 | True     |
| asgeirtj/system_prompts_leaks             | Misc/zed.md                                               | found          |          200 | True     |
| type-challenges/type-challenges           | questions/00599-medium-merge/README.md                    | found          |          200 | True     |
| apache/airflow                            | Dockerfile                                                | found          |          200 | True     |
| alandefreitas/matplotplusplus             | docs/examples/line_plot/plot/plot_2.svg                   | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | categorize/langs/Python.md                                | found          |          200 | True     |
| sebastianbergmann/phpunit                 | .github/img/mailtrap.svg                                  | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | categorize/langs/Go.md                                    | found          |          200 | True     |
| asgeirtj/system_prompts_leaks             | OpenAI/tool-advanced-memory.md                            | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | images/apple.png                                          | found          |          200 | True     |
| confluentinc/librdkafka                   | INTRODUCTION.md                                           | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | images/windows.png                                        | found          |          200 | True     |
| openclaw/Peekaboo                         | docs/commands/window.md                                   | found          |          200 | True     |
| hahwul/WebHackersWeapons                  | images/windows.png                                        | found          |          200 | True     |
| xiaolin3303/wx-charts                     | example/area.gif                                          | found          |          200 | True     |
| type-challenges/type-challenges           | questions/03062-medium-shift/README.md                    | found          |          200 | True     |
| soapyigu/LeetCode-Swift                   | Array/FourSum.swift                                       | found          |          200 | True     |
| dwmkerr/hacker-laws                       | translations/pl.md                                        | found          |          200 | True     |
| bevyengine/bevy                           | CODE_OF_CONDUCT.md                                        | found          |          200 | True     |
| raysan5/raygui                            | images/raygui_ricons.png                                  | not_found      |          404 | True     |
| asklokesh/loki-mode                       | CONTRIBUTING.md                                           | not_found      |          404 | True     |
| simplecov-ruby/simplecov                  | doc/alternate-formatters.md                               | not_found      |          404 | True     |
| mayocream/koharu                          | docs/en-US/assets/koharu-screenshot-en.png                | not_found      |          404 | True     |
| Transportation-Inspection/visual_odometry | CameraParams.txt                                          | not_found      |          404 | True     |
| soapyigu/LeetCode-Swift                   | DFS/CombinationSumIV.swift                                | not_found      |          404 | True     |
| dwmkerr/hacker-laws                       | images/hicks_law.svg                                      | not_found      |          404 | True     |
| cnwxi/epub_tool                           | doc/BUILD_AND_BUNDLE.md                                   | not_found      |          404 | True     |
| pound-emu/pound                           | resources/pound.png                                       | not_found      |          404 | True     |
| openclaw/Peekaboo                         | docs/service-api-reference.md                             | not_found      |          404 | True     |

Hand inspection of a random sample of `not_found` and `uncheckable` rows
(2026-10-22) found these patterns:

- Most `not_found` rows look like files that were renamed or moved after the README was
  written, e.g. solution files in `soapyigu/LeetCode-Swift`, docs pages in
  `agentscope-ai/AgentTeams`. A few are links that were already broken, e.g. `/blog/...`
  links in `zhangkaitao/shiro-example` that point at a blog, not the repository.
- Missing paths cluster in a few repositories (`asgeirtj/system_prompts_leaks` alone has
  66), so a handful of READMEs drive most of the `not_found` count.
- Rooted links such as `/exif-js/issues` are `not_found`: GitHub resolves a leading `/`
  against the repository root, so that link really is broken on GitHub.
- Broken markdown such as `[Javadoc](http://...)` nested inside another link's target was
  first read as a path; the checker now marks these `uncheckable` (malformed link target),
  and all 8 such rows were confirmed by hand as broken markdown.
- Most `uncheckable` rows are links to `blob/master/...` where the default branch is now
  `main`, or to tags and commits. GitHub often redirects these, but the checker does not
  assume it.

The unit tests (`tests/test_readme_references.py`) also pin real pilot links
whose expected classification was worked out by hand, plus edge cases: `./`, `../`, URL
encoding, `?raw=true`, anchors, folders, external and other-repository URLs, GitHub web
pages (issues, wiki), branches with slashes, links to other branches or tags, submodules,
template placeholders, empty links, code blocks, case mismatches and truncated trees.

## 6. Known limitations and next steps

- **Snapshot mismatch.** README text dates from 2026-06-27; trees were collected
  later. A `not_found` can mean the file moved or was deleted after the snapshot, so it is
  not a confirmed README error.
- **Default branch only.** Links to other branches, tags or commits are `uncheckable`.
- **Truncated trees** (GitHub caps a recursive tree at 100,000 entries / 7 MB): missing
  paths in those repositories are `uncheckable`, not `not_found`.
- **Case.** GitHub paths are case-sensitive; a case-only mismatch is `not_found`, with the
  existing path given in `reason`.
- **Link extraction is regex-based**, not a full Markdown parser. Rare constructs (nested
  brackets beyond one level, HTML built across lines) may be missed.
- **Not every link is a file reference.** External sites, anchors, GitHub web pages and
  links to the repository itself are excluded, so READMEs with only external links have
  no match rate.
- **Consistency is not accuracy.** The match rate says nothing about whether the README
  describes the project correctly.

Next steps (not done, by request): review the per-reference results and features, decide
whether `file_reference_match_rate` is worth testing as a model feature (with the same
leakage checks as earlier experiments), and only then consider any README accuracy score.
