---
name: write-momin-blog-exception-ending
tags: [behavior]
runs: 2
max_turns: 6
allowed_tools: [Skill, Read, Glob, Grep]
---

벨로그 글로 자연스럽게 다듬어줘.

목록 API 에 커서 페이지네이션을 적용했다. offset 은 뒤 페이지로 갈수록 느려졌기 때문이다. 정렬 키가 같은 행이 있으면 건너뛰는 행이 생겨서 id 를 두 번째 정렬 키로 넣었다. 다만 관리자 화면은 페이지 번호로 바로 이동해야 해서 아직 offset 을 쓴다.
