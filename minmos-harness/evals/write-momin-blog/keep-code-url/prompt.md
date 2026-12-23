---
name: write-momin-blog-keep-code-url
tags: [behavior]
runs: 2
max_turns: 6
allowed_tools: [Skill, Read, Glob, Grep]
---

벨로그 글로 자연스럽게 다듬어줘.

주문 내역을 조회하는 것에 있어서 처음에는 아래와 같은 쿼리가 사용되어졌슴다.

```sql
SELECT o.id, p.price
FROM orders o JOIN products p ON p.id = o.product_id;
```

가격이 바뀌면 과거 주문 금액도 바뀌어 보이게 됨다. 참고: https://example.com/docs/orders?id=42&tab=price#history
