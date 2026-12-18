# JalKnowledge 0.3.0

JalKnowledge는 프로젝트의 경험과 중앙의 공통 원칙을 Git에서 읽고 정류하는 지식 관리 프레임워크입니다. Markdown 원본과 근거는 일반 체크아웃에서 열 수 있습니다.

## 지식 CLI 0.3.0

Python 3.11 이상에서 소스 루트의 `uv tool install .`로 설치합니다. 검색과 진단에는 PATH에 JalSearch 0.2.0 이상이 필요합니다. 아래 명령은 각각 지정한 저장소 루트에서 실행합니다.

```powershell
jalknowledge --root ../Wiki init-central --repository https://github.com/example/Wiki --knowledge docs/knowledge
jalknowledge init
jalknowledge link ../Wiki
jalknowledge doctor
jalsearch search "selection"
jalknowledge unlink
```

`init --knowledge 상대경로`는 기존 폴더를 재사용합니다. 기본값은 knowledge입니다. 공유할 설정은 .jal-knowledge/config.toml에 저장합니다. 중앙의 HTTPS 식별자와 실제 체크아웃의 대응은 사용자 홈의 .jal-knowledge/locations.json에 기록합니다. JAL_KNOWLEDGE_HOME으로 사용자 설정 폴더를 바꿀 수 있습니다. 같은 식별자로 다시 등록하면 이 사용자의 모든 연결이 새 위치를 사용합니다. 다른 PC에서는 중앙을 준비하고 link를 다시 실행합니다. unlink는 현재 프로젝트의 연결을 해제합니다.

### 0.6 계열에서 이관

깨끗한 Git 작업 트리에서 `jalknowledge migrate`로 목록을 확인하고 `jalknowledge migrate --apply`로 적용합니다. 중앙에서는 두 명령에 `--repository https://github.com/example/Wiki`를 추가합니다. 중앙을 먼저 준비한 뒤 프로젝트에서 doctor를 실행해 실제 검색을 확인합니다. 기존 .ai_planning/knowledge 자료는 제자리에서 사용하고 등록 원문은 .jal-knowledge/legacy에 보존합니다. 배포본과 일치하는 지침, 해시를 검증한 스냅샷과 구형 실행기만 정리합니다. 미지원 지침 또는 변경된 실행기가 발견되면 차이를 검토하세요. Git 변경 내역에서 프로젝트 고유 규칙과 보존 자료를 확인하고 커밋합니다.


## 정류와 이력 검색

JalKnowledge 0.3.0에서 지식 폴더 기준 상대 경로로 실행합니다. 변경 명령은 기본적으로 미리보기이며 `--apply`를 붙여 기록합니다. 원문과 첨부는 그대로 두고 지식 폴더의 `.jal-curation.json`을 프로젝트와 함께 관리합니다. 폴더 전체를 읽을 수 있을 때만 중복 검사를 실행하세요.

```sh
jalknowledge curate
jalknowledge curate --merge cases/export.md inbox/export-copy.md
jalknowledge curate --merge cases/export.md inbox/export-copy.md --apply
jalknowledge curate --state pending cases/new.md --apply
jalknowledge curate --state curated cases/new.md --apply
jalknowledge curate --state retired cases/obsolete.md --apply
jalsearch search "export"
jalsearch --include-history search "export"
```

`curate`는 CRLF를 LF로 맞춘 본문 SHA-256으로 후보를 묶습니다. 먼저 작성자, 원본 위치, 입력과 검증 버전, 첨부를 대조합니다. 독립 관찰은 각각 보존하고, 동일 관찰의 복사본만 대표를 첫 번째 인자로 지정해 병합합니다. 내용이 달라지면 새로 검토합니다. 기존 사본을 분리하려면 해당 경로에 `--state pending`을 적용합니다. 공통 원칙과 예외는 별도 문서로 작성하고 적용 범위와 근거를 연결합니다.

구형 제출은 프로젝트에서 `jalknowledge curate --legacy`로 확인합니다. 프로젝트·중앙의 구형 등록 원문, 후보와 제출 명세, 원본 및 사본의 경로와 해시를 대조합니다. 양쪽 기록 권한이 있을 때만 `--apply`로 두 지식 폴더에 정류 결과를 기록합니다. 중앙만 검색하면 중앙 대표가 보이고 함께 검색하면 프로젝트 원본이 우선합니다. 도중에 중단되면 양쪽 상태를 확인하고 같은 명령을 재실행합니다. JalSearch 0.3.0 이상에서 자동 탐색할 때 적용됩니다.

## 중앙 검토 목록

프로젝트에서 고유한 공유 식별자와 지식 폴더 기준 경로를 확인합니다. 중앙 쓰기와 공유가 허용된 경우 다음처럼 전달합니다.

```sh
jalknowledge submit cases/export.md --project example-team --apply
jalknowledge --root ../Wiki review
jalknowledge --root ../Wiki review <key> --digest <sha256> --state curated --apply
```

연결된 중앙 체크아웃의 `.jal-knowledge/review-queue.json`에는 프로젝트 식별자, 상대 경로, 본문 해시와 검토 상태를 보존합니다. 원문과 첨부는 허용된 프로젝트에서 직접 엽니다. 같은 식별자와 경로는 한 건이며 동일 본문을 다시 보내면 이전 결정을 유지합니다. 본문이 달라지면 이전 해시와 상태를 이력에 남기고 pending으로 돌아갑니다. 검토자는 목록의 해시로 현재 원문을 대조하고 공통 원칙을 반영한 후 curated로, 퇴역 시 retired로 기록합니다. 검토 상태와 검색용 문서 상태는 독립적으로 관리합니다. 원격 공유는 해당 중앙의 Git 절차를 따릅니다.

