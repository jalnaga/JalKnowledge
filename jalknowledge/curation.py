"""지식 원문을 보존하고 검토한 관계와 중앙 후보만 기록합니다."""

from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from .config import config_path, directory, existing_path, linked_root, locked, read, save

STATES = ("pending", "curated", "retired")
LEDGER = ".jal-curation.json"


def add_commands(commands):
    for name, action, help_text in (
        ("curate", curate, "중복 후보를 검토하고 정류 상태를 기록합니다."),
        ("submit", submit, "연결된 중앙에 프로젝트 검토 참조를 전달합니다."),
        ("review", review, "중앙 검토 목록을 조회하거나 상태를 변경합니다."),
    ):
        parser = commands.add_parser(name, help=help_text)
        parser.set_defaults(action=action)
        parser.add_argument("--apply", action="store_true", help="미리 본 변경을 기록합니다.")
        if name == "curate":
            group = parser.add_mutually_exclusive_group()
            group.add_argument("--merge", nargs="+", metavar="PATH", help="대표 문서와 사본 경로")
            group.add_argument("--state", choices=STATES)
            group.add_argument("--legacy", action="store_true", help="중앙의 기존 제출 근거와 대조")
            parser.add_argument("path", nargs="?")
        elif name == "submit":
            parser.add_argument("path")
            parser.add_argument("--project", required=True, help="공유가 허용된 고유 프로젝트 식별자")
        else:
            parser.add_argument("key", nargs="?")
            parser.add_argument("--state", choices=STATES)
            parser.add_argument("--digest", help="검토한 원문에서 CRLF를 LF로 바꾼 SHA-256")


def linked(path):
    if not os.path.lexists(path):
        return False
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def document(folder, name):
    path = Path(name)
    if (path.is_absolute() or path.anchor or path.as_posix() != name or ".." in path.parts
            or path.suffix.lower() not in (".md", ".markdown")):
        raise ValueError("지식 폴더 기준 Markdown 상대 경로를 지정하세요.")
    current = existing_path(folder, name)
    if not current.is_file() or not current.resolve().is_relative_to(folder):
        raise ValueError("원문을 확인할 수 없습니다.")
    return sha256(current.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(path):
    if linked(path):
        raise ValueError("정류 기록에 연결 파일을 사용할 수 없습니다.")
    if not path.exists():
        return {"schema": 1, "entries": {}}
    if not path.is_file():
        raise ValueError("일반 파일 형식의 정류 기록이 필요합니다.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schema") != 1
            or not isinstance(data.get("entries"), dict)
            or not isinstance(data.get("central_copies", []), list)
            or any(not isinstance(item, dict) or item.get("status") not in (*STATES, "alias")
                   or not isinstance(item.get("sha256"), str) for item in data["entries"].values())):
        raise ValueError("정류 기록의 형식을 확인하세요.")
    return data


def record(path, data, apply):
    content = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if apply:
        save(path, content)
    print("적용" if apply else "미리보기", path.name)


def raise_scan_error(error):
    raise error


def scan(folder):
    groups = defaultdict(list)
    for parent, dirs, files in os.walk(folder, onerror=raise_scan_error):
        parent = Path(parent)
        dirs[:] = sorted(d for d in dirs if d != ".git" and not linked(parent / d))
        for name in sorted(files):
            path = parent / name
            if path.suffix.lower() in (".md", ".markdown") and not linked(path):
                relative = path.relative_to(folder).as_posix()
                groups[document(folder, relative)].append(relative)
    return [paths for paths in groups.values() if len(paths) > 1]


def merge(entries, folder, names):
    if len(names) < 2 or len({Path(n) for n in names}) != len(names):
        raise ValueError("대표 원문과 서로 다른 사본을 지정하세요.")
    digests = {document(folder, name) for name in names}
    if len(digests) != 1:
        raise ValueError("본문이 다릅니다. 적용 조건과 예외를 직접 검토하세요.")
    digest = digests.pop()
    for name, entry in entries.items():
        if entry.get("representative") in names[1:] and name not in names:
            raise ValueError("기존 대표의 사본을 함께 검토하세요.")
    entries[names[0]] = {"status": "curated", "sha256": digest}
    for name in names[1:]:
        entries[name] = {"status": "alias", "sha256": digest, "representative": names[0]}


