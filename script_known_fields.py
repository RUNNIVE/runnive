# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이 버전의 Ornel이 **아는** 매크로 데이터 칸 이름 (Script v2의 `keep` 판단용).

`keep`은 "이 버전이 모르는 칸"만 받아, 해석하지 않고 그대로 붙여 둔다. 아는 칸을 `keep`에
넣으면 실행에 쓰이는지 모른 채 끼어드는 셈이라 거부해야 하는데, 그러려면 아는 칸의 목록이 있어야 한다.

엔진(macro_core)·해석기(script_format)·서버·간단 모드·화면 코드가 읽고 쓰는 키 이름에서 모았다.
넉넉하게 잡은 목록이다 - 데이터 칸이 아닌 이름이 섞여 있어도 판정이 보수적으로 될 뿐이다.
엔진이 새 칸을 읽기 시작했는데 여기 없으면 tests/test_script_v2_reader.py가 알려 준다.
"""

KNOWN_FIELDS = frozenset("""
_commit_in_progress _display_target _duration_started_monotonic _engine_checkpoint_id
_rehearsal_question_seq _stop_in_progress _stop_reason _view_delivered action action_count
action_id action_ids action_index action_name action_order action_order_str action_type after_loop_wait
action_types actions active active_run actual_backend actual_browser after after_seq check_once
after_sequence after_trigger agent agent_authoring agent_checkpoint_id agent_checkpoints
agent_choices agent_decision agent_decisions agent_executors agent_fixed agent_output agent_photo_window photo_window photo_process must_exist check_file agent_prompt agent_run agent_run_stopped remote_exclude
ai_intervention_recommended ai_task allow_edits alert aliases align align_enabled align_height align_width align_x
align_y all already_delivered altgraph amount any app app_browser_keep_cookies
app_browser_links_here app_browser_mode app_browser_prewarm append apply approvals approved_at
apps area args arithmetic arrowdown arrowleft arrowright arrowup as asset_id at attached_to
attention_required authorization available available_checkpoints available_signals
awaiting_approval backend background background_watch_names barcode base64 before best
block_sync_origin boolean bot_token bound bracket break_cycle browser browser_path
browser_targets btn button buttons by can_redo can_undo cancel cancelled capabilities capslock
capture capture_key_up capture_mouse_move capture_region capture_regions capture_value carried
case_sensitive category cdp change_order change_order_loop_mode change_order_loop_val changed
channel chat_id checkpoint checkpoint_id choices class_name click click_button click_image
click_mode click_text client_id client_point client_rect clipboard close_window closed cmd code
command commands compatible completed completed_unverified cond cond_index cond_type condition
condition_count condition_image condition_index condition_name condition_orphan condition_text
condition_time condition_type condition_variable conditions conflict connection contains content
content_hash contextmenu continue control control_error converted_count coord coord_space coords
copy count countdown countdown_sec countdown_seconds created_at credential credentials ctrl
curr_action_name curr_action_progress current current_cycle current_cycle_idx
current_fingerprint custom cycle cycle_count cycle_index cycle_name cycle_names cycle_order
cycle_orphan cycle_sequence_index cycle_total cycles cycles_to_run cycles_using_window_binding
daily data data_dir date deduplicated default del delete description desktop dest detail details
detected dir dirty disabled disabled_retries disappear discord display_png display_size double do down
down_button down_time drag drag_duration drag_end dropped dry_run duration duration_ms
duration_seconds durations during dynamic_inputs each editor_active elapsed_seconds embedded
empty enable_background_input enable_remote_notify enable_schedule enable_signal
enable_variables enable_window_binding enabled encoding encrypted end end_x end_y engine
engine_ready entries entry enum error errors esc escape eval event_count events example
exception execution_position execution_status exists exit_code_var expect expected_fingerprint
expr expression extract extract_all failed failure failure_id failure_message failures fallback
file file_op file_ops filename fill filter find find_click fingerprint finished finished_at
fixed fixed_coordinate_steps focus folder format_revision ime_hangul caps_lock capture_scale capture_look ocr_layout csv_header per_pc_variables click_snaps verify_clicks verify_on_error snap_scale snap app_versions for_each for_each_index_var for_each_item_var
for_each_var forced_fields foreground format found from full full_path gap_after geometric
global global_cycle_order global_cycles global_loop_count global_loop_duration
global_loop_duration_unit global_loop_mode global_monitors global_run_count global_sequence
global_settings global_start_time goto group group_count guide h hangulmode hanjamode height hex
hide_first_run_guide hide_overlay hint human hwnd id image image_b64 image_base64 image_targets
images imported include_screenshot index infinite initial initial_text input_mode input_schema
input_variables inputs integer interval interval_expr_unit interval_expression interval_max
interval_max_unit interval_min interval_min_unit interval_mode interval_type interval_unit
interval_units intervals into irreversible is_background is_dirty is_down is_paused is_recording is_running
is_temp keep key key_down key_tap key_up keys keywords kill kind korean_ready label last_detail
last_message last_observation_id last_result last_stop_point later_scopes launch launch_paths
left length limit line list list_kind literal live local logs loop_count loop_duration
loop_duration_unit loop_mode loop_val loop_val_unit loops lower macro macro_fingerprint
macro_name macros managed map marker match match_mode max maximize memo message meta metadata
method metrics middle middle_click mime_type min minimize mkdir mode modifiers move multi n name
name_pattern nd_after_sequence nd_sequence_tasks new_order next_action_name next_run_at none
not_detected_action not_found not_found_action nothing notify now number numlock observation_id
ocr ocr_cache_hits ocr_cache_misses ocr_calls ocr_targets off ok on_error on_fail on_multiple
on_no_match on_timeout once onclick onfail op open_url opened operator order order_loop origin
original_image original_size orphan orphans os outcome output_errors output_schema output_var
output_variables outputs overwrite owner package pagedown pageup params paren passed paste patch
path paths pattern paused_since paused_total pending pending_record_count perceptual_hash
permanent pid pixel playback_speed png point points poll poll_interval poll_interval_unit
poll_seconds port powershell prev_action_name preview preview_steps printscreen process
process_ctl process_name progress prompt proposal_id provider push qr quality question quick r
radius random raw raw_action read read_only reason reasons recent_count recent_files
recipe_count recipe_id recipes record record_capture_key_up record_capture_mouse_move
record_countdown_sec record_group_end record_group_start record_starting recorded_event_count
recording recording_elapsed_sec recording_paused recording_start_cancelled recoverable recovery
recovery_recipe_id recursive replace_all ref region rehearsal rehearsal_browser rehearsal_browser_mode
rehearsal_condition rehearsal_web_in_app rehearse relative relays reloaded remote
remote_alert_on_trigger removed removed_from_pool removed_triggers repeat repeat_duration
repeat_duration_unit repeat_interval repeat_interval_max repeat_interval_max_unit
repeat_interval_min repeat_interval_min_unit repeat_interval_mode repeat_interval_unit
repeat_mode repeat_seq_custom repeat_seq_start repeat_seq_step repeat_sequence_type replace
replace_with report required restart restore restore_hint result results resume retry
retry_attempts retry_cond_index retry_enabled retry_expect retry_max retry_on_fail retry_timeout
retry_timeout_unit rgb right right_click role rule run run_command run_count run_id
run_initiator runnable running s safety same_browser save scale scan scan_interval
scheduled_date scheduled_time schedules schema_version scope screen screen_captures screen_error
screen_region screen_text screenshot script scroll scroll_amount scroll_down scroll_up
scrolllock search_regions search_window seconds section selector separator seq_custom seq_start seq_step
sequence sequence_index sequence_item_index sequence_step_count sequence_tasks sequence_type
server servers session_id session_interactive set_variable settext settings
shared_with_other_cycles shell show_block_mode show_script_mode shown signal signal_expect
signal_name signal_names signal_status signature simple_mode simulated single size skip
skip_run_options_prompt skipped slice sound source source_text spacebar splice split stall_watch
start start_time started started_at state state_revision status status_label step step_count
step_index step_mode step_paused steps stop stop_after_action stop_after_cycle
stop_on_user_input stop_requested stopped stopped_run str style substring succeeded success
success_conditions summary sync sync_url syntax t tab target target_id target_index target_kind
target_name target_role target_type target_value tasks telegram text text_edit text_match text_target texts
threshold time time_mode timeout timeout_minutes timeout_seconds timeout_unit timestamp title
title_pattern total trigger trigger_end trigger_mode trigger_sequence_indices triggers trim type
unchanged undo_scopes unit up updated_at upper url url_filter use_antiban use_fixed_position
use_regex used_by uses_agent_decisions uses_fixed_coordinates uses_retries uses_shell
uses_variables valid validation value values var var_edit_expression var_edit_name
var_edit_operator var_edit_text var_edit_value var_expr var_name var_op var_operator var_val
var_value variable variable_edit variable_initial variable_name variable_names variables
verification verification_failed verification_required verified version versions w wait
wait_after wait_exit wait_for wait_for_image wait_for_text wait_title wait_window warning warnings watch webhook_url
webview_window weekdays what when where why width win win32 window window_binding window_ctl window_error
window_title windows with word workflow workflow_fingerprint workflow_id workflows working_dir
write x y
takeover_pause wait_download newest keyboard_layout yield_to_others agent_quota_wait quota_wait
ui_element element_role element_name element_id click_element set_element_value element_steps
""".split())
KNOWN_FIELDS = KNOWN_FIELDS | {"click_snap_slots", "recorded_key_input"}
