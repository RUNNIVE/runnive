// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 이름·숫자 자리({0})에 넣어 볼 값(2026-12-31). py_coverage.js·code_coverage.js가 같이 쓴다.
// 한 글을 fillOne()이 준 **모든** 모양으로 옮겨 보고 다 되어야 영어가 있는 것이다. 예전엔 여러 값 중 하나만 되면 넘어가서,
// 숫자 '3.5'만 되고 이름은 반만 옮겨지던 글('Condition 이름이 중복되었습니다: …')을 못 잡았다.
const HANGUL = /[가-힣]/;
// 숫자가 들어가는 자리: 뒤에 단위가 오거나('{0}개') 앞에 번호를 부르는 말이 온다('버전 {0}'). 나머지는 이름 자리로 본다.
const NUMBER_AFTER = /^\s*(개|회|번|초|분|시간|일|%|곳|줄|칸|글자|px|장|자|배|단계|명|건|틱|행|월|시|배속|MB|KB|ms|토큰|\/|[x×])/;
const NUMBER_BEFORE = /(버전|화면|요청|\] 조건|최대|\/|[x×])\s*$/;
const KOREAN_NAME = '출근';

// '{0}{1}'처럼 자리가 붙어 있으면 하나는 있을 때만 붙는 머리말·꼬리말이다('요청 3' + ' · 사용자가 중단') - 그것이 없는 모양으로 본다.
const shapes = key => (/\{\d+\}\{\d+\}/.test(key)
    ? [key.replace(/(\{\d+\})\{\d+\}/g, '$1'), key.replace(/\{\d+\}(\{\d+\})/g, '$1')] : [key]);

function fillOne(key) {
    if (!/\{\d+\}/.test(key)) return [key];
    return [['3', 'Name'], ['12', KOREAN_NAME]].map(([number, name]) => key.replace(/\{\d+\}/g, (slot, at) =>
        NUMBER_AFTER.test(key.slice(at + slot.length)) || NUMBER_BEFORE.test(key.slice(0, at)) ? number : name));
}

/** key의 이름·숫자 자리를 채운 글마다 check(글)를 부르고, 모두 참이면 참. */
const everyFill = (key, check) => shapes(key).some(shape => fillOne(shape).every(check));

// 한국어 이름은 그대로 남는 것이 맞다 - 그 이름을 빼고 한국어가 없어야 한다.
const translated = out => out !== null && out !== undefined && !HANGUL.test(String(out).replaceAll(KOREAN_NAME, ''));

module.exports = { everyFill, translated };
