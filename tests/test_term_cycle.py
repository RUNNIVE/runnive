# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 용어: 줄 묶음은 '사이클' 하나(2026-11-22 사용자 결정). 홈 한 목록이 '상자'라고 불러 세부 편집의 '사이클'과
섞였다(처음 쓰는 사람 시험 11·12차). 같은 역할의 말을 다시 쓰면 여기서 실패한다. 다른 뜻의 상자(대화 상자·체크 상자·
목록 상자 등 화면 부품 이름)는 괜찮다."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("frontend/index.html", "frontend/main.js", "frontend/onelist.js", "backend/server.py", "macro_core.py")
OTHER_MEANING = re.compile(r"(대화\s?상자|체크\s?상자|목록\s?상자|입력\s?상자|글상자|선택\s?상자|텍스트\s?상자|단어\s?상자|위치\(상자\)|글자마다\s?상자|콤보\s?상자|설명\s?상자)")


def test_줄_묶음은_사이클이라고만_부른다():
    loose = []
    for rel in FILES:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        for line_no, line in enumerate(text.splitlines(), 1):
            if "상자" in OTHER_MEANING.sub("", line):
                loose.append(f"{rel}:{line_no}: {line.strip()[:80]}")
    assert not loose, "줄 묶음을 '상자'라고 부르는 곳(사이클로):\n" + "\n".join(loose)


def test_실행_묶음이라는_말도_쓰지_않는다():
    for rel in FILES:
        assert "실행 묶음" not in open(os.path.join(ROOT, rel), encoding="utf-8").read(), rel


def test_처음_보는_곳에서_사이클을_한_줄로_푼다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    tips = open(os.path.join(ROOT, "frontend", "term_tips.js"), encoding="utf-8").read()
    assert "사이클은 함께 실행하는 액션의 묶음입니다" in html                         # 도움말
    assert "사이클은 함께 실행하는 액션의 묶음입니다" in tips      # 홈의 '추가할 사이클'에 마우스를 올리면