## 스킬 설치와 사용

공개 저장소를 가져옵니다. Git이 없다면 [공개 저장소](https://github.com/jalnaga/JalKnowledge)에서 ZIP을 받아 풀고 그 경로를 사용하세요.

```powershell
git clone https://github.com/jalnaga/JalKnowledge.git
$source = (Resolve-Path -LiteralPath JalKnowledge).Path
```

아래에서 검토할 프로젝트의 루트와 맡은 역할의 스킬 이름을 지정합니다. Codex는 프로젝트의 `.agents/skills/`에서 스킬을 읽습니다. 스킬 한 폴더만 복사하면 해당 역할을 실행할 수 있습니다. 두 역할을 각각 사용할 때는 역할별로 이름을 바꿔 복사하세요. 독립 검증에는 스킬마다 빈 프로젝트의 설치 경로를 사용하세요.

```powershell
$project = (Resolve-Path -LiteralPath '검토할-프로젝트-경로').Path
$skill = 'project-maintenance' # 중앙 코디네이터는 'long-term-refinement'를 사용하세요.
$skillHome = Join-Path $project '.agents/skills'
$destination = Join-Path $skillHome $skill
if (Test-Path -LiteralPath $destination) { throw "이미 설치된 스킬입니다. $destination" }
New-Item -ItemType Directory -Path $skillHome -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $source "skills/$skill") -Destination $destination -Recurse -ErrorAction Stop
Set-Location -LiteralPath $project
```

프로젝트 루트에서 Codex 세션을 열고 `/skills`에서 설치한 이름을 확인한 뒤 `$project-maintenance` 또는 `$long-term-refinement`를 지정합니다. 스킬 자동 탐색 기능이 없는 호스트에서는 해당 `SKILL.md`를 세션 지침으로 직접 제공할 수 있습니다. 로컬 설치에는 스킬 폴더와 호스트만 필요합니다. 호스트에서 작업을 실행하려면 해당 호스트의 모델과 권한이 필요합니다.

| 역할 | 세션에 제공할 입력 |
|---|---|
| [중앙 코디네이터](skills/long-term-refinement/SKILL.md) | 중앙 후보와 연결 프로젝트, 허용된 열람·공유·편집 범위, 받은 보고와 근거, 결과를 남길 위치 |
| [프로젝트 리드](skills/project-maintenance/SKILL.md) | 배정받은 프로젝트 경로·브랜치·기준, 허용된 열람·편집 범위, 자산과 근거, 결과를 돌려줄 위치 |

## 지식 찾아보기

| 원본 | 적용 상황 |
|---|---|
| [라이브러리 사례](examples/library/selection.md) | 3ds Max 익스포트 도중 임시로 객체 선택을 바꾸고 취소와 성공 경로를 검증할 때 |
| [중앙 원칙 예제](examples/central/selection.md) | 작업 결과에 따라 임시 선택을 복원하거나 작업이 의도한 선택을 남겨야 할 때 |
| [합성 미디어 지도](examples/media/README.md) | 의상에서 승인된 색의 위치나 짧은 소리가 난 구간을 찾아 연결된 원본에서 확인할 때 |

이 표의 자료는 합성 예제입니다. 라이브러리 사례에서 재현 명령과 근거 파일을 열 수 있습니다. 검색에 연동할 때는 프로젝트와 중앙의 지식 경로를 각각 해당 출처의 진입점으로 사용합니다. 이 체크아웃에서는 각각 `examples/library/`와 `examples/central/`이며, 미디어 두 사례는 `examples/media/` 하나의 출처에 있습니다.

[작성·보존·정류 지침](docs/knowledge-guide.md)에서 OKF 작성과 근거 보존 절차를 확인할 수 있습니다.

## 로컬 검증

Python 3.10 이상에서 실행합니다. 설치를 마쳤다면 JalKnowledge 소스 루트로 돌아갑니다. 예제는 Python 표준 라이브러리를 사용합니다.

```powershell
Set-Location -LiteralPath $source
python -B -m unittest discover -s tests -p 'test_*acceptance.py' -v
python -B examples/library/reproduce_selection.py cancel
python -B examples/library/reproduce_selection.py success
```

자동 검사 8건이 두 스킬의 문서 진입점, 사례와 근거의 연결 및 합성 미디어 측정을 확인합니다. 두 재현 명령은 각각 취소 시 `node-101`과 `node-102` 복원, 성공 시 `node-201` 유지를 확인합니다.

설치한 스킬의 형식까지 오프라인으로 확인하려면 로컬에 준비된 `quick_validate.py`와 PyYAML을 사용합니다. 설치 명령에서 지정한 `$destination`이 검사할 스킬 폴더입니다.

```powershell
python -B '로컬-검증기-경로/quick_validate.py' $destination
```

결함 주입 명령은 [라이브러리 사례의 결함 재구성 절](examples/library/selection.md#결함-재구성과-검출)에 있습니다. 별도 세션에서 스킬의 판단과 인계까지 확인할 절차는 [수동 인수 기준](tests/acceptance.md)에 있습니다.

## 라이선스

[MIT License](LICENSE)를 따릅니다.
