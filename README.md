<p align="center">
  <img src="images/vlab-logo.svg" alt="MOAVI Desk" height="56">
</p>

<h3 align="center">일반 업무 · 대학교 실습실 · 연구소 · FPGA/AI 연구실을 위한 가상 데스크톱(VDI) 플랫폼</h3>

<p align="center">
  <a href="https://github.com/dskim1979/makus-vlab/releases/latest"><img alt="Version" src="https://img.shields.io/badge/version-1.5.0-blue"></a>
  <a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-1559d6"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-1559d6">
  <img alt="Proxmox VE" src="https://img.shields.io/badge/Proxmox%20VE-8.x-1559d6">
</p>

---

> **MOAVI Desk는 100% 무료 오픈소스로 배포됩니다.** 엔진 · 콘솔 AGPL-3.0, Windows 클라이언트 MIT — 라이선스 비용 없이 설치하고, 고치고, 다시 배포할 수 있습니다. 유상은 구축 대행뿐입니다.

**MOAVI Desk** 은 Proxmox VE 위에서 동작하는 VDI 플랫폼입니다. 연구원·개발자·교육생·직원에게 데스크톱을 나눠 주고,
GPU·vGPU·FPGA 가속 카드를 필요한 만큼 빌려 쓰게 합니다. 이 저장소는 vLAB 의 **엔진(API 서버)** 입니다.
관리 콘솔과 사용자 작업 공간은 [makus-vlab-console](https://github.com/dskim1979/makus-vlab-console), 전용 클라이언트는 [moavi-desk](https://github.com/dskim1979/moavi-desk) ([v1.1.15](https://github.com/dskim1979/moavi-desk/releases/latest): Windows · macOS · Android, RDP 를 자체 창으로, 인증서 경고 없이 접속(게이트웨이 인증서는 처음 한 번만 신뢰), 실패 이유 안내, 업데이트 알림 · 설치) 입니다.
엔진과 콘솔은 같은 버전 번호를 씁니다(지금 **1.5.0**). 바뀐 내용은 [릴리스](https://github.com/dskim1979/makus-vlab/releases)에 있습니다.

<p align="center"><img src="docs/images/portal.png" alt="사용자 작업 공간" width="900"></p>

| 관리 콘솔 대시보드 | GPU·가속 카드 재고 |
|---|---|
| ![대시보드](docs/images/admin-dashboard.png) | ![GPU·가속 카드](docs/images/accel-inventory.png) |
| **풀 이용 권한** (사용자 · 부서 · AD 그룹) | **접속 ▾** (RDP · 콘솔 · SPICE, 고른 방식이 기본) |
| ![풀 이용 권한](docs/images/pool-grants.png) | ![접속 메뉴](docs/images/portal-rdp.png) |
| **골든 이미지 새 버전 적용** | **빌드 작업 큐** |
| ![골든 롤아웃](docs/images/golden-rollout.png) | ![빌드 작업 큐](docs/images/build-jobs.png) |
| **VM 상세** | **서포트 번들 (기간 지정)** |
| ![VM 관리](docs/images/vm-manage.png) | ![서포트 번들](docs/images/support-bundle.png) |
| **LAB 예약** | **단말 관리 (MOAVI Desk Agent)** |
| ![LAB 예약](docs/images/reservations.png) | ![단말 관리](docs/images/terminals.png) |
| **첫 설정 — 사이트 프로필** | **GPU 작업 큐** |
| ![첫 설정](docs/images/setup-profile.png) | ![GPU 작업 큐](docs/images/gpu-queue.png) |
| **환경 카탈로그** | **연구 데이터셋** |
| ![환경 카탈로그](docs/images/env-catalog.png) | ![데이터셋](docs/images/datasets.png) |
| **네트워크 구성도** (노드 브리지 → VLAN · 분리 망 → 풀 → VM, 열린 포트 · 점검) | **증설 예측** |
| ![네트워크 구성도](docs/images/net-map.png) | ![증설 예측](docs/images/forecast.png) |

화면 전체는 [콘솔 저장소](https://github.com/dskim1979/makus-vlab-console#화면)에 있습니다.
사이트 종류별 안내: [일반 업무 VDI](https://github.com/dskim1979/makus-vlab-console/blob/main/docs/sites/general.md) · [대학교 실습실](https://github.com/dskim1979/makus-vlab-console/blob/main/docs/sites/university.md) · [연구소 · 기업 R&D](https://github.com/dskim1979/makus-vlab-console/blob/main/docs/sites/research.md) · [FPGA · AI 연구실](https://github.com/dskim1979/makus-vlab-console/blob/main/docs/sites/fpgaai.md).

## 주요 기능

사이트마다 쓰는 기능이 달라서, 처음 설정 때 **사이트 프로필**을 고르면 그에 맞는 메뉴만 보입니다(`pegaprox/vlab/features.py`,
`GET /api/vlab/features` · `PUT /api/vlab/admin/features`). 꺼진 기능 묶음은 화면에서 숨고 백그라운드 작업(LAB 일정 · 카드 회수 ·
라이선스 감시 · GPU 큐)도 돌지 않으며, 데이터는 그대로 남습니다.

| 프로필 | 켜지는 기능 묶음 |
|---|---|
| `general` 일반 업무 VDI (데스크톱 100대 안팎) | `org` 조직 · 권한, `external` 외부 접속 |
| `small_lab` 소규모 연구실 | (기본만) |
| `university` 대학교 실습실 | `lab` LAB · 단말 · 예약 · 키오스크, `signup` 가입 · 대량 계정, `org` |
| `research` 연구소 · 기업 R&D | `org`, `external`, `data` 연구 데이터, `ha` 고가용성 |
| 추가 묶음 | `fpga` FPGA 개발, `gpuai` GPU · AI 연구 |

아직 고르지 않았으면 모든 기능이 켜져 있습니다. 무인 설치는 환경 변수 `VLAB_PROFILE=university`, `VLAB_FEATURES=gpuai,fpga`로
처음 값을 정합니다(한 번만 적용, 이후는 콘솔 **설정 > 플랫폼 설정 > 기능**).

| 영역 | 내용 |
|---|---|
| 데스크톱 풀 | 전용·초기화·공유·일정형·빌드 팜 풀, 템플릿 일괄 복제(VMID·이름 자동), 풀 편집, 사용자 할당과 VM 권한 연동 |
| 배포 · 복제 | 배포 마법사와 '템플릿에서 복제'의 **용량 점검**(노드 메모리 · 코어 · 디스크, 노드 한 대가 빠져도 되는지). 공유 저장소(SAN LVM · Ceph · NFS)면 새 VM을 여유 있는 노드에 **나눠 등록**, 전체 복제는 템플릿 노드에서 **2개씩** 돌리고 끝나는 대로 다음 것(`api/vlab.py` `_clone_queue`) |
| 유지 관리 작업 | Windows 업데이트 · Defender 검사를 정한 시간에 풀이나 VM 단위로 몇 대씩 나눠 실행(전체 · 노드별 동시 수). 연결된 사용자가 있으면 기다리고(연결만 끊은 세션은 진행), 재시작은 사용자가 없을 때만(`api/vlab_maint.py`) |
| 릴리스 업데이트 | 하루 한 번 GitHub에서 엔진 · 콘솔 · 전용 클라이언트의 최신 릴리스(노트 · OS별 설치 파일)를 읽어, 관리 콘솔 설정 > 업데이트 · 정보 창, 웹 포털, 전용 클라이언트에 새 버전을 알림. 폐쇄망은 직접 입력 · 버전 고정, 사용자 클라이언트 버전 분포와 최소 버전(`api/vlab_updates.py`) |
| VM 관리 | VM 만들기(ISO · Windows 11은 UEFI/TPM 자동), ISO 업로드 · URL로 받기, 설정 · 디스크 · 네트워크 변경, 스냅샷, 노드 이동, 템플릿 변환, 삭제, 관리자 화면 열기(감사 기록) — 모두 VM별 권한(ACL) 검사 |
| 풀 권한 | 사용자 · 부서(하위 포함) · AD/LDAP 그룹 단위 이용 권한, 권한이 있으면 포털에서 직접 받기(전용 · 초기화 · 빌드 팜) |
| 초기화 · 이미지 | 기준 스냅숏 자동 생성, 데스크톱·풀 단위 초기화(접속 중인 데스크톱은 건너뜀), 골든 이미지 버전 · 배포, 새 버전으로 일괄 교체(할당 · 권한 이전), **템플릿 만들기**(일반 업무 · 연구원 · GPU · NPU · FPGA 무인 설치, Windows 6시간 · Linux 4시간 제한, 설치 화면 보기, `desktpl.py`), **일반화해서 템플릿으로**(손으로 설정한 Windows VM을 복사 · sysprep 일반화 · 템플릿, 원본은 그대로) |
| 접속 | RDP 우선(새 풀 기본: RDP · SPICE · 브라우저, `.rdp`는 H.264 · UDP를 mstsc가 고름, Windows는 첫 RDP 접속 때 원격 데스크톱 · 방화벽 · AVC444 · UDP를 게스트 에이전트로 설정, Linux는 xrdp가 3389에 있을 때만 — 없으면 NO_RDP로 SPICE · VNC), 브라우저(noVNC), SPICE(`.vv`), RDP 파일(`.rdp`, 게스트 에이전트로 주소 조회), 브라우저 RDP(Guacamole · guacamole-auth-json 서명 링크), 공유 풀 접속 라우팅(가장 덜 붐비는 데스크톱 · 최대 접속), 접속 기록, 사용자 전원 제어 |
| 보안 게이트웨이 | 풀마다 두 경로 중 하나: **녹화 방식**(번들 Warpgate — 브라우저 RDP · SSH, RDP 파일, 세션 녹화, 1회용 티켓)과 **장치 연결 방식**(번들 RD 게이트웨이 rdpgw, 콘솔 443 `/remoteDesktopGateway/` — 내 PC 드라이브 · 프린터 · USB, 5분 1회용 토큰, 녹화 없음). 비밀번호는 저장 · 전달하지 않음(`pegaprox/vlab/warpgate.py`, `rdpgw.py`) |
| 외부 데스크톱 | Guacamole 등록과 포트 확인(내장 Guacamole 자동 등록), 가상화하지 않는 실제 PC를 사용자에게 배정 |
| 네트워크 | **격리**: 풀마다 Proxmox 방화벽, MOAVI 게이트웨이만 들어옴, 같은 풀 통신 · 추가 포트 · 나가는 통신(`netiso.py`). **분리**: Proxmox SDN VLAN · VXLAN 세그먼트와 IPAM, 노드 점검, 브리지로 NIC 고르기(`netseg.py`). **구성도**: 노드 브리지(물리) → VLAN · 분리 망(논리) → 풀(열린 포트) → 데스크톱(NIC · VLAN 태그 · IP · 노드)의 연결, 점검 결과(심각한 것부터), 풀 간 통신 표, 풀별 규칙(다른 풀 지정 · 차단 — 마이크로 세그먼트, `api/vlab_netmap.py`) |
| Windows 자동 로그인 | Moavi Logon: 포털 로그인 → RDP → 바로 바탕 화면(두 번째 비밀번호 없음). 모듈은 데스크톱에 스스로 설치, 도메인 조인 때 LSA 보호를 끄고 재시작(`logon_ca.py`, `logon_agent/`). 클라이언트가 데스크톱을 고를 때 미리 준비하고, 다시 골라도 아직 유효하면 그대로 씀. 내장 디렉터리 계정만 대상이며 CA · KDC 인증서 · NTAuth는 DC가 스스로 준비(30년, 갱신 없음) |
| RDP 접속 준비 | 데스크톱 안 단계(RDP 튜닝 · 장치 정책 · NLA · 자동 로그인 · 인증서 읽기)는 동시에, 한 번 한 것은 엔진 재시작 뒤에도 기억(`vlab/rdp_done.py`). 장치 연결 방식 · 직접 접속의 응답에 데스크톱 RDP 인증서의 SHA-256(`rdp_cert`)을 실어, 전용 클라이언트가 인증서 경고 없이 엽니다 |
| GPU·vGPU | GPU 재고, NVIDIA vGPU 프로필, PCI 리소스 매핑, 풀 단위 GPU 정책(전체 GPU / vGPU), 머신 종류에 맞춘 슬롯(q35가 아니면 pcie=1 빼기), 카드 · 패스스루 점검(i440fx · SeaBIOS BAR · 벌루닝 · 자동 시작 · HA · AMD GPU 리셋 · vGPU 라이선스 · 같은 매핑 두 번), 카드가 있으면 메모리 포함 스냅샷 거부 |
| FPGA | AMD Xilinx·Intel FPGA 카드 인식, 카드 대여·연장·반납·자동 반납, 보드 LAB(JTAG USB 연결, 또는 네트워크 JTAG — Xilinx hw_server · XVC · Intel Quartus jtagd를 host:port로 공유해 VM 설정 변경 없이 대여, RDP · Warpgate · SPICE 어느 화면 프로토콜에서나 사용([docs/board-lab-network-jtag.md](docs/board-lab-network-jtag.md)) · 대여 기간 · 자동 분리, Platform Cable USB II 펌웨어 전 ID 경고), Alveo 점검(PF0/PF1 기능 하나만 넘김 · 리셋 때 xclbin 지워짐), 빌드 작업 큐(빈 빌드 VM에서 차례로 실행), 카드별 사용 보고서(CSV) |
| 빌드 결과물 · CI | 작업이 끝나면 비트스트림 · 리포트 · 로그를 NAS `artifacts/<사용자>/<작업>`에 보관 · 내려받기(반출 규칙 적용), GitLab CI · Jenkins 연결(토큰 · `POST /api/vlab/ci/jobs` · 상태 · 결과물) |
| 카드 · 보드 예약 | 포털에서 GPU · NPU · FPGA 카드나 JTAG 보드를 내 데스크톱에 쓸 시간 예약(수량 · 대여 중 · 데스크톱 겹침 검사, 승인, 시작 때 자동 대여 · 끝에 반납) |
| 라이선스 서버 | FlexLM · vGPU 라이선스 서버 포트 자동 감시(5분), 끊김 · 복구 때 웹훅 · 메일 알림, 기능별 라이선스 사용 · 대기 · 거절 |
| GPU · AI 연구 | 환경 카탈로그(OS · 드라이버 · CUDA · 툴체인 버전, 게스트에서 읽기, 호환표), NVIDIA MIG(레이아웃 · 모드, MIG vGPU 프로필), GPU 작업 큐(공정 분배 · 할당량 · 월 GPU-시간), 웹 IDE(JupyterLab · VS Code, vlab-proxy `/ide/`), GPU-시간 보고서, 실사용률과 유휴 카드 회수, 긴 작업 중 끄지 않기, 개인 알림 메일(작업 시작 · 종료, 할당량 80% · 100% — 부서는 책임자에게, 대여 종료 전 · 자동 반납, 웹 IDE 유휴 · 관리자 종료) |
| 연구 데이터 | 데이터셋(NAS 위치 · 풀 · 접근), 포털 파일 전송(이어 올리기 · 이어 받기), 반출 신청 · 승인 · 일회용 링크, 풀별 반출 · 업로드 규칙, 용량 · 반출 보고서(CSV) |
| LAB | LAB · 주간 시간표, 일정형 풀 준비 · 정리, 키오스크, LAB 예약(충돌 검사 · 승인 · 반복 · 참가자 · 자동 준비 · 노쇼 보고서), 단말 에이전트(MOAVI Desk Agent: 등록 코드 · 하트비트 · 키 자동 전달 · 1파일 설치) |
| 공유 저장소 | 풀마다 NFS(autofs) · SMB, 사용자별 home · project · scratch 폴더(엔진이나 사용자가 만들고 VM root는 쓰지 않음), Windows 로그온 드라이브와 바탕 화면 · 문서 · 다운로드 · 사진 리디렉션(홈 드라이브), C 드라이브 숨기기 · 막기, 빌드 작업은 scratch에서, 실패해도 접속은 막지 않음 |
| 사용자 | 로컬 계정 만들기 · 수정 · 삭제 · 비밀번호 · 2단계 인증 초기화 · 잠금 해제, 역할 관리, 내 계정(비밀번호 · TOTP · 받을 알림 메일), 계정 · 신청 알림(가입 승인 · 거절, 데스크톱 배정 · 초기화, 대여 · 반출 결과, 관리자의 비밀번호 · 2단계 인증 초기화는 항상), 관리자에게 가입 심사 대기 경보, AD/LDAP, 가입 신청(메일 확인 · 약관 동의) · 심사, 비밀번호 찾기, CSV 일괄 등록 · 계정 만료, 부서, 유효 권한 조회(권한이 어디서 왔는지) |
| 내장 디렉터리 | AD 가 없는 현장용 선택 기능(`VLAB_DIRECTORY=1`): 설치 묶음의 Samba AD DC 에 포털 계정을 그대로 두어 포털 계정 = 데스크톱 계정. 만들기 · 일괄 등록 · 가입 승인 · 사용 중지 · 삭제 · 부서(그룹)를 바로 반영하고 10분마다 맞춤, 비밀번호는 사용자가 정할 때 DC 로만 보냄(엔진은 저장하지 않음), 데스크톱 도메인 가입(게스트 에이전트: Windows Add-Computer · Linux realm join, 데스크톱별 가입 상태) |
| 운영 | 대시보드, 시스템 요약, 작업 진행(Proxmox 작업 진행률 · 로그), 접속 끊기, 공지 배너, 사용률 보고서(일·풀·사용자별, CSV), 작업 기록(감사), 플랫폼 설정(폐쇄망 모드 포함), 서포트 번들(기간 지정 · 비밀 정보 제거 · IP/사용자 가리기) |
| 증설 예측 | 클러스터마다 하루 한 번 CPU · 메모리 · 스토리지 · 동시 접속 · 카드 사용을 쌓고 추세선으로 기준에 닿는 날 계산(대시보드) |
| 알림 | 사용자 메일(종류별로 끄기: GPU 작업 · 할당량 · 대여 · 웹 IDE · 데스크톱 배정 · 교체 · 이동 · 접속 끊김 · LAB 예약 시작 전 · NAS 90%/100% · 신청 결과, 보안 알림은 항상), 관리자 운영 알림(실습실 PC 승인 대기 · 서버 이중화 · 라이선스 거부 · 긴 작업 실패, `pegaprox/vlab/ops_notices.py`), 경보 채널 · 경보 메일 |
| 클러스터 | Proxmox 클러스터 연결, 노드·스토리지 개요, 노드 유지보수 · 재시작, Proxmox HA 리소스 · 그룹, MOAVI Desk 서버 이중화(활성 · 대기) |

## 구성

```
 사용자 브라우저 / MOAVI Desk 클라이언트 / LAB 키오스크
          │ HTTPS 443
 ┌────────▼──────────────┐  /api   ┌───────────────────────┐
 │ vlab-proxy (nginx)     │───────▶│ vlab-engine (이 저장소) │──── Proxmox VE 클러스터 :8006
 │ 콘솔 · 포털 정적 파일   │        │ API 전용 (WEB_UI=0)    │      (GPU·FPGA 노드, spiceproxy :3128)
 │ /guacamole/ ───────────┼──┐     └───────────────────────┘
 └───────────────────────┘  │
                ┌───────────▼──────────┐
                │ guacamole + guacd     │──── 데스크톱 RDP :3389 (브라우저 RDP)
                └──────────────────────┘
```

- 엔진은 Flask·gevent, 설정은 SQLite(SQLCipher). vLAB 기능은 `pegaprox/vlab/` 와 `pegaprox/api/vlab.py` · `pegaprox/api/vlab_next.py` (`/api/vlab/*`).
- 설치 묶음(docker compose, Guacamole 포함)은 콘솔 저장소의 `deploy/`.
- API 명세: [`docs/openapi.json`](docs/openapi.json)

## 내장 디렉터리 (Samba AD DC)

기관 AD 가 없는 곳에서도 **포털 계정 = 데스크톱 계정** 이 되게 하는 선택 기능입니다. 기관 AD 가 있으면 끄고 그 AD 를
**도메인(AD/LDAP)** 설정에 넣습니다 — 그 설정이 켜져 있으면 내장 DC 는 로그인에 쓰이지 않습니다.

- 설치: 콘솔 저장소 `deploy/` 의 `vlab-directory` 컨테이너(Samba 4.17 AD DC, 내부 DNS). `.env` 에
  `VLAB_DIRECTORY=1` 과 `VLAB_DIRECTORY_IP`(데스크톱 망에서의 주소)를 넣고 `docker compose up -d`. 첫 시작에 도메인을 만들고
  `OU=MOAVI` 아래에 Users · Groups · Desktops · Service, 엔진 계정 `vlab-svc`(OU=MOAVI 만 관리), 가입 계정 `vlab-join`(OU=Desktops 에
  컴퓨터만 만듦)을 둡니다. 자세한 것은 `deploy/README.md` "내장 디렉터리".
- 계정: 포털이 계정을 만들 때(한 명씩 · CSV · 가입 승인) 그 비밀번호로 DC 계정을 만들고, 사용 중지 · 이름 · 메일 · 부서 · 삭제를
  바로 보냅니다(`pegaprox/vlab/directory.py`). 실패하면 기록하고 10분마다 도는 맞춤(활성 서버만)이 다시 합니다. 켜기 전부터 있던
  포털 계정은 다음 로그인 때 그때 입력한 비밀번호로 옮겨집니다. 관리자 계정은 DC 가 멈춰도 들어올 수 있도록 포털 계정으로 남습니다.
- 부서 = 그룹: 부서마다 `dep-<id>` 그룹(설명 = 부서 이름, 하위 부서 그룹은 상위 그룹의 구성원), 모든 계정은 `moavi-users`.
  풀 권한의 "AD 그룹" 에 이 DN 을 넣으면 그대로 동작합니다.
- 로그인: 기존 LDAP 로그인(`pegaprox/utils/ldap.py`)이 내장 DC(LDAPS 636, DC 가 만든 CA 로 인증서 확인)를 봅니다.
  역할 · 테넌트 · 권한은 포털이 정하고 DC 는 누가 누구인지와 그룹만 알려 줍니다.
- 비밀번호: 사용자가 정할 때(가입 신청 · 비밀번호 찾기 · 내 계정 · 관리자의 초기화 · 옮기는 첫 로그인) 그 요청 안에서 DC 의
  비밀번호 설정(unicodePwd)으로만 갑니다. 엔진은 사용자 비밀번호를 저장 · 기록하지 않습니다. 가입 신청은 그 자리에서 사용 중지된 DC
  계정을 만들어 비밀번호를 거기에 두고, 승인하면 켜고 거절하면 지웁니다. 데스크톱 자동 로그인용 비밀번호 보관 기능은 없습니다.
- 도메인 가입: 풀 상세 > 도메인 가입, 또는 `POST /api/vlab/admin/desktops/<id>/domain-join`. QEMU 게스트 에이전트로 Windows 는
  `Add-Computer`(OU=Desktops, 이름 `MD-{vmid}`, DNS 를 DC 로, `moavi-users` 를 원격 데스크톱 사용자에), Linux 는 `realm join`(sssd,
  짧은 이름, 홈 폴더 자동). 가입 계정의 비밀번호는 엔진이 정해 DC 에 넣고 핵심 DB 키로 봉인해 둡니다(NAS 서비스 계정과 같은 방식) —
  게스트에는 에이전트의 stdin 으로만 갑니다. **Windows 템플릿은 sysprep 으로 일반화**해 두어야 합니다(같은 설치본의 복제는 SID ·
  이름이 같음). 가입한 데스크톱의 RDP 파일은 `MOAVI\아이디` 로 로그인합니다.
- 이중화: HA 상대 서버에 두 번째 DC(`VLAB_DIRECTORY_ROLE=replica`)를 두면 DC 끼리 복제하고, 각 서버의 엔진은 자기 쪽 DC 를 씁니다.
  엔진의 봉인된 계정 · 가입 상태 표는 HA 동기화로 넘어갑니다.
- 비밀번호 규칙: 포털 정책과 DC 정책(minPwdLength, 복잡도)을 합친 것을 `GET /api/vlab/password-policy` 로 알리고(가입 · 비밀번호 찾기 ·
  내 계정 화면), 모든 경로에서 그 규칙으로 먼저 검사합니다 — 포털이 받은 비밀번호는 DC 도 받습니다. CSV 일괄 등록의 첫 비밀번호도 그 규칙에 맞춰 만듭니다.
- AD 디렉터리(관리 콘솔 > 사용자 > AD 디렉터리, `pegaprox/vlab/adobjects.py`): 내장 DC 또는 도메인(AD/LDAP)에 설정한 기관 AD 의 OU 트리 ·
  사용자 · 그룹 · OU 를 보고 만들고 바꾸고 사용 중지 · 삭제, 그룹 구성원(직접 · 중첩) 추가 · 제거(자기 자신 · 순환 거부). 바꾸는 것은 그 소스의
  바인드 계정으로 실제 디렉터리에 쓰고 감사 기록에 남깁니다(권한이 없으면 디렉터리가 거부하고 그대로 알림). 내장 DC 에서 포털이 관리하는
  계정 · `moavi-users` · 부서 그룹은 여기서 바꾸지 않습니다(사용자 · 부서 화면에서). 부서와 OU 는 서로 따로 움직입니다.
- API: `/api/vlab/admin/ad/*`(sources · test · tree · objects · object · ous · groups · users · members),
  `/api/vlab/admin/bundled-directory`(상태 · 설정 · 확인 · 맞춤 · 가입 계정 새 비밀번호 · 계정 · 그룹 · 가입 상태),
  `/api/vlab/admin/desktops/<id>/domain-join[/check]`, `/api/vlab/admin/pools/<id>/domain-join`.

## 빠르게 시작하기

설치 묶음(nginx·docker compose)은 콘솔 저장소의 `deploy/` 에 있습니다. 엔진만 띄우려면:

```bash
docker compose up -d --build
```

개발 환경에서 시험:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest tests/test_vlab_api.py tests/test_vlab_accel.py -q
```

## GPU·FPGA 준비

GPU·FPGA 카드는 Proxmox 의 **리소스 매핑**(데이터센터 > 리소스 매핑 > PCI 장치)을 통해 데스크톱에 붙습니다.
같은 모델의 카드를 여러 노드에서 한 매핑에 넣으면, 데스크톱이 어느 노드에서 켜지든 빈 카드를 씁니다.
vGPU 는 NVIDIA vGPU 호스트 드라이버와 라이선스 서버(DLS/CLS)가 필요합니다.

## 기여·보안

- 기여 방법: [CONTRIBUTING.md](CONTRIBUTING.md)
- 보안 문제 신고: [SECURITY.md](SECURITY.md)

## 라이선스와 출처

MOAVI Desk 은 GNU Affero General Public License v3.0([LICENSE](LICENSE))으로 배포합니다.

MOAVI Desk 는 (주)매커스시스템즈가 만든 VDI 플랫폼입니다. 데스크톱 풀 · 접속 · 자동 로그인 · 게이트웨이 · 네트워크 격리 ·
내장 디렉터리 · 가속 카드 · 예약 같은 VDI 기능(`pegaprox/vlab/`, `pegaprox/api/vlab*.py`)과 관리 콘솔 · 사용자 작업 공간 ·
전용 클라이언트는 모두 새로 만들었습니다. 엔진 안의 **Proxmox 클러스터 관리 부분**(노드 · VM 관리, 고가용성, 백업 연동,
예전 관리 화면 `web/`)은 오픈소스 프로젝트 **PegaProx**(© 2025-2026 PegaProx Team, AGPL-3.0)를 바탕으로 합니다.
AGPL-3.0 제7조(b)에 따른 저작자 표시는 [NOTICE](NOTICE) 에 있으며, 제품 화면의 "Powered by PegaProx" 표시와
저작권 고지는 라이선스상 지우거나 가릴 수 없습니다.
네트워크로 서비스하는 경우 제13조에 따라 사용자에게 소스 코드를 제공해야 합니다.

Proxmox 는 Proxmox Server Solutions GmbH 의 상표이며, NVIDIA·AMD·Intel·Xilinx 는 각 회사의 상표입니다.
