# AI testing workflow report - EP-CMP

Run `20261212-041518-ep-cmp`. Every number below comes from files in this folder.

| Stage | Agent | Result |
| --- | --- | --- |
| 1 | Requirement | 11 stories, 32 requirements |
| 2 | Test design | 120 test cases |
| 3 | Test review | score 90/100, coverage 100% |
| 4 | Automation | 32% mapped to existing tests, 82 skeletons |
| 5 | Execution | 202 tests, pass rate 99.5% |
| 6 | Failure analysis | 1 failures {"PRODUCT_BUG": 1} |
| 7 | Defects | 1 drafted, 1 created in Jira |
| 8 | Reporting | RTM with 141 rows, 16/32 requirements passing |

## Human gates

- Gate 1 (Open questions): **approved** by HP at 2026-12-12T04:15:27
- Gate 2 (Test cases): **approved** by HP at 2026-12-12T04:15:31
- Gate 3 (Defect drafts): **approved 1 of 1** by HP at 2026-12-12T04:16:35

## Jira bugs

- CC-51: https://nu-team-jfsojtzx.atlassian.net/browse/CC-51

Files: 01_requirements.json, 01_open_questions.md, 02_test_cases.yaml, 03_review.md, 04_automation_map.json, 05_execution/, 06_failures.json, 07_defects.md, 08_rtm.csv, 08_metrics.json, pipeline_log.jsonl
