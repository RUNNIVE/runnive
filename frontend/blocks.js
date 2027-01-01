// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// Ornel Block Mode (Phase 2)
// This file owns the Blockly workspace. It reads/writes the same engine state
// (actions/cycles/conditions/variables/global_sequence) that main.js's advanced
// mode edits, via the same REST API - there is no separate data model.
//
// Scope decision (see 프로젝트_방향성.md / session plan): block mode only covers
// frequently-used features. Anything else (multi-click per-point key/drag-path,
// search-region conditions, ...) stays advanced-mode-only. Cycles/steps/sequence
// items that use those fields are rendered as locked placeholder blocks (#22 audit).
//
// "반복" simplification: the engine has no group-loop concept - only a whole cycle
// or a single step can repeat. So the "반복" block here only means one thing: "wrap
// my entire cycle body once, and use my count/mode as this cycle's loop_mode /
// loop_count". If a cycle body has no repeat block, the cycle runs loop_mode="once".
//
// "대기" simplification: the engine doesn't have a stand-alone "do nothing" action -
// the wait after an action lives on that action's own cycle step (interval field).
// So a wait block found right after an action block sets THAT action's interval
// instead of creating its own step. A wait block with no preceding action in its
// chain is a no-op (documented, not silently wrong - see help tab in 2-E).
(function () {
    let workspace = null;
    let initialized = false;
    let blocksDefined = false;

    const t = text => window.t ? window.t(text) : text;

    // Translate the template before inserting saved names or exact counts.
    function formatLabel(template, ...values) {
        return t(template).replace(/\{(\d+)\}/g, (_, index) => values[index]);
    }

    // Placeholder shown on a condition block's image preview before anything is
    // captured. A tiny inline SVG so we don't need a static asset file.
    const CAMERA_PLACEHOLDER_DATA_URL = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">' +
        '<rect width="32" height="32" fill="#ddd"/>' +
        '<text x="16" y="22" font-size="16" text-anchor="middle">📷</text></svg>'
    );

    // Shared by any FieldDropdown that needs to offer "pick an action from the pool" (mirrors
    // advanced mode's trigger-sequence-action <select> - see automouse_trigger's "sequence" mode).
    function actionDropdownOptions() {
        const state = window.api && window.api.appState;
        const pool = (state && state.actions) || {};
        const order = (state && state.action_order) || Object.keys(pool);
        const opts = order.filter(id => pool[id]).map(id => [pool[id].name || id, id]);
        return opts.length ? opts : [[t('(액션 없음)'), '']];
    }

    function cycleDropdownOptions() {
        const state = window.api && window.api.appState;
        const cycles = (state && state.cycles) || [];
        return cycles.length ? cycles.map((cycle, index) => {
            const defaultName = `사이클 ${index + 1}`;
            const value = cycle.name || defaultName;
            const label = value === defaultName ? formatLabel('사이클 {0}', index + 1) : value;
            return [label, value];
        }) : [[t('(사이클 없음)'), '']];
    }

    // Matches every time-unit <select> in advanced mode (index.html) exactly - shared by
    // automouse_wait (fixed/random/sequence) and automouse_trigger's TIMEOUT, so block mode no
    // longer has to lock any cycle just because a wait/timeout was set in ms/min/hours (#22 C).
    const TIME_UNIT_OPTIONS = [[t('밀리초'), 'ms'], [t('초'), 's'], [t('분'), 'm'], [t('시간'), 'h']];

    // Full after_trigger/not_detected_action option sets, matching advanced mode's
    // trigger-after / trigger-not-detected <select> exactly (index.html) - #22(A/B) audit.
    // Module-level (not inside defineBlocks) so isStepSupported can derive its allow-list from
    // the same source instead of duplicating the value list and risking drift between them.
    const TRIGGER_AFTER_OPTIONS = [
        [t('계속 진행'), 'resume'], [t('매크로 정지'), 'stop'], [t('처음부터 재시작'), 'restart'],
        [t('사이클 순서 변경'), 'change_order'], [t('타겟 액션 완료 후 종료'), 'stop_after_action'],
        [t('현재 사이클 완료 후 종료'), 'stop_after_cycle'], [t('이 사이클 중단'), 'break_cycle'],
        [t('지정된 액션 실행'), 'sequence'], [t('변수 조작'), 'variable_edit']
    ];
    const TRIGGER_NOT_DETECTED_OPTIONS = [
        [t('건너뛰기'), 'skip'], [t('매크로 정지'), 'stop'], [t('처음부터 재시작'), 'restart'],
        [t('사이클 순서 변경'), 'change_order'], [t('타겟 액션 완료 후 종료'), 'stop_after_action'],
        [t('현재 사이클 완료 후 종료'), 'stop_after_cycle'], [t('이 사이클 중단'), 'break_cycle']
    ];
    // Reduced option sets for automouse_seq_trigger (global_sequence trigger items, #22 F item
    // 21) - matches advanced mode's OWN trigger-setup-modal (trigger-block-after/
    // trigger-block-not-detected in index.html) exactly, which is narrower than the
    // cycle-internal 9/7 above: advanced mode itself never exposes stop_after_action/
    // stop_after_cycle/break_cycle for this specific item type, so block mode doesn't either.
    const SEQ_TRIGGER_AFTER_OPTIONS = [
        [t('계속 진행'), 'resume'], [t('매크로 정지'), 'stop'], [t('처음부터 재시작'), 'restart'],
        [t('사이클 순서 변경'), 'change_order'], [t('지정된 액션 실행'), 'sequence'], [t('변수 조작'), 'variable_edit']
    ];
    const SEQ_TRIGGER_NOT_DETECTED_OPTIONS = [
        [t('건너뛰기'), 'skip'], [t('매크로 정지'), 'stop'], [t('처음부터 재시작'), 'restart'], [t('지정된 액션 실행'), 'sequence']
    ];

    // 고르개의 검사 함수. 같은 것을 다시 골랐을 때 아래 칸을 새로 만들면, 저장된 값(7번)은 그대로인데 화면에만 기본값(1번)이 보였다.
    const whenChanged = (block, name, reshape) => value => {
        if (value !== block.getFieldValue(name)) reshape(value);
        return value;
    };

    const toolboxXml = () => `
        <xml>
            <category name="${t('액션')}" colour="#4C97FF">
                <block type="automouse_click"></block>
                <block type="automouse_multi_click"></block>
                <block type="automouse_drag"></block>
                <block type="automouse_scroll"></block>
                <block type="automouse_key"></block>
            </category>
            <category name="${t('흐름')}" colour="#FFAB19">
                <block type="automouse_wait"></block>
                <block type="automouse_repeat"></block>
                <block type="automouse_step_repeat"></block>
                <block type="automouse_record_group"></block>
            </category>
            <category name="${t('조건 / 트리거')}" colour="#9966FF">
                <block type="automouse_trigger"></block>
                <block type="automouse_condition"></block>
            </category>
            <category name="${t('변수')}" colour="#FF8C1A">
                <block type="automouse_var_set"></block>
                <block type="automouse_var_change"></block>
                <block type="automouse_var_expression"></block>
            </category>
            <category name="${t('실행')}" colour="#5CB85C">
                <block type="automouse_cycle_start"></block>
                <block type="automouse_sequence"></block>
                <block type="automouse_seq_cycle"></block>
                <block type="automouse_seq_trigger"></block>
            </category>
        </xml>
    `;

    // ====================================================
    // Block Definitions
    // ====================================================
    function defineBlocks() {
        if (blocksDefined) return;
        blocksDefined = true;

        Blockly.Blocks['automouse_click'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(new Blockly.FieldDropdown([[t('좌클릭'), 'single'], [t('우클릭'), 'right']]), 'BTN')
                    .appendField('X:')
                    .appendField(new Blockly.FieldNumber(0), 'X')
                    .appendField('Y:')
                    .appendField(new Blockly.FieldNumber(0), 'Y');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#4C97FF');
                this.setTooltip(t('지정한 좌표를 좌클릭 또는 우클릭합니다.'));
            }
        };

        Blockly.Blocks['automouse_multi_click'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('다중'))
                    .appendField(new Blockly.FieldDropdown([
                        [t('좌클릭'), 'left'], [t('우클릭'), 'right'],
                        [t('스크롤 위로'), 'scroll_up'], [t('스크롤 아래로'), 'scroll_down']
                    ]), 'BTN')
                    .appendField(t('좌표'))
                    .appendField(new Blockly.FieldTextInput('0,0 100,100'), 'COORDS');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#4C97FF');
                this.setTooltip(t('여러 좌표에 같은 종류의 동작(좌/우클릭 또는 스크롤)을 순서대로 적용합니다. "x,y x,y ..." 형식으로 입력하세요.'));
            }
        };

        Blockly.Blocks['automouse_drag'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('드래그 시작 X:'))
                    .appendField(new Blockly.FieldNumber(0), 'SX')
                    .appendField('Y:')
                    .appendField(new Blockly.FieldNumber(0), 'SY');
                this.appendDummyInput()
                    .appendField(t('→ 끝 X:'))
                    .appendField(new Blockly.FieldNumber(100), 'EX')
                    .appendField('Y:')
                    .appendField(new Blockly.FieldNumber(100), 'EY');
                this.appendDummyInput()
                    .appendField(t('소요시간(초):'))
                    .appendField(new Blockly.FieldNumber(0.5, 0.05), 'DURATION');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#4C97FF');
                this.setTooltip(t('시작 좌표에서 끝 좌표까지 드래그합니다.'));
                this.setInputsInline(false);
            }
        };

        Blockly.Blocks['automouse_scroll'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(new Blockly.FieldDropdown([[t('위로'), 'scroll_up'], [t('아래로'), 'scroll_down']]), 'DIR')
                    .appendField('X:')
                    .appendField(new Blockly.FieldNumber(0), 'X')
                    .appendField('Y:')
                    .appendField(new Blockly.FieldNumber(0), 'Y')
                    .appendField(t('강도:'))
                    .appendField(new Blockly.FieldNumber(3, 1, undefined, 1), 'AMOUNT');
                this.appendDummyInput()
                    .appendField(new Blockly.FieldCheckbox('TRUE'), 'FIXED_POS')
                    .appendField(t('고정 위치에서 스크롤 (해제 시 현재 마우스 위치에서)'));
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#4C97FF');
                this.setTooltip(t('지정한 좌표에서 스크롤합니다. 체크를 해제하면 X/Y는 무시하고 실행 시점의 마우스 위치에서 스크롤합니다(#22 D).'));
            }
        };

        Blockly.Blocks['automouse_key'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('키:'))
                    .appendField(new Blockly.FieldTextInput('a'), 'KEY');
                this.appendDummyInput()
                    .appendField(new Blockly.FieldCheckbox('FALSE'), 'CTRL').appendField('Ctrl')
                    .appendField(new Blockly.FieldCheckbox('FALSE'), 'SHIFT').appendField('Shift')
                    .appendField(new Blockly.FieldCheckbox('FALSE'), 'ALT').appendField('Alt');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#4C97FF');
                this.setTooltip(t('키보드 키를 누릅니다. 조합키는 체크박스로 선택하세요.'));
            }
        };

        Blockly.Blocks['automouse_wait'] = {
            init: function () {
                this.appendDummyInput('MODE_ROW')
                    .appendField(t('대기'))
                    .appendField(new Blockly.FieldDropdown(
                        [[t('고정'), 'fixed'], [t('랜덤'), 'random'], [t('수열'), 'sequence']],
                        whenChanged(this, 'MODE', newVal => this.updateShape_(newVal))
                    ), 'MODE');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FFAB19');
                this.setTooltip(t('바로 위 액션 다음에 지정한 시간만큼 대기합니다. 랜덤을 선택하면 매번 최소~최대 사이 임의의 시간만큼, 수열을 선택하면 반복할 때마다 등차/등비/커스텀 배열을 따라 점점 변하는 시간만큼 대기합니다.'));
                this.updateShape_('fixed');
            },
            updateShape_: function (mode) {
                ['FIXED_ROW', 'RANDOM_ROW', 'SEQUENCE_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                if (mode === 'random') {
                    this.appendDummyInput('RANDOM_ROW')
                        .appendField(t('최소:'))
                        .appendField(new Blockly.FieldNumber(0.5, 0), 'MIN')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'MIN_UNIT')
                        .appendField(t('최대:'))
                        .appendField(new Blockly.FieldNumber(2, 0), 'MAX')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'MAX_UNIT');
                } else if (mode === 'sequence') {
                    this.appendDummyInput('SEQUENCE_ROW')
                        .appendField('  ↳')
                        .appendField(new Blockly.FieldDropdown(
                            [[t('등차수열'), 'arithmetic'], [t('등비수열'), 'geometric'], [t('커스텀 배열'), 'custom']],
                            whenChanged(this, 'SEQ_TYPE', newVal => this.updateSeqShape_(newVal))
                        ), 'SEQ_TYPE');
                    this.updateSeqShape_(this.getFieldValue('SEQ_TYPE') || 'arithmetic');
                } else {
                    this.appendDummyInput('FIXED_ROW')
                        .appendField(':')
                        .appendField(new Blockly.FieldNumber(1, 0), 'SECONDS')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'UNIT');
                }
            },
            // Sub-shape within SEQUENCE_ROW - mirrors advanced mode's step-seq-math-row (start+step,
            // always in seconds - no unit selector there either) vs step-seq-custom-row (free text).
            updateSeqShape_: function (seqType) {
                ['SEQ_MATH_ROW', 'SEQ_CUSTOM_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                if (seqType === 'custom') {
                    this.appendDummyInput('SEQ_CUSTOM_ROW')
                        .appendField(t('값(초, 쉼표 구분):'))
                        .appendField(new Blockly.FieldTextInput('1.0, 2.0, 0.5'), 'SEQ_CUSTOM');
                } else {
                    this.appendDummyInput('SEQ_MATH_ROW')
                        .appendField(t('시작(초):'))
                        .appendField(new Blockly.FieldNumber(1, 0), 'SEQ_START')
                        .appendField(t('변화량(초):'))
                        .appendField(new Blockly.FieldNumber(0.5), 'SEQ_STEP');
                }
            }
        };

        // An optional sibling right after an action block - sets that action's own repeat count
        // (step.loop_mode/loop_count, distinct from automouse_repeat which repeats the WHOLE
        // cycle). Mainly produced by split_record_action for a repeated key-press run, but usable
        // manually too. See flattenBodyToSteps/buildBlockChain for how it's folded in.
        Blockly.Blocks['automouse_step_repeat'] = {
            init: function () {
                this.appendDummyInput('MODE_ROW')
                    .appendField(t('↻ 바로 위 액션 반복'))
                    .appendField(new Blockly.FieldDropdown(
                        [[t('횟수 지정'), 'count'], [t('시간 지정'), 'duration']],
                        whenChanged(this, 'REPEAT_MODE', newVal => this.updateShape_(newVal))
                    ), 'REPEAT_MODE');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FFAB19');
                this.setTooltip(t('바로 위 액션을 지정한 횟수(또는 시간) 동안 반복합니다. 반복 사이의 간격은 바로 아래 대기 블록으로 설정하세요.'));
                this.updateShape_('count');
            },
            updateShape_: function (mode) {
                ['COUNT_ROW', 'DURATION_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                if (mode === 'duration') {
                    this.appendDummyInput('DURATION_ROW')
                        .appendField(new Blockly.FieldNumber(10, 0), 'DURATION')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'DURATION_UNIT')
                        .appendField(t('동안'));
                } else {
                    this.appendDummyInput('COUNT_ROW')
                        .appendField(new Blockly.FieldNumber(1, 1, undefined, 1), 'COUNT')
                        .appendField(t('번'));
                }
            }
        };

        // NOTE: the engine has no "infinite" loop_mode at the cycle level (only
        // once/count/duration) - infinite repetition is a whole-macro concept
        // (전체 실행 관리's 무한 반복), not a per-cycle one. So this block only offers
        // count/duration, and only makes sense as the sole direct child of a
        // "사이클 시작" block (see syncCycleBlock in the sync section below).
        Blockly.Blocks['automouse_repeat'] = {
            init: function () {
                this.appendDummyInput('MODE_ROW')
                    .appendField(t('반복'))
                    .appendField(new Blockly.FieldDropdown(
                        [[t('횟수 지정'), 'count'], [t('시간 지정'), 'duration']],
                        whenChanged(this, 'REPEAT_MODE', newVal => this.updateShape_(newVal))
                    ), 'REPEAT_MODE');
                this.appendStatementInput('DO');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FFAB19');
                this.setTooltip(t('사이클 시작 바로 아래에 하나만 놓으면, 안에 있는 동작들을 지정한 횟수(또는 시간) 동안 반복합니다.'));
                this.updateShape_('count');
            },
            updateShape_: function (mode) {
                ['COUNT_ROW', 'DURATION_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                const target = this.getInput('DO');
                if (mode === 'duration') {
                    this.appendDummyInput('DURATION_ROW')
                        .appendField(new Blockly.FieldNumber(60, 0), 'DURATION')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'DURATION_UNIT')
                        .appendField(t('동안'));
                    if (target) this.moveInputBefore('DURATION_ROW', 'DO');
                } else {
                    this.appendDummyInput('COUNT_ROW')
                        .appendField(new Blockly.FieldNumber(1, 1, undefined, 1), 'COUNT')
                        .appendField(t('번'));
                    if (target) this.moveInputBefore('COUNT_ROW', 'DO');
                }
            }
        };

        // Purely a visual container - see the record_group_start/end markers it round-trips to
        // (macro_core.py's split_record_action) - they have zero execution effect, exactly like
        // automouse_trigger's DO body markers, just without a condition socket.
        Blockly.Blocks['automouse_record_group'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('🧩 분할된 녹화:'))
                    .appendField(new Blockly.FieldTextInput(t('화면 녹화 분할')), 'LABEL');
                this.appendStatementInput('DO');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FFAB19');
                this.setTooltip(t('화면 녹화를 분할해서 만들어진 여러 동작을 하나로 묶어 표시합니다 (실행에는 영향이 없는 순수 표시용 묶음입니다).'));
            }
        };

        Blockly.Blocks['automouse_cycle_start'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('🔄 사이클 시작:'))
                    .appendField(new Blockly.FieldTextInput(t('사이클 1')), 'NAME');
                this.appendStatementInput('BODY');
                this.setPreviousStatement(false);
                this.setNextStatement(false);
                this.setColour('#5CB85C');
                this.setTooltip(t('하나의 사이클을 나타냅니다. 안에 액션 블록을 순서대로 추가하세요.'));
            },
            // Reach into the same settings modal advanced mode's 🔧 속성 button opens
            // (loop mode/count/interval) - those fields have no block-mode equivalent.
            customContextMenu: function (options) {
                const cycleIndex = blockCycleMap.get(this.id);
                if (cycleIndex === undefined) return;
                options.push({
                    text: t('⚙️ 사이클 설정 열기 (반복/간격)'),
                    enabled: true,
                    callback: () => window.api.openCycleSettings(cycleIndex)
                });
            }
        };

        // Value block (hexagonal Boolean output) - plugs into automouse_trigger's
        // "조건" socket. Only image/text/variable are exposed (search-region,
        // appear/disappear detection mode, etc. stay advanced-mode-only).
        Blockly.Blocks['automouse_condition'] = {
            init: function () {
                this.imageDataUrl_ = null;
                // Canonical multi-element cache (plain JS properties, not Blockly fields - same
                // "field can't hold this, cache it on the instance" convention as imageDataUrl_
                // above). Kept in sync with whichever UI is currently showing (single-capture vs
                // compact summary below) so readConditionBlockSpec always has one source of truth
                // regardless of shape, and so a resync from engine state that finds 2+ elements
                // never gets silently truncated back to 1 by something that only knew about the
                // single-element field.
                this.imagesData_ = [];
                this.textsData_ = [];
                this.appendDummyInput('TYPE_ROW')
                    .appendField(new Blockly.FieldDropdown(
                        [[t('🖼 이미지'), 'image'], [t('📝 텍스트(OCR)'), 'text'], [t('🔢 변수 비교'), 'variable'], [t('⏰ 시간'), 'time']],
                        whenChanged(this, 'COND_TYPE', newVal => this.updateShape_(newVal))
                    ), 'COND_TYPE')
                    .appendField(t('감지 방식:'))
                    .appendField(new Blockly.FieldDropdown([[t('상시'), 'always'], [t('나타날 때'), 'appear'], [t('사라질 때'), 'disappear']]), 'TRIGGER_MODE');
                this.setOutput(true, 'Boolean');
                this.setColour('#9966FF');
                this.setTooltip(t('감지할 조건입니다. "조건이 감지되면" 블록의 소켓에 연결하세요. 감지 방식: 상시=계속 참인 동안 계속 발동, 나타날 때/사라질 때=그 순간에 1번만 발동(시간 조건에는 적용되지 않음).'));
                this.updateShape_('image');
            },
            updateShape_: function (condType) {
                ['IMAGE_ROW', 'TEXT_ROW', 'VAR_ROW', 'TIME_ROW1', 'TIME_ROW2'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                if (condType === 'image') {
                    const imgs = this.imagesData_ || [];
                    if (imgs.length >= 2) {
                        // 2+ registered images: the list itself is advanced-mode-only (see the
                        // right-click menu below) - this block just shows how many there are and
                        // the AND/OR selector. Threshold stays here since it's shared across all
                        // elements, not per-image.
                        this.appendDummyInput('IMAGE_ROW')
                            .appendField(formatLabel('🖼 이미지 {0}개', imgs.length))
                            .appendField(new Blockly.FieldDropdown(
                                [[t('하나라도(OR)'), 'any'], [t('전부(AND)'), 'all']]
                            ), 'MATCH_MODE')
                            .appendField(t('유사도:'))
                            .appendField(new Blockly.FieldNumber(0.8, 0.1, 1.0, 0.05), 'THRESHOLD');
                    } else {
                        this.appendDummyInput('IMAGE_ROW')
                            .appendField(new Blockly.FieldImage(
                                this.imageDataUrl_ || CAMERA_PLACEHOLDER_DATA_URL, 32, 32, t('캡처하려면 클릭'),
                                () => this.captureImage_()
                            ), 'IMAGE_PREVIEW')
                            .appendField(t('유사도:'))
                            .appendField(new Blockly.FieldNumber(0.8, 0.1, 1.0, 0.05), 'THRESHOLD');
                    }
                } else if (condType === 'text') {
                    const txts = this.textsData_ || [];
                    if (txts.length >= 2) {
                        this.appendDummyInput('TEXT_ROW')
                            .appendField(formatLabel('📝 텍스트 {0}개', txts.length))
                            .appendField(new Blockly.FieldDropdown(
                                [[t('하나라도(OR)'), 'any'], [t('전부(AND)'), 'all']]
                            ), 'MATCH_MODE');
                    } else {
                        this.appendDummyInput('TEXT_ROW')
                            .appendField(t('찾을 텍스트:'))
                            .appendField(new Blockly.FieldTextInput('', (newVal) => {
                                this.textsData_ = newVal ? [newVal] : [];
                                return newVal;
                            }), 'TEXT_TARGET');
                    }
                } else if (condType === 'variable') {
                    this.appendDummyInput('VAR_ROW')
                        .appendField(new Blockly.FieldTextInput(t('변수1')), 'VAR_NAME')
                        .appendField(new Blockly.FieldDropdown([['=', '=='], ['>=', '>='], ['<=', '<='], ['>', '>'], ['<', '<']]), 'VAR_OP')
                        .appendField(new Blockly.FieldTextInput('0'), 'VAR_VALUE');
                } else if (condType === 'time') {
                    this.appendDummyInput('TIME_ROW1')
                        .appendField(new Blockly.FieldDropdown(
                            [[t('한 번만(날짜 지정)'), 'once'], [t('매일 반복'), 'daily']],
                            whenChanged(this, 'TIME_MODE', newVal => this.updateTimeShape_(newVal))
                        ), 'TIME_MODE')
                        .appendField(t('시각(HH:MM:SS):'))
                        .appendField(new Blockly.FieldTextInput('00:00:00'), 'TIME_CLOCK');
                    this.updateTimeShape_(this.getFieldValue('TIME_MODE') || 'once');
                }
            },
            // TIME_ROW2 (date + optional sync URL) - the date only matters for "once" mode, but
            // showing it always would misleadingly suggest it's used for "daily" too, so it's
            // folded into the same shape-change pattern as AFTER/MODE elsewhere in this file.
            updateTimeShape_: function (timeMode) {
                if (this.getInput('TIME_ROW2')) this.removeInput('TIME_ROW2');
                const row = this.appendDummyInput('TIME_ROW2');
                if (timeMode === 'once') {
                    row.appendField(t('날짜(YYYY-MM-DD):'))
                        .appendField(new Blockly.FieldTextInput(''), 'TIME_DATE');
                }
                row.appendField(t('서버 시간 동기화 URL(선택):'))
                    .appendField(new Blockly.FieldTextInput(''), 'TIME_SYNC_URL');
            },
            captureImage_: async function () {
                if (!window.api) return;
                const res = await window.api.get('capture_screen_region');
                if (res && res.status === 'success' && res.image_b64) {
                    this.imageDataUrl_ = 'data:image/png;base64,' + res.image_b64;
                    this.imagesData_ = [res.image_b64]; // this in-block capture path only ever
                                                         // manages a single image - registering
                                                         // more is advanced-mode-only (see below)
                    const field = this.getField('IMAGE_PREVIEW');
                    if (field) field.setValue(this.imageDataUrl_);
                }
            },
            // Same "jump to advanced mode" pattern as actionBlockContextMenu below, but only
            // once there are 2+ elements - a single image/text is fully editable right here in
            // the block (unchanged from before this feature), so there's nothing advanced-mode-
            // only to jump to until the list itself needs managing.
            customContextMenu: function (options) {
                const condType = this.getFieldValue('COND_TYPE');
                const count = condType === 'image' ? (this.imagesData_ || []).length
                    : condType === 'text' ? (this.textsData_ || []).length : 0;
                if (count < 2) return;
                const condIndex = blockConditionMap.get(this.id);
                if (condIndex === undefined) return;
                options.push({
                    text: formatLabel(condType === 'image'
                        ? '🛠️ 고급 모드로 편집 (이미지 {0}개)'
                        : '🛠️ 고급 모드로 편집 (텍스트 {0}개)', count),
                    enabled: true,
                    callback: async () => {
                        await window.api.setUiMode('advanced');
                        document.querySelector('[data-tab="condition"]').click();
                        window.api.openEditConditionModal(condIndex);
                    }
                });
            }
        };

        Blockly.Blocks['automouse_trigger'] = {
            init: function () {
                this.appendValueInput('CONDITION')
                    .setCheck('Boolean')
                    .appendField(t('🔔 조건이 감지되면'));
                this.appendDummyInput()
                    .appendField(t('감지 후:'))
                    .appendField(new Blockly.FieldDropdown(
                        TRIGGER_AFTER_OPTIONS,
                        whenChanged(this, 'AFTER', newVal => this.updateShape_(newVal))
                    ), 'AFTER');
                this.appendDummyInput()
                    .appendField(t('최대 대기(0=무한):'))
                    .appendField(new Blockly.FieldNumber(0, 0), 'TIMEOUT')
                    .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'TIMEOUT_UNIT')
                    .appendField(t('시간 초과 시:'))
                    .appendField(new Blockly.FieldDropdown(TRIGGER_NOT_DETECTED_OPTIONS), 'NOT_DETECTED');
                this.updateShape_('resume');
                this.appendStatementInput('DO')
                    .appendField(t('그러면'));
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#9966FF');
                this.setTooltip(t('조건이 감지될 때까지 대기했다가, 감지되면 안의 동작을 실행하고 계속 진행합니다. 최대 대기 시간을 넘기면 "시간 초과 시" 동작이 대신 적용됩니다(0이면 무한정 대기). "사이클 순서 변경"·"지정된 액션 실행"·"변수 조작"을 선택하면 추가 설정 줄이 나타납니다.'));
            },
            // Extra rows only exist for AFTER (감지 후) values that need them - advanced mode's
            // own modal ties these to trigger-after specifically, not trigger-not-detected, even
            // though not_detected_action can also be "change_order" (it then just reuses whatever
            // NEW_ORDER/CHANGE_ORDER_MODE/CHANGE_ORDER_VAL are currently set - same quirk advanced
            // mode has, matched here for parity rather than "fixed" beyond what advanced mode does).
            updateShape_: function (after) {
                ['VAR_EDIT_ROW', 'CHANGE_ORDER_ROW', 'SEQ_TARGET_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                if (after === 'variable_edit') {
                    this.appendDummyInput('VAR_EDIT_ROW')
                        .appendField(t('  ↳ 변수'))
                        .appendField(new Blockly.FieldTextInput(t('변수1')), 'VAR_EDIT_NAME')
                        .appendField(new Blockly.FieldDropdown([
                            ['=', '='], ['+', '+'], ['-', '-'], ['×', '*'], ['÷', '/'], ['%', '%'], [t('수식'), 'expr']
                        ]), 'VAR_EDIT_OP')
                        .appendField(new Blockly.FieldTextInput('0'), 'VAR_EDIT_VALUE');
                    if (this.getInput('DO')) this.moveInputBefore('VAR_EDIT_ROW', 'DO');
                } else if (after === 'change_order') {
                    this.appendDummyInput('CHANGE_ORDER_ROW')
                        .appendField(t('  ↳ 순서(예: 2-3-1)'))
                        .appendField(new Blockly.FieldTextInput('1'), 'NEW_ORDER')
                        .appendField(t('반복:'))
                        .appendField(new Blockly.FieldDropdown([[t('무한'), 'infinite'], [t('횟수'), 'count'], [t('시간(초)'), 'duration']]), 'CHANGE_ORDER_MODE')
                        .appendField(new Blockly.FieldNumber(1, 0), 'CHANGE_ORDER_VAL');
                    if (this.getInput('DO')) this.moveInputBefore('CHANGE_ORDER_ROW', 'DO');
                } else if (after === 'sequence') {
                    this.appendDummyInput('SEQ_TARGET_ROW')
                        .appendField(t('  ↳ 실행할 액션'))
                        .appendField(new Blockly.FieldDropdown(() => actionDropdownOptions()), 'SEQ_TARGET_ACTION');
                    if (this.getInput('DO')) this.moveInputBefore('SEQ_TARGET_ROW', 'DO');
                }
            }
        };

        Blockly.Blocks['automouse_var_set'] = {
            init: function () {
                const objectMarker = t('을(를)');
                const row = this.appendDummyInput()
                    .appendField(t('변수'))
                    .appendField(new Blockly.FieldTextInput(t('변수1')), 'NAME')
                    .appendField(objectMarker || '=')
                    .appendField(new Blockly.FieldNumber(0), 'VALUE');
                if (objectMarker) row.appendField(t('로 설정'));
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FF8C1A');
                this.setTooltip(t('변수 값을 지정한 값으로 설정합니다.'));
            }
        };

        Blockly.Blocks['automouse_var_change'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('변수'))
                    .appendField(new Blockly.FieldTextInput(t('변수1')), 'NAME')
                    .appendField(new Blockly.FieldDropdown([
                        [t('더하기'), '+'], [t('빼기'), '-'], [t('곱하기'), '*'], [t('나누기'), '/'], [t('나머지'), '%']
                    ]), 'OP')
                    .appendField(new Blockly.FieldNumber(1), 'VALUE')
                    .appendField(t('적용'));
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FF8C1A');
                this.setTooltip(t('변수의 현재 값에 더하기·빼기·곱하기·나누기·나머지를 적용합니다.'));
            }
        };

        Blockly.Blocks['automouse_var_expression'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('변수'))
                    .appendField(new Blockly.FieldTextInput(t('결과')), 'NAME')
                    .appendField(':=')
                    .appendField(new Blockly.FieldTextInput(t('(${공격력} * 1.2) / max(${에너지}, 1)')), 'EXPRESSION');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#FF8C1A');
                this.setTooltip(t('등록 변수를 ${변수명}으로 참조해 안전한 계산식의 결과를 저장합니다.'));
            }
        };

        // Top-level block mirroring the "전체 실행 관리" tab: which cycles run, in
        // what order, repeated how (infinite / N times). Duration mode and sequence
        // triggers stay advanced-mode-only - a sequence using them renders locked.
        Blockly.Blocks['automouse_sequence'] = {
            init: function () {
                this.appendDummyInput('MODE_ROW')
                    .appendField(t('▶ 실행 순서 — 전체'))
                    .appendField(new Blockly.FieldDropdown(
                        [[t('무한 반복'), 'infinite'], [t('횟수 지정'), 'count'], [t('시간 지정'), 'duration']],
                        whenChanged(this, 'MODE', newVal => this.updateShape_(newVal))
                    ), 'MODE');
                this.appendStatementInput('ITEMS');
                this.setPreviousStatement(false);
                this.setNextStatement(false);
                this.setColour('#D65C5C');
                this.setTooltip(t('매크로가 실제로 실행하는 순서입니다. "사이클 실행" 블록을 위에서부터 순서대로 추가하세요. 여기 추가하지 않은 사이클은 실행되지 않습니다.'));
                this.updateShape_('infinite');
            },
            updateShape_: function (mode) {
                ['COUNT_ROW', 'DURATION_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });
                const items = this.getInput('ITEMS');
                if (mode === 'count') {
                    this.appendDummyInput('COUNT_ROW')
                        .appendField(new Blockly.FieldNumber(1, 1, undefined, 1), 'COUNT')
                        .appendField(t('번'));
                    if (items) this.moveInputBefore('COUNT_ROW', 'ITEMS');
                } else if (mode === 'duration') {
                    this.appendDummyInput('DURATION_ROW')
                        // 0은 서버가 60으로 바꿔 저장한다 - 받지 않고 적기 전 값으로 되돌린다.
                        .appendField(new Blockly.FieldNumber(60, 0, undefined, undefined, value => (value > 0 ? value : null)), 'DURATION')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'DURATION_UNIT')
                        .appendField(t('동안'));
                    if (items) this.moveInputBefore('DURATION_ROW', 'ITEMS');
                }
            }
        };

        // A single entry inside 실행 순서. Identified by cycle NAME, not index -
        // names are engine-unique and survive cycle deletion/index shifts, which
        // raw indices would not.
        Blockly.Blocks['automouse_seq_cycle'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField(t('사이클 실행:'))
                    .appendField(new Blockly.FieldDropdown(cycleDropdownOptions), 'CYCLE_NAME')
                    .appendField(t('반복:'))
                    .appendField(new Blockly.FieldNumber(1, 1, undefined, 1), 'REPEAT')
                    .appendField(t('번, 다음까지 대기:'))
                    .appendField(new Blockly.FieldNumber(0, 0), 'WAIT')
                    .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'WAIT_UNIT');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#D65C5C');
                this.setTooltip(t('실행 순서에서 이 사이클을 지정한 횟수만큼 실행하고, 다음 항목으로 넘어가기 전 지정한 시간만큼 대기합니다(반복 1번·대기 0이면 기존과 동일).'));
            }
        };

        // A trigger/watch checkpoint placed directly inside 실행 순서, alongside "사이클 실행"
        // items (#22 F item 21). Foreground ("일시정지 후 대기") blocks the sequence pointer at
        // this position until the condition fires or times out; background ("백그라운드 감시")
        // runs on a separate watch thread for the whole macro run regardless of where this block
        // sits in the chain (see start_macro's global_monitors / _check_and_handle_trigger in
        // macro_core.py - position only matters for foreground). Uses a reduced after_trigger/
        // not_detected_action option set (SEQ_TRIGGER_*_OPTIONS, 6/4) - narrower than
        // automouse_trigger's 9/7 - matching advanced mode's own trigger-setup-modal ceiling for
        // this item type. target_type/target_index/action_id ("감지 시 실행") is a concept
        // cycle-internal triggers don't have at all (they use a nested DO body instead).
        Blockly.Blocks['automouse_seq_trigger'] = {
            init: function () {
                this.appendValueInput('CONDITION')
                    .setCheck('Boolean')
                    .appendField(t('👁️ 감시:'));
                this.appendDummyInput('MODE_ROW')
                    .appendField(t('감지 방식:'))
                    .appendField(new Blockly.FieldDropdown([[t('상시'), 'always'], [t('나타날 때'), 'appear'], [t('사라질 때'), 'disappear']]), 'MODE');
                this.appendDummyInput('BG_ROW')
                    .appendField(new Blockly.FieldCheckbox('FALSE', (newVal) => { this.updateShape_('IS_BG', newVal); return newVal; }), 'IS_BG')
                    .appendField(t('백그라운드 감시 (다른 항목과 동시 진행, 위치 무관)'));
                this.appendDummyInput('TARGET_TYPE_ROW')
                    .appendField(t('감지 시 실행:'))
                    .appendField(new Blockly.FieldDropdown(
                        [[t('없음'), 'none'], [t('특정 사이클'), 'cycle'], [t('특정 액션'), 'action']],
                        whenChanged(this, 'TARGET_TYPE', newVal => this.updateShape_('TARGET_TYPE', newVal))
                    ), 'TARGET_TYPE');
                this.appendDummyInput('AFTER_ROW')
                    .appendField(t('감지 후:'))
                    .appendField(new Blockly.FieldDropdown(
                        SEQ_TRIGGER_AFTER_OPTIONS,
                        whenChanged(this, 'AFTER', newVal => this.updateShape_('AFTER', newVal))
                    ), 'AFTER');
                this.setPreviousStatement(true);
                this.setNextStatement(true);
                this.setColour('#9966FF');
                this.setTooltip(t('실행 순서 중 이 위치에서 조건을 기다립니다(백그라운드 감시면 위치와 무관하게 매크로 실행 내내 병렬로 감시). 감지되면 "감지 시 실행" 대상을 실행한 뒤 "감지 후" 동작을 적용합니다.'));
                this.updateShape_();
            },
            // IS_BG/TARGET_TYPE/AFTER each call this directly, passing their OWN name + prospective
            // new value - a field's validator runs BEFORE Blockly commits that value, so reading
            // it back via getFieldValue from inside that same field's own validator sees the OLD
            // value (confirmed live: caused every row to update exactly one interaction late).
            // The other two fields (not currently mid-validation) are read normally. Called with
            // no args from init()/renderFromState after all three are already committed, where
            // getFieldValue is accurate for all of them. Resets each conditional row to plain
            // defaults when its own governing field changes, matching automouse_trigger's existing
            // convention (no cross-rebuild value preservation). SEQ_TARGET_ROW is deliberately NOT
            // touched here - see updateSeqTargetRow_ below for why.
            updateShape_: function (changedField, newVal) {
                const isBg = (changedField === 'IS_BG' ? newVal : this.getFieldValue('IS_BG')) === 'TRUE';
                const targetType = (changedField === 'TARGET_TYPE' ? newVal : this.getFieldValue('TARGET_TYPE')) || 'none';
                const after = (changedField === 'AFTER' ? newVal : this.getFieldValue('AFTER')) || 'resume';

                ['TARGET_CYCLE_ROW', 'TARGET_ACTION_ROW', 'VAR_EDIT_ROW', 'CHANGE_ORDER_ROW', 'TIMEOUT_ROW'].forEach(name => {
                    if (this.getInput(name)) this.removeInput(name);
                });

                if (targetType === 'cycle') {
                    this.appendDummyInput('TARGET_CYCLE_ROW')
                        .appendField(t('  ↳ 사이클'))
                        .appendField(new Blockly.FieldDropdown(cycleDropdownOptions), 'TARGET_CYCLE');
                    this.moveInputBefore('TARGET_CYCLE_ROW', 'AFTER_ROW');
                } else if (targetType === 'action') {
                    this.appendDummyInput('TARGET_ACTION_ROW')
                        .appendField(t('  ↳ 액션'))
                        .appendField(new Blockly.FieldDropdown(() => actionDropdownOptions()), 'TARGET_ACTION');
                    this.moveInputBefore('TARGET_ACTION_ROW', 'AFTER_ROW');
                }

                if (after === 'variable_edit') {
                    this.appendDummyInput('VAR_EDIT_ROW')
                        .appendField(t('  ↳ 변수'))
                        .appendField(new Blockly.FieldTextInput(t('변수1')), 'VAR_EDIT_NAME')
                        .appendField(new Blockly.FieldDropdown([
                            ['=', '='], ['+', '+'], ['-', '-'], ['×', '*'], ['÷', '/'], ['%', '%'], [t('수식'), 'expr']
                        ]), 'VAR_EDIT_OP')
                        .appendField(new Blockly.FieldTextInput('0'), 'VAR_EDIT_VALUE');
                } else if (after === 'change_order') {
                    this.appendDummyInput('CHANGE_ORDER_ROW')
                        .appendField(t('  ↳ 순서(예: 2-3-1)'))
                        .appendField(new Blockly.FieldTextInput('1'), 'NEW_ORDER')
                        .appendField(t('반복:'))
                        .appendField(new Blockly.FieldDropdown([[t('무한'), 'infinite'], [t('횟수'), 'count'], [t('시간(초)'), 'duration']]), 'CHANGE_ORDER_MODE')
                        .appendField(new Blockly.FieldNumber(1, 0), 'CHANGE_ORDER_VAL');
                }

                if (!isBg) {
                    this.appendDummyInput('TIMEOUT_ROW')
                        .appendField(t('  ↳ 최대 대기(0=무한):'))
                        .appendField(new Blockly.FieldNumber(0, 0), 'TIMEOUT')
                        .appendField(new Blockly.FieldDropdown(TIME_UNIT_OPTIONS), 'TIMEOUT_UNIT')
                        .appendField(t('시간 초과 시:'))
                        .appendField(new Blockly.FieldDropdown(
                            SEQ_TRIGGER_NOT_DETECTED_OPTIONS,
                            (newVal) => { this.updateSeqTargetRow_(newVal); return newVal; }
                        ), 'NOT_DETECTED');
                }
                // isBg/after may have just changed whether SEQ_TARGET_ROW is needed too (isBg=true
                // removes NOT_DETECTED entirely; after leaving/entering 'sequence' matters on its
                // own) - recompute using whatever NOT_DETECTED now is (freshly defaulted to
                // 'skip' if TIMEOUT_ROW was just rebuilt above). Passes the already-resolved `after`
                // through explicitly - if THIS updateShape_ call was itself triggered by AFTER's
                // own validator, this.getFieldValue('AFTER') would still be stale (see above).
                this.updateSeqTargetRow_(isBg ? 'skip' : (this.getFieldValue('NOT_DETECTED') || 'skip'), after);
            },
            // Owns SEQ_TARGET_ROW exclusively, and only that row - called both from updateShape_
            // above (after/isBg changed, passing the already-resolved `after`) and directly from
            // NOT_DETECTED's own validator (passing its new value straight through, afterOverride
            // omitted since AFTER isn't mid-validation in that case - this.getFieldValue('AFTER')
            // is accurate there). A validator's field hasn't committed its value yet when called,
            // so reading it back via getFieldValue from inside that SAME field's own validator (or
            // a helper it calls) sees the OLD value - confirmed live (every row updated exactly one
            // interaction late until this was passed through explicitly instead).
            // Never touches TIMEOUT_ROW/NOT_DETECTED itself: an earlier version tried to restore
            // NOT_DETECTED's value here after rebuilding TIMEOUT_ROW, which re-invoked this same
            // validator and recursed until the call stack overflowed. not_detected_action shares
            // the same SEQ_TARGET_ROW/sequence_tasks pair as after_trigger's "sequence" (one pair,
            // no nd_ variant - see macro_core.py's _execute_sequence_trigger), so this row must
            // appear when EITHER wants it.
            updateSeqTargetRow_: function (notDetected, afterOverride) {
                const after = afterOverride !== undefined ? afterOverride : (this.getFieldValue('AFTER') || 'resume');
                const needed = after === 'sequence' || notDetected === 'sequence';
                const has = !!this.getInput('SEQ_TARGET_ROW');
                if (needed && !has) {
                    this.appendDummyInput('SEQ_TARGET_ROW')
                        .appendField(t('  ↳ 실행할 액션'))
                        .appendField(new Blockly.FieldDropdown(() => actionDropdownOptions()), 'SEQ_TARGET_ACTION');
                    if (this.getInput('TIMEOUT_ROW')) this.moveInputBefore('SEQ_TARGET_ROW', 'TIMEOUT_ROW');
                } else if (!needed && has) {
                    this.removeInput('SEQ_TARGET_ROW');
                }
            }
        };

        // Grey locked placeholder for anything built with advanced-only settings.
        // Never synced, never editable - clicking it offers to jump to advanced mode.
        // block.lockedKind_ ('cycle'|'sequence') is set right after creation.
        Blockly.Blocks['automouse_locked'] = {
            init: function () {
                this.appendDummyInput()
                    .appendField('🔒')
                    .appendField(new Blockly.FieldLabelSerializable(''), 'LABEL');
                this.appendDummyInput()
                    .appendField(new Blockly.FieldLabelSerializable(t('고급 설정 사용 중 — 클릭하여 고급 모드에서 수정')), 'WHY');
                this.setPreviousStatement(false);
                this.setNextStatement(false);
                this.setColour('#999999');
                this.setDeletable(false);
                this.setEditable(false);
                this.setTooltip(t('이 항목은 블록 모드가 지원하지 않는 고급 설정(랜덤/수열 대기, 고급 트리거 옵션 등)을 사용하고 있어 여기서 수정할 수 없습니다. 데이터는 그대로 안전하게 보존되며, 고급 모드에서 계속 수정할 수 있습니다.'));
            },
            // If this locked cycle is locked because it contains one or more un-split screen
            // recordings, offer a right-click shortcut to split them right here - the same
            // operation as the 🧩 button in advanced mode's 사이클 관리 tab (see
            // splitRecordingFromBlockMode below), so the user doesn't have to leave block mode
            // just to unlock a cycle that's only blocked by a raw recording.
            customContextMenu: function (options) {
                if (this.lockedKind_ !== 'cycle') return;
                const cycleIndex = lockedCycleMap.get(this.id);
                const state = window.api && window.api.appState;
                if (cycleIndex === undefined || !state || !state.cycles[cycleIndex]) return;
                const actionsPool = state.actions || {};
                (state.cycles[cycleIndex].actions || []).forEach((step, stepIndex) => {
                    if (typeof step === 'string') return;
                    const action = actionsPool[step.action_id];
                    if (!action || action.type !== 'record') return;
                    options.push({
                        text: formatLabel('🧩 "{0}" 분할하기', action.name || t('화면 녹화')),
                        enabled: true,
                        callback: () => splitRecordingFromBlockMode(cycleIndex, stepIndex)
                    });
                });
            }
        };

        // Shared right-click additions for every action block (click/multi/drag/
        // scroll/key) - reaches into the same advanced-mode editing surface instead
        // of duplicating every advanced-only field (multi-click per-point buttons/
        // intervals, drag duration, scroll fixed-position, key modifiers) as native
        // block fields. Assigned to all ACTION_BLOCK_TYPES below.
        function actionBlockContextMenu(options) {
            const block = this;
            const actionId = blockActionMap.get(block.id);
            const state = window.api && window.api.appState;
            if (!actionId || !state || !state.actions || !state.actions[actionId]) return;
            const action = state.actions[actionId];
            const label = action.name || t('이 액션');

            options.push({
                text: formatLabel('🛠️ "{0}" 고급 모드로 편집', label),
                enabled: true,
                callback: () => {
                    const poolIndex = (state.action_order || []).indexOf(actionId);
                    if (poolIndex === -1) return;
                    window.api.openEditActionModal(poolIndex, true);
                }
            });

            // Lower-ceremony alternative to the full modal above, for #2 in 프로젝트_방향성.md:
            // just the screen overlay + drag-to-reposition, writing straight back into this
            // block's own fields. No name field, no 다시찍기 button - only what #2 asked for.
            if (action.type !== 'key_down') {
                const isActive = activeCoordOverlay?.blockId === block.id;
                options.push({
                    text: isActive ? t('⏹️ 좌표 수정 종료') : formatLabel('📍 "{0}" 좌표 화면에서 수정', label),
                    enabled: true,
                    callback: () => {
                        if (isActive) stopCoordOverlay();
                        else startCoordOverlay(block);
                    }
                });
            }

            options.push({
                text: formatLabel('🔍 "{0}" 사용 현황 보기', label),
                enabled: true,
                callback: () => {
                    const usage = window.api.countActionUsage(state, actionId);
                    const lines = usage.map(u => formatLabel('{0} ({1}번)', u.name, u.count));
                    window.api.notify(lines.length ? lines.join('\n') : t('이 액션은 어떤 사이클에서도 사용되지 않습니다.'),
                                      lines.length ? t('사용 중인 사이클') : t('사용 현황'));
                }
            });

            options.push({
                text: formatLabel('🗑️ "{0}" 액션 풀에서 삭제', label),
                enabled: true,
                callback: () => window.api.deleteAction(actionId)
            });
        }
        ACTION_BLOCK_TYPES.forEach(type => {
            Blockly.Blocks[type].customContextMenu = actionBlockContextMenu;
        });
    }

    // Block types that represent an engine action, and the engine action "type"
    // values block mode can render/edit (record + advanced multi/drag point-level
    // detail stay advanced-mode-only, see file header).
    const ACTION_BLOCK_TYPES = ['automouse_click', 'automouse_multi_click', 'automouse_drag', 'automouse_scroll', 'automouse_key'];
    const SUPPORTED_ENGINE_TYPES = ['single', 'right', 'multi', 'drag', 'scroll_up', 'scroll_down', 'key_down'];
    // The engine-side values behind TRIGGER_AFTER_OPTIONS/TRIGGER_NOT_DETECTED_OPTIONS (see the
    // automouse_trigger block definition) that isStepSupported treats as representable - kept in
    // sync with those option lists by deriving from them rather than duplicating the value list.
    const TRIGGER_AFTER_SUPPORTED = TRIGGER_AFTER_OPTIONS.map(o => o[1]);
    const TRIGGER_NOT_DETECTED_SUPPORTED = TRIGGER_NOT_DETECTED_OPTIONS.map(o => o[1]);
    const SEQ_TRIGGER_AFTER_SUPPORTED = SEQ_TRIGGER_AFTER_OPTIONS.map(o => o[1]);
    const SEQ_TRIGGER_NOT_DETECTED_SUPPORTED = SEQ_TRIGGER_NOT_DETECTED_OPTIONS.map(o => o[1]);

    // ====================================================
    // Block -> Engine sync
    // ====================================================
    // Best-effort caches. blockActionMap is solid (action_id is a real, stable
    // engine UUID once created). blockCycleMap caches a cycle_index per cycle-start
    // block; runSync() re-shifts these when a cycle is deleted so indices don't
    // drift, but it does not track cycle *reordering* on the canvas (cycles are
    // synced in whatever order getTopBlocks() returns, which is creation order).
    const blockCycleMap = new Map();     // cycle-start block.id -> cycle_index
    const blockActionMap = new Map();    // action block.id -> action_id
    const blockConditionMap = new Map(); // condition block.id -> condition index (never
                                          // auto-deleted - conditions are a shared pool,
                                          // same as in advanced mode; removing a trigger's
                                          // block just leaves it unreferenced, not deleted,
                                          // to avoid index-shift risk for other triggers)
    const lockedCycleMap = new Map();    // locked placeholder block.id -> cycle_index
                                          // (kept separate from blockCycleMap so sync can
                                          // never edit or delete an advanced-mode cycle)
    // 블록에 칸이 없는 설정(원격 알림, 끝난 뒤 한 번 대기 등)과 블록이 다르게 보여 주는 값(숫자 칸의 글자)을 지킨다.
    // 그린 직후 블록이 읽어 내는 값(base)을 적어 두고, 저장할 때 **base와 달라진 칸만** 새 값으로 쓴다.
    const rowSource = new Map();     // 사이클·실행 순서의 행을 그린 블록 id -> { orig: 원래 행, end: 짝 표시, base }
    const cycleNames = new Map();    // 사이클 블록 id -> 실행 순서 블록이 아는 그 사이클의 이름(서버가 겹치는 이름에 번호를 붙인다)
    const sentFields = new Map();    // 액션·조건(linkKey), 사이클·전체 반복 블록 id -> 서버와 같다고 보는 값
    const seenFields = new Map();    // 액션·조건 블록 id -> 그 블록이 마지막으로 서버와 맞춘 값(catchUp)
    const goneCycles = new Map();    // 지운 사이클 블록 id -> 서버가 지우며 돌려준 사이클. Ctrl+Z로 되살리면 함께 돌려준다
    let syncTimer = null;
    let syncing = false;

    // True from the moment a local edit arms the 600ms debounce until runSync() actually starts
    // running for it - a WIDER window than `syncing` (which only covers the run itself). Without
    // this, maybeRenderFromState only checked `syncing`, so an external state_update arriving
    // during that 600ms gap (e.g. from the auto-backup thread, another connected client, or any
    // other broadcast) would see syncing===false and proceed to workspace.clear()+rebuild from the
    // *server's* state - which doesn't know about the local edit yet - silently discarding it with
    // no error (confirmed live: a block dropped from the toolbox, or any other local edit, could
    // vanish before its own debounce ever got to fire). `syncTimer` itself can't be used for this
    // check since it's never reset to null once fired, so it'd stay truthy forever after the first
    // edit and permanently block re-rendering.
    let syncScheduled = false;
    let syncRun = null;             // 돌고 있는 저장(flush가 기다린다)
    let syncRejected = null;        // 이번 저장에서 서버가 처음 거절한 까닭
    let lastRejected = null;        // 이미 알린 까닭 - 다시 저장할 때마다 같은 말을 띄우지 않는다

    // Set when a state-driven re-render (see maybeRenderFromState below) is requested while
    // runSync() is still mid-flight - runSync's own loop holds block references across several
    // `await`s, and renderFromState disposes/recreates every block, so letting a render run
    // in one of those gaps would invalidate the very blocks runSync is iterating over (observed
    // directly: it silently truncated a cycle's synced steps to whatever was still valid).
    // Deferred here and retried in runSync's `finally` once syncing is safe again.
    let refreshPending = false;

    // At most one "edit coordinates on screen" session at a time (id of the block
    // currently linked to the /api/editor/* overlay - see startCoordOverlay below),
    // mirroring the backend's own single-overlay-window design.
    let activeCoordOverlay = null;

    function scheduleSync() {
        clearTimeout(syncTimer);
        syncScheduled = true;
        syncTimer = setTimeout(startSync, 600);
    }

    // Every engine mutation made by the sync itself (runSync's whole call tree) goes through
    // this wrapper. The blockSync option makes main.js's post() attach an X-Block-Sync header,
    // which the server echoes back as block_sync_origin on the state_update broadcasts those
    // mutations produce - letting the websocket handler recognize them as this workspace's OWN
    // echo and skip re-rendering the canvas for them. Without the tag, every runSync's own
    // POSTs (the server broadcasts after EVERY mutation) bounced back looking like external
    // changes, set refreshPending, and forced a full workspace.clear()+rebuild ~1s after every
    // edit - resetting block positions ("재배열"), wiping blocks not yet connected into a cycle
    // ("사라짐"), and closing any open context menu. Non-sync mutations (e.g. split_recording,
    // the coordinate overlay) deliberately do NOT use this wrapper: their outcome is decided
    // server-side, so the canvas SHOULD re-render from their broadcasts.
    async function syncPost(endpoint, body) {
        const data = await window.api.post(endpoint, body, { blockSync: true });
        if (data?.status === 'error' && !data._errorNotified) {
            syncRejected = syncRejected || data.message || t('요청을 처리하지 못했습니다.');
        }
        return data;
    }

    function startSync() {
        if (!syncing) syncRun = runSync();
        return syncRun;
    }

    // 밀린 저장을 끝낸다. 고급 편집 창이 옛 내용을 읽거나, 연 뒤에 저장이 끼어들어 창의 저장이 거절되지 않게 먼저 부른다.
    async function flush() {
        // Blockly는 바뀐 것을 다음 화면이 그려진 뒤에 알린다. 그것부터 받아야 방금 고친 블록이 저장에서 빠지지 않는다.
        // 창이 숨겨져 있으면 화면이 그려지지 않으므로 오래 기다리지 않는다.
        if (workspace && typeof requestAnimationFrame === 'function') {
            await new Promise(done => {
                const limit = setTimeout(done, 300);
                requestAnimationFrame(() => setTimeout(() => { clearTimeout(limit); done(); }, 0));
            });
        }
        while (workspace && (syncing || syncScheduled)) {
            clearTimeout(syncTimer);
            await startSync();
        }
        await syncRun?.catch(() => {});     // 다 보냈어도 마지막 상태 읽기가 남아 있을 수 있다
    }

    function changedFields(spec, base) {
        return Object.fromEntries(Object.entries(spec)
            .filter(([key, value]) => JSON.stringify(value) !== JSON.stringify(base[key])));
    }

    // 고친 칸만 보낸다. 종류를 바꾸면 그 종류의 칸을 모두 보낸다.
    async function sendChanged(path, block, target, spec) {
        const key = linkKey(block), base = sentFields.get(key) || {};
        const changed = changedFields(spec, base);
        if (!Object.keys(changed).length) return;
        // 화면에 보이는 칸만 spec에 있다. 숨은 칸은 서버의 값이 그대로 남으므로 base에도 남긴다.
        const kindChanged = 'cond_type' in changed || 'action_type' in changed;
        const res = await syncPost(path, { ...target, ...(kindChanged ? spec : changed) });
        if (res && res.status !== 'error') {
            sentFields.set(key, { ...base, ...spec });
            seenFields.set(block.id, spec);
        }
    }

    // 한 액션·조건을 여러 블록이 함께 쓴다. 서버의 값은 블록이 아니라 그 액션·조건마다 하나로 기억한다.
    function linkKey(block) {
        const action = blockActionMap.get(block.id), condition = blockConditionMap.get(block.id);
        return action !== undefined ? `action:${action}` : condition !== undefined ? `condition:${condition}` : block.id;
    }

    // 다른 블록에서 고친 값을 이 블록에도 보인다. 이 블록에서 고치고 아직 저장하지 않은 칸은 그대로 둔다.
    function catchUp(block) {
        const latest = sentFields.get(linkKey(block)), seen = seenFields.get(block.id);
        if (!latest || !seen) return;
        const isCondition = block.type === 'automouse_condition';
        const now = isCondition ? readConditionBlockSpec(block) : readActionBlockSpec(block);
        const mine = changedFields(now, seen);
        if (mine.coords && seen.coords?.length === now.coords.length && latest.coords?.length === now.coords.length) {
            mine.coords = now.coords.map((point, i) => point.map((v, j) => (v === seen.coords[i][j] ? latest.coords[i][j] : v)));
        }
        const merged = { ...latest, ...mine };
        seenFields.set(block.id, latest);
        if (!Object.keys(changedFields(now, merged)).length) return;
        Blockly.Events.disable();       // 사용자의 편집이 아니다 - 저장도 실행 취소 기록도 만들지 않는다
        try {
            if (isCondition) fillConditionBlock(block, merged);
            else fillActionBlock(block, { ...merged, type: merged.action_type });
        } finally {
            Blockly.Events.enable();
        }
    }

    // 대기·반복 블록 하나가 책임지는 칸 묶음. 블록을 떼거나 방식을 바꿔 보이는 칸이 달라지면, 화면에 없던 옛 값(예: 고정 30분)이
    // 되살아나지 않게 묶음 전체를 새 액션과 같게 되돌린 뒤 보이는 값을 쓴다.
    const BLOCK_OWNED = [/^(interval|seq_|sequence_type$)/, /^loop_/];

    // 블록에서 고친 칸만 원래 행에 얹는다. 새 블록은 defaults + spec.
    function rowFor(block, spec, defaults = {}) {
        const { orig, base } = rowSource.get(block.id) || {};
        if (!orig) return { ...defaults, ...spec };
        const row = Object.assign({ ...orig }, changedFields(spec, base));
        for (const owned of BLOCK_OWNED) {
            const pick = from => Object.entries(from).filter(([key]) => owned.test(key));
            const shown = from => pick(from).map(([key]) => key).sort().join();
            if (shown(spec) === shown(base)) continue;
            pick(row).forEach(([key]) => delete row[key]);
            Object.assign(row, Object.fromEntries([...pick(defaults), ...pick(spec)]));
        }
        return row;
    }

    function getStatementChain(block, inputName) {
        const chain = [];
        let target = block.getInputTargetBlock(inputName);
        while (target) {
            chain.push(target);
            target = target.getNextBlock();
        }
        return chain;
    }

    // 캔버스를 엔진 상태에서 다시 그릴 때 스텝의 enabled:false를 블록에 되살린다.
    // 반드시 Blockly 우클릭 메뉴("블록 비활성화")와 **같은 사유(reason)** 를 써야 한다 -
    // 다른 사유로 꺼두면 사용자가 우클릭으로 다시 켜도 내 사유가 남아 영영 꺼진 것처럼 보인다.
    const MANUAL_DISABLED_REASON =
        (window.Blockly && Blockly.constants && Blockly.constants.MANUALLY_DISABLED) || 'MANUALLY_DISABLED';
    function setBlockEnabled(block, enabled) {
        if (typeof block.setDisabledReason === 'function') {
            block.setDisabledReason(!enabled, MANUAL_DISABLED_REASON);   // Blockly v11+
        } else if (typeof block.setEnabled === 'function') {
            block.setEnabled(enabled);                                    // 구버전 호환
        }
    }

    function readActionBlockSpec(block) {
        switch (block.type) {
            case 'automouse_click':
                return {
                    action_type: block.getFieldValue('BTN'),
                    coords: [[Number(block.getFieldValue('X')) || 0, Number(block.getFieldValue('Y')) || 0]]
                };
            case 'automouse_multi_click': {
                // Each token is normally "x,y" (uses the block's own BTN dropdown), but may
                // optionally be prefixed "button:x,y" to override just that one point - the only
                // way #22(D) lets a plain-text field express mixed button types without a full
                // Blockly mutator UI (a variable-length list of per-point sub-blocks), which is
                // out of scope for this pass. Per-point key/drag-path still isn't representable.
                const raw = block.getFieldValue('COORDS') || '';
                const defaultBtn = block.getFieldValue('BTN') || 'left';
                const buttons = [];
                const coords = raw.trim().split(/\s+/).filter(Boolean).map(token => {
                    let btn = defaultBtn;
                    let pairStr = token;
                    const colonIdx = token.indexOf(':');
                    if (colonIdx > -1 && SIMPLE_MULTI_BUTTONS.includes(token.slice(0, colonIdx))) {
                        btn = token.slice(0, colonIdx);
                        pairStr = token.slice(colonIdx + 1);
                    }
                    buttons.push(btn);
                    const parts = pairStr.split(',').map(Number);
                    return [parts[0] || 0, parts[1] || 0];
                });
                const finalCoords = coords.length ? coords : [[0, 0]];
                const finalButtons = buttons.length ? buttons : [defaultBtn];
                return { action_type: 'multi', coords: finalCoords, buttons: finalButtons };
            }
            case 'automouse_drag':
                return {
                    action_type: 'drag',
                    coords: [
                        [Number(block.getFieldValue('SX')) || 0, Number(block.getFieldValue('SY')) || 0],
                        [Number(block.getFieldValue('EX')) || 0, Number(block.getFieldValue('EY')) || 0]
                    ],
                    drag_duration: Number(block.getFieldValue('DURATION')) || 0.5
                };
            case 'automouse_scroll':
                return {
                    action_type: block.getFieldValue('DIR'),
                    coords: [[Number(block.getFieldValue('X')) || 0, Number(block.getFieldValue('Y')) || 0]],
                    scroll_amount: Number(block.getFieldValue('AMOUNT')) || 3,
                    use_fixed_position: block.getFieldValue('FIXED_POS') !== 'FALSE'
                };
            case 'automouse_key': {
                const mods = [];
                if (block.getFieldValue('CTRL') === 'TRUE') mods.push('ctrl');
                if (block.getFieldValue('SHIFT') === 'TRUE') mods.push('shift');
                if (block.getFieldValue('ALT') === 'TRUE') mods.push('alt');
                // 좌표는 보내지 않는다 - 키 입력은 좌표를 안 쓰는데, [[0,0]]을 보내면 고급 모드에서
                // 잡아 둔 좌표가 블록 모드를 다녀올 때마다 0으로 지워졌다(새로 만들 때만 채운다).
                return { action_type: 'key_down', key: block.getFieldValue('KEY') || '', modifiers: mods };
            }
            default:
                return null;
        }
    }

    // --- Coordinate overlay session (#2 in 프로젝트_방향성.md) ---
    // Reuses the exact /api/editor/* backend that openEditActionModal (main.js) already
    // drives for advanced mode's full edit modal - same screen overlay, same global mouse
    // hook. The only new part is where the resulting drag lands: straight into this block's
    // own fields instead of the modal's DOM inputs. See applyCoordFromOverlay below, and the
    // main.js websocket handler that calls it on point_dragged/point_drag_end.
    async function startCoordOverlay(block) {
        const spec = readActionBlockSpec(block);
        if (!spec) return;
        // 좌표 표시는 한 번에 하나다. 여기서 켰다 끄면 최소화한 녹화 편집의 표시까지 꺼진다.
        if (window.RecordTimeline?.minimized?.()) {
            window.RecordTimeline.nudge('녹화 편집을 먼저 저장하거나 닫아 주세요.');
            return;
        }
        stopCoordOverlay();
        const session = { blockId: block.id, id: window.api.nextEditorId() };
        activeCoordOverlay = session;
        block.setHighlighted(true);
        const res = await window.api.startEditorOverlay({
            action_type: spec.action_type,
            points: spec.coords,
            labels: spec.buttons || [],
            hide_markers: false,
            editor_id: session.id,
        }, () => activeCoordOverlay === session);
        const started = window.api._requestSucceeded(res, 'started');
        if (activeCoordOverlay !== session) {
            if (started) window.api.stopEditorOverlay(session.id);
            return;
        }
        if (!started) {
            activeCoordOverlay = null;
            block.setHighlighted(false);
            await window.api.reportRequestFailure(
                res,
                t('좌표 편집 시작 실패'),
                t('좌표 편집기를 시작하지 못했습니다.')
            );
        }
    }

    function stopCoordOverlay() {
        const session = activeCoordOverlay;
        if (!session) return;
        activeCoordOverlay = null;
        workspace?.getBlockById(session.blockId)?.setHighlighted(false);
        window.api.stopEditorOverlay(session.id);
    }

    // Called from main.js's websocket handler on every point_dragged/point_drag_end.
    // Writes the dragged screen position into whichever fields readActionBlockSpec would
    // have read it back out of, so the existing workspace change-listener -> scheduleSync()
    // picks it up exactly like a manually-typed field edit (see workspace.addChangeListener
    // in init() below) - no separate save step needed.
    function applyCoordFromOverlay(index, x, y, editorId) {
        const session = activeCoordOverlay;
        if (!session || session.id !== editorId || !workspace) return;
        const block = workspace.getBlockById(session.blockId);
        if (!block) { stopCoordOverlay(); return; }
        x = Math.round(x); y = Math.round(y);
        if (block.type === 'automouse_click' || block.type === 'automouse_scroll') {
            block.setFieldValue(String(x), 'X');
            block.setFieldValue(String(y), 'Y');
        } else if (block.type === 'automouse_drag') {
            if (index === 0) { block.setFieldValue(String(x), 'SX'); block.setFieldValue(String(y), 'SY'); }
            else { block.setFieldValue(String(x), 'EX'); block.setFieldValue(String(y), 'EY'); }
        } else if (block.type === 'automouse_multi_click') {
            const raw = block.getFieldValue('COORDS') || '';
            const pts = raw.trim().split(/\s+/).filter(Boolean).map(pair => pair.split(',').map(Number));
            if (pts[index]) {
                pts[index] = [x, y];
                block.setFieldValue(pts.map(p => `${p[0]},${p[1]}`).join(' '), 'COORDS');
            }
        }
    }

    // Reads an automouse_wait block's fields into the interval_* spec the engine expects.
    function readWaitBlockSpec(waitBlock) {
        const mode = waitBlock.getFieldValue('MODE') || 'fixed';
        if (mode === 'random') {
            return {
                interval_mode: 'random',
                interval_min: Number(waitBlock.getFieldValue('MIN')) || 0,
                interval_max: Number(waitBlock.getFieldValue('MAX')) || 0,
                interval_min_unit: waitBlock.getFieldValue('MIN_UNIT') || 's',
                interval_max_unit: waitBlock.getFieldValue('MAX_UNIT') || 's'
            };
        }
        if (mode === 'sequence') {
            // seq_start/seq_step/seq_custom are always read against interval_unit at execution
            // time (macro_core.py's _calculate_action_wait_time) - advanced mode's own UI never
            // exposes a unit selector for these (always labelled "(초)"), so pin it to seconds
            // here too rather than leaving it at whatever a prior fixed-mode edit set it to.
            const custom = !!waitBlock.getField('SEQ_CUSTOM');
            return {
                interval_mode: 'sequence',
                interval_unit: 's',
                sequence_type: waitBlock.getFieldValue('SEQ_TYPE') || 'arithmetic',
                ...(custom ? { seq_custom: waitBlock.getFieldValue('SEQ_CUSTOM') || '' } : {
                    seq_start: Number(waitBlock.getFieldValue('SEQ_START')) || 0,
                    seq_step: Number(waitBlock.getFieldValue('SEQ_STEP')) || 0
                })
            };
        }
        return {
            interval_mode: 'fixed',
            interval: Number(waitBlock.getFieldValue('SECONDS')) || 0,
            interval_unit: waitBlock.getFieldValue('UNIT') || 's'
        };
    }

    const NEW_ROW = {
        interval: 1.0, interval_mode: 'fixed', interval_min: 0.5, interval_max: 2.0,
        interval_unit: 's', interval_min_unit: 's', interval_max_unit: 's',
        loop_mode: 'once', loop_count: 1, loop_duration: 60.0, loop_duration_unit: 's'
    };

    // 행 하나가 블록에서 갖는 값. 액션의 반복·대기는 바로 아래에 붙은 블록이 갖는다(없으면 칸도 없다).
    function readRowSpec(b) {
        const enabled = b.isEnabled();
        if (ACTION_BLOCK_TYPES.includes(b.type)) {
            const spec = { enabled };
            let next = b.getNextBlock();
            if (next && next.type === 'automouse_step_repeat') {
                Object.assign(spec, next.getFieldValue('REPEAT_MODE') === 'duration'
                    ? { loop_mode: 'duration', loop_duration: Number(next.getFieldValue('DURATION')) || 0,
                        loop_duration_unit: next.getFieldValue('DURATION_UNIT') || 's' }
                    : { loop_mode: 'count', loop_count: Number(next.getFieldValue('COUNT')) || 1 });
                next = next.getNextBlock();
            }
            if (next && next.type === 'automouse_wait') Object.assign(spec, readWaitBlockSpec(next));
            return spec;
        }
        if (b.type === 'automouse_trigger') return { enabled, ...readTriggerSpec(b) };
        if (b.type === 'automouse_record_group') return { enabled, label: b.getFieldValue('LABEL') || '화면 녹화 분할' };
        const name = b.getFieldValue('NAME') || '';
        if (b.type === 'automouse_var_expression') {
            return { enabled, var_edit_name: name, var_edit_operator: 'expr', var_edit_expression: b.getFieldValue('EXPRESSION') || '0' };
        }
        return {
            enabled, var_edit_name: name,
            var_edit_operator: (b.type === 'automouse_var_set') ? '=' : (b.getFieldValue('OP') || '+'),
            var_edit_value: Number(b.getFieldValue('VALUE')) || 0
        };
    }

    async function ensureActionForBlock(block, cycleIndex) {
        const spec = readActionBlockSpec(block);
        if (!spec) return null;
        let actionId = blockActionMap.get(block.id);
        if (!actionId) {
            // 키 입력처럼 좌표를 쓰지 않는 액션도 만들 때는 좌표 칸이 필요하다(서버가 요구한다).
            const createSpec = spec.coords ? spec : Object.assign({ coords: [[0, 0]] }, spec);
            const res = await syncPost('action/create', Object.assign({ cycle_index: cycleIndex }, createSpec));
            if (res && res.action_id) {
                actionId = res.action_id;
                blockActionMap.set(block.id, actionId);
                sentFields.set(linkKey(block), spec);
                seenFields.set(block.id, spec);
            }
        } else {
            catchUp(block);
            await sendChanged('action/edit', block, { action_id: actionId }, readActionBlockSpec(block));
        }
        return actionId;
    }

    function readConditionBlockSpec(condBlock) {
        const condType = condBlock.getFieldValue('COND_TYPE');
        const spec = { cond_type: condType, trigger_mode: condBlock.getFieldValue('TRIGGER_MODE') || 'always' };
        if (condType === 'image') {
            // imagesData_ is the canonical source regardless of which shape is showing (single
            // capture UI vs 2+ compact summary) - see the "정확성 핵심 주의사항" note on
            // customContextMenu above for why this can't be re-derived from imageDataUrl_ alone.
            spec.images = (condBlock.imagesData_ || []).slice();
            spec.threshold = Number(condBlock.getFieldValue('THRESHOLD')) || 0.8;
        } else if (condType === 'text') {
            spec.texts = (condBlock.textsData_ || []).slice();
        } else if (condType === 'variable') {
            spec.var_name = condBlock.getFieldValue('VAR_NAME') || '';
            spec.var_operator = condBlock.getFieldValue('VAR_OP') || '==';
            spec.var_value = window.api.conditionValue(spec.var_operator, condBlock.getFieldValue('VAR_VALUE') ?? '');
        } else if (condType === 'time') {
            const timeMode = condBlock.getFieldValue('TIME_MODE') || 'once';
            spec.time_mode = timeMode;
            spec.scheduled_time = condBlock.getFieldValue('TIME_CLOCK') || '00:00:00';
            spec.sync_url = condBlock.getFieldValue('TIME_SYNC_URL') || '';
            if (timeMode === 'once') spec.scheduled_date = condBlock.getFieldValue('TIME_DATE') || '';
        }
        if (condBlock.getField('MATCH_MODE')) spec.match_mode = condBlock.getFieldValue('MATCH_MODE') || 'any';
        return spec;
    }

    async function ensureConditionForBlock(condBlock) {
        const state = window.api.appState;
        let condIndex = blockConditionMap.get(condBlock.id);
        if (condIndex === undefined || !state || !state.conditions[condIndex]) {
            const spec = readConditionBlockSpec(condBlock);
            const res = await syncPost('condition/add', spec);
            condIndex = res.index;
            blockConditionMap.set(condBlock.id, condIndex);
            if (condIndex !== undefined) {
                sentFields.set(linkKey(condBlock), spec);
                seenFields.set(condBlock.id, spec);
            }
        } else {
            catchUp(condBlock);
            await sendChanged('condition/edit', condBlock, { index: condIndex }, readConditionBlockSpec(condBlock));
        }
        return condIndex;
    }

    // Recursively flattens a chain of body blocks into the engine's flat cycle-step
    // list. A "조건이 감지되면" trigger block emits a trigger step, then its own DO
    // body flattened right after it, then a "trigger_end" marker so render-from-state
    // can find the body's boundary again later (see file header notes).
    async function flattenBodyToSteps(bodyBlocks, cycleIndex, steps) {
        for (let i = 0; i < bodyBlocks.length; i++) {
            const b = bodyBlocks[i];
            // consumed by the preceding action, see below
            if (b.type === 'automouse_wait' || b.type === 'automouse_step_repeat') continue;
            // A block disabled via the right-click menu (or nested inside a disabled ancestor -
            // isEnabled() accounts for both, see Blockly's getInheritedDisabled) must not execute.
            // It is emitted as a normal step carrying `enabled: false` rather than being dropped:
            // dropping it removed the step from the cycle entirely, so disabling a block and then
            // visiting advanced mode (which re-renders the canvas from engine state) destroyed it
            // for good. The engine skips `enabled: false` steps at execution time instead.
            const row = (fixed, defaults) => {
                const step = Object.assign(rowFor(b, readRowSpec(b), defaults), fixed);
                if (step.enabled !== false) delete step.enabled;   // 활성은 필드 자체를 안 넣는다(옛 파일과 동일한 모양)
                return step;
            };
            const endMark = (type) => rowSource.get(b.id)?.end || { type };

            if (ACTION_BLOCK_TYPES.includes(b.type)) {
                const actionId = await ensureActionForBlock(b, cycleIndex);
                if (!actionId) continue;
                steps.push(row({ action_id: actionId }, NEW_ROW));
            } else if (b.type === 'automouse_trigger') {
                const condBlock = b.getInputTargetBlock('CONDITION');
                if (!condBlock || condBlock.type !== 'automouse_condition') continue; // nothing plugged in yet
                const condIndex = await ensureConditionForBlock(condBlock);
                steps.push(row({ type: 'trigger', cond_index: condIndex }));
                // 자식들은 Blockly의 상속 비활성(getInheritedDisabled) 덕에 각자 isEnabled()가
                // false로 나오므로, 재귀 호출에서 스스로 enabled:false를 달고 나온다.
                await flattenBodyToSteps(getStatementChain(b, 'DO'), cycleIndex, steps);
                steps.push(endMark('trigger_end'));
            } else if (b.type === 'automouse_record_group') {
                steps.push(row({ type: 'record_group_start' }));
                await flattenBodyToSteps(getStatementChain(b, 'DO'), cycleIndex, steps);
                steps.push(endMark('record_group_end'));
            } else if (['automouse_var_expression', 'automouse_var_set', 'automouse_var_change'].includes(b.type)) {
                steps.push(row({ type: 'variable_edit' }));
            }
        }
    }

    // 사이클 전체를 감싼 반복 블록(없으면 1회)
    function cycleRepeatBlock(cycleBlock) {
        const body = getStatementChain(cycleBlock, 'BODY');
        return body.length === 1 && body[0].type === 'automouse_repeat' ? body[0] : null;
    }

    // 지금 고른 반복 방식의 값만 읽는다. 예전에는 반복 블록이 없는(1회) 사이클에도 횟수 1·
    // 시간 60초를 함께 보내서, 고급 모드에서 기억해 둔 값(예: 횟수 3)이 블록 모드를 한 번
    // 다녀오기만 해도 기본값으로 바뀌었다 - 나중에 "횟수 지정"으로 바꾸면 3이 사라져 있었다.
    function readCycleSpec(cycleBlock) {
        const name = cycleBlock.getFieldValue('NAME');
        const rep = cycleRepeatBlock(cycleBlock);
        if (!rep) return { name, loop_mode: 'once' };
        if (rep.getFieldValue('REPEAT_MODE') === 'duration') {
            return { name, loop_mode: 'duration', loop_duration: Number(rep.getFieldValue('DURATION')) || 0,
                loop_duration_unit: rep.getFieldValue('DURATION_UNIT') || 's' };
        }
        return { name, loop_mode: 'count', loop_count: parseInt(rep.getFieldValue('COUNT'), 10) || 1 };
    }

    function readTriggerSpec(b) {
        const afterTrigger = b.getFieldValue('AFTER');
        const spec = {
            after_trigger: afterTrigger,
            timeout: Number(b.getFieldValue('TIMEOUT')) || 0,
            timeout_unit: b.getFieldValue('TIMEOUT_UNIT') || 's',
            not_detected_action: b.getFieldValue('NOT_DETECTED') || 'skip'
        };
        if (afterTrigger === 'variable_edit') {
            const op = b.getFieldValue('VAR_EDIT_OP') || '=';
            const raw = b.getFieldValue('VAR_EDIT_VALUE') || '0';
            spec.var_edit_name = b.getFieldValue('VAR_EDIT_NAME') || '';
            spec.var_edit_operator = op;
            if (op === 'expr') spec.var_edit_expression = raw;
            else spec.var_edit_value = Number(raw) || 0;
        } else if (b.getField('NEW_ORDER')) {
            // Shared by both AFTER and NOT_DETECTED being "change_order" - see the block's
            // updateShape_ comment on why there's only one such row, matching advanced mode.
            // The row only shows for AFTER; when it doesn't, the saved order stays as it is.
            spec.new_order = b.getFieldValue('NEW_ORDER') || '1';
            spec.change_order_loop_mode = b.getFieldValue('CHANGE_ORDER_MODE') || 'infinite';
            spec.change_order_loop_val = Number(b.getFieldValue('CHANGE_ORDER_VAL')) || 0;
        } else if (afterTrigger === 'sequence') {
            const targetId = b.getFieldValue('SEQ_TARGET_ACTION');
            spec.sequence_tasks = targetId ? [{ target_type: 'action', target_id: targetId, loop_mode: 'count', loop_val: 1 }] : [];
            spec.after_sequence = 'resume';
        }
        return spec;
    }

    async function syncCycleBlock(cycleBlock) {
        const state = window.api.appState;
        let cycleIndex = blockCycleMap.get(cycleBlock.id);
        if (cycleIndex === undefined || !state || !state.cycles[cycleIndex]) {
            const gone = goneCycles.get(cycleBlock.id);
            const res = await syncPost('cycle/add', gone ? { restore: gone } : {});
            cycleIndex = res.index;
            blockCycleMap.set(cycleBlock.id, cycleIndex);
            sentFields.delete(cycleBlock.id);
        }
        await sendChanged('cycle/edit', cycleBlock, { cycle_index: cycleIndex }, readCycleSpec(cycleBlock));

        const steps = [];
        const rep = cycleRepeatBlock(cycleBlock);
        await flattenBodyToSteps(rep ? getStatementChain(rep, 'DO') : getStatementChain(cycleBlock, 'BODY'), cycleIndex, steps);
        await syncPost('cycle/steps/replace', { cycle_index: cycleIndex, steps: steps });
    }

    // 실행 순서의 행 하나. 사이클·조건·대상의 번호는 저장할 때마다 다시 찾는다(syncSequenceBlock).
    function readSeqItemSpec(b) {
        if (b.type === 'automouse_seq_cycle') {
            const repeatVal = parseInt(b.getFieldValue('REPEAT'), 10) || 1;
            return {
                interval_mode: 'fixed', interval: Number(b.getFieldValue('WAIT')) || 0, interval_unit: b.getFieldValue('WAIT_UNIT') || 's',
                loop_mode: repeatVal === 1 ? 'once' : 'count', loop_count: repeatVal
            };
        }
        const isBg = b.getFieldValue('IS_BG') === 'TRUE';
        const afterTrigger = b.getFieldValue('AFTER') || 'resume';
        const targetType = b.getFieldValue('TARGET_TYPE') || 'none';
        const item = {
            trigger_mode: b.getFieldValue('MODE') || 'always',
            is_background: isBg,
            target_type: targetType,
            after_trigger: afterTrigger
        };
        if (targetType === 'action') item.action_id = b.getFieldValue('TARGET_ACTION') || '';
        if (afterTrigger === 'variable_edit') {
            const op = b.getFieldValue('VAR_EDIT_OP') || '=';
            const raw = b.getFieldValue('VAR_EDIT_VALUE') || '0';
            item.var_edit_name = b.getFieldValue('VAR_EDIT_NAME') || '';
            item.var_edit_operator = op;
            if (op === 'expr') item.var_edit_expression = raw;
            else item.var_edit_value = Number(raw) || 0;
        } else if (afterTrigger === 'change_order') {
            item.new_order = b.getFieldValue('NEW_ORDER') || '1';
            item.change_order_loop_mode = b.getFieldValue('CHANGE_ORDER_MODE') || 'infinite';
            item.change_order_loop_val = Number(b.getFieldValue('CHANGE_ORDER_VAL')) || 0;
        }
        // not_detected_action shares the same sequence_tasks/after_sequence pair as
        // after_trigger's "sequence" (single pair, no nd_ variant - see
        // macro_core.py's _execute_sequence_trigger), so build it whenever EITHER wants it.
        const notDetected = (!isBg && b.getFieldValue('NOT_DETECTED')) || 'skip';
        if (afterTrigger === 'sequence' || notDetected === 'sequence') {
            const targetId = b.getFieldValue('SEQ_TARGET_ACTION');
            item.sequence_tasks = targetId ? [{ target_type: 'action', target_id: targetId, loop_mode: 'count', loop_val: 1 }] : [];
            item.after_sequence = 'resume';
        }
        if (!isBg) {
            item.timeout = Number(b.getFieldValue('TIMEOUT')) || 0;
            item.timeout_unit = b.getFieldValue('TIMEOUT_UNIT') || 's';
            item.not_detected_action = notDetected;
        }
        return item;
    }

    // 전체 반복. 고른 방식의 칸만 읽는다.
    function readLoopSpec(seqBlock) {
        const mode = seqBlock.getFieldValue('MODE');
        if (mode === 'count') return { loop_mode: mode, loop_count: parseInt(seqBlock.getFieldValue('COUNT'), 10) || 1 };
        if (mode === 'duration') {
            return { loop_mode: mode, loop_duration: Number(seqBlock.getFieldValue('DURATION')),
                loop_duration_unit: seqBlock.getFieldValue('DURATION_UNIT') || 's' };
        }
        return { loop_mode: mode };
    }

    // Syncs the "실행 순서" block into global_sequence + global loop settings.
    // Skipped entirely when the sequence was rendered as a locked placeholder
    // (advanced settings present that blocks can't represent - never overwrite).
    async function syncSequenceBlock() {
        const lockedSeq = workspace.getTopBlocks(false)
            .some(b => b.type === 'automouse_locked' && b.lockedKind_ === 'sequence');
        if (lockedSeq) return;

        const seqBlock = workspace.getTopBlocks(false).find(b => b.type === 'automouse_sequence');
        if (!seqBlock) return; // never rendered/created - leave engine state alone

        // Cycle indices may have just shifted (cycle add/delete above), so resolve
        // names against a freshly fetched state instead of the cached appState.
        await window.api.getAppState();
        const names = (window.api.appState?.cycles || []).map((c, i) => c.name || `사이클 ${i + 1}`);
        const nameToIndex = new Map(names.map((name, i) => [name, i]));
        // 이름을 바꾼 사이클을 고른 칸은 새 이름으로 맞춘다. 두면 없는 사이클로 보고 실행 순서에서 뺐다.
        const renames = new Map();
        blockCycleMap.forEach((index, blockId) => {
            const before = cycleNames.get(blockId);
            if (before !== undefined && before !== names[index]) renames.set(before, names[index]);
            cycleNames.set(blockId, names[index]);
        });
        Blockly.Events.disable();
        try {
            for (const b of getStatementChain(seqBlock, 'ITEMS')) {
                const field = b.getField('CYCLE_NAME') || b.getField('TARGET_CYCLE');
                const renamed = field && renames.get(field.getValue());
                if (!renamed) continue;
                field.getOptions(false);        // 고를 수 있는 이름을 새로 읽는다
                field.setValue(renamed);
            }
        } finally {
            Blockly.Events.enable();
        }

        const items = [];
        for (const b of getStatementChain(seqBlock, 'ITEMS')) {
            if (b.type === 'automouse_seq_cycle') {
                const idx = nameToIndex.get(b.getFieldValue('CYCLE_NAME'));
                if (idx === undefined) continue; // cycle renamed/deleted since dropdown was set
                items.push(Object.assign(rowFor(b, readSeqItemSpec(b), { loop_duration: 60.0 }), { type: 'cycle', cycle_index: idx }));
            } else if (b.type === 'automouse_seq_trigger') {
                const condBlock = b.getInputTargetBlock('CONDITION');
                if (!condBlock || condBlock.type !== 'automouse_condition') continue; // nothing plugged in yet
                const condIndex = await ensureConditionForBlock(condBlock);
                const fixed = { type: 'trigger', condition_index: condIndex };
                if (b.getFieldValue('TARGET_TYPE') === 'cycle') {
                    const ci = nameToIndex.get(b.getFieldValue('TARGET_CYCLE'));
                    // 고른 사이클이 지워졌으면 '없음'이다(서버의 정리와 같다). 0으로 두면 첫 사이클을 대신 실행했다.
                    if (ci === undefined) fixed.target_type = 'none';
                    fixed.target_index = ci ?? 0;
                }
                items.push(Object.assign(rowFor(b, readSeqItemSpec(b)), fixed));
            }
        }
        await syncPost('settings/global_sequence', { sequence: items });

        await sendChanged('settings/global', seqBlock, {}, readLoopSpec(seqBlock));
    }

    async function runSync() {
        if (!workspace || syncing || !window.api) return;
        syncScheduled = false;
        syncing = true;
        syncRejected = null;
        try {
            // **저장하기 직전에, 그 사이 다른 곳에서 매크로가 바뀌지 않았는지 본다.** 블록을 고치면
            // 0.6초 뒤에 저장하는데, 그 사이 다른 파일을 열거나(스크립트 가져오기·녹화 저장·AI의
            // 수정도 같다) 하면 예전에는 **옛 캔버스를 새 매크로 위에 그대로 썼다** - 새로 연 파일의
            // 사이클이 이전 매크로의 사이클로 바뀌고, 그 스텝은 새 파일에 없는 액션을 가리켰다(실측).
            // 캔버스가 마지막으로 그린 뒤 엔진이 바뀌었으면 캔버스를 쓰지 않고 새 상태로 다시 그린다.
            // 그 사이 고친 값 하나는 버려지지만, 다른 매크로를 망가뜨리는 것보다 낫다.
            if (lastRenderedFingerprint !== null) {
                await window.api.getAppState();
                const latest = window.api.appState;
                if (latest && relevantStateFingerprint(latest) !== lastRenderedFingerprint) {
                    refreshPending = false;
                    renderFromState(latest);
                    return;         // finally가 syncing을 풀고 지문을 새로 기록한다
                }
            }
            const cycleBlocks = workspace.getTopBlocks(false).filter(b => b.type === 'automouse_cycle_start');
            const liveCycleBlockIds = new Set(cycleBlocks.map(b => b.id));

            // Delete cycles whose block was removed from the canvas, highest index
            // first, re-shifting the remaining cached indices so they stay correct.
            // Locked cycles live in lockedCycleMap (not blockCycleMap) so they can
            // never be deleted from here, but their indices must shift too.
            const deleteGone = async keepLast => {
              const toDelete = [];
              blockCycleMap.forEach((cycleIndex, blockId) => {
                if (!liveCycleBlockIds.has(blockId)) toDelete.push({ blockId, cycleIndex });
              });
              toDelete.sort((a, b) => b.cycleIndex - a.cycleIndex);
              for (const entry of toDelete) {
                if (keepLast && blockCycleMap.size + lockedCycleMap.size <= 1) return;
                const res = await syncPost('cycle/delete', { cycle_index: entry.cycleIndex });
                // 거절되면(하나뿐인 사이클 등) 연결을 남긴다 - 끊으면 되살린 블록이 사이클을 하나 더 만든다.
                if (!res || res.status === 'error') return;
                blockCycleMap.delete(entry.blockId);
                goneCycles.set(entry.blockId, res.cycle);
                blockCycleMap.forEach((idx, bid) => {
                    if (idx > entry.cycleIndex) blockCycleMap.set(bid, idx - 1);
                });
                lockedCycleMap.forEach((idx, bid) => {
                    if (idx > entry.cycleIndex) lockedCycleMap.set(bid, idx - 1);
                });
              }
            };
            await deleteGone(true);

            for (const cb of cycleBlocks) {
                await syncCycleBlock(cb);
            }
            await deleteGone(false);        // 마지막 하나였던 사이클은 새 사이클이 생긴 뒤에 지운다

            await syncSequenceBlock();
            for (const blockId of [...blockActionMap.keys(), ...blockConditionMap.keys()]) {
                const block = workspace.getBlockById(blockId);
                if (block) catchUp(block);
            }

            // 캔버스에서 사라진 블록은 **연결만 끊는다. 라이브러리의 액션은 지우지 않는다.**
            // 예전에는 여기서 action/delete를 불렀는데, 액션은 여러 사이클이 함께 쓰는 공유
            // 자원이라 블록 하나를 지우면 그 액션을 쓰던 **다른 사이클의 스텝까지 사라졌고**,
            // 같은 사이클에 같은 액션 블록이 둘이면 남은 블록이 없는 액션을 가리키게 됐다
            // (할 일 목록 3번 "화면 녹화 액션 자체가 사라짐"). 고급 모드에서 스텝을 빼는 것과
            // 같게, 이 사이클에서만 빠지고 액션은 라이브러리에 남는다 - 사이클의 스텝은 위
            // syncCycleBlock이 캔버스대로 이미 다시 썼다. 안 쓰는 액션은 라이브러리의
            // '미사용' 필터로 찾아 지운다.
            // 연결은 액션이 라이브러리에 있는 동안 기억한다 - 지운 블록을 Ctrl+Z로 되살리면 새 액션을 만들지 않고 그 액션에 다시 잇는다.
            const known = window.api.appState?.actions || {};
            for (const [blockId, actionId] of Array.from(blockActionMap)) {
                if (!workspace.getBlockById(blockId) && !known[actionId]) blockActionMap.delete(blockId);
            }
        } catch (e) {
            console.error('[OrnelBlocks] sync failed', e);
        } finally {
            syncing = false;
            if (syncRejected && syncRejected !== lastRejected) {
                window.api.showToast(formatLabel('저장하지 못한 블록이 있습니다. {0}', t(syncRejected)));
            }
            lastRejected = syncRejected;
            // Refreshing appState here (rather than waiting for the WebSocket broadcast) mirrors
            // the comment on getAppState() in main.js. Recording the resulting fingerprint as
            // "already reflected on canvas" is what lets show() safely skip re-rendering (and
            // thus preserve on-canvas block positions) the next time this workspace becomes
            // visible again - this sync is the workspace's OWN echo, not an external change.
            await window.api.getAppState();
            // A render got deferred while this sync was running (see refreshPending above) -
            // meaning server state moved beyond what THIS sync itself pushed (some concurrent,
            // out-of-band change). The canvas doesn't reflect that yet, so force a real render
            // instead of the normal fingerprint-gated one - there's no cheaper way to know
            // exactly what's missing, and this path is rare enough that the extra render is fine.
            if (refreshPending) {
                refreshPending = false;
                if (window.api.appState) renderFromState(window.api.appState);
            }
            if (window.api.appState) {
                lastRenderedFingerprint = relevantStateFingerprint(window.api.appState);
            }
        }
    }

    // ====================================================
    // Engine -> Block rendering (initial load only - see note in show())
    // ====================================================
    const ACTION_BLOCK_OF = {
        single: 'automouse_click', right: 'automouse_click', multi: 'automouse_multi_click', drag: 'automouse_drag',
        scroll_up: 'automouse_scroll', scroll_down: 'automouse_scroll', key_down: 'automouse_key'
    };
    function createActionBlockFromEngine(action) {
        const type = ACTION_BLOCK_OF[action.type];
        return type ? fillActionBlock(workspace.newBlock(type), action) : null;
    }

    function fillActionBlock(b, action) {
        const coords = action.coords || [];
        switch (action.type) {
            case 'single':
            case 'right':
                b.setFieldValue(action.type, 'BTN');
                b.setFieldValue(String((coords[0] || [0, 0])[0]), 'X');
                b.setFieldValue(String((coords[0] || [0, 0])[1]), 'Y');
                return b;
            case 'multi': {
                // Always emit an explicit "button:x,y" per point (even when every point shares
                // the same button) rather than only when they differ - simpler and guarantees
                // parse(generate(state)) reproduces the exact buttons array every time.
                const buttons = action.buttons || [];
                b.setFieldValue(coords.map((c, i) => `${buttons[i] || 'left'}:${c[0]},${c[1]}`).join(' '), 'COORDS');
                b.setFieldValue(buttons[0] || 'left', 'BTN');
                return b;
            }
            case 'drag':
                b.setFieldValue(String((coords[0] || [0, 0])[0]), 'SX');
                b.setFieldValue(String((coords[0] || [0, 0])[1]), 'SY');
                b.setFieldValue(String((coords[1] || [0, 0])[0]), 'EX');
                b.setFieldValue(String((coords[1] || [0, 0])[1]), 'EY');
                b.setFieldValue(String(action.drag_duration != null ? action.drag_duration : 0.5), 'DURATION');
                return b;
            case 'scroll_up':
            case 'scroll_down':
                b.setFieldValue(action.type, 'DIR');
                b.setFieldValue(String((coords[0] || [0, 0])[0]), 'X');
                b.setFieldValue(String((coords[0] || [0, 0])[1]), 'Y');
                b.setFieldValue(String(action.scroll_amount != null ? action.scroll_amount : 3), 'AMOUNT');
                b.setFieldValue(action.use_fixed_position === false ? 'FALSE' : 'TRUE', 'FIXED_POS');
                return b;
            case 'key_down': {
                b.setFieldValue(action.key || '', 'KEY');
                const mods = action.modifiers || [];
                b.setFieldValue(mods.includes('ctrl') ? 'TRUE' : 'FALSE', 'CTRL');
                b.setFieldValue(mods.includes('shift') ? 'TRUE' : 'FALSE', 'SHIFT');
                b.setFieldValue(mods.includes('alt') ? 'TRUE' : 'FALSE', 'ALT');
                return b;
            }
            default:
                return null;
        }
    }

    function createConditionBlockFromEngine(cond) {
        if (!cond) return null;
        return fillConditionBlock(workspace.newBlock('automouse_condition'), cond);
    }

    function fillConditionBlock(b, cond) {
        // imagesData_/textsData_ must be populated BEFORE updateShape_ runs, since updateShape_
        // decides single-capture-UI vs compact-summary-UI based on their current length - setting
        // them after would build the wrong shape for a 2+-element condition coming from a
        // just-edited-in-advanced-mode round trip.
        if (cond.cond_type === 'image') b.imagesData_ = window.api.getConditionImages(cond).slice();
        else if (cond.cond_type === 'text') b.textsData_ = window.api.getConditionTexts(cond).slice();
        b.updateShape_(cond.cond_type); // creates the right fields before we set them below
        b.setFieldValue(cond.cond_type, 'COND_TYPE');
        b.setFieldValue(cond.trigger_mode || 'always', 'TRIGGER_MODE');
        if (cond.cond_type === 'image') {
            if (b.imagesData_[0]) {
                b.imageDataUrl_ = 'data:image/png;base64,' + b.imagesData_[0];
                const field = b.getField('IMAGE_PREVIEW'); // only exists in the <2-element shape
                if (field) field.setValue(b.imageDataUrl_);
            }
            b.setFieldValue(String(cond.threshold != null ? cond.threshold : 0.8), 'THRESHOLD');
            if (b.getField('MATCH_MODE')) b.setFieldValue(cond.match_mode === 'all' ? 'all' : 'any', 'MATCH_MODE');
        } else if (cond.cond_type === 'text') {
            if (b.getField('TEXT_TARGET')) b.setFieldValue(b.textsData_[0] || '', 'TEXT_TARGET');
            if (b.getField('MATCH_MODE')) b.setFieldValue(cond.match_mode === 'all' ? 'all' : 'any', 'MATCH_MODE');
        } else if (cond.cond_type === 'variable') {
            b.setFieldValue(cond.var_name || '', 'VAR_NAME');
            b.setFieldValue(cond.var_operator || '==', 'VAR_OP');
            b.setFieldValue(String(cond.var_value != null ? cond.var_value : 0), 'VAR_VALUE');
        } else if (cond.cond_type === 'time') {
            const timeMode = cond.time_mode || 'once';
            b.setFieldValue(timeMode, 'TIME_MODE');
            b.updateTimeShape_(timeMode); // creates TIME_DATE only for "once" before setting it
            b.setFieldValue(cond.scheduled_time || '00:00:00', 'TIME_CLOCK');
            b.setFieldValue(cond.sync_url || '', 'TIME_SYNC_URL');
            if (timeMode === 'once') b.setFieldValue(cond.scheduled_date || '', 'TIME_DATE');
        }
        return b;
    }

    // 블록의 변수 비교 드롭다운이 고를 수 있는 것(automouse_condition의 VAR_OP). 여기 없는 비교(!=, 포함, 비어 있음)를 블록으로
    // 그리면 드롭다운이 그 값을 받지 못해 '같다'로 보였다가 그대로 저장됐다 - 그런 조건은 블록 모드에서 잠근다.
    const BLOCK_VAR_OPS = ['==', '>=', '<=', '>', '<'];

    function isConditionSupported(cond) {
        if (!cond) return false;
        if (cond.search_regions && cond.search_regions.length > 0) return false;
        if (cond.cond_type === 'variable' && !BLOCK_VAR_OPS.includes(cond.var_operator || '==')) return false;
        return ['image', 'text', 'variable', 'time'].includes(cond.cond_type);
    }

    // automouse_trigger's "sequence" mode (지정된 액션 실행) only has a single action-picker
    // field, mirroring advanced mode's own trigger-sequence-action <select> - so it can only
    // represent the exact one-item shape that UI produces. An empty array is fine (no target
    // picked yet); anything with more than one task, a non-"action" target, or a repeat other
    // than the default count/1 came from somewhere block mode can't edit and must stay locked.
    function isSimpleSequenceTasks(tasks) {
        if (!tasks || tasks.length === 0) return true;
        if (tasks.length > 1) return false;
        const t = tasks[0];
        return t.target_type === 'action' && (t.loop_mode || 'count') === 'count' && (t.loop_val ?? 1) === 1;
    }

    // A "multi" action is only representable by automouse_multi_click's coordinate-list if
    // every point's button is drawn from the family COORDS can express per-point via its
    // "button:x,y" prefix (left/right/scroll_up/scroll_down, #22 D - mixed buttons are fine now,
    // each point just carries its own prefix) - the block still has no per-point key/drag-path
    // field, and no per-point interval field either (existing intervals are preserved untouched
    // on sync since block mode edits an existing action rather than recreating it, but can't be
    // authored/edited here). Without this check a multi-click with real per-point key/path
    // overrides would silently render (and, if the user then edited its coordinate count,
    // silently corrupt) as if it were a trivial click list.
    const SIMPLE_MULTI_BUTTONS = ['left', 'right', 'scroll_up', 'scroll_down'];
    function isSimpleMultiClick(action) {
        if (action.type !== 'multi') return true;
        const buttons = action.buttons || [];
        const keys = action.keys || [];
        const paths = action.paths || [];
        const buttonOk = buttons.every(btn => SIMPLE_MULTI_BUTTONS.includes(btn || 'left'));
        return buttonOk && keys.every(k => !k) && paths.every(p => !p);
    }

    // Block mode's wait/trigger-timeout fields are always seconds (no unit selector) -
    // a fixed/random interval or trigger timeout configured in ms/min/hour would be
    // silently misread as seconds if rendered, so those must stay locked too.
    function isSecondsUnit(unit) {
        return (unit || 's') === 's';
    }

    function isStepSupported(step, actionsPool, conditionsPool) {
        if (step.type === 'trigger_end' || step.type === 'record_group_start' || step.type === 'record_group_end') {
            return true; // pure structural markers, zero execution effect - always safe
        }
        if (step.type === 'trigger') {
            const afterTrigger = step.after_trigger || 'resume';
            if (!TRIGGER_AFTER_SUPPORTED.includes(afterTrigger)) return false;
            if (afterTrigger === 'variable_edit'
                    && !['=', '+', '-', '*', '/', '%', 'expr'].includes(step.var_edit_operator || '=')) return false;
            if (afterTrigger === 'sequence' && !isSimpleSequenceTasks(step.sequence_tasks)) return false;
            // 블록이 그릴 수 없는 칸이 있으면 이 사이클을 블록으로 고치지 않는다(저장하면 사라진다) - 🔀 한 번만 확인하는
            // 조건 분기, '실행한 뒤 이 사이클 빠져나가기·정지', '아니면 → 액션 실행'(2026-11-08).
            if (step.check_once) return false;
            if (afterTrigger === 'sequence' && (step.after_sequence || 'resume') !== 'resume') return false;
            const notDetected = step.not_detected_action || 'skip';
            if (!TRIGGER_NOT_DETECTED_SUPPORTED.includes(notDetected)) return false;
            return isConditionSupported(conditionsPool[step.cond_index]);
        }
        if (step.type === 'variable_edit') {
            return ['=', '+', '-', '*', '/', '%', 'expr'].includes(step.var_edit_operator || '=');
        }
        // A per-step repeat is representable via the automouse_step_repeat sibling block
        // (once/count/duration - #22 C).
        if (!['once', 'count', 'duration'].includes(step.loop_mode || 'once')) return false;
        const mode = step.interval_mode || 'fixed';
        if (!['fixed', 'random', 'sequence'].includes(mode)) return false;
        // sequence mode's seq_start/seq_step are always interpreted against interval_unit at
        // execution time (macro_core.py's _calculate_action_wait_time), and block mode's own
        // sequence UI always writes 's' for it (see readWaitBlockSpec) - an existing step using
        // any other unit here must stay locked, or re-syncing would silently normalize it and
        // change what the numbers mean. fixed/random both have their own unit fields now, so no
        // such restriction is needed for them.
        if (mode === 'sequence' && !isSecondsUnit(step.interval_unit)) return false;
        const action = actionsPool[step.action_id];
        if (!action || !SUPPORTED_ENGINE_TYPES.includes(action.type)) return false;
        return isSimpleMultiClick(action);
    }

    // Recursively rebuilds a connected chain of blocks for steps[startIndex,
    // endIndexExclusive). A "trigger" step recurses into its own body up to its
    // matching "trigger_end" marker (depth-counted in case of future nesting).
    function buildBlockChain(steps, startIndex, endIndexExclusive, actionsPool, conditionsPool) {
        let firstBlock = null, lastBlock = null;
        let i = startIndex;
        while (i < endIndexExclusive) {
            const step = steps[i];
            let newBlock = null;
            let skipWaitFold = false;

            if (step.type === 'trigger') {
                let depth = 1;
                let j = i + 1;
                while (j < endIndexExclusive && depth > 0) {
                    if (steps[j].type === 'trigger') depth++;
                    else if (steps[j].type === 'trigger_end') depth--;
                    if (depth > 0) j++;
                }
                // 짝이 없는 트리거는 **몸통이 없는 것**으로 본다.
                // 엔진에게 trigger는 "조건이 될 때까지 기다리는 관문" 하나일 뿐이고
                // 뒤따르는 스텝은 형제다(_execute_trigger_block). 그런데 짝을 못 찾으면
                // j가 끝까지 가서 **뒤의 모든 스텝이 트리거 안에 들어간 것처럼** 그려졌다.
                // 예전 서버가 trigger만 넣고 trigger_end를 안 넣었으므로, 그때 만든
                // 매크로들이 그대로 남아 있다 - 새로 만드는 쪽만 고치면 그것들은 계속 틀린다.
                if (depth > 0) j = i;

                newBlock = workspace.newBlock('automouse_trigger');
                newBlock.updateShape_(step.after_trigger || 'resume');
                newBlock.setFieldValue(step.after_trigger || 'resume', 'AFTER');
                newBlock.setFieldValue(String(step.timeout || 0), 'TIMEOUT');
                newBlock.setFieldValue(step.timeout_unit || 's', 'TIMEOUT_UNIT');
                newBlock.setFieldValue(step.not_detected_action || 'skip', 'NOT_DETECTED');
                if (step.after_trigger === 'variable_edit') {
                    newBlock.setFieldValue(step.var_edit_name || '', 'VAR_EDIT_NAME');
                    newBlock.setFieldValue(step.var_edit_operator || '=', 'VAR_EDIT_OP');
                    newBlock.setFieldValue(
                        step.var_edit_operator === 'expr'
                            ? (step.var_edit_expression || '')
                            : String(step.var_edit_value != null ? step.var_edit_value : 0),
                        'VAR_EDIT_VALUE');
                } else if (step.after_trigger === 'change_order') {
                    newBlock.setFieldValue(step.new_order || '1', 'NEW_ORDER');
                    newBlock.setFieldValue(step.change_order_loop_mode || 'infinite', 'CHANGE_ORDER_MODE');
                    newBlock.setFieldValue(String(step.change_order_loop_val != null ? step.change_order_loop_val : 1), 'CHANGE_ORDER_VAL');
                } else if (step.after_trigger === 'sequence') {
                    const task = (step.sequence_tasks || [])[0];
                    if (task && task.target_id) newBlock.setFieldValue(task.target_id, 'SEQ_TARGET_ACTION');
                }
                newBlock.initSvg();
                newBlock.render();

                const condBlock = createConditionBlockFromEngine(conditionsPool[step.cond_index]);
                if (condBlock) {
                    condBlock.initSvg();
                    condBlock.render();
                    newBlock.getInput('CONDITION').connection.connect(condBlock.outputConnection);
                    blockConditionMap.set(condBlock.id, step.cond_index);
                }

                const inner = buildBlockChain(steps, i + 1, j, actionsPool, conditionsPool);
                if (inner.firstBlock) {
                    newBlock.getInput('DO').connection.connect(inner.firstBlock.previousConnection);
                }
                rowSource.set(newBlock.id, { orig: step, end: steps[j]?.type === 'trigger_end' ? steps[j] : null });
                i = j + 1; // skip past the matching trigger_end
                skipWaitFold = true;
            } else if (step.type === 'record_group_start') {
                let depth = 1;
                let j = i + 1;
                while (j < endIndexExclusive && depth > 0) {
                    if (steps[j].type === 'record_group_start') depth++;
                    else if (steps[j].type === 'record_group_end') depth--;
                    if (depth > 0) j++;
                }
                newBlock = workspace.newBlock('automouse_record_group');
                newBlock.setFieldValue(step.label || '화면 녹화 분할', 'LABEL');
                newBlock.initSvg();
                newBlock.render();

                const inner = buildBlockChain(steps, i + 1, j, actionsPool, conditionsPool);
                if (inner.firstBlock) {
                    newBlock.getInput('DO').connection.connect(inner.firstBlock.previousConnection);
                }
                rowSource.set(newBlock.id, { orig: step, end: steps[j] });
                i = j + 1; // skip past the matching record_group_end
                skipWaitFold = true;
            } else if (step.type === 'variable_edit') {
                if (step.var_edit_operator === 'expr') {
                    newBlock = workspace.newBlock('automouse_var_expression');
                } else {
                    newBlock = workspace.newBlock(step.var_edit_operator === '=' ? 'automouse_var_set' : 'automouse_var_change');
                }
                newBlock.setFieldValue(step.var_edit_name || '', 'NAME');
                if (step.var_edit_operator === 'expr') {
                    newBlock.setFieldValue(step.var_edit_expression || '0', 'EXPRESSION');
                } else {
                    if (newBlock.getField('OP')) newBlock.setFieldValue(step.var_edit_operator || '+', 'OP');
                    newBlock.setFieldValue(String(step.var_edit_value != null ? step.var_edit_value : 0), 'VALUE');
                }
                newBlock.initSvg();
                newBlock.render();
                i++;
                skipWaitFold = true;
            } else {
                const action = actionsPool[step.action_id];
                newBlock = action ? createActionBlockFromEngine(action) : null;
                if (newBlock) {
                    newBlock.initSvg();
                    newBlock.render();
                    blockActionMap.set(newBlock.id, action.id);
                }
                i++;
            }

            if (!newBlock) continue;
            if (!rowSource.has(newBlock.id)) rowSource.set(newBlock.id, { orig: step });
            // 꺼둔 스텝은 캔버스에서도 꺼진 채로 복원한다. 이게 없으면 "블록 비활성화 →
            // 고급 모드 갔다 오기"에서 블록이 멀쩡히 켜진 모습으로 되살아나, 화면과 실제
            // 실행 여부가 어긋난다(엔진은 enabled:false라 여전히 건너뛴다).
            if (step.enabled === false) setBlockEnabled(newBlock, false);
            if (lastBlock) {
                lastBlock.nextConnection.connect(newBlock.previousConnection);
            }
            if (!firstBlock) firstBlock = newBlock;
            lastBlock = newBlock;

            if (!skipWaitFold) {
                if (step.loop_mode === 'duration') {
                    const repeatBlock = workspace.newBlock('automouse_step_repeat');
                    repeatBlock.updateShape_('duration');
                    repeatBlock.setFieldValue('duration', 'REPEAT_MODE');
                    repeatBlock.setFieldValue(String(step.loop_duration != null ? step.loop_duration : 10), 'DURATION');
                    repeatBlock.setFieldValue(step.loop_duration_unit || 's', 'DURATION_UNIT');
                    repeatBlock.initSvg();
                    repeatBlock.render();
                    lastBlock.nextConnection.connect(repeatBlock.previousConnection);
                    lastBlock = repeatBlock;
                } else if (step.loop_mode === 'count' && (step.loop_count || 1) !== 1) {
                    const repeatBlock = workspace.newBlock('automouse_step_repeat');
                    repeatBlock.setFieldValue(String(step.loop_count || 1), 'COUNT');
                    repeatBlock.initSvg();
                    repeatBlock.render();
                    lastBlock.nextConnection.connect(repeatBlock.previousConnection);
                    lastBlock = repeatBlock;
                }
                const waitMode = step.interval_mode || 'fixed';
                const isRandom = waitMode === 'random';
                const isSequence = waitMode === 'sequence';
                const interval = step.interval || 0;
                if (interval > 0 || isRandom || isSequence) {
                    const waitBlock = workspace.newBlock('automouse_wait');
                    waitBlock.updateShape_(waitMode);
                    waitBlock.setFieldValue(waitMode, 'MODE');
                    if (isRandom) {
                        waitBlock.setFieldValue(String(step.interval_min != null ? step.interval_min : 0.5), 'MIN');
                        waitBlock.setFieldValue(step.interval_min_unit || 's', 'MIN_UNIT');
                        waitBlock.setFieldValue(String(step.interval_max != null ? step.interval_max : 2.0), 'MAX');
                        waitBlock.setFieldValue(step.interval_max_unit || 's', 'MAX_UNIT');
                    } else if (isSequence) {
                        const seqType = step.sequence_type || 'arithmetic';
                        waitBlock.setFieldValue(seqType, 'SEQ_TYPE');
                        waitBlock.updateSeqShape_(seqType);
                        if (seqType === 'custom') {
                            waitBlock.setFieldValue(step.seq_custom || '', 'SEQ_CUSTOM');
                        } else {
                            waitBlock.setFieldValue(String(step.seq_start != null ? step.seq_start : 1), 'SEQ_START');
                            waitBlock.setFieldValue(String(step.seq_step != null ? step.seq_step : 0.5), 'SEQ_STEP');
                        }
                    } else {
                        waitBlock.setFieldValue(String(interval), 'SECONDS');
                        waitBlock.setFieldValue(step.interval_unit || 's', 'UNIT');
                    }
                    waitBlock.initSvg();
                    waitBlock.render();
                    lastBlock.nextConnection.connect(waitBlock.previousConnection);
                    lastBlock = waitBlock;
                }
            }
        }
        return { firstBlock, lastBlock };
    }

    // A global_sequence "trigger" item (#22 F item 21) is representable by automouse_seq_trigger
    // only within the reduced after_trigger/not_detected_action set advanced mode's own
    // trigger-setup-modal offers for this item type (narrower than automouse_trigger's
    // cycle-internal 9/7 - see SEQ_TRIGGER_*_OPTIONS), and the same single-action "sequence"
    // shape automouse_trigger's SEQ_TARGET_ROW already requires (isSimpleSequenceTasks).
    // target_type/target_index/action_id is a new axis cycle-internal triggers don't have.
    function isSeqTriggerSupported(item, conditionsPool) {
        const after = item.after_trigger || 'resume';
        if (!SEQ_TRIGGER_AFTER_SUPPORTED.includes(after)) return false;
        if (after === 'variable_edit'
                && !['=', '+', '-', '*', '/', '%', 'expr'].includes(item.var_edit_operator || '=')) return false;
        const isBg = !!item.is_background;
        if (!isBg) {
            const notDetected = item.not_detected_action || 'skip';
            if (!SEQ_TRIGGER_NOT_DETECTED_SUPPORTED.includes(notDetected)) return false;
            if ((after === 'sequence' || notDetected === 'sequence') && !isSimpleSequenceTasks(item.sequence_tasks)) return false;
        } else if (after === 'sequence' && !isSimpleSequenceTasks(item.sequence_tasks)) {
            return false;
        }
        if (!['none', 'cycle', 'action'].includes(item.target_type || 'none')) return false;
        if (!['always', 'appear', 'disappear'].includes(item.trigger_mode || 'always')) return false;
        return isConditionSupported(conditionsPool[item.condition_index]);
    }

    function isSequenceSupported(state) {
        const gs = state.global_settings || {};
        const conditionsPool = state.conditions || [];
        // 실행 순서 블록은 사이클을 이름으로 고른다. 이름이 겹치면 다른 사이클로 바뀌어 저장된다.
        const names = (state.cycles || []).map((c, i) => c.name || `사이클 ${i + 1}`);
        if (new Set(names).size !== names.length) return false;
        // "시간 지정"(duration) is now representable (#22 F) - only "무한/횟수/시간" are real
        // options anyway, so no further restriction needed on gs.loop_mode itself.
        return (state.global_sequence || []).every(item => {
            if (item.type === 'trigger') return isSeqTriggerSupported(item, conditionsPool);
            if (item.type !== 'cycle') return false;
            // automouse_seq_cycle's WAIT is a single fixed number+unit (#22 F) - a random gap
            // between sequence items has no block-mode field at all.
            if ((item.interval_mode || 'fixed') !== 'fixed') return false;
            // REPEAT is a plain count (#22 F) - a "시간 지정" repeat for one sequence item has
            // no block-mode field either.
            if (!['once', 'count'].includes(item.loop_mode || 'once')) return false;
            if (item.var_edit_name) return false;
            return true;
        });
    }

    function createLockedBlock(label, kind, cycleIndex) {
        const b = workspace.newBlock('automouse_locked');
        b.setFieldValue(label, 'LABEL');
        b.lockedKind_ = kind;
        b.initSvg();
        b.render();
        if (kind === 'cycle') lockedCycleMap.set(b.id, cycleIndex);
        return b;
    }

    // Right-click shortcut on a locked cycle block (see automouse_locked's customContextMenu) -
    // same engine call as the 🧩 button in advanced mode's 사이클 관리 tab, just reachable
    // without leaving block mode. Re-renders the canvas afterward directly (bypassing show()'s
    // fingerprint check, which only runs when the tab becomes visible) since this change happens
    // while block mode is already the active view.
    async function splitRecordingFromBlockMode(cycleIndex, stepIndex) {
        if (!window.api) return;
        const state = window.api.appState;
        const step = state?.cycles?.[cycleIndex]?.actions?.[stepIndex];
        const actionId = typeof step === 'string' ? step : step?.action_id;
        if (window.api._recSplitBlockedByDraft(actionId)) return;
        const data = await window.api.post('action/split_recording', { cycle_index: cycleIndex, step_index: stepIndex,
            action_id: actionId, opened_seq: state?.opened_seq });
        if (!data || data.status !== 'split') {
            window.api.notify(data && data.message ? data.message : t('알 수 없는 오류'), t('분할 실패'));
            return;
        }
        await window.api.getAppState();
        if (window.api.appState) {
            renderFromState(window.api.appState);
        }
        await window.api._notifySplitDropped(data);
    }

    function renderFromState(state) {
        if (!workspace || !state) return;
        // 그리는 일은 사용자의 편집이 아니다. Blockly는 신호를 모아 두었다가 다 그린 뒤에 보내서, 여기서 막지 않으면 블록 모드를
        // 열기만 해도 저장이 돌아 매크로가 '수정됨'이 되고, 작업 공간의 Ctrl+Z가 그린 블록을 하나씩 지웠다.
        Blockly.Events.disable();
        try {
            workspace.clear();
            blockCycleMap.clear();
            blockActionMap.clear();
            blockConditionMap.clear();
            rowSource.clear();
            sentFields.clear();
            seenFields.clear();
            goneCycles.clear();
            cycleNames.clear();
            lockedCycleMap.clear();

            const cycles = state.cycles || [];
            const actionsPool = state.actions || {};
            const conditionsPool = state.conditions || [];
            let yCursor = 20;

            // ---- 실행 순서 (global sequence) block, always at the top ----
            if (isSequenceSupported(state)) {
                const seqBlock = workspace.newBlock('automouse_sequence');
                const gs = state.global_settings || {};
                const seqMode = ['count', 'duration'].includes(gs.loop_mode) ? gs.loop_mode : 'infinite';
                seqBlock.updateShape_(seqMode); // creates COUNT/DURATION field before setting it
                seqBlock.setFieldValue(seqMode, 'MODE');
                if (seqMode === 'count') {
                    seqBlock.setFieldValue(String(gs.loop_count || 1), 'COUNT');
                } else if (seqMode === 'duration') {
                    seqBlock.setFieldValue(String(gs.loop_duration != null ? gs.loop_duration : 60), 'DURATION');
                    seqBlock.setFieldValue(gs.loop_duration_unit || 's', 'DURATION_UNIT');
                }
                seqBlock.initSvg();
                seqBlock.render();
                seqBlock.moveBy(20, yCursor);

                let lastItem = null;
                (state.global_sequence || []).forEach(item => {
                    let itemBlock;
                    if (item.type === 'trigger') {
                        itemBlock = workspace.newBlock('automouse_seq_trigger');
                        itemBlock.setFieldValue(item.trigger_mode || 'always', 'MODE');
                        itemBlock.setFieldValue(item.is_background ? 'TRUE' : 'FALSE', 'IS_BG');
                        itemBlock.setFieldValue(item.target_type || 'none', 'TARGET_TYPE');
                        itemBlock.setFieldValue(item.after_trigger || 'resume', 'AFTER');
                        itemBlock.updateShape_(); // creates TARGET_*/VAR_EDIT/CHANGE_ORDER/TIMEOUT rows above
                        if (!item.is_background) {
                            itemBlock.setFieldValue(String(item.timeout || 0), 'TIMEOUT');
                            itemBlock.setFieldValue(item.timeout_unit || 's', 'TIMEOUT_UNIT');
                            // NOT_DETECTED's own validator (updateSeqTargetRow_) reacts to this and
                            // creates SEQ_TARGET_ROW itself if needed - no further updateShape_()
                            // call here (that would tear down and re-default TIMEOUT_ROW again).
                            itemBlock.setFieldValue(item.not_detected_action || 'skip', 'NOT_DETECTED');
                        }
                        const targetType = item.target_type || 'none';
                        if (targetType === 'cycle') {
                            const tc = cycles[item.target_index];
                            if (itemBlock.getField('TARGET_CYCLE')) {
                                itemBlock.setFieldValue(tc ? (tc.name || `사이클 ${item.target_index + 1}`) : '', 'TARGET_CYCLE');
                            }
                        } else if (targetType === 'action' && item.action_id && itemBlock.getField('TARGET_ACTION')) {
                            itemBlock.setFieldValue(item.action_id, 'TARGET_ACTION');
                        }
                        if (item.after_trigger === 'variable_edit') {
                            itemBlock.setFieldValue(item.var_edit_name || '', 'VAR_EDIT_NAME');
                            itemBlock.setFieldValue(item.var_edit_operator || '=', 'VAR_EDIT_OP');
                            itemBlock.setFieldValue(
                                item.var_edit_operator === 'expr'
                                    ? (item.var_edit_expression || '')
                                    : String(item.var_edit_value != null ? item.var_edit_value : 0),
                                'VAR_EDIT_VALUE');
                        } else if (item.after_trigger === 'change_order') {
                            itemBlock.setFieldValue(item.new_order || '1', 'NEW_ORDER');
                            itemBlock.setFieldValue(item.change_order_loop_mode || 'infinite', 'CHANGE_ORDER_MODE');
                            itemBlock.setFieldValue(String(item.change_order_loop_val != null ? item.change_order_loop_val : 1), 'CHANGE_ORDER_VAL');
                        }
                        if (itemBlock.getField('SEQ_TARGET_ACTION')) {
                            const task = (item.sequence_tasks || [])[0];
                            if (task && task.target_id) itemBlock.setFieldValue(task.target_id, 'SEQ_TARGET_ACTION');
                        }
                        itemBlock.initSvg();
                        itemBlock.render();

                        const condBlock = createConditionBlockFromEngine(conditionsPool[item.condition_index]);
                        if (condBlock) {
                            condBlock.initSvg();
                            condBlock.render();
                            itemBlock.getInput('CONDITION').connection.connect(condBlock.outputConnection);
                            blockConditionMap.set(condBlock.id, item.condition_index);
                        }
                    } else {
                        const cyc = cycles[item.cycle_index];
                        if (!cyc) return;
                        itemBlock = workspace.newBlock('automouse_seq_cycle');
                        itemBlock.setFieldValue(cyc.name || `사이클 ${item.cycle_index + 1}`, 'CYCLE_NAME');
                        itemBlock.setFieldValue(String((item.loop_mode === 'count' && item.loop_count) || 1), 'REPEAT');
                        itemBlock.setFieldValue(String(item.interval || 0), 'WAIT');
                        itemBlock.setFieldValue(item.interval_unit || 's', 'WAIT_UNIT');
                        itemBlock.initSvg();
                        itemBlock.render();
                    }
                    rowSource.set(itemBlock.id, { orig: item });
                    if (lastItem) {
                        lastItem.nextConnection.connect(itemBlock.previousConnection);
                    } else {
                        seqBlock.getInput('ITEMS').connection.connect(itemBlock.previousConnection);
                    }
                    lastItem = itemBlock;
                });
                yCursor += 120 + (state.global_sequence || []).length * 40;
            } else {
                const locked = createLockedBlock(t('실행 순서 (전체 실행 관리)'), 'sequence');
                locked.moveBy(20, yCursor);
                yCursor += 120;
            }

            // ---- Cycles ----
            cycles.forEach((cycle, cycleIndex) => {
                const steps = (cycle.actions || []).filter(s => typeof s !== 'string');
                // automouse_repeat (count or duration, #22 C) only ever renders as a wrapper
                // around a non-empty body (see steps.length > 0 below, matching how count mode
                // already behaved) - a count/duration cycle with zero steps would render as a
                // bare unwrapped cycle-start indistinguishable from "once", and the next
                // unrelated runSync() would then read "no repeat block" and silently push
                // loop_mode: 'once' back to the engine, discarding the real repeat setting
                // (found and confirmed live while auditing #22 - not a hypothetical).
                // 🔁 목록마다 반복(for_each)은 블록으로 표현할 방법이 없다. 그런데 그냥
                // 두면 아래 검사를 통과해 **평범한 사이클처럼 그려지고**, 다음 runSync가
                // "반복 블록이 없네"라고 읽어 loop_mode: 'once'를 되밀어 넣는다 - 사용자는
                // 블록 모드를 열어보기만 했는데 목록 반복이 사라진다. 바로 위 count/duration
                // 주석이 말하는 것과 똑같은 사고다. 잠가서 데이터를 지킨다.
                // 사용자 지정 순서(order=)는 줄 번호라, 블록을 빼고 옮기면 서버가 그 사이클만 거절한다 - 캔버스와 저장된 것이 달라지고
                // 다른 사이클로 옮긴 블록은 양쪽에 남았다(2027-01-02).
                const ordered = !!String(cycle.action_order_str || '').trim();
                const supported = cycle.loop_mode !== 'for_each' && !ordered
                    && steps.length === (cycle.actions || []).length    // 글자 하나로 적힌 옛 행은 블록으로 그리지 않아 저장하면 사라진다
                    && (cycle.loop_mode !== 'count' && cycle.loop_mode !== 'duration' || steps.length > 0)
                    && steps.every(s => isStepSupported(s, actionsPool, conditionsPool));
                if (!supported) {
                    const locked = createLockedBlock(formatLabel('사이클: {0}', cycle.name || cycleIndex + 1), 'cycle', cycleIndex);
                    if (ordered) {
                        locked.setFieldValue(t('사용자 지정 순서(order=) 사용 중 — 클릭하여 고급 모드에서 수정'), 'WHY');
                        locked.setTooltip(t('이 사이클은 사용자 지정 순서(order=)로 실행되므로 블록 모드에서 수정할 수 없습니다. 액션 설정은 고급 모드에서, 순서는 스크립트 모드에서 수정하세요.'));
                    }
                    locked.moveBy(20, yCursor);
                    yCursor += 120;
                    return;
                }

                const cycleBlock = workspace.newBlock('automouse_cycle_start');
                cycleBlock.setFieldValue(cycle.name || `사이클 ${cycleIndex + 1}`, 'NAME');
                cycleBlock.initSvg();
                cycleBlock.render();
                cycleBlock.moveBy(20, yCursor);
                blockCycleMap.set(cycleBlock.id, cycleIndex);
                cycleNames.set(cycleBlock.id, cycle.name || `사이클 ${cycleIndex + 1}`);

                let parentConnection = cycleBlock.getInput('BODY').connection;
                if (cycle.loop_mode === 'duration' && steps.length > 0) {
                    const wrapperBlock = workspace.newBlock('automouse_repeat');
                    wrapperBlock.updateShape_('duration');
                    wrapperBlock.setFieldValue('duration', 'REPEAT_MODE');
                    wrapperBlock.setFieldValue(String(cycle.loop_duration != null ? cycle.loop_duration : 60), 'DURATION');
                    wrapperBlock.setFieldValue(cycle.loop_duration_unit || 's', 'DURATION_UNIT');
                    wrapperBlock.initSvg();
                    wrapperBlock.render();
                    parentConnection.connect(wrapperBlock.previousConnection);
                    parentConnection = wrapperBlock.getInput('DO').connection;
                } else if (cycle.loop_mode === 'count' && steps.length > 0) {
                    const wrapperBlock = workspace.newBlock('automouse_repeat');
                    wrapperBlock.setFieldValue(String(cycle.loop_count || 1), 'COUNT');
                    wrapperBlock.initSvg();
                    wrapperBlock.render();
                    parentConnection.connect(wrapperBlock.previousConnection);
                    parentConnection = wrapperBlock.getInput('DO').connection;
                }

                const chain = buildBlockChain(steps, 0, steps.length, actionsPool, conditionsPool);
                if (chain.firstBlock) {
                    parentConnection.connect(chain.firstBlock.previousConnection);
                }

                yCursor += 260;
            });
            for (const b of workspace.getAllBlocks(false)) {
                const source = rowSource.get(b.id);
                if (source) source.base = b.type.startsWith('automouse_seq_') ? readSeqItemSpec(b) : readRowSpec(b);
                const spec = b.type === 'automouse_condition' ? readConditionBlockSpec(b)
                    : b.type === 'automouse_cycle_start' ? readCycleSpec(b)
                    : b.type === 'automouse_sequence' ? readLoopSpec(b) : readActionBlockSpec(b);
                if (!spec) continue;
                sentFields.set(linkKey(b), spec);
                seenFields.set(b.id, spec);
            }
        } finally {
            Blockly.Events.enable();
            workspace.clearUndo();      // 지운 블록을 가리키는 옛 기록
            lastRenderedFingerprint = relevantStateFingerprint(state);
        }
    }

    // ====================================================
    // Lifecycle
    // ====================================================
    function init() {
        if (initialized) return;
        if (typeof Blockly === 'undefined') {
            console.error('[OrnelBlocks] Blockly did not load - check network/CDN.');
            return;
        }
        // Blockly owns these menu, warning, zoom, and accessibility messages.
        for (const key of [
            'ADD_COMMENT', 'CLEAN_UP', 'COLLAPSE_ALL', 'COLLAPSE_BLOCK', 'COLLAPSED_WARNINGS_WARNING',
            'DELETE_ALL_BLOCKS', 'DELETE_BLOCK', 'DELETE_X_BLOCKS', 'DISABLE_BLOCK', 'DUPLICATE_BLOCK',
            'ENABLE_BLOCK', 'EXPAND_ALL', 'EXPAND_BLOCK', 'HELP', 'REDO', 'REMOVE_COMMENT', 'UNDO',
            'ZOOM_IN', 'ZOOM_OUT', 'RESET_ZOOM', 'ARIA_LABEL_TRASH_EMPTY', 'ARIA_TYPE_FIELD_DROPDOWN',
            'BLOCK_LABEL_BEGIN_STACK', 'BLOCK_LABEL_COLLAPSED', 'BLOCK_LABEL_DISABLED', 'BLOCK_LABEL_HAS_INPUT',
            'BLOCK_LABEL_HAS_INPUTS', 'BLOCK_LABEL_TOOLBOX_CATEGORY', 'FIELD_LABEL_EDIT_PREFIX',
            'WORKSPACE_CONTENTS_BLOCKS_MANY', 'WORKSPACE_CONTENTS_BLOCKS_ONE', 'WORKSPACE_CONTENTS_BLOCKS_ZERO',
            'WORKSPACE_CONTENTS_COMMENTS_MANY', 'WORKSPACE_CONTENTS_COMMENTS_ONE',
            'WORKSPACE_LABEL_1_STACK', 'WORKSPACE_LABEL_MANY_STACKS', 'WORKSPACE_LABEL_PLAIN'
        ]) {
            if (Blockly.Msg[key]) Blockly.Msg[key] = t(Blockly.Msg[key]);
        }
        defineBlocks();
        registerOrnelRenderer();
        workspace = Blockly.inject('block-workspace-container', {
            renderer: 'ornel',
            toolbox: toolboxXml(),
            trashcan: true,
            zoom: { controls: true, wheel: true, startScale: 1.0 },
            grid: { spacing: 20, length: 3, colour: '#e0e0e0', snap: true }
        });
        // A field editor's <input> (e.g. a long COORDS/LABEL value) lives inside this container's
        // own .injectionDiv, not floating at document body - so this listener only ever sees drags
        // that originate from block-mode's own editable fields. Without it, click-dragging over
        // already-selected text inside the field triggers the browser's native "drag this text
        // snippet elsewhere" behavior (moves/copies the selection to the drop point) instead of
        // just adjusting the text selection, which is disorienting when editing a long value.
        document.getElementById('block-workspace-container').addEventListener('dragstart', (e) => {
            if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) {
                e.preventDefault();
            }
        });
        // async인 이유: 잠긴 블록을 눌렀을 때 확인 모달(Promise)을 await한다. 그 분기를 타지
        // 않으면 첫 await에 도달하지 않으므로 나머지 로직은 예전처럼 같은 틱에서 동기 실행된다.
        workspace.addChangeListener(async (event) => {
            // Clicking a locked placeholder offers the jump to advanced mode.
            // (CLICK is a UI event, so this must run before the isUiEvent gate.)
            if (event.type === Blockly.Events.CLICK && event.targetType === 'block' && event.blockId) {
                const clicked = workspace.getBlockById(event.blockId);
                const lockedRoot = clicked && clicked.getRootBlock();
                if (lockedRoot && lockedRoot.type === 'automouse_locked') {
                    if (await window.api.confirmDialog(t('이 항목은 고급 설정을 사용하고 있어 블록 모드에서는 수정할 수 없습니다.') + '\n' +
                            t('고급 모드로 이동할까요? (데이터는 그대로 보존됩니다)'),
                            { title: t('고급 모드로 이동'), okText: t('이동') })) {
                        window.api.setUiMode('advanced');
                    }
                    return;
                }
            }
            // Deleting the block currently linked to the coordinate overlay would otherwise
            // leave the overlay window and mouse hook running with nothing to write into.
            if (event.type === Blockly.Events.BLOCK_DELETE && event.blockId === activeCoordOverlay?.blockId) {
                stopCoordOverlay();
            }
            if (event.isUiEvent) return;
            scheduleSync();
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') stopCoordOverlay();
        });
        initialized = true;
    }

    // Only the fields renderFromState actually reads - deliberately excludes UI-churn fields
    // (can_undo, state/running-status, action_count, ...) that change on nearly every websocket
    // heartbeat but have no bearing on what the canvas should show.
    function relevantStateFingerprint(state) {
        return JSON.stringify({
            actions: state.actions, cycles: state.cycles, conditions: state.conditions,
            global_sequence: state.global_sequence, global_settings: state.global_settings
        });
    }

    // Blockly can't compute correct SVG dimensions while its container is
    // display:none, so callers must call show() every time the block tab
    // becomes visible (not just once on first init).
    // Re-rendering from state is skipped when nothing relevant has changed since the last render
    // (tracked via lastRenderedFingerprint) - purely to avoid resetting on-canvas block positions
    // and fighting with in-progress edits every time the user merely tabs away and back (the
    // engine has no notion of on-canvas position at all, so any render uses fixed layout
    // coordinates). But it DOES re-render whenever the engine state actually changed from
    // somewhere other than this workspace's own sync - e.g. a screen recording added to a cycle,
    // a script import, a file load, or an advanced-mode edit - which a plain "only ever once per
    // session" flag would otherwise miss forever after the first visit (a real reported bug: the
    // canvas would keep showing whatever the cycle looked like on first opening block mode, even
    // after later changes made entirely outside block mode). runSync() updates
    // lastRenderedFingerprint itself right after pushing local edits, so the echo of the
    // workspace's own sync is correctly treated as "already reflected," not as an external change.
    let lastRenderedFingerprint = null;
    // 블록 모양: 기본(thrasos) 그대로 두고 한 군데만 바꾼 렌더러.
    //
    // 감싸는 블록(실행 순서·사이클 시작·반복·조건이 감지되면)의 **안쪽 맨 아래 블록**은 아래로
    // 연결 돌기가 튀어나오는데, thrasos는 감싸는 블록의 아래 칸 윗변을 평평하게 그려서 그 돌기가
    // 아래 칸 위로 삐죽 튀어나와 보였다. 여기서는 그 자리에 **돌기 모양의 홈**을 파서 맞물리게
    // 그린다(zelos 렌더러가 같은 자리에 하는 것과 같은 모양). 크기·색·나머지 모양은 그대로다.
    function registerOrnelRenderer() {
        if (registerOrnelRenderer.done) return;
        registerOrnelRenderer.done = true;
        const svgPaths = Blockly.utils.svgPaths;

        function lastChildHasTab(input) {
            let block = input.connectedBlock;
            if (!block) return false;
            while (block.getNextBlock()) block = block.getNextBlock();
            return !!block.nextConnection;
        }

        class OrnelDrawer extends Blockly.blockRendering.Drawer {
            drawStatementInput_(row) {
                const input = row.getLastInput();
                if (!input) return;
                const corners = this.constants_.INSIDE_CORNERS;
                const x = input.xPos + input.notchOffset + input.shape.width;
                const innerTopLeftCorner = input.shape.pathRight
                    + svgPaths.lineOnAxis('h', -(input.notchOffset - corners.width)) + corners.pathTop;
                const innerHeight = row.height - 2 * corners.height;
                const socket = lastChildHasTab(input)
                    ? svgPaths.lineOnAxis('h', input.notchOffset - corners.width) + input.shape.pathLeft
                    : '';
                this.outlinePath_ += svgPaths.lineOnAxis('H', x) + innerTopLeftCorner
                    + svgPaths.lineOnAxis('v', innerHeight) + corners.pathBottom + socket
                    + svgPaths.lineOnAxis('H', row.xPos + row.width);
                this.positionStatementInputConnection_(row);
            }
        }

        class OrnelRenderer extends Blockly.thrasos.Renderer {
            makeDrawer_(block, info) { return new OrnelDrawer(block, info); }
        }

        try {
            Blockly.blockRendering.register('ornel', OrnelRenderer);
        } catch (e) {
            // 이미 등록돼 있으면(같은 페이지에서 다시 불린 경우) 그대로 쓴다.
        }
    }

    function show() {
        init();
        requestAnimationFrame(() => {
            if (workspace) Blockly.svgResize(workspace);
        });
        maybeRenderFromState();
    }

    // Re-renders from the latest engine state if (and only if) it actually differs from what's
    // on canvas - shared by show() (tab-visibility change) and the websocket state_update handler
    // (main.js, so the canvas stays live while block mode is the active UI mode - see #3/#4 in
    // 프로젝트_방향성.md).
    //
    // The fingerprint check MUST come first, before the syncing/syncScheduled deferral. state_update
    // arrives on nearly every websocket heartbeat (see relevantStateFingerprint above), so if we
    // deferred *unconditionally* while a sync is scheduled/running, an ordinary same-state heartbeat
    // landing inside the 600ms sync debounce would set refreshPending, and runSync's finally would
    // then force an unconditional workspace.clear()+rebuild for no real reason. That rebuild wipes
    // any on-canvas-only state the engine doesn't know about yet: a block just dropped from the
    // toolbox but not yet connected into a cycle body (vanishes ~1s after being placed), a locked
    // block being dragged (snaps back to its layout position), or a block with its context menu open
    // (menu closes). None of those change the fingerprint, so returning early here leaves them
    // untouched. Only a genuine external change (script import, file load, screen recording,
    // advanced-mode edit, another client) moves the fingerprint - and only then do we defer (if a
    // sync is mid-flight and disposing blocks now would be unsafe) or render.
    function maybeRenderFromState() {
        if (!window.api || !window.api.appState) return;
        const fp = relevantStateFingerprint(window.api.appState);
        if (fp === lastRenderedFingerprint) return;
        if (syncing || syncScheduled) { refreshPending = true; return; }
        renderFromState(window.api.appState);
    }

    function hide() {
        // Workspace stays alive in the background, but a coordinate-overlay session
        // shouldn't outlive leaving block mode entirely.
        stopCoordOverlay();
    }

    /** 작업 공간의 실행 취소·다시 실행. 되돌릴 것이 없으면 false. */
    function undo(redo = false) {
        if (!(redo ? workspace?.getRedoStack() : workspace?.getUndoStack())?.length) return false;
        workspace.undo(redo);
        return true;
    }

    window.OrnelBlocks = {
        init, show, hide, undo,
        getWorkspace: () => workspace, // debugging/testing use
        forceSync: startSync,          // debugging/testing use; also usable as a manual "지금 저장" trigger
        flush,                         // main.js가 고급 편집 창을 열기 전에 기다린다
        stopCoordOverlay,
        applyCoordFromOverlay          // called by main.js's websocket handler on point_dragged/point_drag_end
    };
})();
