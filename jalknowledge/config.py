"""공유 설정과 사용자별 중앙 경로를 검증합니다."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import tempfile
import tomllib
from urllib.parse import urlsplit


CONFIG = Path(".jal-knowledge/config.toml")


def repository(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.query or url.fragment or not url.path.strip("/")):
        raise ValueError("인증 정보 없는 HTTPS 저장소 주소를 지정하세요.")
    return value.rstrip("/").removesuffix(".git")


def directory(root, relative):
    path = Path(relative)
    if any(Path(part).anchor or part.lower() == ".git" for part in path.parts):
        raise ValueError("허용되지 않은 경로입니다.")
    target = (root / path).resolve()
    if target != root / path or path.anchor or ".." in path.parts or target == root or not target.is_relative_to(root):
        raise ValueError("지식 경로는 저장소 내부의 하위 폴더여야 합니다.")
    return target


def config_path(root):
    folder = directory(root, ".jal-knowledge")
    if folder != root / CONFIG.parent or (root / CONFIG).is_symlink():
        raise ValueError("설정 경로에 연결 파일을 사용할 수 없습니다.")
    return root / CONFIG


@contextmanager
def locked(folder):
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / ".write.lock"
    with lock.open("x"):
        pass
    try:
        yield
    finally:
        lock.unlink()


def save(path, content):
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
    try:
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read(root):
    with config_path(root).open("rb") as stream:
        data = tomllib.load(stream)
    if data.get("schema") != 1 or data.get("role") not in ("project", "central"):
        raise ValueError("지원하지 않는 지식 설정입니다.")
    directory(root, data["knowledge"])
    return data


def write(root, data):
    allowed = {"schema", "role", "knowledge", "central", "repository"}
    if data.keys() - allowed or set(data.get("central", {})) - {"repository"}:
        raise ValueError("추가 설정이 있어 자동 변경을 중단했습니다.")
    lines = ["schema = 1"]
    for key in ("role", "knowledge", "repository"):
        if key in data:
            lines.append(f"{key} = {json.dumps(data[key], ensure_ascii=False)}")
    if "central" in data:
        lines.extend(["", "[central]", "repository = " + json.dumps(data["central"]["repository"])])
    save(config_path(root), "\n".join(lines) + "\n")


def locations():
    home = Path(os.getenv("JAL_KNOWLEDGE_HOME") or Path.home() / ".jal-knowledge")
    if not home.is_absolute():
        raise ValueError("JAL_KNOWLEDGE_HOME에는 절대 경로가 필요합니다.")
    return home / "locations.json"


def mappings():
    path = locations()
    values = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(values, dict):
        raise ValueError("중앙 경로 목록이 손상됐습니다.")
    return values


def register(root, identity):
    path = locations()
    with locked(path.parent):
        values = mappings()
        values[identity] = str(root)
        save(path, json.dumps(values, ensure_ascii=False, indent=2) + "\n")


def central(root):
    data = read(root)
    if data["role"] != "central" or not directory(root, data["knowledge"]).is_dir():
        raise ValueError("중앙 지식 저장소를 확인하세요.")
    return repository(data["repository"])


def linked_root(data):
    identity = data["central"]["repository"]
    other = Path(mappings()[identity])
    if not other.is_absolute() or central(other) != identity:
        raise ValueError("중앙 저장소가 연결 설정과 다릅니다.")
    return other.resolve(strict=True)


def existing_path(root, relative):
    """각 경로 요소를 확인한 뒤 실제 파일이나 폴더만 허용합니다."""
    current = root
    for part in relative.replace("\\", "/").split("/"):
        reserved = os.path.isreserved(part) if hasattr(os.path, "isreserved") else Path(part).is_reserved()
        if (part in ("", ".", "..") or part.lower() == ".git" or ":" in part
                or part.endswith((" ", ".")) or reserved):
            raise ValueError("유효하지 않은 경로입니다.")
        current = current / part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("연결 경로는 확인할 수 없습니다.")
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError("일반 파일과 디렉터리만 허용합니다.")
    return current
