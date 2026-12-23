---
name: write-momin-blog-keep-correction
tags: [behavior]
runs: 2
max_turns: 6
allowed_tools: [Skill, Read, Glob, Grep]
---

벨로그 글로 자연스럽게 다듬어줘.

처음에는 모든 조회에 캐시를 붙이면 된다고 생각했다. 조회가 느린 게 문제였으니까. 아니, 근데 다시 보니 느린 건 조회가 아니었다. 같은 쿼리를 한 요청에서 서른 번 부르고 있었다. 그래서 캐시 대신 쿼리를 한 번으로 합쳤다.
