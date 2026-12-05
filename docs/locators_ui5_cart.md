# Locator stability report

Page: https://ui5.sap.com/test-resources/sap/m/demokit/cart/webapp/index.html

6 loads compared with the first. 17 interactive elements; 116 of 513 element ids appeared in every load.

| Locator strategy | Elements that have it | Findable again in every load | 95% interval |
|---|---|---|---|
| testid | 0 (0%) | 0 (n/a) | n/a to n/a |
| id | 17 (100%) | 15 (88%) | 66% to 97% |
| aria_label | 7 (41%) | 3 (43%) | 16% to 75% |
| name | 0 (0%) | 0 (n/a) | n/a to n/a |
| text | 0 (0%) | 0 (n/a) | n/a to n/a |
| path | 17 (100%) | 16 (94%) | 73% to 99% |

## Best surviving locator per element

- id: 15 (88%)
- path: 1 (5%)
- none: 1 (5%)

## Generated ids (changed between loads)

| Pattern | Distinct values | Examples |
|---|---|---|
| `id-<n>-<n>` | 24 | `id-1795758442607-8`, `id-1795758443268-20` |
| `__item<n>-container-cart---homeView--categoryList-<n>` | 16 | `__item1-container-cart---homeView--categoryList-0`, `__item1-container-cart---homeView--categoryList-1` |
| `__item<n>-container-cart---homeView--categoryList-<n>-content` | 16 | `__item1-container-cart---homeView--categoryList-0-content`, `__item1-container-cart---homeView--categoryList-1-content` |
| `__item<n>-container-cart---homeView--categoryList-<n>-counter` | 16 | `__item1-container-cart---homeView--categoryList-0-counter`, `__item1-container-cart---homeView--categoryList-1-counter` |
| `__box<n>-container-cart---welcomeView--favoriteRow-<n>` | 8 | `__box4-container-cart---welcomeView--favoriteRow-0`, `__box4-container-cart---welcomeView--favoriteRow-1` |
| `__box<n>-container-cart---welcomeView--viewedRow-<n>` | 8 | `__box2-container-cart---welcomeView--viewedRow-0`, `__box2-container-cart---welcomeView--viewedRow-1` |
| `__grid<n>-container-cart---welcomeView--favoriteRow-<n>-wrapperfor-__box<n>-container-cart---welcomeView--favoriteRow-<n` | 8 | `__grid2-container-cart---welcomeView--favoriteRow-0-wrapperfor-__box4-container-cart---welcomeView--favoriteRow-0`, `__grid2-container-cart---welcomeView--favoriteRow-0-wrapperfor-__box5-container-cart---welcomeView--favoriteRow-0` |
| `__grid<n>-container-cart---welcomeView--viewedRow-<n>-wrapperfor-__box<n>-container-cart---welcomeView--viewedRow-<n>` | 8 | `__grid1-container-cart---welcomeView--viewedRow-0-wrapperfor-__box2-container-cart---welcomeView--viewedRow-0`, `__grid1-container-cart---welcomeView--viewedRow-0-wrapperfor-__box3-container-cart---welcomeView--viewedRow-0` |
| `__box<n>-container-cart---welcomeView--promotedRow-<n>` | 4 | `__box0-container-cart---welcomeView--promotedRow-0`, `__box0-container-cart---welcomeView--promotedRow-1` |
| `__button<n>-container-cart---welcomeView--favoriteRow-<n>` | 4 | `__button6-container-cart---welcomeView--favoriteRow-0`, `__button6-container-cart---welcomeView--favoriteRow-1` |
| `__button<n>-container-cart---welcomeView--favoriteRow-<n>-img` | 4 | `__button6-container-cart---welcomeView--favoriteRow-0-img`, `__button6-container-cart---welcomeView--favoriteRow-1-img` |
| `__button<n>-container-cart---welcomeView--favoriteRow-<n>-inner` | 4 | `__button6-container-cart---welcomeView--favoriteRow-0-inner`, `__button6-container-cart---welcomeView--favoriteRow-1-inner` |
| `__button<n>-container-cart---welcomeView--favoriteRow-<n>-tooltip` | 4 | `__button6-container-cart---welcomeView--favoriteRow-0-tooltip`, `__button6-container-cart---welcomeView--favoriteRow-1-tooltip` |
| `__button<n>-container-cart---welcomeView--viewedRow-<n>` | 4 | `__button5-container-cart---welcomeView--viewedRow-0`, `__button5-container-cart---welcomeView--viewedRow-1` |
| `__button<n>-container-cart---welcomeView--viewedRow-<n>-img` | 4 | `__button5-container-cart---welcomeView--viewedRow-0-img`, `__button5-container-cart---welcomeView--viewedRow-1-img` |

## How to read this

- "Findable again" means the same strategy and value matched exactly one element of the same tag in every load. It does not prove it is the *same* element.
- The path strategy only looks stable on pages whose structure does not change.
- Only repeated loads of one page in one state are compared. Releases, user roles and data changes are not simulated.
