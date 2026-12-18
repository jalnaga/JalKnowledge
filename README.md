# JalKnowledge 0.1.0

JalKnowledge는 프로젝트의 경험과 중앙의 공통 원칙을 Git에서 읽고 정류하는 지식 관리 프레임워크입니다. Markdown 원본과 근거는 일반 체크아웃에서 열 수 있습니다.

## 설치와 사용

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
