# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel 시험 실행기.

    python tests/run_tests.py            전부 실행
    python tests/run_tests.py retry      이름에 'retry'가 든 것만

**새 라이브러리를 쓰지 않는다.** pytest를 넣으면 requirements.txt가 늘어나고, 이 프로젝트는
그 파일을 "실제로 필요한 것만" 원칙으로 관리해 왔다(I-1). 시험을 돌리려고 뭔가를 더 깔아야
하면 결국 안 돌리게 된다 - 그게 시험이 없는 것보다 나쁘다.

규칙은 두 개뿐이다.
  - `tests/test_*.py` 파일에 `test_`로 시작하는 함수를 만든다.
  - 그 안에서 `assert`로 확인한다. 예외가 안 나면 통과다.

**실제 마우스를 움직이거나 진짜 저장 폴더를 건드리는 시험은 쓰지 않는다.** 엔진 시험은
`_execute_single_action`처럼 바깥과 닿는 부분을 가짜로 바꿔치기해서, 로직만 확인한다.
"""
import os
import sys
import traceback
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# 시험이 실수로 진짜 저장 폴더를 건드리지 않게 미리 임시 폴더로 돌려둔다.
# (backend.server를 import하는 시험이 생겼을 때를 대비한 안전장치다.)
os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))


def _collect(filter_word=None):
    here = os.path.dirname(os.path.abspath(__file__))
    for fname in sorted(os.listdir(here)):
        if not (fname.startswith("test_") and fname.endswith(".py")):
            continue
        if filter_word and filter_word not in fname:
            continue
        mod_name = fname[:-3]
        mod = __import__(f"tests.{mod_name}", fromlist=["*"])
        for attr in sorted(dir(mod)):
            if attr.startswith("test_"):
                yield mod_name, attr, getattr(mod, attr)


def main():
    filter_word = sys.argv[1] if len(sys.argv) > 1 else None
    passed, failed = 0, []

    for mod_name, name, fn in _collect(filter_word):
        label = f"{mod_name}.{name}"
        try:
            fn()
            passed += 1
            print(f"  통과   {label}")
        except Exception:
            failed.append((label, traceback.format_exc()))
            print(f"  실패   {label}")

    print()
    if failed:
        for label, tb in failed:
            print("=" * 70)
            print(label)
            print(tb)
        print(f"통과 {passed}개, 실패 {len(failed)}개")
        return 1
    print(f"전부 통과 ({passed}개)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
