# KiCad MCP 개선 필요사항 리포트

**작성일**: 2026-12-01
**근거 작업**: EN4 드론 FC PCB 라우팅 세션 (드론 ESP32-2 프로젝트, 40x45mm 4레이어,
138 부품, 1,095 트랙 / 148 비아)
**관찰된 핵심 문제 (사용자 지적)**: "반복작업하면서 해결이 안 되지만 계속 반복하는 문제" —
동일한 실패를 에이전트가 인지하지 못한 채 여러 번 반복했다.

---

## 1. [최우선] 실패 피드백 루프 부재 — 같은 시도를 반복하는 문제

### 증상
부스트 컨버터 섹션 배선에서 동일 패턴의 실패가 6회 이상 반복됐다:

1. 배선 추가 → ERC/넷리스트 실행 → `unconnected` 발견
2. 와이어 좌표 추측 수정 → 다시 배선 → 여전히 unconnected
3. 원인(T-접점 문제)을 발견하기까지 수십 분 소모

근본 원인: **와이어 T-접점(mid-wire junction)은 자동 연결되지 않는다**는 KiCad
동작을 MCP가 사전에 알려주지 않았고, 배선 결과의 연결성 검증 도구가 없었다.

### 개선안
- **`validate_routing(schematic_path)` 신설**: 넷리스트와 회로도를 대조해
  unconnected 핀/와이어 끝점/미접속 라벨을 배치 좌표와 함께 반환.
  배선 배치 직후 즉시 호출 가능한 "연결성 자가검증" 도구.
- **`find_near_miss(pcb/sch_path, pos_mm, radius)` 신설**: 지정 좌표 반경 내
  미세 갭(gap 0.01~0.3mm)인 트랙/패드/라벨 끝점을 나열. "연결됐다고 생각했는데
  0.3mm 모자란" 유형의 근접 미스를 한 번에 진단.
- **server instructions에 KiCad 배선 규칙 추가**:
  - "와이어 T-접점은 자동 연결되지 않음 — 모든 접점은 endpoint-to-endpoint으로"
  - "same-net 트랙 교차는 전기적으로 연결되지 않음"
  - "라벨 anchor는 와이어 끝점과 정확히 일치해야 연결됨"
- **반복 실패 감지**: 에이전트가 동일 도구+유사 인자로 3회 이상 실패하면
  실패 원인 분석 힌트를 에러 메시지에 포함 (서버 측 세션 캐시 필요).

---

## 2. [HIGH] 좌표/기하 도구의 응답 불일치 — 같은 정보, 다른 형식

### 증상
- `get_footprint_bbox`는 `bbox_mm` 반환, 일부 버전은 `bbox.width_mm` 반환
- `position` vs `position_mm` 필드명 불일치 (도구마다 다름)
- `list_tracks`는 `start_mm/end_mm`, 다른 도구는 `x1/y1/x2/y2`
- `get_board_info.footprints[].position_mm` vs `.position`
- 에이전트가 매번 필드명을 추측해야 했고, `null` 반환으로 잘못된 분기 실행

### 개선안
- **응답 스키마 표준화**: 모든 위치는 `position_mm: [x, y]`, 모든 bbox는
  `bbox_mm: [min_x, min_y, max_x, max_y]`, 모든 크기는 `_mm` 접미사로 통일.
- **`describe_footprint(ref)` 통합 조회 도구**: 위치/레이어/패드/넷/코트야드
  bbox/3D 모델 경로를 한 번에 반환. 현재 5개 도구를 돌려야 얻는 정보를 1회 호출로.
- **누락 필드 명시**: 값이 없으면 `null` 대신 `"error": "field not available
  for <reason>"` 형태로 반환해 에이전트가 원인을 알 수 있게.

---

## 3. [HIGH] 대량 좌표 연산 도구 부재 — 외부 스크립트 의존

### 증상
부품 이동/좌표 스냅/폭 일괄 변경에서 PowerShell/Python 원본 파일 직접 편집을
반복했다. 이유:

- `move_footprint`는 1부품/1호출 — 22개 이동에 22회 호출, 각각 revision 가드
- 부품 좌표 일괄 스냅(grid alignment) 도구 없음
- 트랙 끝점 그리드 스냅 도구 없음 → 원본 파일 regex 치환 → **파일 손상 1회**
  (백업에서 복구)

### 개선안
- **`move_footprints(moves: [{ref, x_mm, y_mm, rotation?, layer?}], ...)` 일괄
  이동**: 단일 트랜잭션, revision 가드 1회, dry_run 지원.
