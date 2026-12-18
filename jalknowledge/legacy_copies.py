"""구형 제출 기록에서 검증할 수 있는 Markdown 원본과 사본을 연결합니다."""

from hashlib import sha256
import json
from pathlib import Path
import re

from . import config


_INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError)


def _config(root, role):
    config.existing_path(root, config.CONFIG.as_posix())
    settings = config.read(root)
    if settings["role"] != role:
        raise ValueError("설정의 역할을 확인하세요.")
    legacy = json.loads(config.existing_path(root, f".jal-knowledge/legacy/{role}.json").read_bytes())
    if legacy["schema_version"] != 1 or not re.fullmatch(r"[\w.-]+", legacy["id"]):
        raise ValueError("기존 식별자가 없습니다.")
    return config.existing_path(root, settings["knowledge"]), settings, legacy


def _digest(data):
    return sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _references(folder, project_id, central_id, repository):
    manifest = json.loads(config.existing_path(folder, "manifest.json").read_bytes())
    if (manifest["schema_version"] != 1 or manifest["project_id"] != project_id
            or manifest["central_id"] != central_id or manifest["candidate_sha256"] != folder.name
            or manifest["central_remote"].removesuffix(".git") != repository):
        return []
    candidate = config.existing_path(folder, "candidate.json").read_bytes()
    if folder.name not in (_digest(candidate), sha256(candidate).hexdigest()):
        return []
    data = json.loads(candidate)
    if data["project_id"] != project_id:
        return []
    files = {ref["value"] for ref in data["evidence"]["references"] if ref["type"] == "file"}
    return [item for item in manifest["evidence_files"] if item["source_path"] in files]


def _copy(project, central, local, shared, folder, item):
    name = item["source_path"]
    if "\\" in name or not name.startswith(local.relative_to(project).as_posix() + "/outbox/"):
        return None
    bundled = folder.relative_to(central).as_posix() + "/evidence/" + name
    if item["bundle_path"] != bundled or Path(name).suffix.lower() not in (".md", ".markdown"):
        return None
    source = config.existing_path(project, name)
    copy = config.existing_path(central, bundled)
    original = source.read_bytes()
    digest = _digest(original)
    if item["sha256"] not in (digest, sha256(original).hexdigest()) or digest != _digest(copy.read_bytes()):
        return None
    return {"project": source.relative_to(local).as_posix(),
            "central": copy.relative_to(shared).as_posix(), "sha256": digest}


def discover(project: Path, central: Path) -> list[dict]:
    """검증이 실패한 제출은 검색에 그대로 남깁니다."""
    try:
        local, settings, original = _config(project, "project")
        shared, target, archive = _config(central, "central")
        repository = target["repository"]
        if (settings["central"]["repository"] != repository or original["central_id"] != archive["id"]
                or original["central_remote"].removesuffix(".git") != repository):
            return []
        inbox = config.existing_path(shared, "inbox/" + original["id"])
        folders = sorted(inbox.iterdir())
    except _INVALID:
        return []

    copies = {}
    for entry in folders:
        if not re.fullmatch("[0-9a-f]{64}", entry.name):
            continue
        try:
            folder = config.existing_path(inbox, entry.name)
            items = _references(folder, original["id"], archive["id"], repository)
        except _INVALID:
            continue
        for item in items:
            try:
                record = _copy(project, central, local, shared, folder, item)
            except _INVALID:
                continue
            if record:
                copies[record["central"]] = record
    return list(copies.values())
