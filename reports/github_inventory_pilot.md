# GitHub file inventory pilot

Written by `src/github_inventory.py`. Data collection feasibility only: no model, DVC stage or MLflow run uses this data.

## Fetch results

- Attempted: 20 of 20 selected
- Fetched with a complete tree: 20
- Fetched but truncated (incomplete tree): 0
- Failed: 0
- Skipped after a rate limit: 0
- API calls made: 40; rate-limit remaining afterwards: 19 (unauthenticated)
- Inventory rows: 13385 (11343 files, 2042 directories)

|    repo_id | repo_full_name                                        | resolved_full_name                                    | default_branch   | fetch_status   |   http_status | tree_truncated   |   n_paths |   n_files |   n_directories | error   |
|-----------:|:------------------------------------------------------|:------------------------------------------------------|:-----------------|:---------------|--------------:|:-----------------|----------:|----------:|----------------:|:--------|
| 1163822581 | CszYihen/Yihen-Drama                                  | CszYihen/Yihen-Drama                                  | main             | ok             |           200 | False            |       409 |       310 |              99 |         |
|  981411467 | Fanju6/NetProxy-Magisk                                | Fanju6/NetProxy-Magisk                                | main             | ok             |           200 | False            |      1026 |       762 |             264 |         |
|  481797111 | JunkFood02/Seal                                       | JunkFood02/Seal                                       | main             | ok             |           200 | False            |       580 |       399 |             181 |         |
|     931135 | Leaflet/Leaflet                                       | Leaflet/Leaflet                                       | main             | ok             |           200 | False            |      1138 |      1032 |             106 |         |
|  196813750 | Light-City/CPlusPlusThings                            | Light-City/CPlusPlusThings                            | master           | ok             |           200 | False            |      1021 |       821 |             200 |         |
|  983113668 | MCP-UI-Org/mcp-ui                                     | MCP-UI-Org/mcp-ui                                     | main             | ok             |           200 | False            |       265 |       201 |              64 |         |
|  262359710 | OpenSourceAP/CrossSection                             | OpenSourceAP/CrossSection                             | master           | ok             |           200 | False            |       799 |       779 |              20 |         |
|   78483943 | davidhampgonsalves/hugo-black-and-light-theme         | davidhampgonsalves/hugo-black-and-light-theme         | master           | ok             |           200 | False            |        42 |        30 |              12 |         |
|  938011478 | deepseek-ai/smallpond                                 | deepseek-ai/smallpond                                 | main             | ok             |           200 | False            |        92 |        78 |              14 |         |
|  134091736 | dustinsand/hex-arch-kotlin-spring-boot                | dustinsand/hex-arch-kotlin-spring-boot                | master           | ok             |           200 | False            |       259 |       108 |             151 |         |
| 1089569292 | gausian-AI/Gausian_native_editor                      | gausian-AI/Gausian_native_editor                      | main             | ok             |           200 | False            |       199 |       152 |              47 |         |
|  275178693 | gridhead/sysmon                                       | gridhead/sysmon                                       | master           | ok             |           200 | False            |        88 |        65 |              23 |         |
|  845647044 | hookdeck/outpost                                      | hookdeck/outpost                                      | main             | ok             |           200 | False            |      3039 |      2630 |             409 |         |
|    5109468 | liquidprompt/liquidprompt                             | liquidprompt/liquidprompt                             | master           | ok             |           200 | False            |       166 |       135 |              31 |         |
|   19407311 | pattle/simpsons-in-css                                | pattle/simpsons-in-css                                | master           | ok             |           200 | False            |        32 |        31 |               1 |         |
|  607202370 | pkuliyi2015/multidiffusion-upscaler-for-automatic1111 | pkuliyi2015/multidiffusion-upscaler-for-automatic1111 | main             | ok             |           200 | False            |        20 |        15 |               5 |         |
|  114306758 | quantumlib/Cirq                                       | quantumlib/Cirq                                       | main             | ok             |           200 | False            |      2408 |      2238 |             170 |         |
|  135614069 | sudheerj/reactjs-interview-questions                  | sudheerj/reactjs-interview-questions                  | master           | ok             |           200 | False            |      1544 |      1350 |             194 |         |
|    5448530 | twbs/ratchet                                          | twbs/ratchet                                          | master           | ok             |           200 | False            |       164 |       134 |              30 |         |
|  701102523 | victordibia/autogen-ui                                | victordibia/autogen-ui                                | main             | ok             |           200 | False            |        94 |        73 |              21 |         |