def migrate_copies(root, folder, central, data, apply):
    from .legacy_copies import discover

    other = read(central)
    destination = directory(central, other["knowledge"])
    central_path = destination / LEDGER
    registry = load(central_path)
    groups = defaultdict(list)
    copies = discover(root, central)
    if not copies:
        raise ValueError("검증된 제출 사본이 없습니다.")
    for pair in copies:
        if document(folder, pair["project"]) != pair["sha256"]:
            raise ValueError("검토 도중 원본이 변경됐습니다.")
        groups[pair["project"]].append(pair["central"])
    for source, names in groups.items():
        # 새 제출이 추가돼도 기존에 검토한 대표를 유지합니다.
        names.sort(key=lambda name: (registry["entries"].get(name, {}).get("status") != "curated", name))
        digest = document(folder, source)
        for name in names:
            old = registry["entries"].get(name, {})
            if (old.get("status") in ("retired", "pending")
                    or old.get("representative", names[0]) != names[0]
                    or document(destination, name) != digest):
                raise ValueError("기존 결정 또는 원문 변경을 확인하세요.")
        if data["entries"].get(source, {}).get("status", "curated") != "curated":
            raise ValueError("프로젝트 원본 상태를 확인하세요.")
        data["entries"][source] = {"status": "curated", "sha256": digest}
        if len(names) > 1:
            merge(registry["entries"], destination, names)
        else:
            registry["entries"][names[0]] = {"status": "curated", "sha256": digest}
    data["central_repository"] = other["repository"]
    data["central_copies"] = copies
    print(json.dumps(copies, ensure_ascii=False))
    # 중앙만 갱신된 경우에도 그 안의 대표는 열 수 있고 재실행으로 연결을 완성합니다.
    record(central_path, registry, apply)


def curate(root, folder, other, args):
    path = folder / LEDGER
    data = load(path)
    entries = data["entries"]
    if (args.path is None) != (args.state is None):
        raise ValueError("상태와 문서 경로를 함께 지정하세요.")
    if args.legacy:
        migrate_copies(root, folder, other, data, args.apply)
    elif args.merge:
        merge(entries, folder, args.merge)
        print(json.dumps(args.merge, ensure_ascii=False))
    elif args.state:
        if args.state != "curated" and any(e.get("representative") == args.path for e in entries.values()):
            raise ValueError("사본을 먼저 재분류하세요.")
        entries[args.path] = {"status": args.state, "sha256": document(folder, args.path)}
        print(args.path, args.state)
    else:
        duplicates = scan(folder)
        print(json.dumps({"duplicates": duplicates, "registry": data}, ensure_ascii=False))
        return
    record(path, data, args.apply)


def submit(root, folder, other, args):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", args.project):
        raise ValueError("공유할 프로젝트 식별자를 확인하세요.")
    digest = document(folder, args.path)
    current = load(folder / LEDGER)["entries"].get(args.path, {})
    if current.get("status") in ("alias", "retired"):
        raise ValueError("퇴역 문서와 사본 대신 유효한 대표를 선택하세요.")
    queue = config_path(other).parent / "review-queue.json"
    data = load(queue)
    key = sha256((args.project + "\n" + args.path).encode()).hexdigest()
    previous = data["entries"].get(key)
    if previous and (previous.get("project"), previous.get("path")) != (args.project, args.path):
        raise ValueError("중앙 검토 항목의 식별자가 일치하지 않습니다.")
    if previous and previous["sha256"] == digest:
        print(key, previous["status"], "이미 전달됨", "SHA-256(CRLF→LF)", digest)
        return
    item = dict(project=args.project, path=args.path, sha256=digest, status="pending")
    if previous:
        history = previous.get("history", [])
        item["history"] = [*history, {"sha256": previous["sha256"], "status": previous["status"]}]
    data["entries"][key] = item
    print(key, args.project, args.path, "SHA-256(CRLF→LF)", digest, "갱신" if previous else "신규")
    record(queue, data, args.apply)


def review(root, folder, other, args):
    if read(root)["role"] != "central":
        raise ValueError("중앙에서 실행하세요.")
    queue = config_path(root).parent / "review-queue.json"
    data = load(queue)
    if not any((args.key, args.state, args.digest, args.apply)):
        print(json.dumps(data, ensure_ascii=False))
        return
    if not (args.key and args.state and args.digest):
        raise ValueError("검토 키, 상태, 원문 해시를 함께 지정하세요.")
    item = data["entries"][args.key]
    if item["sha256"] != args.digest:
        raise ValueError("검토 이후 후보가 변경됐습니다.")
    item["status"] = args.state
    print(args.key, args.state)
    record(queue, data, args.apply)


def execute(root, args):
    with ExitStack() as locks:
        if args.apply:
            locks.enter_context(locked(config_path(root).parent))
        config = read(root)
        folder = existing_path(root, config["knowledge"])
        if not folder.is_dir():
            raise ValueError("지식 폴더가 없습니다.")
        other = None
        if args.command == "submit" or getattr(args, "legacy", False):
            if config["role"] != "project" or "central" not in config:
                raise ValueError("중앙이 연결된 프로젝트가 필요합니다.")
            other = linked_root(config)
            if args.apply:
                locks.enter_context(locked(config_path(other).parent))
                if linked_root(config) != other:
                    raise ValueError("중앙 위치가 변경됐습니다.")
        args.action(root, folder, other, args)
