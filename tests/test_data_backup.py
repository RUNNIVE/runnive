# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💼 전체 백업·복원 (3차 점검 A2).

`saves`만 옮기면 버전 기록·AI 작업 목록·예약이 사라졌다. 지키는 것:
  - 데이터 폴더 전체(매크로·버전·카탈로그·예약)를 담고, 비밀·이 PC에 묶인 것·브라우저 로그인·로그는 빼고,
    원격 알림의 웹훅·봇 토큰은 비운다
  - 복원은 이미 있는 파일을 덮어쓰지 않는다(같으면 같음, 다르면 건너뜀)
  - 폴더 밖으로 풀리는 이름·Ornel 백업이 아닌 zip·더 새 백업은 거절한다
  - 백업 파일을 데이터 폴더 안에 만들지 않는다
"""
import json
import os
import tempfile
import zipfile

import pytest

from backend import data_backup
from backend.data_backup import BackupError


def _data_dir(root):
    def put(rel, text):
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    put("saves/작업.ams", "version 2\n")
    put("saves/script_assets/a.png", "png")
    put("saves/notify_config.json", json.dumps({"discord": {"enabled": True, "webhook_url": "https://hook/secret"},
                                                "telegram": {"enabled": True, "bot_token": "123:ABC",
                                                             "bot_token_protected": "blob", "chat_id": "9"}}))
    put("versions/작업.ams/1.ams", "old")
    put("agent_workflows.json", "{}")
    put("prompt_schedules.json", "[]")
    put("credentials.json", "{secret}")
    put("agent_token", "tok")
    put("agent_connections.json", "{}")
    put("app_browser_webview/Cookies", "c")
    put("logs/ornel-status.jsonl", "x")
    put("Failures/1/failure.json", "{}")
    put("saves/_autosave.json", "{}")


def test_필요한_것만_담고_비밀은_뺀다():
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
        _data_dir(root)
        result = data_backup.build(root, os.path.join(out, "b.zip"))
        names = set(zipfile.ZipFile(result["path"]).namelist())
        assert {"saves/작업.ams", "saves/script_assets/a.png", "versions/작업.ams/1.ams", "agent_workflows.json",
                "prompt_schedules.json", data_backup.MANIFEST} <= names
        for gone in ("credentials.json", "agent_token", "agent_connections.json", "app_browser_webview/Cookies",
                     "logs/ornel-status.jsonl", "Failures/1/failure.json", "saves/_autosave.json"):
            assert gone not in names, gone
        notify = json.loads(zipfile.ZipFile(result["path"]).read("saves/notify_config.json"))
        assert notify["discord"]["webhook_url"] == "" and notify["telegram"]["bot_token"] == ""
        assert "bot_token_protected" not in notify["telegram"] and notify["telegram"]["chat_id"] == "9"


def test_복원은_덮어쓰지_않는다():
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, \
            tempfile.TemporaryDirectory() as fresh:
        _data_dir(root)
        path = data_backup.build(root, os.path.join(out, "b.zip"))["path"]
        os.makedirs(os.path.join(fresh, "saves"))
        with open(os.path.join(fresh, "saves", "작업.ams"), "w", encoding="utf-8") as handle:
            handle.write("version 2\n# 이 PC에서 수정한 것\n")
        result = data_backup.restore(path, fresh)
        assert result["kept_existing"] == 1 and "saves/작업.ams" in result["kept_examples"]
        assert open(os.path.join(fresh, "saves", "작업.ams"), encoding="utf-8").read().endswith("수정한 것\n")
        assert open(os.path.join(fresh, "versions", "작업.ams", "1.ams"), encoding="utf-8").read() == "old"
        again = data_backup.restore(path, fresh)
        assert again["restored"] == 0 and again["same"] >= 4


def test_수상한_zip은_거절한다():
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
        plain = os.path.join(out, "plain.zip")
        with zipfile.ZipFile(plain, "w") as archive:
            archive.writestr("a.txt", "x")
        with pytest.raises(BackupError):
            data_backup.restore(plain, root)
        evil = os.path.join(out, "evil.zip")
        with zipfile.ZipFile(evil, "w") as archive:
            archive.writestr(data_backup.MANIFEST, json.dumps({"format": data_backup.FORMAT, "version": 1}))
            archive.writestr("../밖.txt", "x")
            archive.writestr("credentials.json", "{fake}")
        result = data_backup.restore(evil, root)
        assert result["restored"] == 0 and len(result["refused"]) == 2
        assert not os.path.exists(os.path.join(os.path.dirname(root), "밖.txt"))
        newer = os.path.join(out, "newer.zip")
        with zipfile.ZipFile(newer, "w") as archive:
            archive.writestr(data_backup.MANIFEST, json.dumps({"format": data_backup.FORMAT, "version": 99}))
        with pytest.raises(BackupError) as caught:
            data_backup.restore(newer, root)
        assert caught.value.code == "newer_backup"


def test_백업을_데이터_폴더_안에_만들지_않는다():
    with tempfile.TemporaryDirectory() as root:
        _data_dir(root)
        with pytest.raises(BackupError):
            data_backup.build(root, os.path.join(root, "saves", "b.zip"))
