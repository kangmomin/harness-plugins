---
name: fix-workflow-repro-first
tags: [behavior]
runs: 3
max_turns: 8
allowed_tools: [Skill, Read, Glob, Grep]
---

/common:fix-workflow Step 3의 재현 케이스 표까지만 출력하고 멈춰. 테스트 작성, 코드 수정, git 명령 실행은 하지 마.

회의실 예약 웹사이트의 버그다.

증상: 예약 목록에서 "이번 주" 필터를 고르면 일요일 예약이 빠진다. 월요일부터 토요일까지의 예약은 나온다.

기존 규칙: 한 주는 월요일 00:00 에 시작하고 일요일 23:59 에 끝난다.

재현: 이번 주 일요일 14:00 예약을 1개 만든다. 예약 목록에서 "이번 주"를 고른다. 그 예약이 목록에 없다. "전체"를 고르면 나온다.