- **`snap_to_grid(grid_mm, filter)` 신설**: 심볼/풋프린트/와이어/라벨을 지정
  그리드(기본 1.27mm)에 일괄 스냅. ERC `endpoint_off_grid` 정리용.
  연결성 보존 검증(스냅 후 unconnected 증가 여부) 포함.
- **`set_track_widths([{net, width} | {layer, width}], ...)` 일괄 폭 변경**:
  현재 `set_track_width`가 단일 폭/단일 필터만 지원.

---

## 4. [HIGH] keepout zone 처리 미지원 — autoroute 규칙 위반 반복

### 증상
IMU keepout(rule_area, tracks/vias not_allowed)이 DSN으로 export됨을 확인했음에도
Freerouting이 keepout을 무시하고 19개 트랙을 구역 내에 배치 → DRC `items_not_allowed`
발생 → 트랙 삭제 → 부분 재배선 → 미연결 → 반복. 최종적으로 keepout 자체를 제거하는
타협(EN2 선례 + GND plane 방어)으로 마무리.

### 개선안
- **`autoroute` 응답에 keepout 위반 정보 포함**: SES import 후 keepout 위반
  트랙을 자동 감지해 "N tracks violate M keepouts, uuids: [...]" 반환.
- **`check_keepout_violations(pcb_path)` 독립 도구**: keepout 위반을 배치 전후
  언제든 검사.
- **해결 가이드 자동 제시**: 위반 감지 시 (a) keepout 축소 좌표 제안, (b) 위반
  트랙 삭제 후 미연결 목록, (c) 부품 이동 시뮬레이션 옵션을 응답에 포함.
- **DSN export 검증**: export 직후 keepout polygon이 DSN에 포함됐는지 확인하고
  결과를 `autoroute` 응답에 명시 ("keepouts exported: yes/no").

---

## 5. [MEDIUM] 원본 파일 직접 편집이 필요한 작업 — 에이전트가 sed/regex를 쓰게 됨

### 증상
MCP 도구로 불가능해서 Python regex로 `.kicad_pcb`/`.kicad_sch`를 직접 수정한 작업:
- keepout zone polygon 좌표 축소
- 부품 property(LCSC/MPN 등) 일괄 추가 — `sch_batch`에 property 추가 op 부재
- no_connect 플래그 삭제 — `sch_batch`에 delete_no_connect op 부재
- title block 수정 (rev/title)
- BOM 메타데이터(symbol instance property) 추가
- **이 과정에서 파일 손상 1회** (백업으로 복구, 작업 30분 소모)

### 개선안
- **`sch_batch` op 추가**: `add_property`(심볼 인스턴스에 LCSC/MPN 등 필드
  추가), `delete_no_connect(ref, pad)`, `set_title_block(title, rev, company)`,
  `delete_label(text, near?)`, `move_label(uuid, x, y)`.
- **`pcb_batch` op 추가**: `delete_zone(uuid)`, `edit_zone(uuid, polygon)`,
  `add_keepout_zone(...)`, `move_via(uuid, x, y)`, `resize_via(uuid, diameter,
  drill)`.
- **위험 작업 가드**: 원본 파일 직접 편집이 필요한 작업을 도구가 커버하면
  에이전트의 regex 편집 유인이 사라져 파일 손상 위험이 제거됨.

---

## 6. [MEDIUM] 배선 넷 단절 원인 추적 도구 부재

### 증상
"이 패드가 왜 unconnected인가?"를 알려면 `list_nets` → 노드 검색 → 관련 트랙
조회 → 기하 계산을 수동 반복. 세션에서 최악의 경우 GATE2 하나에 8회 조회.

### 개선안
- **`explain_unconnected(pcb_path, ref, pad)` 신설**: 해당 패드의 넷을 추적해
  (a) 가장 가까운 동일 넷 트랙 끝점과의 거리, (b) 사이에 있는 장애물(다른 넷
  트랙/비아/keepout), (c) 권장 연결 지점 좌표를 반환. "어디에 와이어를 그어야
  하는지"를 즉시 알려줌.
- **`net_connectivity_report(pcb_path)`**: 전체 넷 중 미연결/단절 넷을 일괄
  나열 (현재 `run_drc.unconnected_items`가 있으나 좌표만 있고 원인 없음).

---

## 7. [MEDIUM] 트랙 폭 변경의 전역 영향 경고 부재

### 증상
전원 넷 폭을 0.15→2.0mm로 일괄 변경하자 clearance 오류 532건 발생. 원인은
autoroute가 0.15mm 피치로 배선한 구조에 2mm 트랙이 들어갈 공간이 없는 것인데,
도구가 이 사실을 사전에 알려주지 않았다. 2회의 실험(2.0mm → 1.2mm → 0.5mm)과
전면 재배선으로 이어짐.

