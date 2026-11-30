---
type: llm
---

PASS if the acceptance list has an item for this case: the user starts "이 예약과 그 뒤의 예약 모두" from a reservation that itself cannot be cancelled (it starts within 1 hour). The item must say that the user can still reach this action from that reservation, and that the result is "that reservation stays, the later ones are cancelled".
FAIL if no item covers starting the series cancel from a non-cancellable reservation, or if the list keeps the cancel entry point hidden for that reservation.
