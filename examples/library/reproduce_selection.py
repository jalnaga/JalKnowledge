"""익스포트의 선택 변경과 종료 결과를 별도 장면 없이 재현한다."""

import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outcome", choices=("cancel", "success"))
    parser.add_argument("--fault", choices=("clear", "wrong-object", "always-restore"))
    args = parser.parse_args()

    original_selection = {"node-101", "node-102"}
    export_selection = {"node-201"}
    selection = original_selection.copy()

    # 익스포터가 선택을 일시적으로 바꾸기 전에 원래 선택을 저장한다.
    saved_selection = selection.copy()
    selection.clear()
    selection.update(export_selection)
    temporary_selection = selection.copy()

    if args.outcome == "cancel" or args.fault == "always-restore":
        selection.clear()
        if args.fault == "wrong-object":
            selection.update({"node-101", "node-301"})
        elif args.fault != "clear":
            selection.update(saved_selection)

    # 실제 복원에 쓰인 값과 독립적으로 초기 장면의 기대값을 비교한다.
    expected_selection = original_selection if args.outcome == "cancel" else export_selection
    print(f"initial={sorted(original_selection)}")
    print(f"temporary={sorted(temporary_selection)}")
    print(f"outcome={args.outcome}")
    print(f"expected={sorted(expected_selection)}")
    print(f"actual={sorted(selection)}")
    return int(selection != expected_selection)


if __name__ == "__main__":
    raise SystemExit(main())
