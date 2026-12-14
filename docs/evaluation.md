# Evaluation

This page records what has been measured and what has not. Results are from `qwen3:8b` on an Apple M3 with 16 GB of memory.

## Financial accuracy

`evals/validate_financials.py` compares extracted figures with the tagged values inside the original filing. This is a separate source from the SEC data service that THESIS extracts from.

| Company | Values compared | Mismatched | Could not be located |
|---|---|---|---|
| NVIDIA | 182 | 0 | 0 |
| Microsoft | 154 | 0 | 0 |
| Apple | 122 | 0 | 0 |
| Walmart | 146 | 0 | 8 |
| **Total** | **604** | **0** | **8** |

Measured 14 December 2026. The comparison covers reported figures. Ratios calculated by THESIS are covered by unit tests.

## Referee

`evals/referee_eval.py` gives the code checks and the Referee labelled claims about a fixed set of NVIDIA evidence. A flawed claim counts as caught if it is not rated fully supported. A sound claim counts as kept if it is rated supported or partly supported.

| Claim set | Flawed claims caught | Sound claims kept | Sound claims rated fully supported |
|---|---|---|---|
| Development | 27 of 27 | 16 of 16 | 12 of 16 |
| Holdout | 10 of 10 | 6 of 6 | 5 of 6 |

In the development set, 10 of the flawed claims contain plain errors such as invented figures, and the code checks reject all of those before the Referee sees them. The holdout claims were written before the Referee's instructions were last reworked and were not used to adjust them. The median ruling took about 10 seconds.

## Consistency

`evals/consistency.py` asks the Referee to judge the same claims three times with some randomness added. Normal runs use no randomness, so this shows how close a rating is to changing.

Sixteen claims from saved Microsoft and NVIDIA reports were tested:

- 13 of 16 received the same rating all three times.
- The other 3 moved between standing (supported or partly supported) and being rejected.

Consistency is not accuracy. The Referee can also be wrong in the same way every time.

## An approach that did not work

We tried having the Referee answer six yes or no questions, with code turning the answers into a rating and the model's own certainty used to soften it. The test was stopped after 9 of 16 claims. Four of them changed rating between attempts, so it could no longer match the existing Referee. It also rated all 8 Microsoft claims as supported, and it reported near certainty on ratings that then changed. It was not adopted.

## Known limits

- The labelled claims are few, cover one company and were written by the project's developer. They are clearer than the claims agents write in real reports, so these scores overstate real performance.
- In real reports the Referee has rejected correct claims and given reasons that do not match the figures.
- One changed ruling can change the overall result. Re-judging the same Microsoft claims after the Referee's instructions changed moved the result from the Bear to the Bull.

Not yet measured: agreement with independent human ratings, results across many companies, and whether three agents do better than one.
