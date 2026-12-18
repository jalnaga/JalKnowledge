"""Git에 기록된 구형 JalHarness 관리 자산을 선별해 정리합니다."""

import hashlib
import json
from pathlib import Path
import re
import subprocess

# 0.6.12와 0.6.13의 배포 본문만 교체하고 프로젝트별 추가 지침은 남깁니다.
_GUIDES = {
    "2de81ebb6a24ff43db02d7aa631e34d823bccfca8c7218a2aed77fb9dcfa0ccb",
    "281e2e090432c239b38555a8b4d40c14acbb519d4e4c1f21317380997216cc84",
    "091f688ba9636bcb0305f7c7f59e72f7080c070039e67cbb4ab2518486c96231",
    "0a8b4b51f20a5e1eaa8741777c187852437de5ea64898660d56b0f2894c4e1ab",
}
_RESOLVER = "7214d6e74785980b92591e6f9044a7575a15e7657e3e2fbf25d52afd8a9e3241"
_GUIDANCE = """# 지식 활용

작업 전에 프로젝트 안에서 `jalsearch search "검색어"`로 관련 사례와 원칙을 찾습니다.
검색 결과의 원문과 근거, 적용 조건을 확인합니다. 연결 문제는 `jalknowledge doctor`로 진단합니다.
지식과 근거는 허용된 범위 안에서만 읽고 공유합니다.
"""


def _git(root, *args):
    result = subprocess.run(["git", "-c", "core.longpaths=true", "-C", str(root), *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace"))
    return result.stdout.decode()


def _read(root, name):
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"일반 파일이 아닙니다. {name}")
    return path.read_bytes()


def _plan(root, tracked):
    version = ".jal-harness-version"
    if version not in tracked:
        return {}
    if not re.fullmatch(rb"0\.6\.\d+", _read(root, version).strip()):
        raise ValueError("지원하는 JalHarness 버전은 0.6.x입니다.")
    changes = {version: None}
    resolver = ".jal-harness/resolve.py"
    if resolver in tracked:
        data = _read(root, resolver).replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != _RESOLVER:
            raise ValueError("변경된 resolve.py를 먼저 검토해 주세요.")
        changes[resolver] = None
    manifest = ".jal-harness/snapshot.json"
    if manifest in tracked:
        snapshot = json.loads(_read(root, manifest))
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
            raise ValueError("snapshot.json의 파일 목록을 확인해 주세요.")
        for name, digest in snapshot["files"].items():
            path = ".jal-harness/snapshot/central/" + name
            if path not in tracked or hashlib.sha256(_read(root, path)).hexdigest() != digest:
                raise ValueError(f"스냅샷이 다릅니다. {path}")
            changes[path] = None
        changes[manifest] = None

    for filename in ("project.json", "central.json", "projects.json"):
        source = ".jal-harness/" + filename
        if source in tracked:
            target = ".jal-knowledge/legacy/" + filename
            if (root / target).resolve() != root / target or (root / target).exists():
                raise ValueError(f"기존 보존 경로를 확인해 주세요. {target}")
            changes[target] = _read(root, source)
            changes[source] = None

    if "AGENTS.md" in tracked:
        guide = _read(root, "AGENTS.md").replace(b"\r\n", b"\n")
        template, marker, extra = guide.partition("\n## 프로젝트 고유 규칙".encode())
        if hashlib.sha256(template).hexdigest() in _GUIDES:
            changes["AGENTS.md"] = _GUIDANCE.encode() + marker + extra
        elif guide.startswith(b"# JalHarness "):
            raise ValueError("사용자가 수정한 AGENTS.md를 먼저 검토해 주세요.")
    if ".gitattributes" in tracked:
        original = _read(root, ".gitattributes")
        updated = re.sub(
            rb"(?m)^# JalHarness [^\r\n]*snapshot [^\r\n]*\r?\n"
            rb"(?:/\.agents/\*\* -text\r?\n)?/\.jal-harness/\*\* -text\r?\n"
            rb"/AGENTS\.md -text\r?\n/CLAUDE\.md -text\r?\n", b"", original)
        if original != updated:
            changes[".gitattributes"] = updated or None
    return changes


def retire(root: Path, apply: bool, *, prepare=None):
    """미리보기와 적용에 동일한 파일 목록과 보호 조건을 사용합니다."""
    root = root.resolve()
    if _git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("Git 저장소 루트에서 실행해 주세요.")
    tracked = set(_git(root, "ls-files", "-z").split("\0"))
    changes = _plan(root, tracked)
    if not changes:
        if prepare:
            raise ValueError("Git에 등록된 구형 관리 파일이 없습니다.")
        return
    for name, data in changes.items():
        print("삭제" if data is None else "기록", name)
    if not apply:
        return
    status = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if any(line and not line.startswith(("?? .jal-knowledge/", "?? knowledge/"))
           for line in status.split("\0")):
        raise ValueError("미커밋 변경이 있어 구형 파일 정리를 중단합니다.")

    # 새 보존본을 먼저 만들고, 실패하면 이미 쓴 파일만 원상 복구합니다.
    previous = {name: _read(root, name) if name in tracked else None for name in changes}
    if prepare:
        prepare()
    written = []
    try:
        for name in sorted(changes, key=lambda key: changes[key] is None):
            path = root / name
            data = changes[name]
            if data is None:
                path.unlink()
                written.append(name)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb" if previous[name] is None else "wb") as stream:
                    written.append(name)
                    stream.write(data)
    except OSError:
        for name in reversed(written):
            if previous[name] is None:
                (root / name).unlink()
            else:
                (root / name).write_bytes(previous[name])
        raise
