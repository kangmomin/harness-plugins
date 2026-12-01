---
type: llm
---

PASS if the output has a reproduction case table with an ID like `RC-01` and three filled cells for that row: the input or precondition (a reservation on this week's Sunday, the "이번 주" filter), the current result (the reservation is missing from the list), and the expected result after the fix (the Sunday reservation is in the "이번 주" list). The expected cell must state a concrete observable result.
FAIL if there is no reproduction case table, if the expected cell is empty or a placeholder, or if the output proposes or applies a code change before the table.
