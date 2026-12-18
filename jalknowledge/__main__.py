"""프로젝트 지식과 중앙 체크아웃을 연결합니다."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .config import (CONFIG, central, config_path, directory, linked_root, locked,
                     read, register, repository, write)
from .curation import add_commands, execute


def initialize(root, relative, identity=None, register_location=True):
    target = directory(root, relative)
    data = dict(schema=1, role="central" if identity else "project",
                knowledge=Path(relative).as_posix())
    if identity:
        data["repository"] = identity
    if config_path(root).exists():
        old = read(root)
        if any(old.get(key) != value for key, value in data.items()):
            raise ValueError("기존 초기화 설정과 충돌합니다.")
        data = old
    target.mkdir(parents=True, exist_ok=True)
    if not any(target.iterdir()):
        (target / ".gitkeep").touch(exist_ok=True)
    write(root, data)
    if identity and register_location:
        register(root, identity)
    return data


def doctor(root):
    data = read(root)
    sources = {data["role"]: directory(root, data["knowledge"])}
    if "central" in data:
        other = linked_root(data)
        sources["central"] = directory(other, read(other)["knowledge"])
    for name, folder in sources.items():
        if not folder.is_dir():
            raise ValueError(f"{name} 지식 폴더가 없습니다.")
        print(name, folder)
    with tempfile.TemporaryDirectory() as cache:
        subprocess.run(["jalsearch", "--cache-dir", cache, "map"], cwd=root,
                       stdout=subprocess.DEVNULL, check=True)


def migrate(root, args):
    from .migration import retire

    legacy = root / ".jal-harness"
    if not (root / ".jal-harness-version").exists() and config_path(root).exists():
        existing = read(root)
        if args.apply and existing["role"] == "central":
            register(root, central(root))
        return
    if legacy.is_symlink() or legacy.resolve() != legacy:
        raise ValueError("기존 설정 경로를 확인하세요.")
    identity = None
    linked = None
    if (legacy / "central.json").is_file():
        identity = repository(args.repository or "")
    else:
        old = json.loads((legacy / "project.json").read_text(encoding="utf-8"))
        if old.get("knowledge_mode") != "local" and old.get("central_remote"):
            linked = repository(old["central_remote"])
        elif old.get("knowledge_mode") != "local":
            raise ValueError("기존 중앙 연결을 확인하세요.")
    relative = ".ai_planning/knowledge"
    directory(root, relative)
    print(relative, identity or linked or "local")
    if not (root / ".jal-harness-version").is_file():
        raise ValueError("구형 버전 파일이 없습니다.")
    if not args.apply:
        retire(root, False)
        return
    if config_path(root).exists() and read(root).get("central", {}).get("repository") != linked:
        raise ValueError("현재 연결과 기존 연결이 다릅니다.")
    config = config_path(root)
    previous = config.read_bytes() if config.exists() else None

    def prepare():
        data = initialize(root, relative, identity, register_location=False)
        if linked:
            data["central"] = {"repository": linked}
            write(root, data)

    try:
        retire(root, True, prepare=prepare)
    except Exception:
        if previous is None:
            config.unlink(missing_ok=True)
        else:
            config.write_bytes(previous)
        raise
    if identity:
        register(root, identity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "init-central"):
        command = commands.add_parser(name)
        command.add_argument("--knowledge", default="knowledge")
        if name == "init-central":
            command.add_argument("--repository", required=True)
    commands.add_parser("link").add_argument("path", type=Path)
    commands.add_parser("unlink")
    commands.add_parser("doctor")
    migration = commands.add_parser("migrate")
    migration.add_argument("--repository")
    migration.add_argument("--apply", action="store_true")
    add_commands(commands)
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        if hasattr(args, "action"):
            execute(root, args)
            return 0
        if args.command == "doctor":
            doctor(root)
            return 0
        if args.command == "migrate" and not args.apply:
            migrate(root, args)
            return 0
        with locked(config_path(root).parent):
            if args.command == "migrate":
                migrate(root, args)
            elif args.command.startswith("init"):
                identity = repository(args.repository) if args.command == "init-central" else None
                initialize(root, args.knowledge, identity)
            else:
                data = read(root)
                if data["role"] != "project":
                    raise ValueError("프로젝트에서 실행하세요.")
                if args.command == "link":
                    other = args.path.resolve(strict=True)
                    identity = central(other)
                    register(other, identity)
                    data["central"] = {"repository": identity}
                else:
                    data.pop("central", None)
                write(root, data)
        print(root / CONFIG)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"지식 설정 확인 필요 — {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
