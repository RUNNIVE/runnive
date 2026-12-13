# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""작은 창(최소 900x500)에서도 왼쪽 메뉴의 모든 단추에 닿는다(2026-11-07 실제 화면).

메뉴는 높이가 600쯤 필요한데 넘쳐도 굴러가지 않아, 창 높이가 낮으면 다른 이름으로 저장·내보내기·가져오기·최근 작업이
창 밖으로 나가 누를 수 없었다.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_왼쪽_메뉴는_넘치면_굴러간다():
    css = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()
    block = re.search(r"(?m)^\.sidebar \{([^}]*)\}", css).group(1)
    assert re.search(r"overflow-y:\s*auto", block), block


def test_최소_창_높이는_메뉴가_굴러갈_만큼_작다():
    src = open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    height = int(re.search(r"min_size=\((\d+),\s*(\d+)\)", src).group(2))
    assert height <= 600          # 600보다 낮게 줄일 수 있으면 메뉴가 넘친다 - 위 시험이 굴러가게 지킨다