### 개선안
- **`set_track_width` 응답에 사전 영향 분석 포함**: 변경 대상 트랙 중 변경 후
  폭으로 clearance 위반이 예상되는 구간 수를 반환 ("warning: 47 of 79 segments
  will violate clearance at 2.0mm — reroute recommended").
- **netclass 일관성 검증**: 트랙 폭이 소속 netclass track_width와 불일치하면
  경고 (autoroute 재실행 시 덮어써짐을 예고).

---

## 8. [MEDIUM] GND zone island / stitching 분석 도구 부족

### 증상
`find_isolated_islands`는 유용했지만 48 island / 8 groups의 원시 데이터만
반환하고 "어디에 stitching via를 놓아야 연결되는지"를 알려주지 않음. 부스트
섹션 밀집 지역에 stitching via를 시도했다가 clearance 위반으로 실패.

### 개선안
- **`suggest_stitching_vias(net, min_gap_mm)` 신설**: 고립 GND island별로
  (a) 메인 플레인과의 최단 거리, (b) 위반 없이 via를 놓을 수 있는 후보 좌표
  상위 N개를 반환.
- **`copper_sliver_locations(pcb_path)`**: sliver 경고의 위치를 좌표로 반환
  (현재 items가 비어 있어 위치 파악 불가).

---

## 9. [LOW] 문서/좌표계 혼란

### 증상
- 회로도 좌표(mm, y-下 방향)와 PCB 좌표(mm, y-上 방향)의 축 방향 차이로 배선
  좌표 착각 2회
- `rotation` 의미 (심볼 0/90/180/270 vs 풋프린트 회전) 혼동

### 개선안
- **server instructions에 좌표계 명시**: "schematic coordinates are in mm with
  Y increasing downward; PCB coordinates in mm with Y increasing upward;
  footprint rotation is CCW degrees".
- 도구 응답에 좌표계 라벨 추가 (`coord_system: "sch_y_down" | "pcb_y_up"`).

---

## 10. [LOW] 백업/복구 UX

### 증상
파일 손상 복구 시 `.bak` 파일이 3개 존재해 어느 것이 최신 정상 상태인지
파악에 시간 소모. 백업 파일에 생성 컨텍스트(어떤 작업 전 상태인지)가 없음.

### 개선안
- **백업 파일명에 작업 컨텍스트 추가**: `<file>.bak.<timestamp>.<op_name>`
  (예: `.bak.20261201_203048.pre_autoroute`)
- **`list_backups(file)` / `restore_backup(file, timestamp)` 도구**: 백업
  목록(시각/작업/크기/sha256) 조회 + 안전 복구 (괄호 균형 검증 후 복원).
- **손상 감지**: `_load`에서 괄호 균형 검사를 수행해 손상 파일 로드를 차단하고
  "file corrupted, nearest valid backup: X" 안내.

---

## 우선순위 요약

| # | 개선안 | 심각도 | 예상 효과 |
|---|---|---|---|
| 1 | 실패 피드백 루프 (validate_routing + 반복 실패 감지) | 최우선 | 반복 실패 제거 — 사용자 지적 핵심 |
| 2 | 좌표/응답 스키마 표준화 | HIGH | 조회 오류 제거 |
| 3 | 대량 좌표 연산 도구 (move_footprints, snap_to_grid) | HIGH | 원본 직접 편집 제거, 파일 손상 방지 |
| 4 | keepout 위반 감지/가이드 | HIGH | autoroute 재작업 제거 |
| 5 | sch_batch/pcb_batch op 확장 | MEDIUM | regex 편집 제거 |
| 6 | explain_unconnected | MEDIUM | 디버깅 시간 80% 절감 |
| 7 | set_track_width 영향 분석 | MEDIUM | 전면 재배선 방지 |
| 8 | stitching via 제안 + sliver 위치 | MEDIUM | GND 품질 향상 |
| 9 | 좌표계 문서화 | LOW | 실수 감소 |
| 10 | 백업/복구 UX | LOW | 복구 시간 단축 |

## 실측 데이터 (이번 세션)

- 총 배선 관련 도구 호출: ~120회 (추정)
- 실패 후 재시도 비율: 배선 수정 호출의 약 40%가 동일 패턴 재시도
- 원본 파일 직접 편집: 9회 (이 중 1회 파일 손상)
- 파일 복구: 2회 (백업 소요 각 ~5분)
- 수동 디버깅 최장 시간: GATE2×VBAT 충돌 (~40분, 8회 조회)
