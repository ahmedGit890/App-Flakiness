# Flakiness report

40 runs; 0 produced no usable results (infrastructure problems, not counted against any test).
4 tests: 2 flaky, 1 always failing, 1 stable.

| Test | Verdict | Runs | Fail rate | 95% interval | Duration CV |
|---|---|---|---|---|---|
| demo.test_search_results | flaky | 40 | 22% | 12% to 38% | 27% |
| demo.test_profile_page | flaky | 40 | 12% | 5% to 26% | 31% |
| demo.test_checkout_total | always_fails | 40 | 100% | 91% to 100% | 28% |
| demo.test_login | stable | 40 | 0% | 0% to 9% | 28% |

## Failure causes

**demo.test_search_results**
- 9x `TimeoutException: element not clickable after <n>s`

**demo.test_profile_page**
- 5x `StaleElementReferenceException: element <hex> is detached`

**demo.test_checkout_total**
- 40x `AssertionError: expected <n> got <n>`

## How to read this

- A test is flaky if it both passed and failed across identical runs.
- A stable verdict only means no failure was seen. A test failing 5% of the time needs about 59 runs to be caught with 95% confidence (29 runs for 10%, 299 for 1%).
- Duration CV is the standard deviation divided by the mean; large values mean unstable timing, a common cause of flakiness.
- Runs are repeated on the same machine and build; this finds flakiness, not its root cause.
