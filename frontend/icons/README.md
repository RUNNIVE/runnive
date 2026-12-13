# 아이콘

RUNNIVE 확정 디자인(2026-11-29) 선 아이콘 122종. 규칙의 원본은 RUNNIVE Design System(claude.ai 아티팩트
31g8stPvqxQouLHw5hbNUP)의 Assets › Icons, `ICON-PROMPTS.md`, `ICON-INVENTORY.md`.

- 확정 13종(play·stop·record·repeat·window·wait·ai·human-check·settings·save·trash·help·run-map)은 확정판 원본.
- globe·home·clock·file·export·import·search는 확정 시안의 앱 화면에 함께 그려진 선 아이콘.
- 나머지 102종은 ChatGPT 6.2 Astra가 같은 규칙으로 그린 것(2026-11-29). 어느 이모지를 어느 아이콘으로 바꾸는지는
  `docs/design/아이콘-목록표.md`, 화면 HTML에 적용한 문맥 규칙은 `frontend/ui_icons.js`의 RULES.

쓰는 법

- 한 색짜리 그림이다. 파일의 색은 쓰지 않고 투명도만 모양으로 쓴다: `style.css`의 `.ui-icon` + `.ui-icon-<이름>`
  (`mask-image` + `background: currentColor`) - 그래서 밝게·어둡게·상태 색이 파일 하나로 된다.
- HTML에서는 `<span class="ui-icon ui-icon-<이름>" aria-hidden="true"></span>` 뒤에 글자를 둔다. 아이콘만 있는
  단추에는 `aria-label`을 단다. `<option>` 안에는 넣을 수 없으니 글자만 쓴다.
- 새 아이콘은 Design System의 `ICON-PROMPTS.md` 순서로 그리고, 파일을 여기 넣고 `style.css`의 `.ui-icon-<이름>` 한 줄을
  더한다. 같은 이름으로 파일만 바꾸면 화면 전체가 새 그림으로 바뀐다.
- `human-check`는 20px보다 작게 쓰지 않는다.
- 2026-11-29 다시 그린 6종: warning(느낌표), error(새로 - 변환 불가·실패), condition, prime-quota,
  unlink-step, yield.

출처와 권리 (2026-12-05 확인)

- 102종(과 확정판·시안 그림)은 사용자가 ChatGPT(소비자용, OpenAI Terms of Use 적용)로 만들었다. 약관(시행 2026-01-01,
  openai.com/policies/row-terms-of-use)의 'Ownership of content': 출력물은 사용자 소유이고 OpenAI는 가진 권리를 넘겨준다
  (법이 허락하는 한도). 그러니 유료 앱의 아이콘으로 써도 약관상 막는 줄은 없다.
- 그 대신 약관이 말하는 것: ① 출력물은 **유일하지 않다** - 다른 사람도 비슷한 그림을 받을 수 있고 그 그림까지 우리 것이
  되지는 않는다 ② 남의 권리를 침해하지 않는지는 **쓰는 사람 책임**(보증 없음) ③ 사람이 만든 것처럼 내세우지 말 것.
  → 그래서 그림을 그릴 때 "기존 아이콘 세트를 베끼지 말라"는 줄을 넣었고(Design System `ICON-PROMPTS.md`), 단순한 선
  아이콘이라 특정 세트와 겹칠 가능성은 낮지만 **출시 전 한 번 눈으로 비교**한다(출시_전_할일 §1-5).
- API·회사용 제품으로 다시 그리면 그때는 OpenAI Business Terms가 적용되니 다시 확인한다. 법률 자문은 아니다.
- 앱 안에 제3자 고지 화면을 만들 때 "아이콘 일부는 AI(ChatGPT)로 만들었다"를 한 줄 넣는다.
