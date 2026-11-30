# contest — 공모전 통합 저장소

공모전마다 규정, 기획, 제작 자료와 제출 이력을 한곳에서 관리합니다.

## 프로젝트

| 연도 | 공모전 | 작품 | 상태 | 마감 |
| --- | --- | --- | --- | --- |
| 2026 | [한국체육산업개발 공공데이터 활용 경진대회](contests/2026-ksponco-public-data/README.md) | K-Show Day | 팀 검토용 기획 초안·데이터 검증 전 | 2026-12-01 |
| 2026 | [서울관광 프롬프톤](contests/2026-seoul-tourism-promptathon/README.md) | ReRoute Seoul | 개발 기획 초안·공식 조건 확인 중 | 2026-11-29 |
| 2026 | [외교부 제2회 KOREAZ 콘텐츠 공모전](contests/2026-koreaz-2/README.md) | 2036: TERMS & CONDITIONS | 90초 제작 설계·비주얼 검증 | 2026-10-25 |
| 2026 | [과기정통부 제1회 지역 현안 해결 솔루션 챌린지](contests/2026-regional-solution-challenge/README.md) | 서울 서북권 고령자 폭염보행 체감열 지도·그늘배치 | 제안서 초안 완료·수치 대조 | 2026-10-11 |
| 2026 | [제주관광공사 2026 제주 관광 데이터 활용사례 공모전](contests/2026-jeju-tourism-data/README.md) | (주제 미정) | 공고 분석 완료·주제 설계 전 | 2026-10-31 |
| 2026 | [aT 2026 AI 농산물 가격예측 온라인 해커톤](contests/2026-at-nongnet-hackathon/README.md) | 공급 국면을 읽고 이유까지 보여주는 가격예보 | 예선 기술서 초안 완료·접수번호 대기 | 2026-10-18 |

## 구조

```text
docs/                         통합 저장소 운영 안내
contests/<연도>-<공모전>/
  README.md                   작품 개요와 진행상황
  docs/                       규정·콘셉트·리서치·스토리보드
  script/                     대본·샷리스트
  subtitles/                  자막과 타이밍 기록
  prompts/                    이미지·영상·음성 프롬프트
  assets/                     이미지·영상·음성·참고자료
  export/                     편집본·최종 제출본
```

새 공모전은 독립 디렉터리로 추가하고 이 표에 등록합니다. 공통 운영 기준은 [저장소 안내](docs/repository-guide.md)를 참고하세요. 현재 등록된 마감과 규정은 2026-10-06 확인 기준이며 제출 전 다시 확인합니다.