## Example file paths (real API output)

- `CszYihen/Yihen-Drama`: `README.md`, `assets/image-20260224191748119.png`, `assets/image-20260224191924589.png`
- `Fanju6/NetProxy-Magisk`: `.gitattributes`, `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`
- `JunkFood02/Seal`: `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`, `.github/ISSUE_TEMPLATE/config.yml`
- `Leaflet/Leaflet`: `.gitattributes`, `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`
- `Light-City/CPlusPlusThings`: `.gitignore`, `.vscode/settings.json`, `README.md`
- `MCP-UI-Org/mcp-ui`: `.github/CONTRIBUTING.md`, `.github/copilot-instructions.md`, `.github/workflows/ci.yml`
- `OpenSourceAP/CrossSection`: `.gitignore`, `Docs/CRSP-v2-Migration.md`, `Docs/Comparison_to_HLZ.csv`
- `davidhampgonsalves/hugo-black-and-light-theme`: `.gitignore`, `LICENSE`, `README.md`
- `deepseek-ai/smallpond`: `.github/workflows/ci.yml`, `.gitignore`, `LICENSE`
- `dustinsand/hex-arch-kotlin-spring-boot`: `.editorconfig`, `.gitignore`, `.travis.yml`
- `gausian-AI/Gausian_native_editor`: `.continue/assistants/new-assistant.yaml`, `.gitignore`, `.vscode/c_cpp_properties.json`
- `gridhead/sysmon`: `.gitignore`, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`
- `hookdeck/outpost`: `.agents/skills/hookdeck-outpost-docs-format/SKILL.md`, `.air.toml`, `.cursor/rules/agent-evaluation-authoring.mdc`
- `liquidprompt/liquidprompt`: `.editorconfig`, `.github/ISSUE_TEMPLATE/bug.md`, `.github/ISSUE_TEMPLATE/config.yml`
- `pattle/simpsons-in-css`: `README.md`, `apu.html`, `bart.html`
- `pkuliyi2015/multidiffusion-upscaler-for-automatic1111`: `.github/FUNDING.yml`, `.gitignore`, `LICENSE`
- `quantumlib/Cirq`: `.codecov.yaml`, `.editorconfig`, `.git-blame-ignore-revs`
- `sudheerj/reactjs-interview-questions`: `.github/FUNDING.yml`, `.gitignore`, `LICENSE`
- `twbs/ratchet`: `.gitattributes`, `.gitignore`, `.travis.yml`
- `victordibia/autogen-ui`: `.gitignore`, `LICENSE`, `MANIFEST.in`

## Most common file extensions

| extension   |   files |
|:------------|--------:|
| .md         |    2098 |
| .py         |    1879 |
| .ts         |     920 |
| .go         |     850 |
| .json       |     569 |
| .js         |     453 |
| .kt         |     432 |
| .cpp        |     416 |
| (none)      |     343 |
| .do         |     337 |
| .repr       |     285 |
| .png        |     254 |
| .java       |     248 |
| .map        |     237 |
| .html       |     159 |

## README references vs collected paths

In-repo links and images in each README (from `documentation.csv`) are normalised to repo-relative paths and looked up in the tree. External URLs and anchors are skipped. This is a feasibility check, not an accuracy score: the README snapshot (2026-06-27) and the tree (today) are months apart, so a miss can mean the file moved, not that the README is wrong.

| match     |   references |
|:----------|-------------:|
| found     |          230 |
| not_found |            9 |

Repositories with at least one in-repo reference: 18 of 20 fetched.

Examples:

- found: `CszYihen/Yihen-Drama` `./assets/image-20260224191748119.png` → `assets/image-20260224191748119.png`
- found: `CszYihen/Yihen-Drama` `./assets/image-20260224191924589.png` → `assets/image-20260224191924589.png`
- found: `CszYihen/Yihen-Drama` `./assets/image-20260224192126991.png` → `assets/image-20260224192126991.png`
- found: `CszYihen/Yihen-Drama` `./assets/image-20260224192636477.png` → `assets/image-20260224192636477.png`
- not_found: `Fanju6/NetProxy-Magisk` `README_ZH.md` → `README_ZH.md`
- not_found: `Leaflet/Leaflet` `src/images/logo.svg` → `src/images/logo.svg`
- not_found: `Light-City/CPlusPlusThings` `LICENSE` → `LICENSE`
- not_found: `Light-City/CPlusPlusThings` `./cpp2.0/template_template.cpp` → `cpp2.0/template_template.cpp`
