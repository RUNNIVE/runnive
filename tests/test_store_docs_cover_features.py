# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스토어 제출 문서가 '밖으로 나가는 기능'을 빠짐없이 적고 있는가.

2026-10-17 점검에서 개인정보 고지가 9월에 멈춰 "PC 밖으로 나가는 경우는 2가지뿐"이라고 쓰는 동안
텔레그램 답·창 없이 묻기가 생겼다(정책 10.1.1 정확한 설명). 밖과 통신하는 모듈을 새로 만들면
이 시험이 실패한다 - 그 기능을 개인정보 고지와 runFullTrust 사유에 적은 뒤 아래 표에 넣을 것.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 통신하는 모듈 → (개인정보 고지에 있어야 할 말, 스토어 README 사유에 있어야 할 말). None = 이 PC 안 통신만.
NETWORK_MODULES = {
    "backend/rehearsal_scene_generation.py": ("예시 이미지 만들기", "Example image generation"),
    "backend/notifier.py": ("Discord", "Telegram bot"),
    "backend/remote_answer.py": ("밖에서 답하기", "Telegram 1:1"),
    "backend/headless_judge.py": ("창 없이 질문", "Codex"),
    "macro_core.py": ("서버 시각 맞추기", None),        # 시간 조건 동기화 주소 + 디버깅 브라우저(127.0.0.1)
    "agent_cli.py": (None, None),                       # 이 PC의 Ornel(127.0.0.1)만
    "backend/server.py": (None, None),
    "backend/local_http.py": (None, None),              # 이 PC 안(127.0.0.1) 요청만 - 프록시를 쓰지 않게
    "backend/web_servers.py": (None, None),             # 이 PC의 미리보기 서버 확인
    "main_app.py": (None, None),                        # 이미 켜진 이 PC의 Ornel 확인
}
NETWORK_RE = re.compile(r"^\s*(import requests|import urllib\.request|from urllib import request|import http\.client"
                        r"|import websockets|from websockets)", re.M)


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def _network_modules():
    found = set()
    for folder in ("", "backend"):
        for name in os.listdir(os.path.join(ROOT, folder) if folder else ROOT):
            rel = f"{folder}/{name}" if folder else name
            if name.endswith(".py") and os.path.isfile(os.path.join(ROOT, rel)) and NETWORK_RE.search(_read(rel)):
                found.add(rel)
    return found


def test_통신하는_모듈은_모두_표에_있다():
    unknown = sorted(_network_modules() - set(NETWORK_MODULES) - {"macro_core_backup.py"})
    assert not unknown, f"밖과 통신하는 새 모듈: {unknown} - 개인정보 고지·README 사유에 적고 표에 추가하세요"


def test_개인정보_고지와_runFullTrust_사유가_그_기능을_적고_있다():
    privacy = _read("packaging/PRIVACY.md")
    readme = _read("packaging/README.md")
    for module, (privacy_word, readme_word) in NETWORK_MODULES.items():
        if privacy_word:
            assert privacy_word in privacy, f"PRIVACY.md에 '{privacy_word}'({module})가 없습니다"
        if readme_word:
            assert readme_word in readme, f"packaging/README.md 사유에 '{readme_word}'({module})가 없습니다"
    assert "2가지뿐" not in privacy
