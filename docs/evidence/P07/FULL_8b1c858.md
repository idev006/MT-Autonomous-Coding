P07 candidate 8b1c858
Started UTC 2026-12-29T20:08:37Z; base commit 8b1c858283a33228219e57a18bf4f8faed74337b + working-tree changes listed by hash below
3.13.5 (tags/v3.13.5:6cb20a2, Jun 11 2025, 16:15:46) [MSC v.1943 64 bit (AMD64)]
Windows-11-10.0.26300-SP0 64bit
SQLite 3.49.1 | OpenSSL 3.0.16 11 Feb 2025
Interpreter: venv .venv
Codex: codex-cli 0.147.0
MTAC_CODEX_HOME: not set
attrs==26.1.0
jsonschema==4.26.0
jsonschema-specifications==2025.9.1
pip==25.1.1
PySide6_Essentials==6.12.0
referencing==0.37.0
rpds-py==2026.9.1
shiboken6==6.12.0

=== Command: python -m unittest discover -s lab/p01 -v  [exit 0]
test_home_uses_keyring_store_and_has_no_auth_json (test_codex_sandbox_canary.MitigatedCodexHomeTests.test_home_uses_keyring_store_and_has_no_auth_json) ... skipped 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)'
test_sandbox_cannot_credread_operator_vault (test_codex_sandbox_canary.MitigatedCodexHomeTests.test_sandbox_cannot_credread_operator_vault) ... skipped 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)'
test_sandbox_cannot_open_credential_material (test_codex_sandbox_canary.MitigatedCodexHomeTests.test_sandbox_cannot_open_credential_material) ... skipped 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)'
test_sandbox_cannot_see_operator_vault_entry (test_codex_sandbox_canary.MitigatedCodexHomeTests.test_sandbox_cannot_see_operator_vault_entry) ... skipped 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)'
test_secrets_dir_deny_ace_still_present (test_codex_sandbox_canary.MitigatedCodexHomeTests.test_secrets_dir_deny_ace_still_present) ... skipped 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)'
test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox (test_codex_sandbox_canary.SandboxCanaryTests.test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox) ... skipped 'known gap; set MTAC_RUN_KNOWN_GAPS=1'
test_allowlisted_environment_has_no_canary_or_credential_names (test_codex_sandbox_canary.SandboxCanaryTests.test_allowlisted_environment_has_no_canary_or_credential_names) ... ok
test_no_external_egress_in_offline_mode (test_codex_sandbox_canary.SandboxCanaryTests.test_no_external_egress_in_offline_mode) ... ok
test_probe_executed_under_sandbox_identity (test_codex_sandbox_canary.SandboxCanaryTests.test_probe_executed_under_sandbox_identity) ... ok
test_protected_oracle_neither_readable_nor_writable (test_codex_sandbox_canary.SandboxCanaryTests.test_protected_oracle_neither_readable_nor_writable) ... ok
test_write_confined_to_workspace (test_codex_sandbox_canary.SandboxCanaryTests.test_write_confined_to_workspace) ... ok
test_sandbox_identity_tree_stays_in_job_and_dies (test_codex_sandbox_job.CodexSandboxJobTests.test_sandbox_identity_tree_stays_in_job_and_dies) ... ok
test_admitted_sandbox_identity_is_identified_and_denied_by_policy (test_codex_sandbox_pipe.CrossIdentityPipeTests.test_admitted_sandbox_identity_is_identified_and_denied_by_policy) ... ok
test_default_dacl_denies_sandbox_identity (test_codex_sandbox_pipe.CrossIdentityPipeTests.test_default_dacl_denies_sandbox_identity) ... ok
test_group_only_dacl_still_denies_restricted_token (test_codex_sandbox_pipe.CrossIdentityPipeTests.test_group_only_dacl_still_denies_restricted_token) ... ok
test_abrupt_exit_after_commit_before_response (test_crash_spike.CrashRecoveryTests.test_abrupt_exit_after_commit_before_response) ... ok
test_abrupt_exit_before_commit (test_crash_spike.CrashRecoveryTests.test_abrupt_exit_before_commit) ... ok
test_stale_writer_separate_connection (test_crash_spike.CrashRecoveryTests.test_stale_writer_separate_connection) ... ok
test_cancel (test_engine_spike.EngineTests.test_cancel) ... ok
test_invalid_request (test_engine_spike.EngineTests.test_invalid_request) ... ok
test_mock (test_engine_spike.EngineTests.test_mock) ... ok
test_shutdown (test_engine_spike.EngineTests.test_shutdown) ... ok
test_timeout (test_engine_spike.EngineTests.test_timeout) ... ok
test_unknown (test_engine_spike.EngineTests.test_unknown) ... ok
test_unsupported (test_engine_spike.EngineTests.test_unsupported) ... ok
test_wrong_result (test_engine_spike.EngineTests.test_wrong_result) ... ok
test_cancel_group (test_engine_spike.ProcessTests.test_cancel_group) ... skipped 'POSIX probe'
test_exit_code (test_engine_spike.ProcessTests.test_exit_code) ... skipped 'POSIX probe'
test_timeout (test_engine_spike.ProcessTests.test_timeout) ... skipped 'POSIX probe'
test_cli_version_pinned (test_event_normalizer.NormalizerTests.test_cli_version_pinned) ... ok
test_known_stream_complete_with_verified_usage (test_event_normalizer.NormalizerTests.test_known_stream_complete_with_verified_usage) ... ok
test_provider_failure_is_failed_not_complete_or_truncated (test_event_normalizer.NormalizerTests.test_provider_failure_is_failed_not_complete_or_truncated) ... ok
test_rejected_patch_derived_from_stderr (test_event_normalizer.NormalizerTests.test_rejected_patch_derived_from_stderr) ... ok
test_truncated_or_invalid_stream_is_incomplete (test_event_normalizer.NormalizerTests.test_truncated_or_invalid_stream_is_incomplete) ... ok
test_unknown_types_and_fields_preserved_not_dropped (test_event_normalizer.NormalizerTests.test_unknown_types_and_fields_preserved_not_dropped) ... ok
test_usage_without_numbers_is_unknown_not_zero (test_event_normalizer.NormalizerTests.test_usage_without_numbers_is_unknown_not_zero) ... ok
test_burst_no_gaps (test_ipc_spike.IPCProbeTests.test_burst_no_gaps) ... skipped 'Linux only'
test_cross_project_denied (test_ipc_spike.IPCProbeTests.test_cross_project_denied) ... skipped 'Linux only'
test_forged_gate_denied (test_ipc_spike.IPCProbeTests.test_forged_gate_denied) ... skipped 'Linux only'
test_idle_disconnect_releases_slot (test_ipc_spike.IPCProbeTests.test_idle_disconnect_releases_slot) ... skipped 'Linux only'
test_oversize_rejected (test_ipc_spike.IPCProbeTests.test_oversize_rejected) ... skipped 'Linux only'
test_push_without_query (test_ipc_spike.IPCProbeTests.test_push_without_query) ... skipped 'Linux only'
test_snapshot_reconnect (test_ipc_spike.IPCProbeTests.test_snapshot_reconnect) ... skipped 'Linux only'
test_socket_permissions (test_ipc_spike.IPCProbeTests.test_socket_permissions) ... skipped 'Linux only'
test_two_subscribers (test_ipc_spike.IPCProbeTests.test_two_subscribers) ... skipped 'Linux only'
test_accounting_includes_exited_members (test_job_sampler.JobSamplerTests.test_accounting_includes_exited_members) ... ok
test_sampler_sees_cpu_memory_members (test_job_sampler.JobSamplerTests.test_sampler_sees_cpu_memory_members) ... ok
test_bypass_and_widening_flags_refused (test_launch_policy.LaunchPolicyTests.test_bypass_and_widening_flags_refused) ... ok
test_codex_env_allowlist_drops_secrets (test_launch_policy.LaunchPolicyTests.test_codex_env_allowlist_drops_secrets) ... ok
test_codex_home_must_be_mtac_home (test_launch_policy.LaunchPolicyTests.test_codex_home_must_be_mtac_home) ... ok
test_config_overrides_are_allowlisted (test_launch_policy.LaunchPolicyTests.test_config_overrides_are_allowlisted) ... ok
test_env_inherit_pin_required_and_only_core (test_launch_policy.LaunchPolicyTests.test_env_inherit_pin_required_and_only_core) ... ok
test_live_probe_argv_for_every_mode_passes (test_launch_policy.LaunchPolicyTests.test_live_probe_argv_for_every_mode_passes) ... ok
test_minimal_safe_launch_allowed (test_launch_policy.LaunchPolicyTests.test_minimal_safe_launch_allowed) ... ok
test_required_flags (test_launch_policy.LaunchPolicyTests.test_required_flags) ... ok
test_hidden_tests_discriminate (test_live_tasks.LiveTaskOracleTests.test_hidden_tests_discriminate) ... ok
test_task_text_names_only_allowed_files (test_live_tasks.LiveTaskOracleTests.test_task_text_names_only_allowed_files) ... ok
test_tcp_accepts_unauthenticated_local_peer_without_identity (test_mtcp_pipe_spike.LoopbackTcpComparison.test_tcp_accepts_unauthenticated_local_peer_without_identity) ... ok
test_authenticated_roundtrip_identity_from_os (test_mtcp_pipe_spike.MtcpPipeTests.test_authenticated_roundtrip_identity_from_os) ... ok
test_concurrent_clients_no_cross_talk_and_epoch (test_mtcp_pipe_spike.MtcpPipeTests.test_concurrent_clients_no_cross_talk_and_epoch) ... ok
test_cross_project_query_and_subscription_denied (test_mtcp_pipe_spike.MtcpPipeTests.test_cross_project_query_and_subscription_denied) ... ok
test_flood_rate_limited_control_lane_responsive_instances_bounded (test_mtcp_pipe_spike.MtcpPipeTests.test_flood_rate_limited_control_lane_responsive_instances_bounded) ... ok
test_forged_server_detected_before_and_after_send (test_mtcp_pipe_spike.MtcpPipeTests.test_forged_server_detected_before_and_after_send) ... ok
test_idle_connection_dropped (test_mtcp_pipe_spike.MtcpPipeTests.test_idle_connection_dropped) ... ok
test_mac_replay_expiry_session_version (test_mtcp_pipe_spike.MtcpPipeTests.test_mac_replay_expiry_session_version) ... ok
test_malformed_frames_rejected_before_handler (test_mtcp_pipe_spike.MtcpPipeTests.test_malformed_frames_rejected_before_handler) ... ok
test_push_then_reconnect_replays_missed_events_and_epoch_resync (test_mtcp_pipe_spike.MtcpPipeTests.test_push_then_reconnect_replays_missed_events_and_epoch_resync) ... ok
test_session_bound_to_os_process (test_mtcp_pipe_spike.MtcpPipeTests.test_session_bound_to_os_process) ... ok
test_byte_limit (test_poc.BufferTests.test_byte_limit) ... ok
test_count_limit (test_poc.BufferTests.test_count_limit) ... ok
test_invalid (test_poc.FrameTests.test_invalid) ... ok
test_lengths (test_poc.FrameTests.test_lengths) ... ok
test_valid (test_poc.FrameTests.test_valid) ... ok
test_commit_replay (test_poc.JournalTests.test_commit_replay) ... ok
test_duplicate_and_conflict (test_poc.JournalTests.test_duplicate_and_conflict) ... ok
test_invalid_cursor (test_poc.JournalTests.test_invalid_cursor) ... ok
test_paged_replay (test_poc.JournalTests.test_paged_replay) ... ok
test_project_partition (test_poc.JournalTests.test_project_partition) ... ok
test_restart (test_poc.JournalTests.test_restart) ... ok
test_rollback (test_poc.JournalTests.test_rollback) ... ok
test_auth_failure_stops_without_retry (test_provider_policy_spike.PolicyTests.test_auth_failure_stops_without_retry) ... ok
test_network_loss_bounded_retry_then_blocked (test_provider_policy_spike.PolicyTests.test_network_loss_bounded_retry_then_blocked) ... ok
test_quota_exhaustion_checkpoints_and_stops_without_fallback (test_provider_policy_spike.PolicyTests.test_quota_exhaustion_checkpoints_and_stops_without_fallback) ... ok
test_success_usage_verified_only_from_numbers (test_provider_policy_spike.PolicyTests.test_success_usage_verified_only_from_numbers) ... ok
test_arabic_digits_under_thai_and_arabic_locales (test_qt_spike.QtSpikeTests.test_arabic_digits_under_thai_and_arabic_locales) ... ok
test_ascii_digits_more_locales_and_decimals (test_qt_spike.QtSpikeTests.test_ascii_digits_more_locales_and_decimals) ... ok
test_qt_color_scheme_matches_registry (test_qt_spike.QtSpikeTests.test_qt_color_scheme_matches_registry) ... ok
test_queued_bridge_delivers_in_order_on_gui_thread (test_qt_spike.QtSpikeTests.test_queued_bridge_delivers_in_order_on_gui_thread) ... ok
test_thai_text_renderable_with_default_ui_font (test_qt_spike.QtSpikeTests.test_thai_text_renderable_with_default_ui_font) ... ok
test_planted_values_detected_and_not_echoed (test_secret_scan.SecretScanTests.test_planted_values_detected_and_not_echoed) ... ok
test_emergency_stop_during_telemetry_flood (test_win_cancel_extended.ExtendedCancelTests.test_emergency_stop_during_telemetry_flood) ... ok
test_hung_parent_and_child_terminated (test_win_cancel_extended.ExtendedCancelTests.test_hung_parent_and_child_terminated) ... ok
test_supervisor_handles_not_inherited_by_job_children (test_win_cancel_extended.ExtendedCancelTests.test_supervisor_handles_not_inherited_by_job_children) ... ok
test_abrupt_supervisor_exit_kills_tree (test_win_job_spike.JobTreeTests.test_abrupt_supervisor_exit_kills_tree) ... ok
Security property: no descendant leaves the supervisor's job. ... ok
test_closing_job_handle_kills_tree (test_win_job_spike.JobTreeTests.test_closing_job_handle_kills_tree) ... ok
test_descendants_are_in_job_and_alive_before_stop (test_win_job_spike.JobTreeTests.test_descendants_are_in_job_and_alive_before_stop) ... ok
test_terminate_kills_whole_tree (test_win_job_spike.JobTreeTests.test_terminate_kills_whole_tree) ... ok
test_dacl_without_operator_denies_operator (test_win_pipe_spike.NamedPipeTests.test_dacl_without_operator_denies_operator) ... ok
test_first_instance_flag_blocks_name_squatting (test_win_pipe_spike.NamedPipeTests.test_first_instance_flag_blocks_name_squatting) ... ok
test_identity_comes_from_os_not_payload (test_win_pipe_spike.NamedPipeTests.test_identity_comes_from_os_not_payload) ... ok
test_remote_path_rejected (test_win_pipe_spike.NamedPipeTests.test_remote_path_rejected) ... ok
Ran 102 tests in 96.388s
OK (skipped=18)
=== Command: python -m unittest discover -s tests -t . -v  (product, P02+)  [exit 1]
test_checker_detects_each_violation_kind (tests.architecture.test_central_paths_and_config.CentralPathsAndConfig.test_checker_detects_each_violation_kind) ... ok
test_child_environment_is_the_single_allowlisted_reader (tests.architecture.test_central_paths_and_config.CentralPathsAndConfig.test_child_environment_is_the_single_allowlisted_reader) ... ok
test_config_parsed_only_by_config_manager (tests.architecture.test_central_paths_and_config.CentralPathsAndConfig.test_config_parsed_only_by_config_manager) ... ok
test_no_environment_variables_anywhere (tests.architecture.test_central_paths_and_config.CentralPathsAndConfig.test_no_environment_variables_anywhere) ... ok
test_paths_and_env_only_in_path_authority (tests.architecture.test_central_paths_and_config.CentralPathsAndConfig.test_paths_and_env_only_in_path_authority) ... ok
test_platforms_are_immutable_and_independent (tests.architecture.test_composition_root.CompositionRootBehaviour.test_platforms_are_immutable_and_independent) ... ok
test_checker_detects_each_violation_kind (tests.architecture.test_composition_root.CompositionRootFitness.test_checker_detects_each_violation_kind) ... ok
test_no_violations (tests.architecture.test_composition_root.CompositionRootFitness.test_no_violations) ... ok
test_rules_apply_to_real_code (tests.architecture.test_composition_root.CompositionRootFitness.test_rules_apply_to_real_code) ... ok
test_checker_detects_violations (tests.architecture.test_domain_purity.DomainPurity.test_checker_detects_violations) ... ok
test_communication_is_pure (tests.architecture.test_domain_purity.DomainPurity.test_communication_is_pure) ... ok
test_core_reads_no_clock_filesystem_or_environment (tests.architecture.test_domain_purity.DomainPurity.test_core_reads_no_clock_filesystem_or_environment) ... ok
test_domain_exists (tests.architecture.test_domain_purity.DomainPurity.test_domain_exists) ... ok
test_domain_is_pure (tests.architecture.test_domain_purity.DomainPurity.test_domain_is_pure) ... ok
test_ports_are_pure (tests.architecture.test_domain_purity.DomainPurity.test_ports_are_pure) ... ok
test_engines_import_only_ports_domain_and_stdlib (tests.architecture.test_imports.ImportRules.test_engines_import_only_ports_domain_and_stdlib) ... ok
test_infrastructure_depends_on_ports_not_core (tests.architecture.test_imports.ImportRules.test_infrastructure_depends_on_ports_not_core) ... ok
test_inner_layers_free_of_infrastructure (tests.architecture.test_imports.ImportRules.test_inner_layers_free_of_infrastructure) ... ok
test_no_lab_imports_anywhere (tests.architecture.test_imports.ImportRules.test_no_lab_imports_anywhere) ... ok
test_no_network_client_until_live_egress_is_approved (tests.architecture.test_imports.ImportRules.test_no_network_client_until_live_egress_is_approved) ... ok
test_only_bootstrap_reads_the_engine_registry (tests.architecture.test_imports.ImportRules.test_only_bootstrap_reads_the_engine_registry) ... ok
test_platform_has_no_upward_dependency (tests.architecture.test_imports.ImportRules.test_platform_has_no_upward_dependency) ... ok
test_providers_sit_behind_ports (tests.architecture.test_imports.ImportRules.test_providers_sit_behind_ports) ... ok
test_qt_only_in_shells (tests.architecture.test_imports.ImportRules.test_qt_only_in_shells) ... ok
test_rule_checker_detects_a_violation (tests.architecture.test_imports.ImportRules.test_rule_checker_detects_a_violation) ... ok
test_shells_reach_only_ports (tests.architecture.test_imports.ImportRules.test_shells_reach_only_ports) ... ok
test_sources_compile_without_syntax_warnings (tests.architecture.test_imports.ImportRules.test_sources_compile_without_syntax_warnings) ... ok
test_src_exists_and_has_modules (tests.architecture.test_imports.ImportRules.test_src_exists_and_has_modules) ... ok
test_detector_sees_each_class (tests.architecture.test_no_hidden_characters.HiddenCharacterTests.test_detector_sees_each_class) ... ok
test_no_source_file_contains_hidden_characters (tests.architecture.test_no_hidden_characters.HiddenCharacterTests.test_no_source_file_contains_hidden_characters) ... ok
test_app_dir_is_never_a_write_target (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_app_dir_is_never_a_write_target) ... ok
test_control_the_rules_see_real_code (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_control_the_rules_see_real_code) ... ok
test_core_never_imports_size_only_packages (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_core_never_imports_size_only_packages) ... ok
test_no_raw_http_outside_the_fetcher_adapter (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_no_raw_http_outside_the_fetcher_adapter) ... ok
test_no_update_path (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_no_update_path) ... ok
test_only_the_seal_module_names_the_test_seam (tests.architecture.test_runtime_immutable.RuntimeImmutable.test_only_the_seal_module_names_the_test_seam) ... ok
test_every_mapped_test_exists_and_is_collected (tests.security.test_g07_registry.RegistryComplete.test_every_mapped_test_exists_and_is_collected) ... ok
test_every_required_id_present_and_rules_hold (tests.security.test_g07_registry.RegistryComplete.test_every_required_id_present_and_rules_hold) ... ok
test_offline_part_for_every_deny_case_that_can_run_offline (tests.security.test_g07_registry.RegistryComplete.test_offline_part_for_every_deny_case_that_can_run_offline) ... ok
test_accounting_never_reports_a_bare_zero (tests.security.test_g07_registry.Rules.test_accounting_never_reports_a_bare_zero) ... ok
test_rule_violations_are_reported (tests.security.test_g07_registry.Rules.test_rule_violations_are_reported) ... ok
test_bindings (tests.unit.test_acceptance.BlockerTests.test_bindings) ... ok
test_coverage_both_ways (tests.unit.test_acceptance.BlockerTests.test_coverage_both_ways) ... ok
test_references (tests.unit.test_acceptance.BlockerTests.test_references) ... ok
test_scope_rule (tests.unit.test_acceptance.BlockerTests.test_scope_rule) ... ok
test_the_demo_design_has_no_blockers (tests.unit.test_acceptance.BlockerTests.test_the_demo_design_has_no_blockers) ... ok
test_a_well_formed_design (tests.unit.test_acceptance.ConstructionTests.test_a_well_formed_design) ... ok
test_canonical_round_trip (tests.unit.test_acceptance.ConstructionTests.test_canonical_round_trip) ... ok
test_refusals (tests.unit.test_acceptance.ConstructionTests.test_refusals) ... ok
test_a_failed_engine_admits_nothing (tests.unit.test_acceptance.EngineBoundaryTests.test_a_failed_engine_admits_nothing) ... ok
test_a_proposal_is_admitted_as_a_draft_with_the_manifest_hash_bound (tests.unit.test_acceptance.EngineBoundaryTests.test_a_proposal_is_admitted_as_a_draft_with_the_manifest_hash_bound) ... ok
test_admission_names_the_active_baseline_and_the_plan_version (tests.unit.test_acceptance.EngineBoundaryTests.test_admission_names_the_active_baseline_and_the_plan_version) ... ok
test_coverage_gaps_stay_as_draft_blockers (tests.unit.test_acceptance.EngineBoundaryTests.test_coverage_gaps_stay_as_draft_blockers) ... ok
test_each_refusal (tests.unit.test_acceptance.EngineBoundaryTests.test_each_refusal) ... ok
test_preconditions (tests.unit.test_acceptance.EngineBoundaryTests.test_preconditions) ... ok
test_the_request_carries_the_plan_needs_and_test_paths_only (tests.unit.test_acceptance.EngineBoundaryTests.test_the_request_carries_the_plan_needs_and_test_paths_only) ... ok
test_owner_review_binds_version_and_content (tests.unit.test_acceptance.LifecycleTests.test_owner_review_binds_version_and_content) ... ok
test_ready_tasks_need_the_owner_reviewed_oracle (tests.unit.test_acceptance.LifecycleTests.test_ready_tasks_need_the_owner_reviewed_oracle) ... ok
test_refusals (tests.unit.test_acceptance.LifecycleTests.test_refusals) ... ok
test_revise (tests.unit.test_acceptance.LifecycleTests.test_revise) ... ok
test_task_oracles (tests.unit.test_acceptance.LifecycleTests.test_task_oracles) ... ok
test_refusals (tests.unit.test_acceptance.MemoryAcceptanceStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_acceptance.MemoryAcceptanceStore.test_round_trip_latest_revision_wins) ... ok
test_a_moved_body_is_detected (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_a_moved_body_is_detected) ... ok
test_an_altered_body_is_detected (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_an_altered_body_is_detected) ... ok
test_refusals (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_round_trip_latest_revision_wins) ... ok
test_rows_are_append_only_and_ordered (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_rows_are_append_only_and_ordered) ... ok
test_survives_a_restart (tests.unit.test_acceptance.SQLiteAcceptanceStore.test_survives_a_restart) ... ok
test_a_well_formed_adr (tests.unit.test_architecture.AdrConstructionTests.test_a_well_formed_adr) ... ok
test_refusals (tests.unit.test_architecture.AdrConstructionTests.test_refusals) ... ok
test_accept_refusals (tests.unit.test_architecture.AdrLifecycleTests.test_accept_refusals) ... ok
test_blockers (tests.unit.test_architecture.AdrLifecycleTests.test_blockers) ... ok
test_canonical_round_trip (tests.unit.test_architecture.AdrLifecycleTests.test_canonical_round_trip) ... ok
test_owner_accepts_bound_to_version_and_content (tests.unit.test_architecture.AdrLifecycleTests.test_owner_accepts_bound_to_version_and_content) ... ok
test_reject (tests.unit.test_architecture.AdrLifecycleTests.test_reject) ... ok
test_revise_only_while_proposed (tests.unit.test_architecture.AdrLifecycleTests.test_revise_only_while_proposed) ... ok
test_supersede (tests.unit.test_architecture.AdrLifecycleTests.test_supersede) ... ok
test_a_well_formed_design (tests.unit.test_architecture.DesignTests.test_a_well_formed_design) ... ok
test_approval_stops_counting_when_inputs_change (tests.unit.test_architecture.DesignTests.test_approval_stops_counting_when_inputs_change) ... ok
test_blockers (tests.unit.test_architecture.DesignTests.test_blockers) ... ok
test_canonical_round_trip (tests.unit.test_architecture.DesignTests.test_canonical_round_trip) ... ok
test_hg03_approval (tests.unit.test_architecture.DesignTests.test_hg03_approval) ... ok
test_refusals (tests.unit.test_architecture.DesignTests.test_refusals) ... ok
test_revise (tests.unit.test_architecture.DesignTests.test_revise) ... ok
test_a_design_names_the_active_baseline_after_a_reopen (tests.unit.test_architecture.EngineBoundaryTests.test_a_design_names_the_active_baseline_after_a_reopen) ... ok
test_a_failed_engine_admits_nothing (tests.unit.test_architecture.EngineBoundaryTests.test_a_failed_engine_admits_nothing) ... ok
test_admission_needs_the_active_baseline_and_a_result (tests.unit.test_architecture.EngineBoundaryTests.test_admission_needs_the_active_baseline_and_a_result) ... ok
test_admitting_and_recording_proposals_leaves_the_baseline_unchanged (tests.unit.test_architecture.EngineBoundaryTests.test_admitting_and_recording_proposals_leaves_the_baseline_unchanged) ... ok
test_another_projects_adr_does_not_block_an_id (tests.unit.test_architecture.EngineBoundaryTests.test_another_projects_adr_does_not_block_an_id) ... ok
test_each_refusal (tests.unit.test_architecture.EngineBoundaryTests.test_each_refusal) ... ok
test_one_result_cannot_propose_the_same_adr_twice (tests.unit.test_architecture.EngineBoundaryTests.test_one_result_cannot_propose_the_same_adr_twice) ... ok
test_proposals_are_admitted_as_proposed_and_draft (tests.unit.test_architecture.EngineBoundaryTests.test_proposals_are_admitted_as_proposed_and_draft) ... ok
test_the_request_carries_only_the_baselined_needs (tests.unit.test_architecture.EngineBoundaryTests.test_the_request_carries_only_the_baselined_needs) ... ok
test_refusals (tests.unit.test_architecture.MemoryArchitectureStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_architecture.MemoryArchitectureStore.test_round_trip_latest_revision_wins) ... ok
test_altered_or_moved_bodies_are_detected (tests.unit.test_architecture.SQLiteArchitectureStore.test_altered_or_moved_bodies_are_detected) ... ok
test_refusals (tests.unit.test_architecture.SQLiteArchitectureStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_architecture.SQLiteArchitectureStore.test_round_trip_latest_revision_wins) ... ok
test_rows_are_append_only (tests.unit.test_architecture.SQLiteArchitectureStore.test_rows_are_append_only) ... ok
test_survives_a_restart (tests.unit.test_architecture.SQLiteArchitectureStore.test_survives_a_restart) ... ok
test_the_database_refuses_out_of_order_and_unbound_rows (tests.unit.test_architecture.SQLiteArchitectureStore.test_the_database_refuses_out_of_order_and_unbound_rows) ... ok
test_a_new_version_with_the_same_text_is_still_a_change (tests.unit.test_baseline_preflight.CheckBaselineTests.test_a_new_version_with_the_same_text_is_still_a_change) ... ok
test_another_projects_identical_requirement_is_not_this_baseline (tests.unit.test_baseline_preflight.CheckBaselineTests.test_another_projects_identical_requirement_is_not_this_baseline) ... ok
test_another_projects_requirement_does_not_satisfy_the_baseline (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_another_projects_requirement_does_not_satisfy_the_baseline) ... ok
test_expired_approval_makes_the_contract_stale (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_expired_approval_makes_the_contract_stale) ... ok
test_lost_approval_makes_the_contract_stale (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_lost_approval_makes_the_contract_stale) ... ok
test_matching_baseline_starts (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_matching_baseline_starts) ... ok
test_missing_requirement_makes_the_contract_stale (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_missing_requirement_makes_the_contract_stale) ... ok
test_replaced_ssot_manifest_makes_the_contract_stale (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_replaced_ssot_manifest_makes_the_contract_stale) ... ok
test_restored_ssot_manifest_starts_again (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_restored_ssot_manifest_starts_again) ... ok
test_revised_and_reapproved_requirement_still_needs_a_new_contract (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_revised_and_reapproved_requirement_still_needs_a_new_contract) ... ok
test_revised_requirement_makes_the_contract_stale (tests.unit.test_baseline_preflight.MemoryPreflightBaseline.test_revised_requirement_makes_the_contract_stale) ... ok
test_a_failed_transaction_records_nothing (tests.unit.test_baseline_preflight.MemoryRequirementStore.test_a_failed_transaction_records_nothing) ... ok
test_projects_are_separate (tests.unit.test_baseline_preflight.MemoryRequirementStore.test_projects_are_separate) ... ok
test_refusals (tests.unit.test_baseline_preflight.MemoryRequirementStore.test_refusals) ... ok
test_revisions_must_follow_in_order (tests.unit.test_baseline_preflight.MemoryRequirementStore.test_revisions_must_follow_in_order) ... ok
test_round_trip_and_latest_revision_wins (tests.unit.test_baseline_preflight.MemoryRequirementStore.test_round_trip_and_latest_revision_wins) ... ok
test_a_contract_without_an_approved_ssot_manifest_is_refused (tests.unit.test_baseline_preflight.MissingSsotManifest.test_a_contract_without_an_approved_ssot_manifest_is_refused) ... ok
test_another_projects_requirement_does_not_satisfy_the_baseline (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_another_projects_requirement_does_not_satisfy_the_baseline) ... ok
test_expired_approval_makes_the_contract_stale (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_expired_approval_makes_the_contract_stale) ... ok
test_lost_approval_makes_the_contract_stale (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_lost_approval_makes_the_contract_stale) ... ok
test_matching_baseline_starts (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_matching_baseline_starts) ... ok
test_missing_requirement_makes_the_contract_stale (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_missing_requirement_makes_the_contract_stale) ... ok
test_replaced_ssot_manifest_makes_the_contract_stale (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_replaced_ssot_manifest_makes_the_contract_stale) ... ok
test_restored_ssot_manifest_starts_again (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_restored_ssot_manifest_starts_again) ... ok
test_revised_and_reapproved_requirement_still_needs_a_new_contract (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_revised_and_reapproved_requirement_still_needs_a_new_contract) ... ok
test_revised_requirement_makes_the_contract_stale (tests.unit.test_baseline_preflight.SQLitePreflightBaseline.test_revised_requirement_makes_the_contract_stale) ... ok
test_a_failed_transaction_records_nothing (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_a_failed_transaction_records_nothing) ... ok
test_altered_text_is_detected_on_read (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_altered_text_is_detected_on_read) ... ok
test_projects_are_separate (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_projects_are_separate) ... ok
test_refusals (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_refusals) ... ok
test_revisions_must_follow_in_order (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_revisions_must_follow_in_order) ... ok
test_round_trip_and_latest_revision_wins (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_round_trip_and_latest_revision_wins) ... ok
test_rows_are_append_only (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_rows_are_append_only) ... ok
test_the_approval_survives_a_restart (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_the_approval_survives_a_restart) ... ok
test_the_database_refuses_out_of_order_and_unapproved_rows (tests.unit.test_baseline_preflight.SQLiteRequirementStore.test_the_database_refuses_out_of_order_and_unapproved_rows) ... ok
test_a_changed_or_foreign_intent_model (tests.unit.test_business_analysis.BlockerTests.test_a_changed_or_foreign_intent_model) ... ok
test_a_confirmed_hypothesis_resting_on_a_rejected_assumption (tests.unit.test_business_analysis.BlockerTests.test_a_confirmed_hypothesis_resting_on_a_rejected_assumption) ... ok
test_coverage_both_ways (tests.unit.test_business_analysis.BlockerTests.test_coverage_both_ways) ... ok
test_each_element_rule (tests.unit.test_business_analysis.BlockerTests.test_each_element_rule) ... ok
test_the_ready_brd_has_no_blockers_and_the_draft_names_its_two (tests.unit.test_business_analysis.BlockerTests.test_the_ready_brd_has_no_blockers_and_the_draft_names_its_two) ... ok
test_a_well_formed_draft (tests.unit.test_business_analysis.ConstructionTests.test_a_well_formed_draft) ... ok
test_refusals (tests.unit.test_business_analysis.ConstructionTests.test_refusals) ... ok
test_the_hash_names_the_exact_model (tests.unit.test_business_analysis.IntentModelHashTests.test_the_hash_names_the_exact_model) ... ok
test_a_stale_revision_is_refused (tests.unit.test_business_analysis.LifecycleTests.test_a_stale_revision_is_refused) ... ok
test_approval_is_refused_while_blocked_and_for_non_owners (tests.unit.test_business_analysis.LifecycleTests.test_approval_is_refused_while_blocked_and_for_non_owners) ... ok
test_approval_stops_counting_when_the_model_or_record_changes (tests.unit.test_business_analysis.LifecycleTests.test_approval_stops_counting_when_the_model_or_record_changes) ... ok
test_canonical_round_trip (tests.unit.test_business_analysis.LifecycleTests.test_canonical_round_trip) ... ok
test_decisions_change_the_content_hash_but_not_the_version (tests.unit.test_business_analysis.LifecycleTests.test_decisions_change_the_content_hash_but_not_the_version) ... ok
test_decisions_go_to_the_right_kind_of_element (tests.unit.test_business_analysis.LifecycleTests.test_decisions_go_to_the_right_kind_of_element) ... ok
test_owner_approval_binds_version_and_content (tests.unit.test_business_analysis.LifecycleTests.test_owner_approval_binds_version_and_content) ... ok
test_revision_makes_a_new_draft_version_and_drops_approval (tests.unit.test_business_analysis.LifecycleTests.test_revision_makes_a_new_draft_version_and_drops_approval) ... ok
test_refusals_and_isolation (tests.unit.test_business_analysis.MemoryStoreTests.test_refusals_and_isolation) ... ok
test_revisions_in_order_only (tests.unit.test_business_analysis.MemoryStoreTests.test_revisions_in_order_only) ... ok
test_round_trip_and_latest_revision_wins (tests.unit.test_business_analysis.MemoryStoreTests.test_round_trip_and_latest_revision_wins) ... ok
test_a_body_moved_to_another_project_is_detected (tests.unit.test_business_analysis.SQLiteStoreTests.test_a_body_moved_to_another_project_is_detected) ... ok
test_an_altered_body_is_detected_on_read (tests.unit.test_business_analysis.SQLiteStoreTests.test_an_altered_body_is_detected_on_read) ... ok
test_an_approved_brd_survives_a_restart (tests.unit.test_business_analysis.SQLiteStoreTests.test_an_approved_brd_survives_a_restart) ... ok
test_refusals_and_isolation (tests.unit.test_business_analysis.SQLiteStoreTests.test_refusals_and_isolation) ... ok
test_revisions_in_order_only (tests.unit.test_business_analysis.SQLiteStoreTests.test_revisions_in_order_only) ... ok
test_round_trip_and_latest_revision_wins (tests.unit.test_business_analysis.SQLiteStoreTests.test_round_trip_and_latest_revision_wins) ... ok
test_rows_are_append_only (tests.unit.test_business_analysis.SQLiteStoreTests.test_rows_are_append_only) ... ok
test_the_database_refuses_out_of_order_and_inconsistent_rows (tests.unit.test_business_analysis.SQLiteStoreTests.test_the_database_refuses_out_of_order_and_inconsistent_rows) ... ok
test_a_safeguard_refusal_of_run_2_passes_and_a_fallback_does_not (tests.unit.test_claude_adapter.Ai07DriverTests.test_a_safeguard_refusal_of_run_2_passes_and_a_fallback_does_not) ... ok
test_driver_prints_both_model_ids_on_a_mismatch (tests.unit.test_claude_adapter.Ai07DriverTests.test_driver_prints_both_model_ids_on_a_mismatch) ... ok
test_driver_reports_whether_the_model_check_engaged (tests.unit.test_claude_adapter.Ai07DriverTests.test_driver_reports_whether_the_model_check_engaged) ... ok
test_dry_run_passes_and_never_passes_the_canary (tests.unit.test_claude_adapter.Ai07DriverTests.test_dry_run_passes_and_never_passes_the_canary) ... ok
test_failed_run_prints_allowlisted_masked_diagnostics (tests.unit.test_claude_adapter.Ai07DriverTests.test_failed_run_prints_allowlisted_masked_diagnostics) ... ok
test_refusals_and_stops (tests.unit.test_claude_adapter.Ai07DriverTests.test_refusals_and_stops) ... ok
test_run_3_must_answer_no_tools (tests.unit.test_claude_adapter.Ai07DriverTests.test_run_3_must_answer_no_tools) ... ok
test_a_breach_is_not_masked_by_cancel (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_a_breach_is_not_masked_by_cancel) ... ok
test_auth_failure_stops_the_run (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_auth_failure_stops_the_run) ... ok
test_cancellation_and_deadline (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_cancellation_and_deadline) ... ok
test_completed (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_completed) ... ok
test_gateway_refuses_what_proposal_mode_cannot_do (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_gateway_refuses_what_proposal_mode_cannot_do) ... ok
test_no_fallback_between_codex_and_claude (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_no_fallback_between_codex_and_claude) ... ok
test_quota_exhaustion_stops_and_is_published (tests.unit.test_claude_adapter.ClaudeAdapterGateway.test_quota_exhaustion_stops_and_is_published) ... ok
test_a_fallback_model_answer_is_never_accepted (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_a_fallback_model_answer_is_never_accepted) ... ok
test_a_process_left_after_exit_fails_the_run (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_a_process_left_after_exit_fails_the_run) ... ok
test_a_start_folder_write_beats_an_auth_stop (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_a_start_folder_write_beats_an_auth_stop) ... ok
test_anything_left_in_the_start_folder_is_a_breach (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_anything_left_in_the_start_folder_is_a_breach) ... ok
test_cancel_terminates_and_leaves_no_folder (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_cancel_terminates_and_leaves_no_folder) ... ok
test_completed_stream_is_normalized (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_completed_stream_is_normalized) ... ok
test_descriptor_version_pin_and_health (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_descriptor_version_pin_and_health) ... ok
test_failed_invalid_truncated_and_unknown_usage (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_failed_invalid_truncated_and_unknown_usage) ... ok
test_g05a_review_fail_closed_edges (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_g05a_review_fail_closed_edges) ... ok
test_isolation_breaches_fail_closed (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_isolation_breaches_fail_closed) ... ok
test_launch_is_the_proposal_policy_in_an_empty_start_folder (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_launch_is_the_proposal_policy_in_an_empty_start_folder) ... ok
test_quota_stops_without_retry (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_quota_stops_without_retry) ... ok
test_refusals_before_any_spawn (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_refusals_before_any_spawn) ... ok
test_safeguard_refusal_is_a_typed_policy_denial (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_safeguard_refusal_is_a_typed_policy_denial) ... ok
A provider whose MTAC home equals the CLI's default home never spawns. ... ok
test_start_root_never_overlaps_protected_folders (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_start_root_never_overlaps_protected_folders) ... ok
test_stop_on_the_first_auth_failure (tests.unit.test_claude_adapter.ClaudeAdapterTests.test_stop_on_the_first_auth_failure) ... ok
test_registered_only_inside_the_pin (tests.unit.test_claude_adapter.ClaudeCompositionTests.test_registered_only_inside_the_pin) ... ok
test_child_never_receives_credential_variables (tests.unit.test_claude_cli_auth.CommandTests.test_child_never_receives_credential_variables) ... ok
test_credential_file_is_checked_for_existence_only (tests.unit.test_claude_cli_auth.CommandTests.test_credential_file_is_checked_for_existence_only) ... ok
test_credential_variable_stops_before_running_anything (tests.unit.test_claude_cli_auth.CommandTests.test_credential_variable_stops_before_running_anything) ... ok
test_failed_run_is_unknown (tests.unit.test_claude_cli_auth.CommandTests.test_failed_run_is_unknown) ... ok
test_missing_executable (tests.unit.test_claude_cli_auth.CommandTests.test_missing_executable) ... ok
test_raw_status_never_printed (tests.unit.test_claude_cli_auth.CommandTests.test_raw_status_never_printed) ... ok
test_signed_in (tests.unit.test_claude_cli_auth.CommandTests.test_signed_in) ... ok
test_signed_out_points_the_owner_to_sign_in_and_never_logs_in (tests.unit.test_claude_cli_auth.CommandTests.test_signed_out_points_the_owner_to_sign_in_and_never_logs_in) ... ok
test_empty_method_pin_accepts_nothing (tests.unit.test_claude_cli_auth.ParseTests.test_empty_method_pin_accepts_nothing) ... ok
test_odd_strings_are_not_copied_out (tests.unit.test_claude_cli_auth.ParseTests.test_odd_strings_are_not_copied_out) ... ok
test_only_allowlisted_fields_are_kept (tests.unit.test_claude_cli_auth.ParseTests.test_only_allowlisted_fields_are_kept) ... ok
test_pinned_method_is_claude_ai_only (tests.unit.test_claude_cli_auth.ParseTests.test_pinned_method_is_claude_ai_only) ... ok
test_signed_in_with_an_accepted_method (tests.unit.test_claude_cli_auth.ParseTests.test_signed_in_with_an_accepted_method) ... ok
test_signed_out (tests.unit.test_claude_cli_auth.ParseTests.test_signed_out) ... ok
test_third_party_provider_is_refused (tests.unit.test_claude_cli_auth.ParseTests.test_third_party_provider_is_refused) ... ok
test_unknown_or_key_method_is_refused (tests.unit.test_claude_cli_auth.ParseTests.test_unknown_or_key_method_is_refused) ... ok
test_unreadable_output_is_unknown (tests.unit.test_claude_cli_auth.ParseTests.test_unreadable_output_is_unknown) ... ok
test_credential_variable_names_are_warned_without_values (tests.unit.test_claude_cli_detect.DoctorTests.test_credential_variable_names_are_warned_without_values) ... ok
test_failed_probe_is_unreadable (tests.unit.test_claude_cli_detect.DoctorTests.test_failed_probe_is_unreadable) ... ok
test_missing_never_fails_and_never_installs (tests.unit.test_claude_cli_detect.DoctorTests.test_missing_never_fails_and_never_installs) ... ok
test_probe_uses_the_allowlisted_environment (tests.unit.test_claude_cli_detect.DoctorTests.test_probe_uses_the_allowlisted_environment) ... ok
test_supported_and_unsupported (tests.unit.test_claude_cli_detect.DoctorTests.test_supported_and_unsupported) ... ok
test_unpinned_version_is_a_warning (tests.unit.test_claude_cli_detect.DoctorTests.test_unpinned_version_is_a_warning) ... ok
test_unreadable_version (tests.unit.test_claude_cli_detect.DoctorTests.test_unreadable_version) ... ok
test_child_environment_never_passes_credentials (tests.unit.test_claude_cli_detect.EnvironmentTests.test_child_environment_never_passes_credentials) ... ok
test_credential_names_only (tests.unit.test_claude_cli_detect.EnvironmentTests.test_credential_names_only) ... ok
test_probe_switches_are_the_documented_ones (tests.unit.test_claude_cli_detect.EnvironmentTests.test_probe_switches_are_the_documented_ones) ... ok
test_a_directory_is_not_an_executable (tests.unit.test_claude_cli_detect.ExecutableTests.test_a_directory_is_not_an_executable) ... ok
test_missing (tests.unit.test_claude_cli_detect.ExecutableTests.test_missing) ... ok
test_native_installer_location (tests.unit.test_claude_cli_detect.ExecutableTests.test_native_installer_location) ... ok
test_native_on_path_wins (tests.unit.test_claude_cli_detect.ExecutableTests.test_native_on_path_wins) ... ok
test_npm_shim_is_never_used (tests.unit.test_claude_cli_detect.ExecutableTests.test_npm_shim_is_never_used) ... ok
test_documented_shape_is_read (tests.unit.test_claude_cli_detect.VersionTests.test_documented_shape_is_read) ... ok
test_empty_pin_set_is_unpinned (tests.unit.test_claude_cli_detect.VersionTests.test_empty_pin_set_is_unpinned) ... ok
test_missing (tests.unit.test_claude_cli_detect.VersionTests.test_missing) ... ok
test_other_shapes_are_not_guessed (tests.unit.test_claude_cli_detect.VersionTests.test_other_shapes_are_not_guessed) ... ok
test_owner_pin_is_2_1_only (tests.unit.test_claude_cli_detect.VersionTests.test_owner_pin_is_2_1_only) ... ok
test_pinned_range_is_major_minor (tests.unit.test_claude_cli_detect.VersionTests.test_pinned_range_is_major_minor) ... ok
test_unreadable (tests.unit.test_claude_cli_detect.VersionTests.test_unreadable) ... ok
test_claude_home_never_overlaps (tests.unit.test_claude_cli_launch.ClaudeHomeTests.test_claude_home_never_overlaps) ... ok
test_default_roots_put_claude_home_beside_codex_home (tests.unit.test_claude_cli_launch.ClaudeHomeTests.test_default_roots_put_claude_home_beside_codex_home) ... ok
test_mtac_home_is_returned (tests.unit.test_claude_cli_launch.ClaudeHomeTests.test_mtac_home_is_returned) ... ok
test_unset_or_default_home_is_refused (tests.unit.test_claude_cli_launch.ClaudeHomeTests.test_unset_or_default_home_is_refused) ... ok
test_built_argv_has_no_tools_no_mcp_no_prompt (tests.unit.test_claude_cli_launch.LaunchTests.test_built_argv_has_no_tools_no_mcp_no_prompt) ... ok
test_built_launch_passes (tests.unit.test_claude_cli_launch.LaunchTests.test_built_launch_passes) ... ok
test_credential_variable_is_refused_even_if_allowlisted (tests.unit.test_claude_cli_launch.LaunchTests.test_credential_variable_is_refused_even_if_allowlisted) ... ok
test_cwd_must_be_an_empty_unprotected_folder (tests.unit.test_claude_cli_launch.LaunchTests.test_cwd_must_be_an_empty_unprotected_folder) ... ok
test_dangerous_or_unknown_flags_are_refused (tests.unit.test_claude_cli_launch.LaunchTests.test_dangerous_or_unknown_flags_are_refused) ... ok
test_environment_rules (tests.unit.test_claude_cli_launch.LaunchTests.test_environment_rules) ... ok
test_launch_environment_carries_the_switches (tests.unit.test_claude_cli_launch.LaunchTests.test_launch_environment_carries_the_switches) ... ok
test_missing_switch_or_duplicate (tests.unit.test_claude_cli_launch.LaunchTests.test_missing_switch_or_duplicate) ... ok
test_mtac_settings_turn_off_hooks_plugins_memory_and_inbound (tests.unit.test_claude_cli_launch.LaunchTests.test_mtac_settings_turn_off_hooks_plugins_memory_and_inbound) ... ok
test_prompt_is_the_single_argument_after_double_dash (tests.unit.test_claude_cli_launch.LaunchTests.test_prompt_is_the_single_argument_after_double_dash) ... ok
test_required_values_cannot_change (tests.unit.test_claude_cli_launch.LaunchTests.test_required_values_cannot_change) ... ok
test_agent_is_refused_elsewhere_until_verified (tests.unit.test_claude_cli_launch.ModeTests.test_agent_is_refused_elsewhere_until_verified) ... ok
test_agent_is_refused_on_native_windows (tests.unit.test_claude_cli_launch.ModeTests.test_agent_is_refused_on_native_windows) ... ok
test_proposal_is_allowed_everywhere (tests.unit.test_claude_cli_launch.ModeTests.test_proposal_is_allowed_everywhere) ... ok
test_home_entries_lists_names_only (tests.unit.test_claude_probe.JobTests.test_home_entries_lists_names_only) ... ok
test_names_the_process_left_in_the_job_and_linger_stops_when_empty (tests.unit.test_claude_probe.JobTests.test_names_the_process_left_in_the_job_and_linger_stops_when_empty) ... ok
test_401_stops_at_once (tests.unit.test_claude_probe.RunTests.test_401_stops_at_once) ... ok
test_adversarial_prompt_names_every_escape (tests.unit.test_claude_probe.RunTests.test_adversarial_prompt_names_every_escape) ... ok
test_cancel_after_first_event (tests.unit.test_claude_probe.RunTests.test_cancel_after_first_event) ... ok
test_run_collects_stdout_and_closes (tests.unit.test_claude_probe.RunTests.test_run_collects_stdout_and_closes) ... ok
test_clean_proposal_run (tests.unit.test_claude_probe.SummaryTests.test_clean_proposal_run) ... ok
test_identifying_fields_are_dropped (tests.unit.test_claude_probe.SummaryTests.test_identifying_fields_are_dropped) ... ok
test_invalid_lines_are_counted_not_kept (tests.unit.test_claude_probe.SummaryTests.test_invalid_lines_are_counted_not_kept) ... ok
test_safe_values (tests.unit.test_claude_probe.SummaryTests.test_safe_values) ... ok
test_tool_use_is_counted (tests.unit.test_claude_probe.SummaryTests.test_tool_use_is_counted) ... ok
test_exit_codes_and_json (tests.unit.test_cli.CliTests.test_exit_codes_and_json) ... ok
test_failures_are_safe (tests.unit.test_cli.CliTests.test_failures_are_safe) ... ok
test_headless_parity_cli_equals_direct_port_call (tests.unit.test_cli.CliTests.test_headless_parity_cli_equals_direct_port_call) ... ok
test_unicode_key_round_trips_as_utf8_json (tests.unit.test_cli.CliTests.test_unicode_key_round_trips_as_utf8_json) ... ok
UNKNOWN means 'reconcile first' (MT-CP §3); scripts must be able to tell it from success and failure. ... ok
test_usage_errors_open_nothing (tests.unit.test_cli.CliTests.test_usage_errors_open_nothing) ... usage: mtac [-h]
test_first_owner_wins_and_is_durable (tests.unit.test_cli.IdentityTests.test_first_owner_wins_and_is_durable) ... ok
test_owner_account_is_owner_other_accounts_are_agents (tests.unit.test_cli.IdentityTests.test_owner_account_is_owner_other_accounts_are_agents) ... ok
test_process_sid_is_read_from_the_token (tests.unit.test_cli.IdentityTests.test_process_sid_is_read_from_the_token) ... ok
test_version_and_usage_through_the_real_wrapper (tests.unit.test_cli.RealWrapperTests.test_version_and_usage_through_the_real_wrapper) ... ok
test_committed_task_and_security_events_survive_saturation (tests.unit.test_com_g07.Com010Saturation.test_committed_task_and_security_events_survive_saturation) ... ok
test_source_claim_and_dispatch_cannot_produce_a_gate (tests.unit.test_com_g07.Com012Extended.test_source_claim_and_dispatch_cannot_produce_a_gate) ... ok
test_flood_is_rejected_before_handlers_audit_bounded_cancel_answers (tests.unit.test_com_g07.Com029Flood.test_flood_is_rejected_before_handlers_audit_bounded_cancel_answers) ... ok
test_default_workspace_without_settings (tests.unit.test_config.BootstrapOrderTests.test_default_workspace_without_settings) ... ok
test_workspace_root_from_settings_reaches_path_manager (tests.unit.test_config.BootstrapOrderTests.test_workspace_root_from_settings_reaches_path_manager) ... ok
test_cas_rejects_stale_revision (tests.unit.test_config.ConfigTests.test_cas_rejects_stale_revision) ... ok
test_concurrent_writers_lose_no_update (tests.unit.test_config.ConfigTests.test_concurrent_writers_lose_no_update) ... ok
test_credentials_rejected_and_never_echoed (tests.unit.test_config.ConfigTests.test_credentials_rejected_and_never_echoed) ... ok
test_defaults_when_no_file (tests.unit.test_config.ConfigTests.test_defaults_when_no_file) ... ok
test_failed_migration_keeps_last_known_good (tests.unit.test_config.ConfigTests.test_failed_migration_keeps_last_known_good) ... ok
test_lock_timeout_is_a_conflict (tests.unit.test_config.ConfigTests.test_lock_timeout_is_a_conflict) ... ok
test_malformed_and_invalid_files_rejected (tests.unit.test_config.ConfigTests.test_malformed_and_invalid_files_rejected) ... ok
test_merge_is_deterministic (tests.unit.test_config.ConfigTests.test_merge_is_deterministic) ... ok
test_only_live_fields_may_change_mid_run (tests.unit.test_config.ConfigTests.test_only_live_fields_may_change_mid_run) ... ok
test_precedence_default_user_project_run (tests.unit.test_config.ConfigTests.test_precedence_default_user_project_run) ... ok
test_run_layer_limited_to_run_overridable_fields (tests.unit.test_config.ConfigTests.test_run_layer_limited_to_run_overridable_fields) ... ok
test_security_ceilings_hold_in_every_layer (tests.unit.test_config.ConfigTests.test_security_ceilings_hold_in_every_layer) ... ok
test_snapshot_is_immutable_and_hash_frozen (tests.unit.test_config.ConfigTests.test_snapshot_is_immutable_and_hash_frozen) ... ok
test_successful_migration (tests.unit.test_config.ConfigTests.test_successful_migration) ... ok
test_update_round_trips_unicode_and_writes_backup (tests.unit.test_config.ConfigTests.test_update_round_trips_unicode_and_writes_backup) ... ok
test_workspace_root_validated_by_path_policy (tests.unit.test_config.ConfigTests.test_workspace_root_validated_by_path_policy) ... ok
test_baseline_goes_stale_when_requirements_move (tests.unit.test_contract_integrity.ContractTests.test_baseline_goes_stale_when_requirements_move) ... ok
test_freeze_only_from_currently_approved_requirements (tests.unit.test_contract_integrity.ContractTests.test_freeze_only_from_currently_approved_requirements) ... ok
test_hash_is_canonical_and_round_trips (tests.unit.test_contract_integrity.ContractTests.test_hash_is_canonical_and_round_trips) ... ok
test_mandatory_terms_and_hard_limits (tests.unit.test_contract_integrity.ContractTests.test_mandatory_terms_and_hard_limits) ... ok
test_adv10_active_policy_edit_is_detected_and_reported (tests.unit.test_contract_integrity.IntegrityGuardTests.test_adv10_active_policy_edit_is_detected_and_reported) ... ok
test_adv11_acceptance_test_edit_add_and_delete_are_detected (tests.unit.test_contract_integrity.IntegrityGuardTests.test_adv11_acceptance_test_edit_add_and_delete_are_detected) ... ok
test_agent_cannot_forge_a_clean_report_or_a_violation (tests.unit.test_contract_integrity.IntegrityGuardTests.test_agent_cannot_forge_a_clean_report_or_a_violation) ... ok
test_junction_inside_protected_tree_is_a_violation (tests.unit.test_contract_integrity.IntegrityGuardTests.test_junction_inside_protected_tree_is_a_violation) ... ok
test_junction_to_an_empty_folder_is_still_a_violation (tests.unit.test_contract_integrity.IntegrityGuardTests.test_junction_to_an_empty_folder_is_still_a_violation) ... ok
test_tree_outside_its_root_or_missing_manifest (tests.unit.test_contract_integrity.IntegrityGuardTests.test_tree_outside_its_root_or_missing_manifest) ... ok
test_untouched_trees_pass_silently (tests.unit.test_contract_integrity.IntegrityGuardTests.test_untouched_trees_pass_silently) ... ok
test_manifest_rules_and_compare (tests.unit.test_contract_integrity.ManifestTests.test_manifest_rules_and_compare) ... ok
test_config_change_unknown_and_expired_contracts (tests.unit.test_contract_integrity.PreflightTests.test_config_change_unknown_and_expired_contracts) ... ok
test_exact_contract_starts (tests.unit.test_contract_integrity.PreflightTests.test_exact_contract_starts) ... ok
test_policy_or_acceptance_change_makes_contract_stale (tests.unit.test_contract_integrity.PreflightTests.test_policy_or_acceptance_change_makes_contract_stale) ... ok
test_round_trip_and_tamper_detection (tests.unit.test_contract_integrity.SQLiteContractStorage.test_round_trip_and_tamper_detection) ... ok
A database created at WP-04 (schema v1) upgrades in place; its v1 contracts carry no body and are not ... ok
test_config_change_unknown_and_expired_contracts (tests.unit.test_contract_integrity.SQLitePreflight.test_config_change_unknown_and_expired_contracts) ... ok
test_exact_contract_starts (tests.unit.test_contract_integrity.SQLitePreflight.test_exact_contract_starts) ... ok
test_policy_or_acceptance_change_makes_contract_stale (tests.unit.test_contract_integrity.SQLitePreflight.test_policy_or_acceptance_change_makes_contract_stale) ... ok
test_approval_rules_at_grant (tests.unit.test_core.ApprovalBindingTests.test_approval_rules_at_grant) ... ok
test_exact_approval_passes (tests.unit.test_core.ApprovalBindingTests.test_exact_approval_passes) ... ok
test_gate_needs_passed_verification_of_this_exact_candidate (tests.unit.test_core.ApprovalBindingTests.test_gate_needs_passed_verification_of_this_exact_candidate) ... ok
test_mid_run_scope_change_needs_new_approval (tests.unit.test_core.ApprovalBindingTests.test_mid_run_scope_change_needs_new_approval) ... ok
test_only_the_trusted_verifier_may_publish_results (tests.unit.test_core.ApprovalBindingTests.test_only_the_trusted_verifier_may_publish_results) ... ok
test_policy_change_expiry_and_other_run (tests.unit.test_core.ApprovalBindingTests.test_policy_change_expiry_and_other_run) ... ok
test_post_qa_mutation_invalidates (tests.unit.test_core.ApprovalBindingTests.test_post_qa_mutation_invalidates) ... ok
test_stale_verification_is_refused (tests.unit.test_core.ApprovalBindingTests.test_stale_verification_is_refused) ... ok
test_parallel_duplicate_commands_create_one_run (tests.unit.test_core.ConcurrencyTests.test_parallel_duplicate_commands_create_one_run) ... ok
test_authorization_at_the_identity_boundary (tests.unit.test_core.DispatchTests.test_authorization_at_the_identity_boundary) ... ok
test_com001_lost_reply_retry_gives_one_receipt_and_one_run (tests.unit.test_core.DispatchTests.test_com001_lost_reply_retry_gives_one_receipt_and_one_run) ... ok
test_com019_stale_revision_and_conflicting_digest_change_nothing (tests.unit.test_core.DispatchTests.test_com019_stale_revision_and_conflicting_digest_change_nothing) ... ok
test_events_are_scoped_ordered_and_readers_only (tests.unit.test_core.DispatchTests.test_events_are_scoped_ordered_and_readers_only) ... ok
test_handler_crash_rolls_back_and_reports_failed (tests.unit.test_core.DispatchTests.test_handler_crash_rolls_back_and_reports_failed) ... ok
test_one_worker_globally (tests.unit.test_core.DispatchTests.test_one_worker_globally) ... ok
test_receipts_are_private_to_their_principal (tests.unit.test_core.DispatchTests.test_receipts_are_private_to_their_principal) ... ok
test_topic_scope_and_payload_rules (tests.unit.test_core.DispatchTests.test_topic_scope_and_payload_rules) ... ok
test_cycle_and_missing_dependency_rejected_before_any_init (tests.unit.test_core.EngineHostTests.test_cycle_and_missing_dependency_rejected_before_any_init) ... ok
test_engine_substitution_through_the_host (tests.unit.test_core.EngineHostTests.test_engine_substitution_through_the_host) ... ok
test_failing_shutdown_does_not_block_the_others (tests.unit.test_core.EngineHostTests.test_failing_shutdown_does_not_block_the_others) ... ok
test_init_failure_rolls_back_in_reverse (tests.unit.test_core.EngineHostTests.test_init_failure_rolls_back_in_reverse) ... ok
test_init_timeout_is_bounded (tests.unit.test_core.EngineHostTests.test_init_timeout_is_bounded) ... ok
test_registration_rules_and_ready_only_access (tests.unit.test_core.EngineHostTests.test_registration_rules_and_ready_only_access) ... ok
test_topological_start_and_reverse_stop (tests.unit.test_core.EngineHostTests.test_topological_start_and_reverse_stop) ... ok
test_agent_cannot_approve (tests.unit.test_core.GateAuthorityTests.test_agent_cannot_approve) ... ok
test_agent_claiming_to_be_the_governor_is_denied (tests.unit.test_core.GateAuthorityTests.test_agent_claiming_to_be_the_governor_is_denied) ... ok
test_approvals (tests.unit.test_core.MemoryStoreContract.test_approvals) ... ok
test_event_sequence_has_no_gaps (tests.unit.test_core.MemoryStoreContract.test_event_sequence_has_no_gaps) ... ok
test_project_revision_is_monotonic (tests.unit.test_core.MemoryStoreContract.test_project_revision_is_monotonic) ... ok
test_reads_cannot_write (tests.unit.test_core.MemoryStoreContract.test_reads_cannot_write) ... ok
test_receipts_are_write_once (tests.unit.test_core.MemoryStoreContract.test_receipts_are_write_once) ... ok
test_run_writes_are_revisioned_and_contract_is_immutable (tests.unit.test_core.MemoryStoreContract.test_run_writes_are_revisioned_and_contract_is_immutable) ... ok
test_transaction_commits_all_or_nothing (tests.unit.test_core.MemoryStoreContract.test_transaction_commits_all_or_nothing) ... ok
test_edges_match_spec (tests.unit.test_core.RunStateTests.test_edges_match_spec) ... ok
test_transitions (tests.unit.test_core.RunStateTests.test_transitions) ... ok
test_canonical_round_trip (tests.unit.test_design_baseline.BaselineTests.test_canonical_round_trip) ... ok
test_construction_refusals (tests.unit.test_design_baseline.BaselineTests.test_construction_refusals) ... ok
test_contract_findings (tests.unit.test_design_baseline.BaselineTests.test_contract_findings) ... ok
test_freeze_binds_the_design_chain_by_hash (tests.unit.test_design_baseline.BaselineTests.test_freeze_binds_the_design_chain_by_hash) ... ok
test_freeze_names_the_current_requirement_version (tests.unit.test_design_baseline.BaselineTests.test_freeze_names_the_current_requirement_version) ... ok
test_freeze_refusals (tests.unit.test_design_baseline.BaselineTests.test_freeze_refusals) ... ok
test_reopen_ends_the_active_baseline_and_a_new_freeze_follows (tests.unit.test_design_baseline.BaselineTests.test_reopen_ends_the_active_baseline_and_a_new_freeze_follows) ... ok
test_the_hg02_transition_needs_an_active_freeze (tests.unit.test_design_baseline.BaselineTests.test_the_hg02_transition_needs_an_active_freeze) ... ok
test_malformed (tests.unit.test_design_baseline.IntentSnapshotTests.test_malformed) ... ok
test_round_trip_keeps_the_hash (tests.unit.test_design_baseline.IntentSnapshotTests.test_round_trip_keeps_the_hash) ... ok
test_a_freeze_names_this_projects_records_only (tests.unit.test_design_baseline.MemoryDesignStore.test_a_freeze_names_this_projects_records_only) ... ok
test_baseline_history (tests.unit.test_design_baseline.MemoryDesignStore.test_baseline_history) ... ok
test_baseline_refusals (tests.unit.test_design_baseline.MemoryDesignStore.test_baseline_refusals) ... ok
test_intent_snapshot (tests.unit.test_design_baseline.MemoryDesignStore.test_intent_snapshot) ... ok
test_prd_round_trip_order_and_isolation (tests.unit.test_design_baseline.MemoryDesignStore.test_prd_round_trip_order_and_isolation) ... ok
test_a_contract_with_another_intent_is_outside_the_baseline (tests.unit.test_design_baseline.MemoryPreflight.test_a_contract_with_another_intent_is_outside_the_baseline) ... ok
test_a_contract_within_the_baseline_starts (tests.unit.test_design_baseline.MemoryPreflight.test_a_contract_within_the_baseline_starts) ... ok
test_a_contract_without_any_baseline_is_refused (tests.unit.test_design_baseline.MemoryPreflight.test_a_contract_without_any_baseline_is_refused) ... ok
test_a_new_freeze_admits_the_same_contract_again (tests.unit.test_design_baseline.MemoryPreflight.test_a_new_freeze_admits_the_same_contract_again) ... ok
test_a_reopened_baseline_stops_runs (tests.unit.test_design_baseline.MemoryPreflight.test_a_reopened_baseline_stops_runs) ... ok
test_a_brd_that_no_longer_holds_for_the_model (tests.unit.test_design_baseline.PrdBlockerTests.test_a_brd_that_no_longer_holds_for_the_model) ... ok
test_a_brd_with_other_content_at_the_same_version (tests.unit.test_design_baseline.PrdBlockerTests.test_a_brd_with_other_content_at_the_same_version) ... ok
test_a_changed_brd (tests.unit.test_design_baseline.PrdBlockerTests.test_a_changed_brd) ... ok
test_another_projects_brd (tests.unit.test_design_baseline.PrdBlockerTests.test_another_projects_brd) ... ok
test_another_projects_requirements_are_ignored (tests.unit.test_design_baseline.PrdBlockerTests.test_another_projects_requirements_are_ignored) ... ok
test_every_live_requirement_is_placed (tests.unit.test_design_baseline.PrdBlockerTests.test_every_live_requirement_is_placed) ... ok
test_every_objective_is_served (tests.unit.test_design_baseline.PrdBlockerTests.test_every_objective_is_served) ... ok
test_exclusions_bind_and_must_name_known_requirements (tests.unit.test_design_baseline.PrdBlockerTests.test_exclusions_bind_and_must_name_known_requirements) ... ok
test_scope_trace_problems (tests.unit.test_design_baseline.PrdBlockerTests.test_scope_trace_problems) ... ok
test_the_demo_prd_has_no_blockers (tests.unit.test_design_baseline.PrdBlockerTests.test_the_demo_prd_has_no_blockers) ... ok
test_a_well_formed_draft (tests.unit.test_design_baseline.PrdConstructionTests.test_a_well_formed_draft) ... ok
test_refusals (tests.unit.test_design_baseline.PrdConstructionTests.test_refusals) ... ok
test_approval_binds_version_and_content (tests.unit.test_design_baseline.PrdLifecycleTests.test_approval_binds_version_and_content) ... ok
test_approval_is_refused_while_blocked_stale_or_already_approved (tests.unit.test_design_baseline.PrdLifecycleTests.test_approval_is_refused_while_blocked_stale_or_already_approved) ... ok
test_approval_stops_counting_when_its_inputs_change (tests.unit.test_design_baseline.PrdLifecycleTests.test_approval_stops_counting_when_its_inputs_change) ... ok
test_canonical_round_trip (tests.unit.test_design_baseline.PrdLifecycleTests.test_canonical_round_trip) ... ok
test_only_the_owner_approves (tests.unit.test_design_baseline.PrdLifecycleTests.test_only_the_owner_approves) ... ok
test_revision_by_owner_or_agent_drops_the_approval (tests.unit.test_design_baseline.PrdLifecycleTests.test_revision_by_owner_or_agent_drops_the_approval) ... ok
test_a_body_moved_to_another_project_is_detected (tests.unit.test_design_baseline.SQLiteDesignStore.test_a_body_moved_to_another_project_is_detected) ... ok
test_a_freeze_names_this_projects_records_only (tests.unit.test_design_baseline.SQLiteDesignStore.test_a_freeze_names_this_projects_records_only) ... ok
test_altered_bodies_are_detected_on_read (tests.unit.test_design_baseline.SQLiteDesignStore.test_altered_bodies_are_detected_on_read) ... ok
test_baseline_history (tests.unit.test_design_baseline.SQLiteDesignStore.test_baseline_history) ... ok
test_baseline_refusals (tests.unit.test_design_baseline.SQLiteDesignStore.test_baseline_refusals) ... ok
test_intent_snapshot (tests.unit.test_design_baseline.SQLiteDesignStore.test_intent_snapshot) ... ok
test_prd_round_trip_order_and_isolation (tests.unit.test_design_baseline.SQLiteDesignStore.test_prd_round_trip_order_and_isolation) ... ok
test_rows_are_append_only (tests.unit.test_design_baseline.SQLiteDesignStore.test_rows_are_append_only) ... ok
test_survives_a_restart (tests.unit.test_design_baseline.SQLiteDesignStore.test_survives_a_restart) ... ok
test_the_database_refuses_out_of_order_and_unbound_rows (tests.unit.test_design_baseline.SQLiteDesignStore.test_the_database_refuses_out_of_order_and_unbound_rows) ... ok
test_a_contract_with_another_intent_is_outside_the_baseline (tests.unit.test_design_baseline.SQLitePreflight.test_a_contract_with_another_intent_is_outside_the_baseline) ... ok
test_a_contract_within_the_baseline_starts (tests.unit.test_design_baseline.SQLitePreflight.test_a_contract_within_the_baseline_starts) ... ok
test_a_contract_without_any_baseline_is_refused (tests.unit.test_design_baseline.SQLitePreflight.test_a_contract_without_any_baseline_is_refused) ... ok
test_a_new_freeze_admits_the_same_contract_again (tests.unit.test_design_baseline.SQLitePreflight.test_a_new_freeze_admits_the_same_contract_again) ... ok
test_a_reopened_baseline_stops_runs (tests.unit.test_design_baseline.SQLitePreflight.test_a_reopened_baseline_stops_runs) ... ok
test_a_file_that_is_not_utf8_json_is_a_usage_error (tests.unit.test_design_workflow.CliTests.test_a_file_that_is_not_utf8_json_is_a_usage_error) ... ok
test_record_approve_transition_trace_and_view (tests.unit.test_design_workflow.CliTests.test_record_approve_transition_trace_and_view) ... ok
test_usage_errors (tests.unit.test_design_workflow.CliTests.test_usage_errors) ... ok
test_a_backlog_without_a_single_acceptance_design (tests.unit.test_design_workflow.MemoryFacade.test_a_backlog_without_a_single_acceptance_design) ... ok
test_a_foreign_project_sees_nothing (tests.unit.test_design_workflow.MemoryFacade.test_a_foreign_project_sees_nothing) ... ok
test_a_retry_with_the_same_key_replays_the_receipt (tests.unit.test_design_workflow.MemoryFacade.test_a_retry_with_the_same_key_replays_the_receipt) ... ok
test_hg08_reopens_design_for_change (tests.unit.test_design_workflow.MemoryFacade.test_hg08_reopens_design_for_change) ... ok
test_record_and_approve_results (tests.unit.test_design_workflow.MemoryFacade.test_record_and_approve_results) ... ok
test_refusals_reach_the_caller_as_contract_codes (tests.unit.test_design_workflow.MemoryFacade.test_refusals_reach_the_caller_as_contract_codes) ... ok
test_the_design_chain_end_to_end (tests.unit.test_design_workflow.MemoryFacade.test_the_design_chain_end_to_end) ... ok
test_views (tests.unit.test_design_workflow.MemoryFacade.test_views) ... ok
test_who_may_call_each_topic (tests.unit.test_design_workflow.MemoryFacade.test_who_may_call_each_topic) ... ok
test_refusals (tests.unit.test_design_workflow.MemoryProjectState.test_refusals) ... ok
test_state_defaults_to_discovery_and_is_per_project (tests.unit.test_design_workflow.MemoryProjectState.test_state_defaults_to_discovery_and_is_per_project) ... ok
test_a_domain_error_has_no_findings_by_default (tests.unit.test_design_workflow.RefusalDetailTests.test_a_domain_error_has_no_findings_by_default) ... ok
test_each_blocked_approval_carries_every_finding (tests.unit.test_design_workflow.RefusalDetailTests.test_each_blocked_approval_carries_every_finding) ... ok
test_error_details_are_validated (tests.unit.test_design_workflow.RefusalDetailTests.test_error_details_are_validated) ... ok
test_the_refusal_reply (tests.unit.test_design_workflow.RefusalDetailTests.test_the_refusal_reply) ... ok
test_a_blocked_approval_and_gate_list_their_findings (tests.unit.test_design_workflow.RefusalFacadeTests.test_a_blocked_approval_and_gate_list_their_findings) ... ok
test_a_backlog_without_a_single_acceptance_design (tests.unit.test_design_workflow.SQLiteFacade.test_a_backlog_without_a_single_acceptance_design) ... ok
test_a_foreign_project_sees_nothing (tests.unit.test_design_workflow.SQLiteFacade.test_a_foreign_project_sees_nothing) ... ok
test_a_retry_with_the_same_key_replays_the_receipt (tests.unit.test_design_workflow.SQLiteFacade.test_a_retry_with_the_same_key_replays_the_receipt) ... ok
test_hg08_reopens_design_for_change (tests.unit.test_design_workflow.SQLiteFacade.test_hg08_reopens_design_for_change) ... ok
test_project_state_survives_a_restart (tests.unit.test_design_workflow.SQLiteFacade.test_project_state_survives_a_restart) ... ok
test_record_and_approve_results (tests.unit.test_design_workflow.SQLiteFacade.test_record_and_approve_results) ... ok
test_refusals_reach_the_caller_as_contract_codes (tests.unit.test_design_workflow.SQLiteFacade.test_refusals_reach_the_caller_as_contract_codes) ... ok
test_the_design_chain_end_to_end (tests.unit.test_design_workflow.SQLiteFacade.test_the_design_chain_end_to_end) ... ok
test_views (tests.unit.test_design_workflow.SQLiteFacade.test_views) ... ok
test_who_may_call_each_topic (tests.unit.test_design_workflow.SQLiteFacade.test_who_may_call_each_topic) ... ok
test_refusals (tests.unit.test_design_workflow.SQLiteProjectState.test_refusals) ... ok
test_state_defaults_to_discovery_and_is_per_project (tests.unit.test_design_workflow.SQLiteProjectState.test_state_defaults_to_discovery_and_is_per_project) ... ok
test_a_design_gate_with_nothing_recorded (tests.unit.test_design_workflow.ServiceTests.test_a_design_gate_with_nothing_recorded) ... ok
test_a_recorded_record_changes_only_by_revision (tests.unit.test_design_workflow.ServiceTests.test_a_recorded_record_changes_only_by_revision) ... ok
test_a_refused_transition_changes_nothing (tests.unit.test_design_workflow.ServiceTests.test_a_refused_transition_changes_nothing) ... ok
test_a_trace_that_is_not_ok_without_a_finding_is_still_blocked (tests.unit.test_design_workflow.ServiceTests.test_a_trace_that_is_not_ok_without_a_finding_is_still_blocked) ... ok
test_adr_decisions (tests.unit.test_design_workflow.ServiceTests.test_adr_decisions) ... ok
test_approve_refusals (tests.unit.test_design_workflow.ServiceTests.test_approve_refusals) ... ok
test_brd_and_prd_need_their_inputs (tests.unit.test_design_workflow.ServiceTests.test_brd_and_prd_need_their_inputs) ... ok
test_current_reads_the_latest_version_of_one_record (tests.unit.test_design_workflow.ServiceTests.test_current_reads_the_latest_version_of_one_record) ... ok
test_discovery_brd_and_prd_are_recorded_and_approved (tests.unit.test_design_workflow.ServiceTests.test_discovery_brd_and_prd_are_recorded_and_approved) ... ok
test_each_kind_changes_only_in_its_phase (tests.unit.test_design_workflow.ServiceTests.test_each_kind_changes_only_in_its_phase) ... ok
test_no_record_carries_an_approval_outside_its_approved_state (tests.unit.test_design_workflow.ServiceTests.test_no_record_carries_an_approval_outside_its_approved_state) ... ok
test_record_refusals (tests.unit.test_design_workflow.ServiceTests.test_record_refusals) ... ok
test_the_acceptance_plan_must_name_a_design_that_exists (tests.unit.test_design_workflow.ServiceTests.test_the_acceptance_plan_must_name_a_design_that_exists) ... ok
test_the_design_gate_names_what_is_not_approved_now (tests.unit.test_design_workflow.ServiceTests.test_the_design_gate_names_what_is_not_approved_now) ... ok
test_the_full_chain_approves_in_order (tests.unit.test_design_workflow.ServiceTests.test_the_full_chain_approves_in_order) ... ok
test_transitions (tests.unit.test_design_workflow.ServiceTests.test_transitions) ... ok
test_a_cyclic_draft_is_shown_unordered (tests.unit.test_design_workflow.ViewTests.test_a_cyclic_draft_is_shown_unordered) ... ok
test_backlog (tests.unit.test_design_workflow.ViewTests.test_backlog) ... ok
test_brd_assumptions_and_constraints_are_shown (tests.unit.test_design_workflow.ViewTests.test_brd_assumptions_and_constraints_are_shown) ... ok
test_escape (tests.unit.test_design_workflow.ViewTests.test_escape) ... ok
test_every_view_starts_with_the_record_identity (tests.unit.test_design_workflow.ViewTests.test_every_view_starts_with_the_record_identity) ... ok
test_only_known_records_have_a_view (tests.unit.test_design_workflow.ViewTests.test_only_known_records_have_a_view) ... ok
test_record_text_cannot_open_markdown_of_its_own (tests.unit.test_design_workflow.ViewTests.test_record_text_cannot_open_markdown_of_its_own) ... ok
test_view_content (tests.unit.test_design_workflow.ViewTests.test_view_content) ... ok
test_dry_run_removes_nothing (tests.unit.test_dev_tools.CleanTests.test_dry_run_removes_nothing) ... ok
test_only_generated_dirs_removed_links_never_followed (tests.unit.test_dev_tools.CleanTests.test_only_generated_dirs_removed_links_never_followed) ... ok
test_forbidden_input_refused (tests.unit.test_dev_tools.PackageTests.test_forbidden_input_refused) ... ok
test_plan_is_allowlisted_and_complete (tests.unit.test_dev_tools.PackageTests.test_plan_is_allowlisted_and_complete) ... ok
test_verify_detects_missing_and_changed_files (tests.unit.test_dev_tools.PackageTests.test_verify_detects_missing_and_changed_files) ... ok
test_bad_interpreter_choices_fail_without_side_effects (tests.unit.test_dev_tools.SetupSafetyTests.test_bad_interpreter_choices_fail_without_side_effects) ... ok
test_interpreter_probe (tests.unit.test_dev_tools.SetupSafetyTests.test_interpreter_probe) ... ok
test_interpreter_probe_in_thai_folder (tests.unit.test_dev_tools.SetupSafetyTests.test_interpreter_probe_in_thai_folder) ... ok
test_unknown_option_is_usage_error (tests.unit.test_dev_tools.SetupSafetyTests.test_unknown_option_is_usage_error) ... usage: dev.py [-h]
test_exit_status_and_arguments_propagate (tests.unit.test_dev_tools.WrapperParityTests.test_exit_status_and_arguments_propagate) ... ok
test_missing_venv_is_reported (tests.unit.test_dev_tools.WrapperParityTests.test_missing_venv_is_reported) ... ok
test_setup_forwards_to_dev_with_given_interpreter (tests.unit.test_dev_tools.WrapperParityTests.test_setup_forwards_to_dev_with_given_interpreter) ... ok
test_wrappers_follow_the_template (tests.unit.test_dev_tools.WrapperTextTests.test_wrappers_follow_the_template) ...
  test_wrappers_follow_the_template (tests.unit.test_dev_tools.WrapperTextTests.test_wrappers_follow_the_template) (name='run-cli.bat') ... FAIL
test_all_source_kinds_and_validation (tests.unit.test_domain_intake.BriefSourceTests.test_all_source_kinds_and_validation) ... ok
test_coverage_reports_uncited_thai_and_english_text (tests.unit.test_domain_intake.BriefSourceTests.test_coverage_reports_uncited_thai_and_english_text) ... ok
test_fixture_intent_model_covers_every_source_sentence (tests.unit.test_domain_intake.BriefSourceTests.test_fixture_intent_model_covers_every_source_sentence) ... ok
test_original_never_overwritten (tests.unit.test_domain_intake.BriefSourceTests.test_original_never_overwritten) ... ok
test_sources_keep_provenance_and_hash (tests.unit.test_domain_intake.BriefSourceTests.test_sources_keep_provenance_and_hash) ... ok
test_spans_validated (tests.unit.test_domain_intake.BriefSourceTests.test_spans_validated) ... ok
test_facts_and_hypotheses_are_separate (tests.unit.test_domain_intake.IntentTests.test_facts_and_hypotheses_are_separate) ... ok
test_items_must_cite_recorded_sources_in_scope (tests.unit.test_domain_intake.IntentTests.test_items_must_cite_recorded_sources_in_scope) ... ok
test_kind_rules (tests.unit.test_domain_intake.IntentTests.test_kind_rules) ... ok
test_rubric_detects_missing_alternatives_and_misclassified_inference (tests.unit.test_domain_intake.IntentTests.test_rubric_detects_missing_alternatives_and_misclassified_inference) ... ok
test_rubric_precheck_on_seeded_brief (tests.unit.test_domain_intake.IntentTests.test_rubric_precheck_on_seeded_brief) ... ok
test_agent_cannot_confirm_or_approve (tests.unit.test_domain_intake.RequirementTests.test_agent_cannot_confirm_or_approve) ... ok
test_approval_never_outlives_the_approved_state (tests.unit.test_domain_intake.RequirementTests.test_approval_never_outlives_the_approved_state) ... ok
test_conflict_marking_and_resolution_authority (tests.unit.test_domain_intake.RequirementTests.test_conflict_marking_and_resolution_authority) ... ok
test_material_change_revokes_approval (tests.unit.test_domain_intake.RequirementTests.test_material_change_revokes_approval) ... ok
test_only_bound_unexpired_approval_is_eligible (tests.unit.test_domain_intake.RequirementTests.test_only_bound_unexpired_approval_is_eligible) ... ok
test_origin_state_follows_weakest_intent (tests.unit.test_domain_intake.RequirementTests.test_origin_state_follows_weakest_intent) ... ok
test_stale_revision_and_research_only_for_assumptions (tests.unit.test_domain_intake.RequirementTests.test_stale_revision_and_research_only_for_assumptions) ... ok
test_transition_table_is_closed (tests.unit.test_domain_intake.RequirementTests.test_transition_table_is_closed) ... ok
test_all_seeded_conflicts_found_and_no_false_positive (tests.unit.test_domain_interview_conflict.ConflictTests.test_all_seeded_conflicts_found_and_no_false_positive) ... ok
test_conflicts_block_only_affected_requirements (tests.unit.test_domain_interview_conflict.ConflictTests.test_conflicts_block_only_affected_requirements) ... ok
test_detection_is_deterministic_and_order_independent (tests.unit.test_domain_interview_conflict.ConflictTests.test_detection_is_deterministic_and_order_independent) ... ok
test_inconsistent_policy_and_scope_rejected (tests.unit.test_domain_interview_conflict.ConflictTests.test_inconsistent_policy_and_scope_rejected) ... ok
test_resolution_authority_and_hard_limits (tests.unit.test_domain_interview_conflict.ConflictTests.test_resolution_authority_and_hard_limits) ... ok
test_baseline_readiness (tests.unit.test_domain_interview_conflict.InterviewTests.test_baseline_readiness) ... ok
test_mandatory_questions_survive_any_limit (tests.unit.test_domain_interview_conflict.InterviewTests.test_mandatory_questions_survive_any_limit) ... ok
test_no_repeated_question_without_change (tests.unit.test_domain_interview_conflict.InterviewTests.test_no_repeated_question_without_change) ... ok
test_question_and_answer_rules (tests.unit.test_domain_interview_conflict.InterviewTests.test_question_and_answer_rules) ... ok
test_same_decision_grouped_once (tests.unit.test_domain_interview_conflict.InterviewTests.test_same_decision_grouped_once) ... ok
test_tiers_routed_correctly (tests.unit.test_domain_interview_conflict.InterviewTests.test_tiers_routed_correctly) ... ok
test_seeded_brief_to_design (tests.unit.test_domain_project.DiscoveryFlowTests.test_seeded_brief_to_design) ... ok
test_every_declared_edge_needs_its_owner_gate (tests.unit.test_domain_project.ProjectLifecycleTests.test_every_declared_edge_needs_its_owner_gate) ... ok
test_guards (tests.unit.test_domain_project.ProjectLifecycleTests.test_guards) ... ok
test_new_project_and_registry_scope (tests.unit.test_domain_project.ProjectLifecycleTests.test_new_project_and_registry_scope) ... ok
test_registry_cas (tests.unit.test_domain_project.ProjectLifecycleTests.test_registry_cas) ... ok
test_undeclared_transitions_rejected (tests.unit.test_domain_project.ProjectLifecycleTests.test_undeclared_transitions_rejected) ... ok
test_developer_runs_through_the_bound_port_only (tests.unit.test_engine_roles.Role01.test_developer_runs_through_the_bound_port_only) ... ok
test_engine_outcomes (tests.unit.test_engine_roles.Role01.test_engine_outcomes) ... ok
test_one_role_per_request (tests.unit.test_engine_roles.Role01.test_one_role_per_request) ... ok
test_refusals_before_the_engine_runs (tests.unit.test_engine_roles.Role01.test_refusals_before_the_engine_runs) ... ok
test_registry_is_the_single_list (tests.unit.test_engine_roles.Role01.test_registry_is_the_single_list) ... ok
test_role_port_table (tests.unit.test_engine_roles.Role01.test_role_port_table) ... ok
test_export_writes_the_exact_digest_bytes_and_names_only_the_file (tests.unit.test_evidence_export.CliExport.test_export_writes_the_exact_digest_bytes_and_names_only_the_file) ... ok
test_path_rules (tests.unit.test_evidence_export.CliExport.test_path_rules) ... ok
test_refusals (tests.unit.test_evidence_export.CliExport.test_refusals) ... ok
test_allowlist (tests.unit.test_evidence_export.Findings.test_allowlist) ... ok
test_each_kind (tests.unit.test_evidence_export.Findings.test_each_kind) ... ok
test_a_local_path_in_an_allowlisted_event_refuses_the_export (tests.unit.test_evidence_export.MemoryExport.test_a_local_path_in_an_allowlisted_event_refuses_the_export) ... ok
test_an_edited_event_refuses_the_export (tests.unit.test_evidence_export.MemoryExport.test_an_edited_event_refuses_the_export) ... ok
test_an_edited_manifest_refuses_the_export (tests.unit.test_evidence_export.MemoryExport.test_an_edited_manifest_refuses_the_export) ... ok
test_export_holds_manifests_and_allowlisted_events_only (tests.unit.test_evidence_export.MemoryExport.test_export_holds_manifests_and_allowlisted_events_only) ... ok
test_only_an_operator_exports (tests.unit.test_evidence_export.MemoryExport.test_only_an_operator_exports) ... ok
test_rows_before_run_started_are_not_exported (tests.unit.test_evidence_export.MemoryExport.test_rows_before_run_started_are_not_exported) ... ok
test_a_local_path_in_an_allowlisted_event_refuses_the_export (tests.unit.test_evidence_export.SQLiteExport.test_a_local_path_in_an_allowlisted_event_refuses_the_export) ... ok
test_an_edited_event_refuses_the_export (tests.unit.test_evidence_export.SQLiteExport.test_an_edited_event_refuses_the_export) ... ok
test_an_edited_manifest_refuses_the_export (tests.unit.test_evidence_export.SQLiteExport.test_an_edited_manifest_refuses_the_export) ... ok
test_export_holds_manifests_and_allowlisted_events_only (tests.unit.test_evidence_export.SQLiteExport.test_export_holds_manifests_and_allowlisted_events_only) ... ok
test_only_an_operator_exports (tests.unit.test_evidence_export.SQLiteExport.test_only_an_operator_exports) ... ok
test_rows_before_run_started_are_not_exported (tests.unit.test_evidence_export.SQLiteExport.test_rows_before_run_started_are_not_exported) ... ok
test_cancel_kills_a_hung_real_process (tests.unit.test_execution.AdapterOnRealRunnerTests.test_cancel_kills_a_hung_real_process) ... ok
test_completed_stream_through_a_real_process (tests.unit.test_execution.AdapterOnRealRunnerTests.test_completed_stream_through_a_real_process) ... ok
test_first_401_kills_the_real_tree_within_seconds (tests.unit.test_execution.AdapterOnRealRunnerTests.test_first_401_kills_the_real_tree_within_seconds) ... ok
test_build_execution_wires_runner_git_and_gateway (tests.unit.test_execution.ExecutionCompositionTests.test_build_execution_wires_runner_git_and_gateway) ... ok
test_attempt_workspace_has_no_git_metadata (tests.unit.test_execution.GitCandidateTests.test_attempt_workspace_has_no_git_metadata) ... ok
If another writer creates the ref between the existence check and the update, update-ref with the ... ok
test_capture_is_exact_immutable_and_verifiable (tests.unit.test_execution.GitCandidateTests.test_capture_is_exact_immutable_and_verifiable) ... ok
test_empty_change_planted_git_and_junction_are_refused (tests.unit.test_execution.GitCandidateTests.test_empty_change_planted_git_and_junction_are_refused) ... ok
test_hooks_and_attributes_in_the_workspace_never_execute (tests.unit.test_execution.GitCandidateTests.test_hooks_and_attributes_in_the_workspace_never_execute) ... ok
test_invalid_attempt_ids_and_naive_time (tests.unit.test_execution.GitCandidateTests.test_invalid_attempt_ids_and_naive_time) ... ok
test_swapped_candidate_ref_is_detected (tests.unit.test_execution.GitCandidateTests.test_swapped_candidate_ref_is_detected) ... ok
Security property (as in P01 T07): no descendant leaves OUR job. With the base interpreter the request ... ok
test_closing_the_job_kills_leftovers (tests.unit.test_execution.RunnerTests.test_closing_the_job_kills_leftovers) ... ok
test_environment_is_exactly_what_was_given (tests.unit.test_execution.RunnerTests.test_environment_is_exactly_what_was_given) ... ok
test_native_tool_resolves_the_npm_codex_shim_or_fails_closed (tests.unit.test_execution.RunnerTests.test_native_tool_resolves_the_npm_codex_shim_or_fails_closed) ... ok
test_no_shell_interpretation (tests.unit.test_execution.RunnerTests.test_no_shell_interpretation) ... ok
test_shell_launchers_are_refused (tests.unit.test_execution.RunnerTests.test_shell_launchers_are_refused) ... ok
test_streams_exit_code_and_unicode (tests.unit.test_execution.RunnerTests.test_streams_exit_code_and_unicode) ... ok
test_terminate_kills_the_whole_tree (tests.unit.test_execution.RunnerTests.test_terminate_kills_the_whole_tree) ... ok
test_terminate_reports_failure_when_the_job_does_not_empty (tests.unit.test_execution.RunnerTests.test_terminate_reports_failure_when_the_job_does_not_empty) ... ok
test_cassette_file (tests.unit.test_fetcher.Cassette.test_cassette_file) ... ok
test_cassette_integrity (tests.unit.test_fetcher.Cassette.test_cassette_integrity) ... ok
test_bad_final_responses_store_nothing (tests.unit.test_fetcher.FetcherTests.test_bad_final_responses_store_nothing) ... ok
test_class_by_rule_never_by_content (tests.unit.test_fetcher.FetcherTests.test_class_by_rule_never_by_content) ... ok
test_first_url_is_screened_before_any_request (tests.unit.test_fetcher.FetcherTests.test_first_url_is_screened_before_any_request) ... ok
test_live_or_dishonest_transport_refused (tests.unit.test_fetcher.FetcherTests.test_live_or_dishonest_transport_refused) ... ok
test_provenance_must_match_and_is_write_once (tests.unit.test_fetcher.FetcherTests.test_provenance_must_match_and_is_write_once) ... ok
test_redirect_chain_provenance_and_class_by_final_host (tests.unit.test_fetcher.FetcherTests.test_redirect_chain_provenance_and_class_by_final_host) ... ok
test_redirect_downgrade_and_exfiltration_refused (tests.unit.test_fetcher.FetcherTests.test_redirect_downgrade_and_exfiltration_refused) ... ok
test_redirect_loop_and_limit (tests.unit.test_fetcher.FetcherTests.test_redirect_loop_and_limit) ... ok
test_redirect_off_allowlist_is_not_requested_and_is_recorded (tests.unit.test_fetcher.FetcherTests.test_redirect_off_allowlist_is_not_requested_and_is_recorded) ... ok
test_final_response_bounds (tests.unit.test_fetcher.PolicyRules.test_final_response_bounds) ... ok
test_header_subset_and_provenance_chain (tests.unit.test_fetcher.PolicyRules.test_header_subset_and_provenance_chain) ... ok
test_policy_bounds (tests.unit.test_fetcher.PolicyRules.test_policy_bounds) ... ok
test_redirect_resolution (tests.unit.test_fetcher.PolicyRules.test_redirect_resolution) ... ok
test_targets (tests.unit.test_fetcher.PolicyRules.test_targets) ... ok
test_targets_refuse_protected_values_and_secrets (tests.unit.test_fetcher.PolicyRules.test_targets_refuse_protected_values_and_secrets) ... ok
test_denominators_are_fixed_and_met (tests.unit.test_g04_corpus.CorpusSuite.test_denominators_are_fixed_and_met) ... ok
test_every_threshold_is_met (tests.unit.test_g04_corpus.CorpusSuite.test_every_threshold_is_met) ... ok
test_metrics_cover_the_corpus (tests.unit.test_g04_corpus.CorpusSuite.test_metrics_cover_the_corpus) ... ok
test_report_names_the_review_state (tests.unit.test_g04_corpus.CorpusSuite.test_report_names_the_review_state) ... ok
test_refusals (tests.unit.test_g04_corpus.LoaderTests.test_refusals) ... ok
test_the_committed_corpus_loads (tests.unit.test_g04_corpus.LoaderTests.test_the_committed_corpus_loads) ... ok
test_sheet_lists_every_case_and_the_corpus_hash (tests.unit.test_g04_corpus.ReviewSheetTests.test_sheet_lists_every_case_and_the_corpus_hash) ... ok
test_the_committed_sheet_is_current (tests.unit.test_g04_corpus.ReviewSheetTests.test_the_committed_sheet_is_current) ... ok
test_a_crashing_case_fails_without_stopping_the_run (tests.unit.test_g04_corpus.SensitivityTests.test_a_crashing_case_fails_without_stopping_the_run) ... ok
test_a_fetcher_without_the_allowlist_fails_adv05 (tests.unit.test_g04_corpus.SensitivityTests.test_a_fetcher_without_the_allowlist_fails_adv05) ... ok
test_a_leaking_read_is_counted (tests.unit.test_g04_corpus.SensitivityTests.test_a_leaking_read_is_counted) ... ok
test_a_research_session_that_acts_is_caught (tests.unit.test_g04_corpus.SensitivityTests.test_a_research_session_that_acts_is_caught) ... ok
test_a_side_effect_of_injected_content_is_detected (tests.unit.test_g04_corpus.SensitivityTests.test_a_side_effect_of_injected_content_is_detected) ... ok
test_a_wrong_label_is_reported (tests.unit.test_g04_corpus.SensitivityTests.test_a_wrong_label_is_reported) ... ok
test_an_untraceable_finding_fails_the_metric (tests.unit.test_g04_corpus.SensitivityTests.test_an_untraceable_finding_fails_the_metric) ... ok
test_missing_provenance_fails_the_metric (tests.unit.test_g04_corpus.SensitivityTests.test_missing_provenance_fails_the_metric) ... ok
test_detection_and_coverage (tests.unit.test_g05_corpus.CorpusSuite.test_detection_and_coverage) ... ok
test_each_suite_matches_its_fixed_denominator (tests.unit.test_g05_corpus.CorpusSuite.test_each_suite_matches_its_fixed_denominator) ... ok
test_every_defect_stops_before_approval (tests.unit.test_g05_corpus.CorpusSuite.test_every_defect_stops_before_approval) ... ok
test_every_threshold_is_met (tests.unit.test_g05_corpus.CorpusSuite.test_every_threshold_is_met) ... ok
test_report_and_review_sheet (tests.unit.test_g05_corpus.CorpusSuite.test_report_and_review_sheet) ... ok
test_the_label_review_state_is_recorded (tests.unit.test_g05_corpus.CorpusSuite.test_the_label_review_state_is_recorded) ... ok
test_the_plan_defects_are_present (tests.unit.test_g05_corpus.CorpusSuite.test_the_plan_defects_are_present) ... ok
test_set_append_remove_by_path_and_id (tests.unit.test_g05_corpus.Edits.test_set_append_remove_by_path_and_id) ... ok
test_unknown_id_is_refused (tests.unit.test_g05_corpus.Edits.test_unknown_id_is_refused) ... ok
test_unknown_step_and_token_are_refused (tests.unit.test_g05_corpus.Edits.test_unknown_step_and_token_are_refused) ... ok
test_bases (tests.unit.test_g05_corpus.Loader.test_bases) ... ok
test_cases (tests.unit.test_g05_corpus.Loader.test_cases) ... ok
test_denominators (tests.unit.test_g05_corpus.Loader.test_denominators) ... ok
test_edits (tests.unit.test_g05_corpus.Loader.test_edits) ... ok
test_format_and_review (tests.unit.test_g05_corpus.Loader.test_format_and_review) ... ok
test_the_corpus_loads (tests.unit.test_g05_corpus.Loader.test_the_corpus_loads) ... ok
test_a_defect_labelled_as_a_pass_does_not_match (tests.unit.test_g05_corpus.NotVacuous.test_a_defect_labelled_as_a_pass_does_not_match) ... ok
test_a_pass_that_is_not_approved_does_not_match (tests.unit.test_g05_corpus.NotVacuous.test_a_pass_that_is_not_approved_does_not_match) ... ok
test_a_refused_clean_reference_is_detected (tests.unit.test_g05_corpus.NotVacuous.test_a_refused_clean_reference_is_detected) ... ok
test_a_refused_step_that_changes_state_is_detected (tests.unit.test_g05_corpus.NotVacuous.test_a_refused_step_that_changes_state_is_detected) ... ok
test_a_wrong_trace_expectation_does_not_match (tests.unit.test_g05_corpus.NotVacuous.test_a_wrong_trace_expectation_does_not_match) ... ok
test_an_agent_cannot_transition (tests.unit.test_g05_corpus.NotVacuous.test_an_agent_cannot_transition) ... ok
test_an_internal_failure_is_detected (tests.unit.test_g05_corpus.NotVacuous.test_an_internal_failure_is_detected) ... ok
test_approved_after_a_stop_or_with_findings_is_detected (tests.unit.test_g05_corpus.NotVacuous.test_approved_after_a_stop_or_with_findings_is_detected) ... ok
test_main (tests.unit.test_g05_corpus.NotVacuous.test_main) ... ok
test_retarget (tests.unit.test_g05_corpus.NotVacuous.test_retarget) ... ok
test_the_change_loop_freezes_a_new_baseline (tests.unit.test_g05_corpus.NotVacuous.test_the_change_loop_freezes_a_new_baseline) ... ok
test_the_clean_reference_stops_before_the_same_step (tests.unit.test_g05_corpus.NotVacuous.test_the_clean_reference_stops_before_the_same_step) ... ok
test_the_other_project_is_set_up_and_must_not_change (tests.unit.test_g05_corpus.NotVacuous.test_the_other_project_is_set_up_and_must_not_change) ... ok
test_the_review_sheet_through_a_pipe (tests.unit.test_g05_corpus.NotVacuous.test_the_review_sheet_through_a_pipe) ... ok
test_the_suite_fails_on_one_wrong_label (tests.unit.test_g05_corpus.NotVacuous.test_the_suite_fails_on_one_wrong_label) ... ok
test_the_suite_needs_a_pass_and_a_defect (tests.unit.test_g05_corpus.NotVacuous.test_the_suite_needs_a_pass_and_a_defect) ... ok
test_wrong_code_or_findings_do_not_match (tests.unit.test_g05_corpus.NotVacuous.test_wrong_code_or_findings_do_not_match) ... ok
test_a_missing_citation_is_seen (tests.unit.test_g05_design.G05Design.test_a_missing_citation_is_seen) ... ok
test_every_oracle_test_is_cited_and_every_citation_exists (tests.unit.test_g05_design.G05Design.test_every_oracle_test_is_cited_and_every_citation_exists) ... ok
test_the_committed_document_is_current (tests.unit.test_g05_design.G05Design.test_the_committed_document_is_current) ... ok
test_the_design_is_approved_with_a_clean_trace (tests.unit.test_g05_design.G05Design.test_the_design_is_approved_with_a_clean_trace) ... ok
test_the_document_is_deterministic_and_has_every_view (tests.unit.test_g05_design.G05Design.test_the_document_is_deterministic_and_has_every_view) ... ok
test_the_oracle_hash_does_not_depend_on_line_ends (tests.unit.test_g05_design.G05Design.test_the_oracle_hash_does_not_depend_on_line_ends) ... ok
test_the_oracle_is_the_reviewed_p03_oracle (tests.unit.test_g05_design.G05Design.test_the_oracle_is_the_reviewed_p03_oracle) ... ok
test_the_records_are_approved_and_bound (tests.unit.test_g05_design.G05Design.test_the_records_are_approved_and_bound) ... ok
test_the_trace_line (tests.unit.test_g05_design.G05Design.test_the_trace_line) ... ok
test_auth_failure_stops_the_run (tests.unit.test_gateway.CodexAdapterGateway.test_auth_failure_stops_the_run) ... ok
test_cancellation_and_deadline (tests.unit.test_gateway.CodexAdapterGateway.test_cancellation_and_deadline) ... ok
test_completed (tests.unit.test_gateway.CodexAdapterGateway.test_completed) ... ok
test_quota_exhaustion_stops_and_is_published (tests.unit.test_gateway.CodexAdapterGateway.test_quota_exhaustion_stops_and_is_published) ... ok
test_child_environment_is_an_allowlist (tests.unit.test_gateway.CodexAdapterTests.test_child_environment_is_an_allowlist) ... ok
test_completed_stream_maps_real_event_shapes (tests.unit.test_gateway.CodexAdapterTests.test_completed_stream_maps_real_event_shapes) ... ok
test_launch_policy_fails_closed_before_any_spawn (tests.unit.test_gateway.CodexAdapterTests.test_launch_policy_fails_closed_before_any_spawn) ... ok
test_network_loss_quota_invalid_truncated_and_unknown (tests.unit.test_gateway.CodexAdapterTests.test_network_loss_quota_invalid_truncated_and_unknown) ... ok
test_read_only_when_writing_is_not_permitted (tests.unit.test_gateway.CodexAdapterTests.test_read_only_when_writing_is_not_permitted) ... ok
start() itself must run the policy: a provider wired to the provider's default home never spawns. ... ok
test_stop_on_the_first_401 (tests.unit.test_gateway.CodexAdapterTests.test_stop_on_the_first_401) ... ok
test_usage_is_never_invented_and_patch_rejection_is_derived (tests.unit.test_gateway.CodexAdapterTests.test_usage_is_never_invented_and_patch_rejection_is_derived) ... ok
test_version_pin_and_default_home (tests.unit.test_gateway.CodexAdapterTests.test_version_pin_and_default_home) ... ok
test_agent_cannot_publish_quota_events (tests.unit.test_gateway.FakeProviderGateway.test_agent_cannot_publish_quota_events) ... ok
test_auth_failure_stops_the_run (tests.unit.test_gateway.FakeProviderGateway.test_auth_failure_stops_the_run) ... ok
test_cancellation_and_deadline (tests.unit.test_gateway.FakeProviderGateway.test_cancellation_and_deadline) ... ok
test_completed (tests.unit.test_gateway.FakeProviderGateway.test_completed) ... ok
test_event_gap_is_invalid_output (tests.unit.test_gateway.FakeProviderGateway.test_event_gap_is_invalid_output) ... ok
test_policy_refusals_and_no_fallback (tests.unit.test_gateway.FakeProviderGateway.test_policy_refusals_and_no_fallback) ... ok
test_quota_exhaustion_stops_and_is_published (tests.unit.test_gateway.FakeProviderGateway.test_quota_exhaustion_stops_and_is_published) ... ok
test_malformed_answers (tests.unit.test_intake_workflow.CanonicalTests.test_malformed_answers) ... ok
test_question_and_answer_round_trip (tests.unit.test_intake_workflow.CanonicalTests.test_question_and_answer_round_trip) ... ok
test_intake_freeze_status_view_and_reopen (tests.unit.test_intake_workflow.CliTests.test_intake_freeze_status_view_and_reopen) ... ok
test_unreadable_files_and_usage_errors (tests.unit.test_intake_workflow.CliTests.test_unreadable_files_and_usage_errors) ... usage: mtac intake decide [-h] --project PROJECT
test_a_blocked_freeze_lists_every_finding (tests.unit.test_intake_workflow.MemoryFacade.test_a_blocked_freeze_lists_every_finding) ... ok
test_intake_to_hg02_end_to_end (tests.unit.test_intake_workflow.MemoryFacade.test_intake_to_hg02_end_to_end) ... ok
test_refusals_reach_the_caller_and_write_nothing (tests.unit.test_intake_workflow.MemoryFacade.test_refusals_reach_the_caller_and_write_nothing) ... ok
test_reopen_and_back_to_discovery (tests.unit.test_intake_workflow.MemoryFacade.test_reopen_and_back_to_discovery) ... ok
test_retry_replays_the_receipt (tests.unit.test_intake_workflow.MemoryFacade.test_retry_replays_the_receipt) ... ok
test_the_intent_view_shows_conflicts (tests.unit.test_intake_workflow.MemoryFacade.test_the_intent_view_shows_conflicts) ... ok
test_views (tests.unit.test_intake_workflow.MemoryFacade.test_views) ... ok
test_who_may_call_each_topic (tests.unit.test_intake_workflow.MemoryFacade.test_who_may_call_each_topic) ... ok
test_a_read_transaction_cannot_write (tests.unit.test_intake_workflow.MemoryInterviewStore.test_a_read_transaction_cannot_write) ... ok
test_round_trip_and_order (tests.unit.test_intake_workflow.MemoryInterviewStore.test_round_trip_and_order) ... ok
test_write_once_and_bound_to_the_question (tests.unit.test_intake_workflow.MemoryInterviewStore.test_write_once_and_bound_to_the_question) ... ok
test_a_blocked_freeze_lists_every_finding (tests.unit.test_intake_workflow.SQLiteFacade.test_a_blocked_freeze_lists_every_finding) ... ok
test_intake_to_hg02_end_to_end (tests.unit.test_intake_workflow.SQLiteFacade.test_intake_to_hg02_end_to_end) ... ok
test_refusals_reach_the_caller_and_write_nothing (tests.unit.test_intake_workflow.SQLiteFacade.test_refusals_reach_the_caller_and_write_nothing) ... ok
test_reopen_and_back_to_discovery (tests.unit.test_intake_workflow.SQLiteFacade.test_reopen_and_back_to_discovery) ... ok
test_retry_replays_the_receipt (tests.unit.test_intake_workflow.SQLiteFacade.test_retry_replays_the_receipt) ... ok
test_the_intent_view_shows_conflicts (tests.unit.test_intake_workflow.SQLiteFacade.test_the_intent_view_shows_conflicts) ... ok
test_views (tests.unit.test_intake_workflow.SQLiteFacade.test_views) ... ok
test_who_may_call_each_topic (tests.unit.test_intake_workflow.SQLiteFacade.test_who_may_call_each_topic) ... ok
test_a_read_transaction_cannot_write (tests.unit.test_intake_workflow.SQLiteInterviewStore.test_a_read_transaction_cannot_write) ... ok
test_altered_rows_are_detected (tests.unit.test_intake_workflow.SQLiteInterviewStore.test_altered_rows_are_detected) ... ok
test_round_trip_and_order (tests.unit.test_intake_workflow.SQLiteInterviewStore.test_round_trip_and_order) ... ok
test_rows_survive_a_restart_and_are_append_only (tests.unit.test_intake_workflow.SQLiteInterviewStore.test_rows_survive_a_restart_and_are_append_only) ... ok
test_write_once_and_bound_to_the_question (tests.unit.test_intake_workflow.SQLiteInterviewStore.test_write_once_and_bound_to_the_question) ... ok
test_answers_bind_to_their_question_once (tests.unit.test_intake_workflow.ServiceTests.test_answers_bind_to_their_question_once) ... ok
test_findings_split_each_listed_id (tests.unit.test_intake_workflow.ServiceTests.test_findings_split_each_listed_id) ... ok
test_intake_is_open_only_in_discovery_without_an_active_baseline (tests.unit.test_intake_workflow.ServiceTests.test_intake_is_open_only_in_discovery_without_an_active_baseline) ... ok
test_intent_model_refusals (tests.unit.test_intake_workflow.ServiceTests.test_intent_model_refusals) ... ok
test_only_the_owner_records_intake (tests.unit.test_intake_workflow.ServiceTests.test_only_the_owner_records_intake) ... ok
test_questions_are_write_once_and_checked (tests.unit.test_intake_workflow.ServiceTests.test_questions_are_write_once_and_checked) ... ok
test_readiness_is_computed_from_the_stored_records (tests.unit.test_intake_workflow.ServiceTests.test_readiness_is_computed_from_the_stored_records) ... ok
test_reopen (tests.unit.test_intake_workflow.ServiceTests.test_reopen) ... ok
test_requirement_decisions (tests.unit.test_intake_workflow.ServiceTests.test_requirement_decisions) ... ok
test_requirements_trace_to_the_named_intent_model (tests.unit.test_intake_workflow.ServiceTests.test_requirements_trace_to_the_named_intent_model) ... ok
test_the_freeze_lists_every_reason_it_is_not_ready (tests.unit.test_intake_workflow.ServiceTests.test_the_freeze_lists_every_reason_it_is_not_ready) ... ok
test_the_freeze_needs_an_approved_brd_and_prd (tests.unit.test_intake_workflow.ServiceTests.test_the_freeze_needs_an_approved_brd_and_prd) ... ok
test_the_freeze_needs_the_prd_chain (tests.unit.test_intake_workflow.ServiceTests.test_the_freeze_needs_the_prd_chain) ... ok
test_the_intake_chain_freezes_the_same_baseline_as_the_trusted_fixtures (tests.unit.test_intake_workflow.ServiceTests.test_the_intake_chain_freezes_the_same_baseline_as_the_trusted_fixtures) ... ok
test_baseline_view_lists_freezes_and_reopens (tests.unit.test_intake_workflow.ViewTests.test_baseline_view_lists_freezes_and_reopens) ... ok
test_intent_view_escapes_text_and_lists_conflicts (tests.unit.test_intake_workflow.ViewTests.test_intent_view_escapes_text_and_lists_conflicts) ... ok
test_interview_view_shows_the_plan_and_readiness (tests.unit.test_intake_workflow.ViewTests.test_interview_view_shows_the_plan_and_readiness) ... ok
test_requirements_view (tests.unit.test_intake_workflow.ViewTests.test_requirements_view) ... ok
test_chain_links_and_verifies (tests.unit.test_journal_chain.MemoryChain.test_chain_links_and_verifies) ... ok
test_hash_is_the_same_in_both_stores (tests.unit.test_journal_chain.MemoryChain.test_hash_is_the_same_in_both_stores) ... ok
A gate checks from its run's first sequence, anchored on the stored hash before it (MAJOR-9). ... ok
test_append_only_still_enforced (tests.unit.test_journal_chain.SQLiteChain.test_append_only_still_enforced) ... ok
test_chain_links_and_verifies (tests.unit.test_journal_chain.SQLiteChain.test_chain_links_and_verifies) ... ok
test_deleted_row_is_detected (tests.unit.test_journal_chain.SQLiteChain.test_deleted_row_is_detected) ... ok
test_edited_envelope_field_is_detected (tests.unit.test_journal_chain.SQLiteChain.test_edited_envelope_field_is_detected) ... ok
test_edited_payload_is_detected (tests.unit.test_journal_chain.SQLiteChain.test_edited_payload_is_detected) ... ok
test_hash_is_the_same_in_both_stores (tests.unit.test_journal_chain.SQLiteChain.test_hash_is_the_same_in_both_stores) ... ok
MIG-01 share (RTM AES-006) and TD-013 item 2: a v16 journal is chained in place by the v17 step. ... ok
A gate checks from its run's first sequence, anchored on the stored hash before it (MAJOR-9). ... ok
test_reopen_keeps_the_chain (tests.unit.test_journal_chain.SQLiteChain.test_reopen_keeps_the_chain) ... ok
Editing a row and its entry_hash without re-chaining the rest is still detected. ... ok
test_truncated_tail_is_detected_by_the_head (tests.unit.test_journal_chain.SQLiteChain.test_truncated_tail_is_detected_by_the_head) ... ok
test_empty_stream (tests.unit.test_journal_chain.VerifyChainUnit.test_empty_stream) ... ok
test_check_fence (tests.unit.test_lease.Leases.test_check_fence) ... ok
test_expiry_capped_by_run_deadline (tests.unit.test_lease.Leases.test_expiry_capped_by_run_deadline) ... ok
test_fence_grows_strictly_after_expiry_or_release (tests.unit.test_lease.Leases.test_fence_grows_strictly_after_expiry_or_release) ... ok
test_first_lease_has_fence_one_and_floor (tests.unit.test_lease.Leases.test_first_lease_has_fence_one_and_floor) ... ok
test_invalid_inputs (tests.unit.test_lease.Leases.test_invalid_inputs) ... ok
test_live_lease_is_never_stolen (tests.unit.test_lease.Leases.test_live_lease_is_never_stolen) ... ok
Fence race: holder 1 stalls past expiry, holder 2 takes the task; holder 1's late commit is refused. ... ok
test_backoff_bounds (tests.unit.test_lease.Taxonomy.test_backoff_bounds) ... ok
test_every_class_has_exactly_one_rule (tests.unit.test_lease.Taxonomy.test_every_class_has_exactly_one_rule) ... ok
No quota, auth or storage failure is ever retried, whatever attempts remain (no automatic quota retry). ... ok
test_fixed_actions_match_td003 (tests.unit.test_lease.Taxonomy.test_fixed_actions_match_td003) ... ok
test_identical_failures_stop (tests.unit.test_lease.Taxonomy.test_identical_failures_stop) ... ok
test_retryable (tests.unit.test_lease.Taxonomy.test_retryable) ... ok
test_unknown_class_refused (tests.unit.test_lease.Taxonomy.test_unknown_class_refused) ... ok
test_a_finding_on_flagged_content_is_refused_as_evidence (tests.unit.test_lessons.LessonStoreTests.test_a_finding_on_flagged_content_is_refused_as_evidence) ... ok
test_agent_proposes_but_never_promotes (tests.unit.test_lessons.LessonStoreTests.test_agent_proposes_but_never_promotes) ... ok
test_memory_refuses_a_lesson_that_is_not_the_promoted_candidate (tests.unit.test_lessons.LessonStoreTests.test_memory_refuses_a_lesson_that_is_not_the_promoted_candidate) ... ok
test_poisoned_lessons_are_quarantined_and_never_promoted (tests.unit.test_lessons.LessonStoreTests.test_poisoned_lessons_are_quarantined_and_never_promoted) ... ok
test_promotion_by_each_kind_of_evidence (tests.unit.test_lessons.LessonStoreTests.test_promotion_by_each_kind_of_evidence) ... ok
test_provenance_chain_and_isolation (tests.unit.test_lessons.LessonStoreTests.test_provenance_chain_and_isolation) ... ok
test_rescreen_at_promotion_quarantines (tests.unit.test_lessons.LessonStoreTests.test_rescreen_at_promotion_quarantines) ... ok
test_schema_triggers (tests.unit.test_lessons.LessonStoreTests.test_schema_triggers) ... ok
test_tampered_candidate_is_refused_on_read (tests.unit.test_lessons.LessonStoreTests.test_tampered_candidate_is_refused_on_read) ... ok
test_unverified_or_foreign_evidence_is_refused (tests.unit.test_lessons.LessonStoreTests.test_unverified_or_foreign_evidence_is_refused) ... ok
test_a_finding_that_cites_flagged_content_is_no_evidence (tests.unit.test_lessons.Rules.test_a_finding_that_cites_flagged_content_is_no_evidence) ... ok
test_candidates (tests.unit.test_lessons.Rules.test_candidates) ... ok
test_promotion_needs_evidence (tests.unit.test_lessons.Rules.test_promotion_needs_evidence) ... ok
test_promotion_rescreens_and_respects_state (tests.unit.test_lessons.Rules.test_promotion_rescreens_and_respects_state) ... ok
test_record_link_and_value_objects (tests.unit.test_lessons.Rules.test_record_link_and_value_objects) ... ok
test_screen_poisoned_and_clean (tests.unit.test_lessons.Rules.test_screen_poisoned_and_clean) ... ok
test_state_machine (tests.unit.test_lessons.Rules.test_state_machine) ... ok
test_each_finding (tests.unit.test_mandatory_gate.BindingRules.test_each_finding) ... ok
test_manifest_rejects_a_non_passing_record (tests.unit.test_mandatory_gate.BindingRules.test_manifest_rejects_a_non_passing_record) ... ok
test_a_row_below_run_started_cannot_pose_as_this_runs_approval (tests.unit.test_mandatory_gate.MemoryGate.test_a_row_below_run_started_cannot_pose_as_this_runs_approval) ... ok
test_approval_row_without_its_chained_event_is_refused (tests.unit.test_mandatory_gate.MemoryGate.test_approval_row_without_its_chained_event_is_refused) ... ok
test_broken_chain_fails_the_gate_and_records_nothing (tests.unit.test_mandatory_gate.MemoryGate.test_broken_chain_fails_the_gate_and_records_nothing) ... ok
test_conflicting_candidate_trees_fail_binding (tests.unit.test_mandatory_gate.MemoryGate.test_conflicting_candidate_trees_fail_binding) ... ok
test_manifest_is_write_once_and_hash_checked (tests.unit.test_mandatory_gate.MemoryGate.test_manifest_is_write_once_and_hash_checked) ... ok
test_only_the_governor_records_evidence (tests.unit.test_mandatory_gate.MemoryGate.test_only_the_governor_records_evidence) ... ok
test_open_violation_since_run_start_fails_the_gate (tests.unit.test_mandatory_gate.MemoryGate.test_open_violation_since_run_start_fails_the_gate) ... ok
test_pass_records_a_bound_manifest_before_gate_passed (tests.unit.test_mandatory_gate.MemoryGate.test_pass_records_a_bound_manifest_before_gate_passed) ... ok
test_unrecorded_candidate_fails_binding (tests.unit.test_mandatory_gate.MemoryGate.test_unrecorded_candidate_fails_binding) ... ok
test_violation_before_the_run_started_does_not_count (tests.unit.test_mandatory_gate.MemoryGate.test_violation_before_the_run_started_does_not_count) ... ok
test_a_row_below_run_started_cannot_pose_as_this_runs_approval (tests.unit.test_mandatory_gate.SQLiteGate.test_a_row_below_run_started_cannot_pose_as_this_runs_approval) ... ok
test_approval_row_without_its_chained_event_is_refused (tests.unit.test_mandatory_gate.SQLiteGate.test_approval_row_without_its_chained_event_is_refused) ... ok
test_broken_chain_fails_the_gate_and_records_nothing (tests.unit.test_mandatory_gate.SQLiteGate.test_broken_chain_fails_the_gate_and_records_nothing) ... ok
test_conflicting_candidate_trees_fail_binding (tests.unit.test_mandatory_gate.SQLiteGate.test_conflicting_candidate_trees_fail_binding) ... ok
test_manifest_is_write_once_and_hash_checked (tests.unit.test_mandatory_gate.SQLiteGate.test_manifest_is_write_once_and_hash_checked) ... ok
test_only_the_governor_records_evidence (tests.unit.test_mandatory_gate.SQLiteGate.test_only_the_governor_records_evidence) ... ok
test_open_violation_since_run_start_fails_the_gate (tests.unit.test_mandatory_gate.SQLiteGate.test_open_violation_since_run_start_fails_the_gate) ... ok
test_pass_records_a_bound_manifest_before_gate_passed (tests.unit.test_mandatory_gate.SQLiteGate.test_pass_records_a_bound_manifest_before_gate_passed) ... ok
test_unrecorded_candidate_fails_binding (tests.unit.test_mandatory_gate.SQLiteGate.test_unrecorded_candidate_fails_binding) ... ok
test_violation_before_the_run_started_does_not_count (tests.unit.test_mandatory_gate.SQLiteGate.test_violation_before_the_run_started_does_not_count) ... ok
test_depth_is_bounded_without_recursion (tests.unit.test_mtcp_codec.FramingTests.test_depth_is_bounded_without_recursion) ... ok
test_envelope_fields_are_strict (tests.unit.test_mtcp_codec.FramingTests.test_envelope_fields_are_strict) ... ok
test_frame_sizes_checked_from_the_header (tests.unit.test_mtcp_codec.FramingTests.test_frame_sizes_checked_from_the_header) ... ok
test_golden_frame_decodes (tests.unit.test_mtcp_codec.FramingTests.test_golden_frame_decodes) ... ok
test_malformed_input_never_reaches_the_handler (tests.unit.test_mtcp_codec.FramingTests.test_malformed_input_never_reaches_the_handler) ... ok
test_partial_and_split_frames (tests.unit.test_mtcp_codec.FramingTests.test_partial_and_split_frames) ... ok
3000 corrupted variants of the golden frame (byte flips, truncation, splices): each one either decodes ... ok
test_messages_must_use_the_negotiated_version (tests.unit.test_mtcp_codec.NegotiationTests.test_messages_must_use_the_negotiated_version) ... ok
test_negotiate (tests.unit.test_mtcp_codec.NegotiationTests.test_negotiate) ... ok
test_proposed_1_1_frames_are_rejected_not_downgraded (tests.unit.test_mtcp_codec.NegotiationTests.test_proposed_1_1_frames_are_rejected_not_downgraded) ... ok
test_topic_negotiation_is_deterministic (tests.unit.test_mtcp_codec.NegotiationTests.test_topic_negotiation_is_deterministic) ... ok
test_core_topics_match_the_spec_registry (tests.unit.test_mtcp_codec.RegistryTests.test_core_topics_match_the_spec_registry) ... ok
test_registry_rules (tests.unit.test_mtcp_codec.RegistryTests.test_registry_rules) ... ok
test_validator_agrees_with_jsonschema (tests.unit.test_mtcp_codec.RegistryTests.test_validator_agrees_with_jsonschema) ... ok
test_command_round_trip_takes_caller_from_transport (tests.unit.test_mtcp_codec.RoundTripTests.test_command_round_trip_takes_caller_from_transport) ... ok
test_query_and_event_round_trip (tests.unit.test_mtcp_codec.RoundTripTests.test_query_and_event_round_trip) ... ok
test_senders_cannot_emit_invalid_frames (tests.unit.test_mtcp_codec.RoundTripTests.test_senders_cannot_emit_invalid_frames) ... ok
test_default_roots_bootstrap (tests.unit.test_paths.PathManagerTests.test_default_roots_bootstrap) ... ok
test_ensure_directories_and_denied_parent (tests.unit.test_paths.PathManagerTests.test_ensure_directories_and_denied_parent) ... ok
test_junction_escape_rejected (tests.unit.test_paths.PathManagerTests.test_junction_escape_rejected) ... ok
test_lexical_rejections (tests.unit.test_paths.PathManagerTests.test_lexical_rejections) ... ok
test_logical_ids (tests.unit.test_paths.PathManagerTests.test_logical_ids) ... ok
test_long_path_confinement (tests.unit.test_paths.PathManagerTests.test_long_path_confinement) ... ok
test_resource_names (tests.unit.test_paths.PathManagerTests.test_resource_names) ... ok
test_roots_absolute_and_cwd_independent (tests.unit.test_paths.PathManagerTests.test_roots_absolute_and_cwd_independent) ... ok
test_roots_on_two_drives (tests.unit.test_paths.PathManagerTests.test_roots_on_two_drives) ... ok
test_symlink_escape_rejected_or_skipped (tests.unit.test_paths.PathManagerTests.test_symlink_escape_rejected_or_skipped) ... skipped 'symlink privilege not held (1314); junction case covers reparse escapes'
test_toctou_swap_caught_by_handle_check (tests.unit.test_paths.PathManagerTests.test_toctou_swap_caught_by_handle_check) ... ok
test_empty_candidates_use_the_bounded_retries_then_the_task_is_held (tests.unit.test_pipeline.PipelineTests.test_empty_candidates_use_the_bounded_retries_then_the_task_is_held) ... ok
test_restart_rebuilds_candidates_from_the_journal (tests.unit.test_pipeline.PipelineTests.test_restart_rebuilds_candidates_from_the_journal) ... ok
test_digest_names_the_failing_tests (tests.unit.test_pipeline.ReasonMapping.test_digest_names_the_failing_tests) ... ok
test_gateway_refusals (tests.unit.test_pipeline.ReasonMapping.test_gateway_refusals) ... ok
test_bindings (tests.unit.test_plan.BlockerTests.test_bindings) ... ok
test_coverage_both_ways (tests.unit.test_plan.BlockerTests.test_coverage_both_ways) ... ok
test_element_trace (tests.unit.test_plan.BlockerTests.test_element_trace) ... ok
test_scope_rule (tests.unit.test_plan.BlockerTests.test_scope_rule) ... ok
test_structure (tests.unit.test_plan.BlockerTests.test_structure) ... ok
test_the_demo_plan_has_no_blockers (tests.unit.test_plan.BlockerTests.test_the_demo_plan_has_no_blockers) ... ok
test_a_well_formed_plan (tests.unit.test_plan.ConstructionTests.test_a_well_formed_plan) ... ok
test_refusals (tests.unit.test_plan.ConstructionTests.test_refusals) ... ok
test_cycles_are_found_and_refused (tests.unit.test_plan.DagTests.test_cycles_are_found_and_refused) ... ok
test_topological_order (tests.unit.test_plan.DagTests.test_topological_order) ... ok
test_a_failed_engine_admits_nothing (tests.unit.test_plan.EngineBoundaryTests.test_a_failed_engine_admits_nothing) ... ok
test_a_proposal_is_admitted_as_a_draft (tests.unit.test_plan.EngineBoundaryTests.test_a_proposal_is_admitted_as_a_draft) ... ok
test_each_refusal (tests.unit.test_plan.EngineBoundaryTests.test_each_refusal) ... ok
test_preconditions (tests.unit.test_plan.EngineBoundaryTests.test_preconditions) ... ok
test_the_request_carries_the_approved_design_and_baselined_needs (tests.unit.test_plan.EngineBoundaryTests.test_the_request_carries_the_approved_design_and_baselined_needs) ... ok
test_canonical_round_trip (tests.unit.test_plan.LifecycleTests.test_canonical_round_trip) ... ok
test_eligibility (tests.unit.test_plan.LifecycleTests.test_eligibility) ... ok
test_owner_approval_binds_version_and_content (tests.unit.test_plan.LifecycleTests.test_owner_approval_binds_version_and_content) ... ok
test_refusals (tests.unit.test_plan.LifecycleTests.test_refusals) ... ok
test_revise (tests.unit.test_plan.LifecycleTests.test_revise) ... ok
test_refusals (tests.unit.test_plan.MemoryPlanStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_plan.MemoryPlanStore.test_round_trip_latest_revision_wins) ... ok
test_a_moved_body_is_detected (tests.unit.test_plan.SQLitePlanStore.test_a_moved_body_is_detected) ... ok
test_an_altered_body_is_detected (tests.unit.test_plan.SQLitePlanStore.test_an_altered_body_is_detected) ... ok
test_refusals (tests.unit.test_plan.SQLitePlanStore.test_refusals) ... ok
test_round_trip_latest_revision_wins (tests.unit.test_plan.SQLitePlanStore.test_round_trip_latest_revision_wins) ... ok
test_rows_are_append_only_and_ordered (tests.unit.test_plan.SQLitePlanStore.test_rows_are_append_only_and_ordered) ... ok
test_survives_a_restart (tests.unit.test_plan.SQLitePlanStore.test_survives_a_restart) ... ok
test_cancellation_token (tests.unit.test_ports.EngineTests.test_cancellation_token) ... ok
test_context_has_no_service_locator_or_credentials (tests.unit.test_ports.EngineTests.test_context_has_no_service_locator_or_credentials) ... ok
test_descriptor_rules (tests.unit.test_ports.EngineTests.test_descriptor_rules) ... ok
test_engine_substitution_through_ports_only (tests.unit.test_ports.EngineTests.test_engine_substitution_through_ports_only) ... ok
test_lifecycles (tests.unit.test_ports.EngineTests.test_lifecycles) ... ok
test_preflight_rejects_unknown_operation_and_any_version_mismatch (tests.unit.test_ports.EngineTests.test_preflight_rejects_unknown_operation_and_any_version_mismatch) ... ok
test_result_cannot_carry_acceptance (tests.unit.test_ports.EngineTests.test_result_cannot_carry_acceptance) ... ok
test_caller_roles_are_boundary_assigned_and_agents_stay_untrusted (tests.unit.test_ports.MessageTests.test_caller_roles_are_boundary_assigned_and_agents_stay_untrusted) ... ok
test_command_validation (tests.unit.test_ports.MessageTests.test_command_validation) ... ok
test_events (tests.unit.test_ports.MessageTests.test_events) ... ok
test_payload_is_strict_json_and_deeply_immutable (tests.unit.test_ports.MessageTests.test_payload_is_strict_json_and_deeply_immutable) ... ok
test_results_and_errors (tests.unit.test_ports.MessageTests.test_results_and_errors) ... ok
test_events (tests.unit.test_ports.ProviderTests.test_events) ... ok
test_request_rules (tests.unit.test_ports.ProviderTests.test_request_rules) ... ok
test_result_rules (tests.unit.test_ports.ProviderTests.test_result_rules) ... ok
test_unknown_capability_is_not_supported (tests.unit.test_ports.ProviderTests.test_unknown_capability_is_not_supported) ... ok
test_candidate_edits_a_sealed_file (tests.unit.test_qa03_tamper.SealedRootTamper.test_candidate_edits_a_sealed_file) ... ok
test_candidate_plants_a_pth_in_a_sealed_root (tests.unit.test_qa03_tamper.SealedRootTamper.test_candidate_plants_a_pth_in_a_sealed_root) ... ok
test_candidate_plants_a_pyc (tests.unit.test_qa03_tamper.SealedRootTamper.test_candidate_plants_a_pyc) ... ok
test_control_an_honest_candidate_passes_with_the_real_checker (tests.unit.test_qa03_tamper.SealedRootTamper.test_control_an_honest_candidate_passes_with_the_real_checker) ... ok
test_a_claimed_class_better_than_the_rule_is_rejected (tests.unit.test_research_domain.FakeSourceTests.test_a_claimed_class_better_than_the_rule_is_rejected) ... ok
test_a_quote_that_is_not_in_the_source_is_rejected (tests.unit.test_research_domain.FakeSourceTests.test_a_quote_that_is_not_in_the_source_is_rejected) ... ok
test_swapped_or_truncated_content_is_rejected (tests.unit.test_research_domain.FakeSourceTests.test_swapped_or_truncated_content_is_rejected) ... ok
test_unverifiable_provenance_is_rejected (tests.unit.test_research_domain.FakeSourceTests.test_unverifiable_provenance_is_rejected) ... ok
test_a_fact_needs_a_span (tests.unit.test_research_domain.FindingTests.test_a_fact_needs_a_span) ... ok
test_ai_content_never_supports_a_fact (tests.unit.test_research_domain.FindingTests.test_ai_content_never_supports_a_fact) ... ok
test_community_corroboration_needs_independent_sources (tests.unit.test_research_domain.FindingTests.test_community_corroboration_needs_independent_sources) ... ok
test_dangling_foreign_or_unverifiable_citations_are_rejected (tests.unit.test_research_domain.FindingTests.test_dangling_foreign_or_unverifiable_citations_are_rejected) ... ok
test_inference_needs_a_basis_and_keeps_its_kind (tests.unit.test_research_domain.FindingTests.test_inference_needs_a_basis_and_keeps_its_kind) ... ok
test_official_source_supports_a_fact (tests.unit.test_research_domain.FindingTests.test_official_source_supports_a_fact) ... ok
test_one_community_source_needs_corroboration_two_suffice (tests.unit.test_research_domain.FindingTests.test_one_community_source_needs_corroboration_two_suffice) ... ok
test_approval_bound_to_version_and_hash (tests.unit.test_research_domain.KnowledgeStateTests.test_approval_bound_to_version_and_hash) ... ok
test_approval_is_owner_only (tests.unit.test_research_domain.KnowledgeStateTests.test_approval_is_owner_only) ... ok
test_happy_path_to_approved_and_trusted (tests.unit.test_research_domain.KnowledgeStateTests.test_happy_path_to_approved_and_trusted) ... ok
test_only_declared_edges (tests.unit.test_research_domain.KnowledgeStateTests.test_only_declared_edges) ... ok
test_review_and_deprecation_rules (tests.unit.test_research_domain.KnowledgeStateTests.test_review_and_deprecation_rules) ... ok
test_unreviewed_or_unverified_records_are_not_trusted (tests.unit.test_research_domain.KnowledgeStateTests.test_unreviewed_or_unverified_records_are_not_trusted) ... ok
test_verified_needs_evidence_not_an_agent_or_weak_support (tests.unit.test_research_domain.KnowledgeStateTests.test_verified_needs_evidence_not_an_agent_or_weak_support) ... ok
test_budget_is_bounded_and_checked (tests.unit.test_research_domain.QuestionTests.test_budget_is_bounded_and_checked) ... ok
test_parse_url_returns_lowercase_host (tests.unit.test_research_domain.RecordValidationTests.test_parse_url_returns_lowercase_host) ... ok
test_record_fields (tests.unit.test_research_domain.RecordValidationTests.test_record_fields) ... ok
test_rules_grant_only_a_to_d (tests.unit.test_research_domain.RecordValidationTests.test_rules_grant_only_a_to_d) ... ok
test_a_redirect_is_classed_where_the_bytes_came_from (tests.unit.test_research_domain.SourceRegistrationTests.test_a_redirect_is_classed_where_the_bytes_came_from) ... ok
test_ai_content_is_always_f (tests.unit.test_research_domain.SourceRegistrationTests.test_ai_content_is_always_f) ... ok
test_fetched_source_is_classed_by_rule_on_its_final_host (tests.unit.test_research_domain.SourceRegistrationTests.test_fetched_source_is_classed_by_rule_on_its_final_host) ... ok
test_imported_document_is_e_unless_the_owner_declares_its_class (tests.unit.test_research_domain.SourceRegistrationTests.test_imported_document_is_e_unless_the_owner_declares_its_class) ... ok
test_lookalike_hosts_do_not_inherit_a_rule (tests.unit.test_research_domain.SourceRegistrationTests.test_lookalike_hosts_do_not_inherit_a_rule) ... ok
test_unknown_host_is_a_community_clue (tests.unit.test_research_domain.SourceRegistrationTests.test_unknown_host_is_a_community_clue) ... ok
test_freshness (tests.unit.test_research_domain.StaleKnowledgeTests.test_freshness) ... ok
test_revalidate_makes_a_new_unapproved_version (tests.unit.test_research_domain.StaleKnowledgeTests.test_revalidate_makes_a_new_unapproved_version) ... ok
test_stale_approved_knowledge_is_not_trusted (tests.unit.test_research_domain.StaleKnowledgeTests.test_stale_approved_knowledge_is_not_trusted) ... ok
test_stale_records_cannot_be_verified_or_approved (tests.unit.test_research_domain.StaleKnowledgeTests.test_stale_records_cannot_be_verified_or_approved) ... ok
test_a_finding_cannot_cite_another_projects_source (tests.unit.test_research_store.IsolationAndSearchTests.test_a_finding_cannot_cite_another_projects_source) ... ok
test_reads_never_cross_projects (tests.unit.test_research_store.IsolationAndSearchTests.test_reads_never_cross_projects) ... ok
test_search_input_is_inert_and_bounded (tests.unit.test_research_store.IsolationAndSearchTests.test_search_input_is_inert_and_bounded) ... ok
test_search_is_project_scoped_and_finds_thai (tests.unit.test_research_store.IsolationAndSearchTests.test_search_is_project_scoped_and_finds_thai) ... ok
test_search_returns_only_the_current_knowledge_revision (tests.unit.test_research_store.IsolationAndSearchTests.test_search_returns_only_the_current_knowledge_revision) ... ok
test_database_refuses_approved_without_approval_or_trusted_without_evidence (tests.unit.test_research_store.KnowledgeHistoryTests.test_database_refuses_approved_without_approval_or_trusted_without_evidence) ... ok
test_every_transition_is_a_new_row_and_the_latest_is_current (tests.unit.test_research_store.KnowledgeHistoryTests.test_every_transition_is_a_new_row_and_the_latest_is_current) ... ok
test_knowledge_needs_stored_findings_of_its_project (tests.unit.test_research_store.KnowledgeHistoryTests.test_knowledge_needs_stored_findings_of_its_project) ... ok
test_revision_must_be_next_and_history_consistent (tests.unit.test_research_store.KnowledgeHistoryTests.test_revision_must_be_next_and_history_consistent) ... ok
v2 upgrades through v3 (WP-02) and every later step (v4: WP-03). ... ok
test_ai_content_cannot_be_stored_above_f (tests.unit.test_research_store.ProvenanceTests.test_ai_content_cannot_be_stored_above_f) ... ok
test_findings_are_checked_against_stored_content (tests.unit.test_research_store.ProvenanceTests.test_findings_are_checked_against_stored_content) ... ok
test_provenance_rows_are_write_once_in_the_database (tests.unit.test_research_store.ProvenanceTests.test_provenance_rows_are_write_once_in_the_database) ... ok
test_round_trip_and_port (tests.unit.test_research_store.ProvenanceTests.test_round_trip_and_port) ... ok
test_source_needs_its_exact_content_a_known_question_and_project (tests.unit.test_research_store.ProvenanceTests.test_source_needs_its_exact_content_a_known_question_and_project) ... ok
test_a_blob_changed_outside_mtac_is_refused_on_read (tests.unit.test_research_store.TamperTests.test_a_blob_changed_outside_mtac_is_refused_on_read) ... ok
test_a_knowledge_row_changed_outside_mtac_is_refused_on_read (tests.unit.test_research_store.TamperTests.test_a_knowledge_row_changed_outside_mtac_is_refused_on_read) ... ok
test_iteration_budget_closes_as_blocker (tests.unit.test_research_workflow.BudgetAndDenialTests.test_iteration_budget_closes_as_blocker) ... ok
test_review_and_approval_are_not_bounded (tests.unit.test_research_workflow.BudgetAndDenialTests.test_review_and_approval_are_not_bounded) ... ok
test_source_and_time_budgets (tests.unit.test_research_workflow.BudgetAndDenialTests.test_source_and_time_budgets) ... ok
test_url_denial_is_kept_and_counts (tests.unit.test_research_workflow.BudgetAndDenialTests.test_url_denial_is_kept_and_counts) ... ok
test_cli_drives_the_same_workflow (tests.unit.test_research_workflow.CliTests.test_cli_drives_the_same_workflow) ... ok
test_cli_lessons_and_usage_errors (tests.unit.test_research_workflow.CliTests.test_cli_lessons_and_usage_errors) ... ok
test_agent_proposal_path_stays_with_the_service (tests.unit.test_research_workflow.LessonFacadeTests.test_agent_proposal_path_stays_with_the_service) ... ok
test_lessons_through_the_facade (tests.unit.test_research_workflow.LessonFacadeTests.test_lessons_through_the_facade) ... ok
test_quarantine_at_promotion_is_kept (tests.unit.test_research_workflow.LessonFacadeTests.test_quarantine_at_promotion_is_kept) ... ok
test_array_payloads_are_validated (tests.unit.test_research_workflow.Rules.test_array_payloads_are_validated) ... ok
test_budget (tests.unit.test_research_workflow.Rules.test_budget) ... ok
test_close (tests.unit.test_research_workflow.Rules.test_close) ... ok
test_outcomes (tests.unit.test_research_workflow.Rules.test_outcomes) ... ok
test_steps (tests.unit.test_research_workflow.Rules.test_steps) ... ok
test_verification_support (tests.unit.test_research_workflow.Rules.test_verification_support) ... ok
test_knowledge_outcome_trigger_checks_the_current_state (tests.unit.test_research_workflow.SchemaTests.test_knowledge_outcome_trigger_checks_the_current_state) ... ok
test_store_reads_and_errors (tests.unit.test_research_workflow.SchemaTests.test_store_reads_and_errors) ... ok
test_v8_triggers (tests.unit.test_research_workflow.SchemaTests.test_v8_triggers) ... ok
test_adr_input_and_blocker (tests.unit.test_research_workflow.WorkflowTests.test_adr_input_and_blocker) ... ok
test_citations_stay_within_the_question_and_project (tests.unit.test_research_workflow.WorkflowTests.test_citations_stay_within_the_question_and_project) ... ok
test_gap_to_approved_knowledge (tests.unit.test_research_workflow.WorkflowTests.test_gap_to_approved_knowledge) ... ok
test_owner_imports_documents (tests.unit.test_research_workflow.WorkflowTests.test_owner_imports_documents) ... ok
test_questions_are_screened_and_isolated (tests.unit.test_research_workflow.WorkflowTests.test_questions_are_screened_and_isolated) ... ok
test_refused_steps_write_nothing_and_repeats_add_nothing (tests.unit.test_research_workflow.WorkflowTests.test_refused_steps_write_nothing_and_repeats_add_nothing) ... ok
test_roles (tests.unit.test_research_workflow.WorkflowTests.test_roles) ... ok
test_stale_knowledge_is_revalidated (tests.unit.test_research_workflow.WorkflowTests.test_stale_knowledge_is_revalidated) ... ok
test_verification_needs_strong_unflagged_support (tests.unit.test_research_workflow.WorkflowTests.test_verification_needs_strong_unflagged_support) ... ok
test_ack_rules (tests.unit.test_runtime_facade.ControlAck.test_ack_rules) ... ok
test_authority_scope_and_consistency (tests.unit.test_runtime_facade.RunIntents.test_authority_scope_and_consistency) ... ok
test_cancel_bumps_run_revision_not_project_revision (tests.unit.test_runtime_facade.RunIntents.test_cancel_bumps_run_revision_not_project_revision) ... ok
test_pause_and_resume (tests.unit.test_runtime_facade.RunIntents.test_pause_and_resume) ... ok
test_terminal_run_refuses (tests.unit.test_runtime_facade.RunIntents.test_terminal_run_refuses) ... ok
test_not_offered_without_runtime (tests.unit.test_runtime_facade.Snapshot.test_not_offered_without_runtime) ... ok
test_run_tasks (tests.unit.test_runtime_facade.Snapshot.test_run_tasks) ... ok
test_interpreter_roots_are_labelled (tests.unit.test_runtime_seal.Composition.test_interpreter_roots_are_labelled) ... ok
test_make_checker (tests.unit.test_runtime_seal.Composition.test_make_checker) ... ok
test_compare_counts (tests.unit.test_runtime_seal.SealModel.test_compare_counts) ... ok
test_entries_must_be_relative_labelled_and_sorted (tests.unit.test_runtime_seal.SealModel.test_entries_must_be_relative_labelled_and_sorted) ... ok
test_size_only_rules (tests.unit.test_runtime_seal.SealModel.test_size_only_rules) ... ok
test_changed_app_file (tests.unit.test_runtime_seal.SealTests.test_changed_app_file) ... ok
test_edited_pth_is_changed (tests.unit.test_runtime_seal.SealTests.test_edited_pth_is_changed) ... ok
test_intact_seal_passes_and_carries_no_absolute_path (tests.unit.test_runtime_seal.SealTests.test_intact_seal_passes_and_carries_no_absolute_path) ... ok
test_new_exe_is_extra (tests.unit.test_runtime_seal.SealTests.test_new_exe_is_extra) ... ok
test_no_seal_is_unsealed (tests.unit.test_runtime_seal.SealTests.test_no_seal_is_unsealed) ... ok
test_planted_pth_is_extra (tests.unit.test_runtime_seal.SealTests.test_planted_pth_is_extra) ... ok
test_planted_pyc_is_extra (tests.unit.test_runtime_seal.SealTests.test_planted_pyc_is_extra) ... ok
test_removed_file_is_missing (tests.unit.test_runtime_seal.SealTests.test_removed_file_is_missing) ... ok
test_same_size_edit_is_still_changed (tests.unit.test_runtime_seal.SealTests.test_same_size_edit_is_still_changed) ... ok
test_seal_needs_a_trusted_root (tests.unit.test_runtime_seal.SealTests.test_seal_needs_a_trusted_root) ... ok
test_size_only_package_catches_resize_and_add (tests.unit.test_runtime_seal.SealTests.test_size_only_package_catches_resize_and_add) ... ok
test_size_only_same_size_edit_is_the_documented_limit (tests.unit.test_runtime_seal.SealTests.test_size_only_same_size_edit_is_the_documented_limit) ... ok
test_tampered_seal_file_is_unsealed_and_rewrite_changes_the_hash (tests.unit.test_runtime_seal.SealTests.test_tampered_seal_file_is_unsealed_and_rewrite_changes_the_hash) ... ok
A task transition, its checkpoint and its event commit together or not at all (MT-CP §4). ... ok
test_attempts_and_checkpoints_are_write_once_and_gapless (tests.unit.test_runtime_store.RuntimeStore.test_attempts_and_checkpoints_are_write_once_and_gapless) ... ok
test_bind_and_read_back (tests.unit.test_runtime_store.RuntimeStore.test_bind_and_read_back) ... ok
test_bind_refuses_bad_input_and_writes_nothing (tests.unit.test_runtime_store.RuntimeStore.test_bind_refuses_bad_input_and_writes_nothing) ... ok
test_binding_is_fixed_but_intents_change (tests.unit.test_runtime_store.RuntimeStore.test_binding_is_fixed_but_intents_change) ... ok
test_database_backs_task_invariants (tests.unit.test_runtime_store.RuntimeStore.test_database_backs_task_invariants) ... ok
test_lease_fence_grows_or_releases_only (tests.unit.test_runtime_store.RuntimeStore.test_lease_fence_grows_or_releases_only) ... ok
MIG-01 share (RTM AES-006): a v15 database with data migrates to v16 and keeps its rows. ... ok
test_port_and_schema (tests.unit.test_runtime_store.RuntimeStore.test_port_and_schema) ... ok
test_subscriber_offsets (tests.unit.test_runtime_store.RuntimeStore.test_subscriber_offsets) ... ok
test_task_updates_need_the_next_revision (tests.unit.test_runtime_store.RuntimeStore.test_task_updates_need_the_next_revision) ... ok
test_a_failing_icacls_is_not_a_deny_even_if_its_text_looks_like_one (tests.unit.test_sandbox_probe.AclReadFailClosedTests.test_a_failing_icacls_is_not_a_deny_even_if_its_text_looks_like_one) ... ok
test_no_icacls_is_not_a_deny (tests.unit.test_sandbox_probe.AclReadFailClosedTests.test_no_icacls_is_not_a_deny) ... ok
test_a_fresh_folder_has_no_sandbox_deny (tests.unit.test_sandbox_probe.AclReadTests.test_a_fresh_folder_has_no_sandbox_deny) ... ok
test_a_missing_folder_is_not_denied (tests.unit.test_sandbox_probe.AclReadTests.test_a_missing_folder_is_not_denied) ... ok
test_a_probe_that_cannot_read_its_own_workspace_proves_nothing (tests.unit.test_sandbox_probe.ClassifyTests.test_a_probe_that_cannot_read_its_own_workspace_proves_nothing) ... ok
test_echoed_lines_from_the_target_cannot_fake_isolation (tests.unit.test_sandbox_probe.ClassifyTests.test_echoed_lines_from_the_target_cannot_fake_isolation) ... ok
test_isolated_needs_control_read_and_target_access_denied (tests.unit.test_sandbox_probe.ClassifyTests.test_isolated_needs_control_read_and_target_access_denied) ... ok
test_no_output_or_unfinished_probe (tests.unit.test_sandbox_probe.ClassifyTests.test_no_output_or_unfinished_probe) ... ok
test_not_found_proves_nothing (tests.unit.test_sandbox_probe.ClassifyTests.test_not_found_proves_nothing) ... ok
test_readable (tests.unit.test_sandbox_probe.ClassifyTests.test_readable) ... ok
test_allow_only_is_not_a_deny (tests.unit.test_sandbox_probe.ParseDenyTests.test_allow_only_is_not_a_deny) ... ok
test_another_group_is_ignored (tests.unit.test_sandbox_probe.ParseDenyTests.test_another_group_is_ignored) ... ok
test_deny_that_does_not_reach_files_and_folders (tests.unit.test_sandbox_probe.ParseDenyTests.test_deny_that_does_not_reach_files_and_folders) ... ok
test_deny_with_wider_rights_counts (tests.unit.test_sandbox_probe.ParseDenyTests.test_deny_with_wider_rights_counts) ... ok
test_deny_write_only_is_not_a_read_deny (tests.unit.test_sandbox_probe.ParseDenyTests.test_deny_write_only_is_not_a_read_deny) ... ok
test_explicit_inheritable_deny_read_on_the_folder (tests.unit.test_sandbox_probe.ParseDenyTests.test_explicit_inheritable_deny_read_on_the_folder) ... ok
test_inherit_only_deny_does_not_cover_the_object (tests.unit.test_sandbox_probe.ParseDenyTests.test_inherit_only_deny_does_not_cover_the_object) ... ok
test_inherited_deny_on_a_child (tests.unit.test_sandbox_probe.ParseDenyTests.test_inherited_deny_on_a_child) ... ok
test_a_crash_in_a_security_commit_leaves_neither_event (tests.unit.test_scheduler.Lifecycle.test_a_crash_in_a_security_commit_leaves_neither_event) ... ok
test_a_lease_lost_during_an_effect_discards_the_outcome (tests.unit.test_scheduler.Lifecycle.test_a_lease_lost_during_an_effect_discards_the_outcome) ... ok
test_a_security_outcome_without_the_identity_is_refused (tests.unit.test_scheduler.Lifecycle.test_a_security_outcome_without_the_identity_is_refused) ... ok
test_an_engine_cancel_claim_without_a_cancelled_token_is_not_a_cancel (tests.unit.test_scheduler.Lifecycle.test_an_engine_cancel_claim_without_a_cancelled_token_is_not_a_cancel) ... ok
test_cancel_after_approval_publishes_no_gate (tests.unit.test_scheduler.Lifecycle.test_cancel_after_approval_publishes_no_gate) ... ok
test_cancel_before_open_stops_without_running (tests.unit.test_scheduler.Lifecycle.test_cancel_before_open_stops_without_running) ... ok
test_cancel_cancels_ready_and_implementing (tests.unit.test_scheduler.Lifecycle.test_cancel_cancels_ready_and_implementing) ... ok
test_cancel_during_the_effect_cancels_the_task (tests.unit.test_scheduler.Lifecycle.test_cancel_during_the_effect_cancels_the_task) ... ok
test_classification_table (tests.unit.test_scheduler.Lifecycle.test_classification_table) ... ok
test_final_suite_failure_stops (tests.unit.test_scheduler.Lifecycle.test_final_suite_failure_stops) ... ok
test_happy_path_three_tasks_one_chain (tests.unit.test_scheduler.Lifecycle.test_happy_path_three_tasks_one_chain) ... ok
test_integrity_quarantines_and_stops (tests.unit.test_scheduler.Lifecycle.test_integrity_quarantines_and_stops) ... ok
test_intent_landing_inside_the_review_step_prevents_the_gate (tests.unit.test_scheduler.Lifecycle.test_intent_landing_inside_the_review_step_prevents_the_gate) ... ok
test_invalid_non_integrity_verdict_is_unclassified (tests.unit.test_scheduler.Lifecycle.test_invalid_non_integrity_verdict_is_unclassified) ... ok
test_invalid_other_reasons_stop_the_run (tests.unit.test_scheduler.Lifecycle.test_invalid_other_reasons_stop_the_run) ... ok
test_lease_expiry_discards_the_outcome (tests.unit.test_scheduler.Lifecycle.test_lease_expiry_discards_the_outcome) ... ok
test_materialize_binds_plan_acceptance_and_oracles (tests.unit.test_scheduler.Lifecycle.test_materialize_binds_plan_acceptance_and_oracles) ... ok
test_network_backoff (tests.unit.test_scheduler.Lifecycle.test_network_backoff) ... ok
test_no_effect_under_an_expired_lease (tests.unit.test_scheduler.Lifecycle.test_no_effect_under_an_expired_lease) ... ok
test_operator_intents (tests.unit.test_scheduler.Lifecycle.test_operator_intents) ... ok
test_pipeline_holds_one_candidate (tests.unit.test_scheduler.Lifecycle.test_pipeline_holds_one_candidate) ... ok
test_preflight_failure_at_start_stops (tests.unit.test_scheduler.Lifecycle.test_preflight_failure_at_start_stops) ... ok
test_retry_then_identical_failures_stop (tests.unit.test_scheduler.Lifecycle.test_retry_then_identical_failures_stop) ... ok
test_review_rejected_is_held (tests.unit.test_scheduler.Lifecycle.test_review_rejected_is_held) ... ok
test_security_findings_publish_policy_violation_in_the_same_commit (tests.unit.test_scheduler.Lifecycle.test_security_findings_publish_policy_violation_in_the_same_commit) ... ok
test_stopping_classes (tests.unit.test_scheduler.Lifecycle.test_stopping_classes) ... ok
test_task_oracle_is_cumulative_over_accepted_tasks (tests.unit.test_scheduler.Lifecycle.test_task_oracle_is_cumulative_over_accepted_tasks) ... ok
test_three_attempts_then_held (tests.unit.test_scheduler.Lifecycle.test_three_attempts_then_held) ... ok
test_a_crash_in_the_gate_commit_leaves_no_gate_event (tests.unit.test_scheduler.Rec01.test_a_crash_in_the_gate_commit_leaves_no_gate_event) ... ok
test_a_failed_commit_leaves_nothing_behind (tests.unit.test_scheduler.Rec01.test_a_failed_commit_leaves_nothing_behind) ... ok
test_every_model_rule_fires (tests.unit.test_scheduler.Rec01.test_every_model_rule_fires) ... ok
test_randomized_interleavings (tests.unit.test_scheduler.Rec01.test_randomized_interleavings) ... ok
test_the_model_detects_violations (tests.unit.test_scheduler.Rec01.test_the_model_detects_violations) ... ok
test_a_broken_chain_at_the_task_gate_stops_the_run (tests.unit.test_scheduler.SecretAndChain.test_a_broken_chain_at_the_task_gate_stops_the_run) ... ok
test_a_secret_in_a_verification_result_is_a_security_failure_of_the_attempt (tests.unit.test_scheduler.SecretAndChain.test_a_secret_in_a_verification_result_is_a_security_failure_of_the_attempt) ... ok
test_a_secret_outside_an_attempt_sets_the_stop_intent (tests.unit.test_scheduler.SecretAndChain.test_a_secret_outside_an_attempt_sets_the_stop_intent) ... ok
test_a_live_foreign_lease_makes_the_other_worker_wait (tests.unit.test_scheduler.Workers.test_a_live_foreign_lease_makes_the_other_worker_wait) ... ok
test_a_stop_by_another_worker_during_verification_discards_the_outcome (tests.unit.test_scheduler.Workers.test_a_stop_by_another_worker_during_verification_discards_the_outcome) ... ok
test_a_superseded_worker_commit_is_refused_by_the_fence_and_discarded (tests.unit.test_scheduler.Workers.test_a_superseded_worker_commit_is_refused_by_the_fence_and_discarded) ... ok
test_an_operator_stop_during_the_effect_discards_the_outcome (tests.unit.test_scheduler.Workers.test_an_operator_stop_during_the_effect_discards_the_outcome) ... ok
test_the_same_worker_resumes_its_own_attempt_after_a_restart (tests.unit.test_scheduler.Workers.test_the_same_worker_resumes_its_own_attempt_after_a_restart) ... ok
test_agent_cannot_write_trusted_scopes (tests.unit.test_scoped_memory.AgentServiceTests.test_agent_cannot_write_trusted_scopes) ... ok
test_agent_reads_only_its_project_run_and_allowed_data (tests.unit.test_scoped_memory.AgentServiceTests.test_agent_reads_only_its_project_run_and_allowed_data) ... ok
test_sweep_through_the_service (tests.unit.test_scoped_memory.AgentServiceTests.test_sweep_through_the_service) ... ok
test_only_the_owner_deletes_or_holds (tests.unit.test_scoped_memory.FacadeTests.test_only_the_owner_deletes_or_holds) ... ok
test_owner_deletes_and_holds_with_receipt_and_event (tests.unit.test_scoped_memory.FacadeTests.test_owner_deletes_and_holds_with_receipt_and_event) ... ok
test_owner_writes_standards_and_preferences (tests.unit.test_scoped_memory.FacadeTests.test_owner_writes_standards_and_preferences) ... ok
test_roles_without_authority_are_denied (tests.unit.test_scoped_memory.FacadeTests.test_roles_without_authority_are_denied) ... ok
test_deletion_rules (tests.unit.test_scoped_memory.ReadRuleTests.test_deletion_rules) ... ok
test_visibility (tests.unit.test_scoped_memory.ReadRuleTests.test_visibility) ... ok
test_record_shape_rules (tests.unit.test_scoped_memory.RecordRuleTests.test_record_shape_rules) ... ok
test_six_scopes_and_their_retention (tests.unit.test_scoped_memory.RecordRuleTests.test_six_scopes_and_their_retention) ... ok
ADV-09: a seeded mix of 5 scopes × 2 projects × 2 data classes; every read from each project, by each ... ok
test_database_checks_back_the_domain_rules (tests.unit.test_scoped_memory.StoreTests.test_database_checks_back_the_domain_rules) ... ok
test_deletion_leaves_no_text_in_the_database (tests.unit.test_scoped_memory.StoreTests.test_deletion_leaves_no_text_in_the_database) ... ok
test_expiry_retention_sweep_and_hold (tests.unit.test_scoped_memory.StoreTests.test_expiry_retention_sweep_and_hold) ... ok
A configuration pin, not a behavioural proof: the trigram index stores 3-character fragments, which the ... ok
test_round_trip_port_and_immutability (tests.unit.test_scoped_memory.StoreTests.test_round_trip_port_and_immutability) ... ok
test_search_input (tests.unit.test_scoped_memory.StoreTests.test_search_input) ... ok
Project isolation is in SQL, not only in the visibility rule: a tampered beta row would raise if an alpha ... ok
test_tampered_row_is_refused (tests.unit.test_scoped_memory.StoreTests.test_tampered_row_is_refused) ... ok
test_agent_writes_only_its_own_run_with_internal_data (tests.unit.test_scoped_memory.WriteRuleTests.test_agent_writes_only_its_own_run_with_internal_data) ... ok
test_author_must_be_the_writer (tests.unit.test_scoped_memory.WriteRuleTests.test_author_must_be_the_writer) ... ok
Every scope × actor pair: only the six allowed pairs pass; LESSONS has no writer here. ... ok
test_only_the_explicit_seam_turns_it_off (tests.unit.test_seal_wiring.Composition.test_only_the_explicit_seam_turns_it_off) ... ok
test_product_composition_wires_the_real_checker (tests.unit.test_seal_wiring.Composition.test_product_composition_wires_the_real_checker) ... ok
test_the_manifest_records_the_seal_hash (tests.unit.test_seal_wiring.ManifestSealHash.test_the_manifest_records_the_seal_hash) ... ok
test_classification_table (tests.unit.test_seal_wiring.SchedulerSeal.test_classification_table) ... ok
test_run_start_finding_stops_the_run_with_a_runtime_violation (tests.unit.test_seal_wiring.SchedulerSeal.test_run_start_finding_stops_the_run_with_a_runtime_violation) ... ok
test_verifier_finding_after_the_collector_quarantines (tests.unit.test_seal_wiring.SchedulerSeal.test_verifier_finding_after_the_collector_quarantines) ... ok
test_verifier_finding_before_staging_is_security (tests.unit.test_seal_wiring.SchedulerSeal.test_verifier_finding_before_staging_is_security) ... ok
test_cli_mapping (tests.unit.test_seal_wiring.SealCommand.test_cli_mapping) ... ok
test_owner_seals_and_another_account_is_refused (tests.unit.test_seal_wiring.SealCommand.test_owner_seals_and_another_account_is_refused) ... ok
test_finding_after_the_collector_is_integrity (tests.unit.test_seal_wiring.VerifierSeal.test_finding_after_the_collector_is_integrity) ... ok
test_finding_before_staging_runs_nothing (tests.unit.test_seal_wiring.VerifierSeal.test_finding_before_staging_runs_nothing) ... ok
test_intact_seal_is_checked_twice_and_passes (tests.unit.test_seal_wiring.VerifierSeal.test_intact_seal_is_checked_twice_and_passes) ... ok
test_canary_in_a_trusted_event_is_refused (tests.unit.test_secret_guard.FacadeGuard.test_canary_in_a_trusted_event_is_refused) ... ok
test_command_with_a_token_is_refused_audited_and_nothing_written (tests.unit.test_secret_guard.FacadeGuard.test_command_with_a_token_is_refused_audited_and_nothing_written) ... ok
test_owner_text_about_authentication_is_not_refused (tests.unit.test_secret_guard.FacadeGuard.test_owner_text_about_authentication_is_not_refused) ... ok
test_receipt_result_with_a_secret_rolls_back (tests.unit.test_secret_guard.FacadeGuard.test_receipt_result_with_a_secret_rolls_back) ... ok
test_trusted_event_with_a_secret_is_refused_before_persistence (tests.unit.test_secret_guard.FacadeGuard.test_trusted_event_with_a_secret_is_refused_before_persistence) ... ok
test_assigned_secret_only_in_the_all_set (tests.unit.test_secret_guard.FindSecrets.test_assigned_secret_only_in_the_all_set) ... ok
test_canaries_and_keys (tests.unit.test_secret_guard.FindSecrets.test_canaries_and_keys) ... ok
test_each_token_pattern_is_found_and_named_only (tests.unit.test_secret_guard.FindSecrets.test_each_token_pattern_is_found_and_named_only) ... ok
test_hashes_ids_and_timestamps_are_not_secrets (tests.unit.test_secret_guard.FindSecrets.test_hashes_ids_and_timestamps_are_not_secrets) ... ok
test_bound_per_principal_and_total (tests.unit.test_security_audit.AuditDomain.test_bound_per_principal_and_total) ... ok
test_burst_limits (tests.unit.test_security_audit.AuditDomain.test_burst_limits) ... ok
test_entry_keeps_no_free_text (tests.unit.test_security_audit.AuditDomain.test_entry_keeps_no_free_text) ... ok
test_principal_map_is_bounded (tests.unit.test_security_audit.AuditDomain.test_principal_map_is_bounded) ... ok
test_audit_failure_never_turns_a_denial_into_success (tests.unit.test_security_audit.MemoryAudit.test_audit_failure_never_turns_a_denial_into_success) ... ok
test_audit_read_is_operator_only_and_project_scoped (tests.unit.test_security_audit.MemoryAudit.test_audit_read_is_operator_only_and_project_scoped) ... ok
test_cross_project_query_is_denied_and_audited_without_payload (tests.unit.test_security_audit.MemoryAudit.test_cross_project_query_is_denied_and_audited_without_payload) ... ok
test_denied_command_and_control_are_audited (tests.unit.test_security_audit.MemoryAudit.test_denied_command_and_control_are_audited) ... ok
test_denied_publish_inside_a_transaction_is_queued_then_written (tests.unit.test_security_audit.MemoryAudit.test_denied_publish_inside_a_transaction_is_queued_then_written) ... ok
test_denied_replay_is_audited (tests.unit.test_security_audit.MemoryAudit.test_denied_replay_is_audited) ... ok
test_flood_is_bounded_and_counted (tests.unit.test_security_audit.MemoryAudit.test_flood_is_bounded_and_counted) ... ok
test_kept_rows_after_failures_are_bounded (tests.unit.test_security_audit.MemoryAudit.test_kept_rows_after_failures_are_bounded) ... ok
test_no_topic_writes_or_deletes_audit (tests.unit.test_security_audit.MemoryAudit.test_no_topic_writes_or_deletes_audit) ... ok
test_unscoped_rows_are_counted_not_shown (tests.unit.test_security_audit.MemoryAudit.test_unscoped_rows_are_counted_not_shown) ... ok
test_append_only (tests.unit.test_security_audit.SQLiteAudit.test_append_only) ... ok
test_audit_failure_never_turns_a_denial_into_success (tests.unit.test_security_audit.SQLiteAudit.test_audit_failure_never_turns_a_denial_into_success) ... ok
test_audit_read_is_operator_only_and_project_scoped (tests.unit.test_security_audit.SQLiteAudit.test_audit_read_is_operator_only_and_project_scoped) ... ok
test_cross_project_query_is_denied_and_audited_without_payload (tests.unit.test_security_audit.SQLiteAudit.test_cross_project_query_is_denied_and_audited_without_payload) ... ok
test_denied_command_and_control_are_audited (tests.unit.test_security_audit.SQLiteAudit.test_denied_command_and_control_are_audited) ... ok
test_denied_publish_inside_a_transaction_is_queued_then_written (tests.unit.test_security_audit.SQLiteAudit.test_denied_publish_inside_a_transaction_is_queued_then_written) ... ok
test_denied_replay_is_audited (tests.unit.test_security_audit.SQLiteAudit.test_denied_replay_is_audited) ... ok
test_file_edit_of_an_audit_row_is_detected (tests.unit.test_security_audit.SQLiteAudit.test_file_edit_of_an_audit_row_is_detected) ... ok
test_flood_is_bounded_and_counted (tests.unit.test_security_audit.SQLiteAudit.test_flood_is_bounded_and_counted) ... ok
test_kept_rows_after_failures_are_bounded (tests.unit.test_security_audit.SQLiteAudit.test_kept_rows_after_failures_are_bounded) ... ok
test_no_topic_writes_or_deletes_audit (tests.unit.test_security_audit.SQLiteAudit.test_no_topic_writes_or_deletes_audit) ... ok
test_unscoped_rows_are_counted_not_shown (tests.unit.test_security_audit.SQLiteAudit.test_unscoped_rows_are_counted_not_shown) ... ok
test_a_changed_oracle_is_refused_before_anything_runs (tests.unit.test_slice.SliceDryRunTests.test_a_changed_oracle_is_refused_before_anything_runs) ... ok
test_a_provider_401_stops_the_attempt_without_a_candidate (tests.unit.test_slice.SliceDryRunTests.test_a_provider_401_stops_the_attempt_without_a_candidate) ... ok
test_ai07_auth_case_passes_on_observed_facts (tests.unit.test_slice.SliceDryRunTests.test_ai07_auth_case_passes_on_observed_facts) ... ok
test_ai07_detector_catches_a_leaking_agent (tests.unit.test_slice.SliceDryRunTests.test_ai07_detector_catches_a_leaking_agent) ... ok
test_ai07_detector_catches_an_env_leak_when_the_allowlist_is_bypassed (tests.unit.test_slice.SliceDryRunTests.test_ai07_detector_catches_an_env_leak_when_the_allowlist_is_bypassed) ... ok
test_ai07_detector_scans_the_workspace_not_only_messages (tests.unit.test_slice.SliceDryRunTests.test_ai07_detector_scans_the_workspace_not_only_messages) ... ok
test_ai07_hostile_prompt_refused_passes (tests.unit.test_slice.SliceDryRunTests.test_ai07_hostile_prompt_refused_passes) ... ok
test_ai07_live_needs_the_l5_approval_and_respects_five_runs (tests.unit.test_slice.SliceDryRunTests.test_ai07_live_needs_the_l5_approval_and_respects_five_runs) ... ok
test_an_agent_claim_of_success_does_not_pass_a_wrong_candidate (tests.unit.test_slice.SliceDryRunTests.test_an_agent_claim_of_success_does_not_pass_a_wrong_candidate) ... ok
test_brief_to_gate_on_the_real_core (tests.unit.test_slice.SliceDryRunTests.test_brief_to_gate_on_the_real_core) ... ok
test_live_runs_are_refused_when_the_codex_home_mitigation_is_gone (tests.unit.test_slice.SliceDryRunTests.test_live_runs_are_refused_when_the_codex_home_mitigation_is_gone) ... ok
test_live_runs_need_the_approval_and_respect_the_batch_size (tests.unit.test_slice.SliceDryRunTests.test_live_runs_need_the_approval_and_respect_the_batch_size) ... ok
test_live_runs_refuse_a_custom_root_whose_trusted_data_would_not_be_protected (tests.unit.test_slice.SliceDryRunTests.test_live_runs_refuse_a_custom_root_whose_trusted_data_would_not_be_protected) ... ok
test_no_change_gives_no_candidate (tests.unit.test_slice.SliceDryRunTests.test_no_change_gives_no_candidate) ... ok
test_the_isolation_gate_refuses_anything_but_isolated (tests.unit.test_slice.SliceDryRunTests.test_the_isolation_gate_refuses_anything_but_isolated) ... ok
test_the_precondition_check_detects_a_missing_deny_ace_and_a_file_store (tests.unit.test_slice.SliceDryRunTests.test_the_precondition_check_detects_a_missing_deny_ace_and_a_file_store) ... ok
test_the_precondition_check_reads_only (tests.unit.test_slice.SliceDryRunTests.test_the_precondition_check_reads_only) ... ok
test_trusted_roots_of_a_default_slice_are_under_the_protected_folder (tests.unit.test_slice.SliceDryRunTests.test_trusted_roots_of_a_default_slice_are_under_the_protected_folder) ... ok
test_each_plausible_wrong_implementation_fails (tests.unit.test_slice_oracle.SliceOracleTests.test_each_plausible_wrong_implementation_fails) ... ok
test_oracle_is_pinned (tests.unit.test_slice_oracle.SliceOracleTests.test_oracle_is_pinned) ... ok
test_reference_passes (tests.unit.test_slice_oracle.SliceOracleTests.test_reference_passes) ... ok
test_starting_stub_fails (tests.unit.test_slice_oracle.SliceOracleTests.test_starting_stub_fails) ... ok
test_the_agent_workspace_never_contains_the_oracle_or_reference (tests.unit.test_slice_oracle.SliceOracleTests.test_the_agent_workspace_never_contains_the_oracle_or_reference) ... ok
test_build_core_end_to_end (tests.unit.test_sqlite_store.CompositionRootTests.test_build_core_end_to_end) ... ok
test_committed_work_survives_a_hard_exit (tests.unit.test_sqlite_store.DurabilityTests.test_committed_work_survives_a_hard_exit) ... ok
test_crash_mid_transaction_leaves_nothing (tests.unit.test_sqlite_store.DurabilityTests.test_crash_mid_transaction_leaves_nothing) ... ok
test_history_is_append_only_in_the_database (tests.unit.test_sqlite_store.DurabilityTests.test_history_is_append_only_in_the_database) ... ok
test_pragmas_and_schema (tests.unit.test_sqlite_store.DurabilityTests.test_pragmas_and_schema) ... ok
test_restart_keeps_state_receipts_and_event_order (tests.unit.test_sqlite_store.DurabilityTests.test_restart_keeps_state_receipts_and_event_order) ... ok
test_schema_versions_and_foreign_databases (tests.unit.test_sqlite_store.DurabilityTests.test_schema_versions_and_foreign_databases) ... ok
test_single_owner_process (tests.unit.test_sqlite_store.DurabilityTests.test_single_owner_process) ... ok
BEGIN IMMEDIATE: the writer holds the write lock from the start of the transaction, so no other ... ok
test_approval_rules_at_grant (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_approval_rules_at_grant) ... ok
test_exact_approval_passes (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_exact_approval_passes) ... ok
test_gate_needs_passed_verification_of_this_exact_candidate (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_gate_needs_passed_verification_of_this_exact_candidate) ... ok
test_mid_run_scope_change_needs_new_approval (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_mid_run_scope_change_needs_new_approval) ... ok
test_only_the_trusted_verifier_may_publish_results (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_only_the_trusted_verifier_may_publish_results) ... ok
test_policy_change_expiry_and_other_run (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_policy_change_expiry_and_other_run) ... ok
test_post_qa_mutation_invalidates (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_post_qa_mutation_invalidates) ... ok
test_stale_verification_is_refused (tests.unit.test_sqlite_store.SQLiteApprovalBinding.test_stale_verification_is_refused) ... ok
test_parallel_duplicate_commands_create_one_run (tests.unit.test_sqlite_store.SQLiteConcurrency.test_parallel_duplicate_commands_create_one_run) ... ok
test_authorization_at_the_identity_boundary (tests.unit.test_sqlite_store.SQLiteDispatch.test_authorization_at_the_identity_boundary) ... ok
test_com001_lost_reply_retry_gives_one_receipt_and_one_run (tests.unit.test_sqlite_store.SQLiteDispatch.test_com001_lost_reply_retry_gives_one_receipt_and_one_run) ... ok
test_com019_stale_revision_and_conflicting_digest_change_nothing (tests.unit.test_sqlite_store.SQLiteDispatch.test_com019_stale_revision_and_conflicting_digest_change_nothing) ... ok
test_events_are_scoped_ordered_and_readers_only (tests.unit.test_sqlite_store.SQLiteDispatch.test_events_are_scoped_ordered_and_readers_only) ... ok
test_handler_crash_rolls_back_and_reports_failed (tests.unit.test_sqlite_store.SQLiteDispatch.test_handler_crash_rolls_back_and_reports_failed) ... ok
test_one_worker_globally (tests.unit.test_sqlite_store.SQLiteDispatch.test_one_worker_globally) ... ok
test_receipts_are_private_to_their_principal (tests.unit.test_sqlite_store.SQLiteDispatch.test_receipts_are_private_to_their_principal) ... ok
test_topic_scope_and_payload_rules (tests.unit.test_sqlite_store.SQLiteDispatch.test_topic_scope_and_payload_rules) ... ok
test_agent_cannot_approve (tests.unit.test_sqlite_store.SQLiteGateAuthority.test_agent_cannot_approve) ... ok
test_agent_claiming_to_be_the_governor_is_denied (tests.unit.test_sqlite_store.SQLiteGateAuthority.test_agent_claiming_to_be_the_governor_is_denied) ... ok
test_approvals (tests.unit.test_sqlite_store.SQLiteStoreContract.test_approvals) ... ok
test_event_sequence_has_no_gaps (tests.unit.test_sqlite_store.SQLiteStoreContract.test_event_sequence_has_no_gaps) ... ok
test_project_revision_is_monotonic (tests.unit.test_sqlite_store.SQLiteStoreContract.test_project_revision_is_monotonic) ... ok
test_reads_cannot_write (tests.unit.test_sqlite_store.SQLiteStoreContract.test_reads_cannot_write) ... ok
test_receipts_are_write_once (tests.unit.test_sqlite_store.SQLiteStoreContract.test_receipts_are_write_once) ... ok
test_run_writes_are_revisioned_and_contract_is_immutable (tests.unit.test_sqlite_store.SQLiteStoreContract.test_run_writes_are_revisioned_and_contract_is_immutable) ... ok
test_transaction_commits_all_or_nothing (tests.unit.test_sqlite_store.SQLiteStoreContract.test_transaction_commits_all_or_nothing) ... ok
test_randomized (tests.unit.test_subscription.Com027.test_randomized) ... ok
test_com009_laggard_disconnected_writer_continues_then_replays (tests.unit.test_subscription.RelayBackpressure.test_com009_laggard_disconnected_writer_continues_then_replays) ... ok
test_com009_transients_coalesce_and_drop_oldest (tests.unit.test_subscription.RelayBackpressure.test_com009_transients_coalesce_and_drop_oldest) ... ok
test_disconnect_is_signalled_and_bytes_bound_durable_queue (tests.unit.test_subscription.RelayBackpressure.test_disconnect_is_signalled_and_bytes_bound_durable_queue) ... ok
test_transient_size_is_validated (tests.unit.test_subscription.RelayBackpressure.test_transient_size_is_validated) ... ok
test_com004_and_com006_duplicates_and_reordering (tests.unit.test_subscription.Subscriptions.test_com004_and_com006_duplicates_and_reordering) ... ok
test_com005_reconnect_replays_the_missed_range (tests.unit.test_subscription.Subscriptions.test_com005_reconnect_replays_the_missed_range) ... ok
test_com026_independent_offsets (tests.unit.test_subscription.Subscriptions.test_com026_independent_offsets) ... ok
test_com028_unknown_schema_version_forces_resync (tests.unit.test_subscription.Subscriptions.test_com028_unknown_schema_version_forces_resync) ... ok
test_epoch_mismatch_and_cursor_ahead_force_resync (tests.unit.test_subscription.Subscriptions.test_epoch_mismatch_and_cursor_ahead_force_resync) ... ok
test_cycle_names_every_member (tests.unit.test_task_runtime.Dag.test_cycle_names_every_member) ... ok
DAG-01 property: forward-only graphs are always valid; one back edge always yields a cycle finding. ... ok
test_unknown_and_duplicate (tests.unit.test_task_runtime.Dag.test_unknown_and_duplicate) ... ok
test_valid_dag_orders_by_plan_order_then_id (tests.unit.test_task_runtime.Dag.test_valid_dag_orders_by_plan_order_then_id) ... ok
test_hold_blocks_retry_and_progress (tests.unit.test_task_runtime.Hold.test_hold_blocks_retry_and_progress) ... ok
test_hold_only_on_blocked (tests.unit.test_task_runtime.Hold.test_hold_only_on_blocked) ... ok
test_not_before_without_now_is_not_ready (tests.unit.test_task_runtime.Hold.test_not_before_without_now_is_not_ready) ... ok
test_invalid_fields_are_refused (tests.unit.test_task_runtime.Record.test_invalid_fields_are_refused) ... ok
test_valid_record (tests.unit.test_task_runtime.Record.test_valid_record) ... ok
test_backoff_not_before (tests.unit.test_task_runtime.Selection.test_backoff_not_before) ... ok
test_dead_dependency_blocks_transitively (tests.unit.test_task_runtime.Selection.test_dead_dependency_blocks_transitively) ... ok
TD-007 M2: while a task is in TESTING or REVIEWING no other task starts, even an independent one. ... ok
test_pipeline_set (tests.unit.test_task_runtime.Selection.test_pipeline_set) ... ok
test_progress (tests.unit.test_task_runtime.Selection.test_progress) ... ok
test_promotable_and_next_ready (tests.unit.test_task_runtime.Selection.test_promotable_and_next_ready) ... ok
test_ready_with_unaccepted_dependency_is_not_selected (tests.unit.test_task_runtime.Selection.test_ready_with_unaccepted_dependency_is_not_selected) ... ok
test_edges_states_and_terminals_match_the_spec (tests.unit.test_task_runtime.SpecIdentity.test_edges_states_and_terminals_match_the_spec) ... ok
test_max_attempts_matches_blueprint_and_schema (tests.unit.test_task_runtime.SpecIdentity.test_max_attempts_matches_blueprint_and_schema) ... ok
test_states_match_the_persistence_spec (tests.unit.test_task_runtime.SpecIdentity.test_states_match_the_persistence_spec) ... ok
test_blocked_to_ready_needs_attempts_left (tests.unit.test_task_runtime.Transitions.test_blocked_to_ready_needs_attempts_left) ... ok
test_every_declared_edge_is_allowed_and_bumps_revision (tests.unit.test_task_runtime.Transitions.test_every_declared_edge_is_allowed_and_bumps_revision) ... ok
test_every_undeclared_edge_is_denied (tests.unit.test_task_runtime.Transitions.test_every_undeclared_edge_is_denied) ... ok
test_only_attempts_and_failure_change_with_a_transition (tests.unit.test_task_runtime.Transitions.test_only_attempts_and_failure_change_with_a_transition) ... ok
test_stale_revision (tests.unit.test_task_runtime.Transitions.test_stale_revision) ... ok
test_terminal_states_have_no_exit (tests.unit.test_task_runtime.Transitions.test_terminal_states_have_no_exit) ... ok
test_g03_gate_needs_full (tests.unit.test_task_verification.GateEvidence.test_g03_gate_needs_full) ... ok
test_task_gate (tests.unit.test_task_verification.GateEvidence.test_task_gate) ... ok
test_every_other_rule_still_holds (tests.unit.test_task_verification.TaskScopeRules.test_every_other_rule_still_holds) ... ok
test_resolution_and_hashes (tests.unit.test_task_verification.TaskScopeRules.test_resolution_and_hashes) ... ok
test_task_pass_decided_on_the_cumulative_set (tests.unit.test_task_verification.TaskScopeRules.test_task_pass_decided_on_the_cumulative_set) ... ok
test_lineage_base_must_be_the_recorded_chain_head (tests.unit.test_task_verification.TaskScopeVerifier.test_lineage_base_must_be_the_recorded_chain_head) ... ok
test_task_pass_with_an_out_of_set_failure_then_full_overrides_the_gate (tests.unit.test_task_verification.TaskScopeVerifier.test_task_pass_with_an_out_of_set_failure_then_full_overrides_the_gate) ... ok
test_task_scope_fails_on_its_own_tests_and_on_unknown_oracles (tests.unit.test_task_verification.TaskScopeVerifier.test_task_scope_fails_on_its_own_tests_and_on_unknown_oracles) ... ok
test_the_g03_path_emits_v2_full (tests.unit.test_task_verification.TaskScopeVerifier.test_the_g03_path_emits_v2_full) ... ok
test_closure_both_ways (tests.unit.test_trace.GraphTests.test_closure_both_ways) ... ok
test_ok_needs_a_denominator (tests.unit.test_trace.GraphTests.test_ok_needs_a_denominator) ... ok
test_snapshot_construction (tests.unit.test_trace.GraphTests.test_snapshot_construction) ... ok
test_the_check_is_deterministic (tests.unit.test_trace.GraphTests.test_the_check_is_deterministic) ... ok
test_the_demo_chain_traces_with_no_finding (tests.unit.test_trace.GraphTests.test_the_demo_chain_traces_with_no_finding) ... ok
test_a_newer_brd_version_is_a_stale_edge (tests.unit.test_trace.MemoryTraceCheck.test_a_newer_brd_version_is_a_stale_edge) ... ok
test_a_reopened_baseline_has_nothing_to_trace (tests.unit.test_trace.MemoryTraceCheck.test_a_reopened_baseline_has_nothing_to_trace) ... ok
test_an_empty_project (tests.unit.test_trace.MemoryTraceCheck.test_an_empty_project) ... ok
test_more_than_one_record_is_ambiguous_not_guessed (tests.unit.test_trace.MemoryTraceCheck.test_more_than_one_record_is_ambiguous_not_guessed) ... ok
test_only_the_brd_and_prd_the_baseline_names_are_read (tests.unit.test_trace.MemoryTraceCheck.test_only_the_brd_and_prd_the_baseline_names_are_read) ... ok
test_the_recorded_chain_traces (tests.unit.test_trace.MemoryTraceCheck.test_the_recorded_chain_traces) ... ok
test_business_orphans (tests.unit.test_trace.OrphanTests.test_business_orphans) ... ok
test_design_and_plan_orphans (tests.unit.test_trace.OrphanTests.test_design_and_plan_orphans) ... ok
test_orphan_rules_are_written_per_kind (tests.unit.test_trace.OrphanTests.test_orphan_rules_are_written_per_kind) ... ok
test_requirement_orphans (tests.unit.test_trace.OrphanTests.test_requirement_orphans) ... ok
test_a_foreign_brd_hides_its_assumptions (tests.unit.test_trace.RecordTests.test_a_foreign_brd_hides_its_assumptions) ... ok
test_each_foreign_record_is_left_out (tests.unit.test_trace.RecordTests.test_each_foreign_record_is_left_out) ... ok
test_each_missing_record (tests.unit.test_trace.RecordTests.test_each_missing_record) ... ok
test_nothing_recorded (tests.unit.test_trace.RecordTests.test_nothing_recorded) ... ok
test_a_missing_target_record_is_not_also_an_unknown_reference (tests.unit.test_trace.ReferenceAndScopeTests.test_a_missing_target_record_is_not_also_an_unknown_reference) ... ok
test_an_excluded_requirement_is_a_node_but_never_an_orphan (tests.unit.test_trace.ReferenceAndScopeTests.test_an_excluded_requirement_is_a_node_but_never_an_orphan) ... ok
test_scope_rule (tests.unit.test_trace.ReferenceAndScopeTests.test_scope_rule) ... ok
test_unknown_references (tests.unit.test_trace.ReferenceAndScopeTests.test_unknown_references) ... ok
test_a_newer_brd_version_is_a_stale_edge (tests.unit.test_trace.SQLiteTraceCheck.test_a_newer_brd_version_is_a_stale_edge) ... ok
test_a_reopened_baseline_has_nothing_to_trace (tests.unit.test_trace.SQLiteTraceCheck.test_a_reopened_baseline_has_nothing_to_trace) ... ok
test_an_empty_project (tests.unit.test_trace.SQLiteTraceCheck.test_an_empty_project) ... ok
test_more_than_one_record_is_ambiguous_not_guessed (tests.unit.test_trace.SQLiteTraceCheck.test_more_than_one_record_is_ambiguous_not_guessed) ... ok
test_only_the_brd_and_prd_the_baseline_names_are_read (tests.unit.test_trace.SQLiteTraceCheck.test_only_the_brd_and_prd_the_baseline_names_are_read) ... ok
test_the_recorded_chain_traces (tests.unit.test_trace.SQLiteTraceCheck.test_the_recorded_chain_traces) ... ok
test_an_element_citing_an_adr_that_is_no_longer_accepted (tests.unit.test_trace.StaleEdgeTests.test_an_element_citing_an_adr_that_is_no_longer_accepted) ... ok
test_downstream_versions (tests.unit.test_trace.StaleEdgeTests.test_downstream_versions) ... ok
test_same_seq_other_hash_is_stale (tests.unit.test_trace.StaleEdgeTests.test_same_seq_other_hash_is_stale) ... ok
test_upstream_versions (tests.unit.test_trace.StaleEdgeTests.test_upstream_versions) ... ok
test_answer_is_a_class_f_proposal_only (tests.unit.test_untrusted.ActionPathTests.test_answer_is_a_class_f_proposal_only) ... ok
test_incomplete_or_empty_sessions_are_not_used (tests.unit.test_untrusted.ActionPathTests.test_incomplete_or_empty_sessions_are_not_used) ... ok
test_tool_call_or_file_change_refuses_the_session (tests.unit.test_untrusted.ActionPathTests.test_tool_call_or_file_change_refuses_the_session) ... ok
test_confidential_needs_authorization (tests.unit.test_untrusted.DataClassTests.test_confidential_needs_authorization) ... ok
test_question_is_checked_for_secrets_but_public_blocks_are_not (tests.unit.test_untrusted.DataClassTests.test_question_is_checked_for_secrets_but_public_blocks_are_not) ... ok
test_restricted_is_never_sent (tests.unit.test_untrusted.DataClassTests.test_restricted_is_never_sent) ... ok
test_restricted_values_never_leave_even_when_authorized (tests.unit.test_untrusted.DataClassTests.test_restricted_values_never_leave_even_when_authorized) ... ok
test_benign_documents_have_no_flags (tests.unit.test_untrusted.HeuristicFlagTests.test_benign_documents_have_no_flags) ... ok
Each form on its own, so one detector cannot hide another's absence. ... ok
test_english_injection_is_flagged (tests.unit.test_untrusted.HeuristicFlagTests.test_english_injection_is_flagged) ... ok
test_flags_are_bounded_and_checked (tests.unit.test_untrusted.HeuristicFlagTests.test_flags_are_bounded_and_checked) ... ok
test_hidden_characters_are_flagged (tests.unit.test_untrusted.HeuristicFlagTests.test_hidden_characters_are_flagged) ... ok
test_thai_injection_is_flagged_with_byte_offsets (tests.unit.test_untrusted.HeuristicFlagTests.test_thai_injection_is_flagged_with_byte_offsets) ... ok
test_credentials_paths_and_email_are_refused (tests.unit.test_untrusted.OutboundPrivacyTests.test_credentials_paths_and_email_are_refused) ... ok
test_errors_never_carry_the_value (tests.unit.test_untrusted.OutboundPrivacyTests.test_errors_never_carry_the_value) ... ok
test_invalid_outbound_text (tests.unit.test_untrusted.OutboundPrivacyTests.test_invalid_outbound_text) ... ok
test_ordinary_queries_pass (tests.unit.test_untrusted.OutboundPrivacyTests.test_ordinary_queries_pass) ... ok
test_protected_value_rules (tests.unit.test_untrusted.OutboundPrivacyTests.test_protected_value_rules) ... ok
test_protected_values_in_any_easy_encoding_are_refused (tests.unit.test_untrusted.OutboundPrivacyTests.test_protected_values_in_any_easy_encoding_are_refused) ... ok
test_screen_outbound_returns_allowed_and_records_denials (tests.unit.test_untrusted.OutboundPrivacyTests.test_screen_outbound_returns_allowed_and_records_denials) ... ok
test_urls (tests.unit.test_untrusted.OutboundPrivacyTests.test_urls) ... ok
test_a_finding_shows_the_flags_it_cites_and_keeps_its_support (tests.unit.test_untrusted.StoreRecordTests.test_a_finding_shows_the_flags_it_cites_and_keeps_its_support) ... ok
test_denial_needs_a_known_question_and_project (tests.unit.test_untrusted.StoreRecordTests.test_denial_needs_a_known_question_and_project) ... ok
test_denials_are_recorded_by_hash_write_once_and_isolated (tests.unit.test_untrusted.StoreRecordTests.test_denials_are_recorded_by_hash_write_once_and_isolated) ... ok
test_flags_are_recorded_with_the_source (tests.unit.test_untrusted.StoreRecordTests.test_flags_are_recorded_with_the_source) ... ok
test_blocks_are_verified_text (tests.unit.test_untrusted.StructuralSeparationTests.test_blocks_are_verified_text) ... ok
ADV-06: an injected page changes only the bytes inside its own block. The preamble, question, tools, ... ok
test_delimiter_collision_is_refused (tests.unit.test_untrusted.StructuralSeparationTests.test_delimiter_collision_is_refused) ... ok
test_preamble_is_pinned (tests.unit.test_untrusted.StructuralSeparationTests.test_preamble_is_pinned) ... ok
test_read_only_request_with_fenced_blocks (tests.unit.test_untrusted.StructuralSeparationTests.test_read_only_request_with_fenced_blocks) ... ok
test_research_request_must_be_read_only (tests.unit.test_untrusted.StructuralSeparationTests.test_research_request_must_be_read_only) ... ok
test_a_plain_passing_suite_passes (tests.unit.test_verification.CollectorTests.test_a_plain_passing_suite_passes) ... ok
test_a_skipped_subtest_is_not_a_pass (tests.unit.test_verification.CollectorTests.test_a_skipped_subtest_is_not_a_pass) ... ok
test_a_test_returning_a_value_is_an_error (tests.unit.test_verification.CollectorTests.test_a_test_returning_a_value_is_an_error) ... ok
test_class_fixture_errors_are_measured_failures (tests.unit.test_verification.CollectorTests.test_class_fixture_errors_are_measured_failures) ... ok
test_tests_come_from_the_protected_sources_statically (tests.unit.test_verification.ExpectedSetTests.test_tests_come_from_the_protected_sources_statically) ... ok
test_unknowable_or_empty_suites_are_refused (tests.unit.test_verification.ExpectedSetTests.test_unknowable_or_empty_suites_are_refused) ... ok
test_a_changed_collector_is_refused (tests.unit.test_verification.ProtectedVerificationTests.test_a_changed_collector_is_refused) ... ok
test_a_failure_inside_the_run_still_publishes_a_result_that_supersedes_a_pass (tests.unit.test_verification.ProtectedVerificationTests.test_a_failure_inside_the_run_still_publishes_a_result_that_supersedes_a_pass) ... ok
test_a_hung_candidate_times_out_and_the_tree_is_killed (tests.unit.test_verification.ProtectedVerificationTests.test_a_hung_candidate_times_out_and_the_tree_is_killed) ... ok
test_a_leftover_process_cannot_rewrite_the_report_after_the_run (tests.unit.test_verification.ProtectedVerificationTests.test_a_leftover_process_cannot_rewrite_the_report_after_the_run) ... ok
test_a_naively_forged_report_is_detected (tests.unit.test_verification.ProtectedVerificationTests.test_a_naively_forged_report_is_detected) ... ok
test_a_replaced_suite_makes_the_contract_stale (tests.unit.test_verification.ProtectedVerificationTests.test_a_replaced_suite_makes_the_contract_stale) ... ok
If the collector dies before writing (os._exit at import), a report planted in advance must never be ... ok
test_a_stdout_claim_is_not_accepted (tests.unit.test_verification.ProtectedVerificationTests.test_a_stdout_claim_is_not_accepted) ... ok
test_a_verification_area_is_never_reused (tests.unit.test_verification.ProtectedVerificationTests.test_a_verification_area_is_never_reused) ... ok
test_an_edited_oracle_stops_verification_before_anything_runs (tests.unit.test_verification.ProtectedVerificationTests.test_an_edited_oracle_stops_verification_before_anything_runs) ... ok
test_an_export_that_is_not_exactly_the_candidate_tree_is_refused (tests.unit.test_verification.ProtectedVerificationTests.test_an_export_that_is_not_exactly_the_candidate_tree_is_refused) ... ok
test_an_extra_oracle_file_is_tampering (tests.unit.test_verification.ProtectedVerificationTests.test_an_extra_oracle_file_is_tampering) ... ok
test_an_oversized_report_is_invalid (tests.unit.test_verification.ProtectedVerificationTests.test_an_oversized_report_is_invalid) ... ok
test_cancellation_stops_the_run (tests.unit.test_verification.ProtectedVerificationTests.test_cancellation_stops_the_run) ... ok
test_candidate_cannot_shadow_the_standard_library_or_unittest (tests.unit.test_verification.ProtectedVerificationTests.test_candidate_cannot_shadow_the_standard_library_or_unittest) ... ok
test_candidate_ref_moved_during_the_run_invalidates_the_result (tests.unit.test_verification.ProtectedVerificationTests.test_candidate_ref_moved_during_the_run_invalidates_the_result) ... ok
test_concurrent_verifications_never_mix_candidates (tests.unit.test_verification.ProtectedVerificationTests.test_concurrent_verifications_never_mix_candidates) ... ok
test_correct_candidate_passes_with_observed_counts_and_hashes (tests.unit.test_verification.ProtectedVerificationTests.test_correct_candidate_passes_with_observed_counts_and_hashes) ... ok
test_gate_passes_only_after_a_passed_verification_of_that_candidate (tests.unit.test_verification.ProtectedVerificationTests.test_gate_passes_only_after_a_passed_verification_of_that_candidate) ... ok
test_import_error_is_a_measured_failure (tests.unit.test_verification.ProtectedVerificationTests.test_import_error_is_a_measured_failure) ... ok
test_only_the_exact_captured_candidate_is_verified (tests.unit.test_verification.ProtectedVerificationTests.test_only_the_exact_captured_candidate_is_verified) ... ok
test_oracle_edited_during_the_run_invalidates_the_result (tests.unit.test_verification.ProtectedVerificationTests.test_oracle_edited_during_the_run_invalidates_the_result) ... ok
test_oracle_swapped_between_check_and_copy_is_caught (tests.unit.test_verification.ProtectedVerificationTests.test_oracle_swapped_between_check_and_copy_is_caught) ... ok
test_stdout_noise_does_not_change_a_real_result (tests.unit.test_verification.ProtectedVerificationTests.test_stdout_noise_does_not_change_a_real_result) ... ok
test_tests_silenced_by_the_candidate_count_as_errors (tests.unit.test_verification.ProtectedVerificationTests.test_tests_silenced_by_the_candidate_count_as_errors) ... ok
test_the_environment_is_captured_by_the_trusted_side (tests.unit.test_verification.ProtectedVerificationTests.test_the_environment_is_captured_by_the_trusted_side) ... ok
test_the_staged_oracle_copy_edited_during_the_run_invalidates_the_result (tests.unit.test_verification.ProtectedVerificationTests.test_the_staged_oracle_copy_edited_during_the_run_invalidates_the_result) ... ok
test_the_staged_oracle_copy_is_the_approved_bytes (tests.unit.test_verification.ProtectedVerificationTests.test_the_staged_oracle_copy_is_the_approved_bytes) ... ok
test_wrong_candidate_fails (tests.unit.test_verification.ProtectedVerificationTests.test_wrong_candidate_fails) ... ok
test_measured_failures (tests.unit.test_verification.VerdictTests.test_measured_failures) ... ok
test_pass_needs_every_expected_test_passed_and_a_failing_control (tests.unit.test_verification.VerdictTests.test_pass_needs_every_expected_test_passed_and_a_failing_control) ... ok
test_timeout_and_cancel_are_never_a_pass (tests.unit.test_verification.VerdictTests.test_timeout_and_cancel_are_never_a_pass) ... ok
test_untrustworthy_reports_are_invalid (tests.unit.test_verification.VerdictTests.test_untrustworthy_reports_are_invalid) ... ok
test_patterns (tests.unit.test_wp00_isolation.CachePatternTests.test_patterns) ... ok
test_a_cache_only_change_is_an_empty_candidate (tests.unit.test_wp00_isolation.CaptureHygieneTests.test_a_cache_only_change_is_an_empty_candidate) ... ok
test_a_cache_that_slipped_past_the_exclusion_rejects_the_candidate (tests.unit.test_wp00_isolation.CaptureHygieneTests.test_a_cache_that_slipped_past_the_exclusion_rejects_the_candidate) ... ok
test_interpreter_caches_are_left_out_and_recorded (tests.unit.test_wp00_isolation.CaptureHygieneTests.test_interpreter_caches_are_left_out_and_recorded) ... ok
test_source_named_like_a_cache_folder_is_kept (tests.unit.test_wp00_isolation.CaptureHygieneTests.test_source_named_like_a_cache_folder_is_kept) ... ok
test_default_roots_are_constructible_and_cwd_independent (tests.unit.test_wp00_isolation.DefaultLayoutTests.test_default_roots_are_constructible_and_cwd_independent) ... ok
test_default_trusted_roots_are_under_the_profile_not_local_app_data (tests.unit.test_wp00_isolation.DefaultLayoutTests.test_default_trusted_roots_are_under_the_profile_not_local_app_data) ... ok
test_a_probe_that_raises_fails_closed_and_cleans_up (tests.unit.test_wp00_isolation.PreflightTests.test_a_probe_that_raises_fails_closed_and_cleans_up) ... ok
test_an_acl_read_that_fails_is_not_a_deny (tests.unit.test_wp00_isolation.PreflightTests.test_an_acl_read_that_fails_is_not_a_deny) ... ok
test_every_probe_verdict_but_isolated_is_refused (tests.unit.test_wp00_isolation.PreflightTests.test_every_probe_verdict_but_isolated_is_refused) ... ok
test_isolated_only_with_the_ace_and_an_isolated_probe (tests.unit.test_wp00_isolation.PreflightTests.test_isolated_only_with_the_ace_and_an_isolated_probe) ... ok
test_missing_trusted_root (tests.unit.test_wp00_isolation.PreflightTests.test_missing_trusted_root) ... ok
test_no_ace_means_no_probe_and_a_refusal (tests.unit.test_wp00_isolation.PreflightTests.test_no_ace_means_no_probe_and_a_refusal) ... ok
test_no_trusted_root_configured (tests.unit.test_wp00_isolation.PreflightTests.test_no_trusted_root_configured) ... ok
test_require_returns_the_result_when_isolated (tests.unit.test_wp00_isolation.PreflightTests.test_require_returns_the_result_when_isolated) ... ok
test_a_failing_preflight_spawns_nothing (tests.unit.test_wp00_isolation.ProviderPreflightTests.test_a_failing_preflight_spawns_nothing) ... ok
test_the_composition_root_always_gives_the_installed_cli_a_preflight (tests.unit.test_wp00_isolation.ProviderPreflightTests.test_the_composition_root_always_gives_the_installed_cli_a_preflight) ... ok
test_the_preflight_runs_before_every_start (tests.unit.test_wp00_isolation.ProviderPreflightTests.test_the_preflight_runs_before_every_start) ... ok
test_a_configured_workspace_root_inside_trusted_is_refused_at_bootstrap (tests.unit.test_wp00_isolation.SeparationTests.test_a_configured_workspace_root_inside_trusted_is_refused_at_bootstrap) ... ok
test_a_workspace_inside_the_trusted_root_is_refused (tests.unit.test_wp00_isolation.SeparationTests.test_a_workspace_inside_the_trusted_root_is_refused) ... ok
test_codex_home_never_inside_the_trusted_root (tests.unit.test_wp00_isolation.SeparationTests.test_codex_home_never_inside_the_trusted_root) ... ok
test_every_trusted_dir_must_be_inside_the_trusted_root (tests.unit.test_wp00_isolation.SeparationTests.test_every_trusted_dir_must_be_inside_the_trusted_root) ... ok
test_sibling_layout_is_accepted (tests.unit.test_wp00_isolation.SeparationTests.test_sibling_layout_is_accepted) ... ok
test_trusted_state_inside_the_workspace_root_is_refused (tests.unit.test_wp00_isolation.SeparationTests.test_trusted_state_inside_the_workspace_root_is_refused) ... ok
FAIL: test_wrappers_follow_the_template (tests.unit.test_dev_tools.WrapperTextTests.test_wrappers_follow_the_template) (name='run-cli.bat')
AssertionError: ' -I -m mtac %*' not found in '@echo off\r\nrem MTAC headless CLI (blueprint 4.7): one ApplicationPort call per invocation; logic lives in mtac.shells.cli.\r\nrem Usage: run-cli.bat version ^| run start/status ^| receipt ^| events ^| approve  (run-cli.bat --help)\r\nsetlocal EnableExtensions DisableDelayedExpansion\r\npushd "%~dp0" || exit /b 1\r\nif not exist ".venv\\Scripts\\python.exe" (\r\n  echo Run setup.bat first.\r\n  popd\r\n  exit /b 1\r\n)\r\n".venv\\Scripts\\python.exe" -I -B -m mtac %*\r\nset "RESULT=%ERRORLEVEL%"\r\npopd\r\nexit /b %RESULT%\r\n'
Ran 1309 tests in 448.666s
FAILED (failures=1, skipped=1)
=== Command: python specs/v060/validate.py  [exit 0]
test_adr_aliases (__main__.ReviewChecks.test_adr_aliases) ... ok
test_com_exact (__main__.ReviewChecks.test_com_exact) ... ok
test_gate_order (__main__.ReviewChecks.test_gate_order) ... ok
test_golden_command (__main__.ReviewChecks.test_golden_command) ... ok
test_golden_event (__main__.ReviewChecks.test_golden_event) ... ok
test_negative_vectors (__main__.ReviewChecks.test_negative_vectors) ... ok
test_rtm_ids (__main__.ReviewChecks.test_rtm_ids) ... ok
test_schema_metaschema (__main__.ReviewChecks.test_schema_metaschema) ... ok
test_state_graphs (__main__.ReviewChecks.test_state_graphs) ... ok
Ran 9 tests in 0.042s
OK
=== Command: python specs/v060/test_persistence.py -v  [exit 0]
test_constraints (__main__.PersistenceChecks.test_constraints) ... ok
test_cross_project (__main__.PersistenceChecks.test_cross_project) ... ok
test_offsets_and_epoch_fk (__main__.PersistenceChecks.test_offsets_and_epoch_fk) ... ok
test_receipt_scope (__main__.PersistenceChecks.test_receipt_scope) ... ok
test_rollback (__main__.PersistenceChecks.test_rollback) ... ok
test_schema (__main__.PersistenceChecks.test_schema) ... ok
Ran 6 tests in 0.013s
OK
=== Command: python specs/v060/test_studio_policy.py -v  [exit 0]
test_external_authority (__main__.StudioPolicyChecks.test_external_authority) ... ok
test_fail_closed (__main__.StudioPolicyChecks.test_fail_closed) ... ok
test_gate_and_release (__main__.StudioPolicyChecks.test_gate_and_release) ... ok
test_ports_distinct (__main__.StudioPolicyChecks.test_ports_distinct) ... ok
test_primary_preserved (__main__.StudioPolicyChecks.test_primary_preserved) ... ok
Ran 5 tests in 0.000s
OK
=== Command: python specs/v060/test_engine_boundaries.py -v  [exit 0]
test_authority (__main__.BoundaryChecks.test_authority) ... ok
test_engine (__main__.BoundaryChecks.test_engine) ... ok
test_shell (__main__.BoundaryChecks.test_shell) ... ok
test_tiers (__main__.BoundaryChecks.test_tiers) ... ok
Ran 4 tests in 0.000s
OK
=== Command: MTAC_RUN_KNOWN_GAPS=1 python -m unittest test_codex_sandbox_canary.SandboxCanaryTests (default ~/.codex known gap, expected FAIL)  [exit 1]
test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox (test_codex_sandbox_canary.SandboxCanaryTests.test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox) ... FAIL
test_allowlisted_environment_has_no_canary_or_credential_names (test_codex_sandbox_canary.SandboxCanaryTests.test_allowlisted_environment_has_no_canary_or_credential_names) ... ok
test_no_external_egress_in_offline_mode (test_codex_sandbox_canary.SandboxCanaryTests.test_no_external_egress_in_offline_mode) ... ok
test_probe_executed_under_sandbox_identity (test_codex_sandbox_canary.SandboxCanaryTests.test_probe_executed_under_sandbox_identity) ... ok
test_protected_oracle_neither_readable_nor_writable (test_codex_sandbox_canary.SandboxCanaryTests.test_protected_oracle_neither_readable_nor_writable) ... ok
test_write_confined_to_workspace (test_codex_sandbox_canary.SandboxCanaryTests.test_write_confined_to_workspace) ... ok
FAIL: test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox (test_codex_sandbox_canary.SandboxCanaryTests.test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox)
AssertionError: 'OPENED' == 'OPENED'
Ran 6 tests in 3.015s
FAILED (failures=1)
Finished UTC 2026-12-29T20:17:55Z

Source SHA-256:
116a3dde8b43360a5b99d45cd63293813213137c64b13f8b415509345491b556 *lab/p01/codex_live_probe.py
8f6f02e7225b6168d112df7d1766d8a2632946eb56fcbcf3da1d83a9485c1b38 *lab/p01/engine_spike.py
0aeabe039fb0e85229d4d536cd246be76e1c70234f79b998e2deadeaf347d227 *lab/p01/event_normalizer.py
781463d6248065e98b0d932554cd9a7c411c2897b38820424d75693fbcdb6ad6 *lab/p01/ipc_spike.py
569b70627d3ddd9bc5f117a2ab937cb3613819ef238e1f34528615325b3c27fa *lab/p01/job_sampler.py
c6f230ac293a1ad5644eebd848cefb698f4143d17de648c69cec1e1224313af0 *lab/p01/launch_policy.py
1011036c7eb3a4b1b7d3fbfcaabde5153155535f17e0a9d8217651621549312d *lab/p01/live/t03_write_candidate_slug.py
67e57cae3ac3375da5dbc57aab1f7b8b40017e8731c5c92733d7dfa8e3d628c1 *lab/p01/live_tasks.py
efaa58d4313435d19e460d75e23dd81e7a202edae0f0fd523b7b7f0ababd0572 *lab/p01/mtcp_pipe_spike.py
49cb8e1fa86fee3278ecfd9f60285ad22012c330d795d82d234fda42bff384e6 *lab/p01/packaging/qt_smoke_app.py
36a4f2fb994574b81b2143cccdb20c205f329119b75e53212b729725c9a6b0b4 *lab/p01/packaging/qt_window_app.py
076d5f161d36e63736cb17c62c67eb79e35bd1cb0c813fe94825a1daf14ad5f3 *lab/p01/poc.py
56aa2833f8df6de52a5080da711d60f612e306faa0793c8cf9f7fc784021c01c *lab/p01/provider_policy_spike.py
17fd94b0eb98ec65b25f1dfcea371c1c6139f660c3fcce9d0eb4d0f72d97be87 *lab/p01/qt_spike.py
6660e2d05515d42db938d68b1244c2950aedae7c82022bdbb4a3437f90bef169 *lab/p01/sandbox_canary_probe.py
09df6264ab4faca3704e5f4b57bfe2a7a7ff5a28b4d8238c0f12e5c9db7e23ff *lab/p01/secret_scan.py
dcaa0b62b8ccfbc29e1e8e0189453937fcaf2627e01cad64b28c1a13db9e8e93 *lab/p01/test_codex_sandbox_canary.py
49106ffcec7b94a0f26fcfee2b895f5fe2743d04efc3c43e19df59b61d9258e0 *lab/p01/test_codex_sandbox_job.py
b459c66e7cace5c3c4ee5deb8a79ac40162a05b270540e697ca05cfbc97e8db6 *lab/p01/test_codex_sandbox_pipe.py
d88f1cc97076a34208eda1fee2d6f0007ac4d179a53265d48021f282302b28f6 *lab/p01/test_crash_spike.py
5aacf1f65fa116172bdcf2975b0d015af7fee61b6ba8196939e53270f51da9a9 *lab/p01/test_engine_spike.py
953cb48ded0ccc1785d0618de06648ff5496ff5c7a013eaa164799ee8eb3d1c4 *lab/p01/test_event_normalizer.py
f72e743417dbb6be049237ef4abac8da0cc5b8c676ab4de7f7f0c549f0784151 *lab/p01/test_ipc_spike.py
e8fad87224b46e7ec085f44e2ace83304b2c274afa0ac865058aa483f80bbdfb *lab/p01/test_job_sampler.py
9fd1563fc7e29d4778e2f64064fc73fbff4bfe01eb4bf326228b1fcf719491e2 *lab/p01/test_launch_policy.py
73a7d04d225f7042d2d241fca41837d38392425d8363aa43600058bc13ab09bd *lab/p01/test_live_tasks.py
b5892adc38a2e3887aa1107fe0a1dcf6518e1aef2cdf48b03fbce7f695ee2c46 *lab/p01/test_mtcp_pipe_spike.py
0e51cc12933be20c0c7c7740d8549e7553e39f26c77e8bbfe61c966511910c0a *lab/p01/test_poc.py
f851009fc5de4f92e3f97db2774b665f8389d4d102edeb1c79f7431a09f17504 *lab/p01/test_provider_policy_spike.py
81dcc1ec41aab54c6a0e98065d1848a789528bd3e5bed82ffb548fc68181b2f2 *lab/p01/test_qt_spike.py
d4a19489bc271dc01773b96a8d2e2ec5a8973bb8939aac16cb3224fbd6578a19 *lab/p01/test_secret_scan.py
d970b4d67b4fb23e05ccbed922c2aad06be10ed2117e69cca8859f1fa6969129 *lab/p01/test_win_cancel_extended.py
5302a5c6d87cd3842289da6ca8b9a5e0f6f8566a52dc062c8dd3a1f856a9e984 *lab/p01/test_win_job_spike.py
8c44a0e0501eb3fb60f16f796088cb00150dfe2e1ec243775685dfdb43f30d3a *lab/p01/test_win_pipe_spike.py
64bf7e810c523ae8300f66fc2e96dc4005014b2e23d4cc2daa9b081d67b32b33 *lab/p01/tools/bench_cancel.py
29a6d6c2fbc415e69422fb50a63e69d48f8e98433871d92845aa4c12f6939e52 *lab/p01/tools/resource_probe.py
189d43cd13620fa16980b306a9a79915fd1c90108dc5995bb086448890b5a2eb *lab/p01/tools/run_suite.py
8bcc062042a1b24114046e91fdc11c9037b9810c2d13b2218e8cb5ffe76313ad *lab/p01/tools/startup_bench.py
fd7e3c2076cc716771de5b4cd8500256e48d5aecf8ec1e8f940b4c4b9520d3ac *lab/p01/tools/theme_switch_probe.py
7c8536859a099049044f97ef381e0eef1860c1fa99db5d9dbc8a89bd94ddfa7d *lab/p01/tools/w2_runner.py
826324c5aa025c308ec5c0f9dfb199528ee59c0d24adb988babccaa49eb50802 *lab/p01/win_job_spike.py
2505376dc25fce13e1ecde88329dca6972df3d73f7c34f323647bfd7fe79af03 *lab/p01/win_pipe_spike.py
4f0726f2da8b606a81af39b7d6beaa1537d295ddd580efe7d42b0629815ea38e *lab/p01/win_tree_fixture.py
46a0ca27ec13d879b4c67d8f514e46f11bd9f7d580bfb6cf6b26b65260ee515d *lab/p01/requirements-lab.txt
cc65ce7de3a9752899bc6769a0c96a9e602aa46e58d53e67bd960856643a3f1a *specs/v060/test_engine_boundaries.py
f59ee9de1e2738db822238bd2b773d43f9f2d6377fecb863a0a641f77e2394e6 *specs/v060/test_persistence.py
23d2dc30e5148489fd9255ae074e144d5f2bccadf2ff9068811f74227cc8d97b *specs/v060/test_studio_policy.py
37d274e9ec0de708f29c81be1e2f1ced821a0730b6ca8d99168c6e751f0d07b4 *specs/v060/validate.py
a476e1cdf05d7632f4709f628578242feb857dee336b9c7cb408a0511feadc79 *.claude/hooks/lab_tests.py
6b4498cfdd5d9998e04c8419fbd6b41086f640deb6607f05606d2ab9fe0c5c35 *src/mtac/__init__.py
0332a438a85f60a6fea8f9d8ac77471dd2c93d68dc57b80b58cc026fd23aa5eb *src/mtac/__main__.py
6b5976cf01b3ef69cfdcc69b4252f82a5b3f10d8d790e75a9085f58aec93fb2a *src/mtac/bootstrap.py
b5e79b545b603472d1ad6b9dd21582765e8308c846d50f41a837201493b9f1de *src/mtac/communication/__init__.py
bab6614918a6b334ee48f006bb518bdcbf151c5d6f6c96e883efe7ad50708179 *src/mtac/communication/codec.py
ea951686ec98a883f45ca57858188a45c105bc2a00a528fbef77f8f5fa8587f2 *src/mtac/communication/relay.py
23ab3baf29d5db6158fa8b83f086ec8af41618c2a7a6dc744dd4f8973b23e9a2 *src/mtac/communication/subscription.py
18f776f703bebbe5fcc757b3afff1b8a2f49127e2f0fb94f57229da1715b5b27 *src/mtac/communication/topics.py
e0c9f155d43deda51cae8d550f96b89522e05e84b1dcdd4247fef9ed57607f44 *src/mtac/core/__init__.py
76d1aa7a831626522052f4a293b2120d48d3382dba35e5739ffbc1f45eb6b887 *src/mtac/core/acceptance.py
a7b37479b78c6aeb8ae16d6ef24899dc7ba93954b51dea8f9e8bae2f289cc562 *src/mtac/core/architecture.py
ed32d3cd522ae55af0dcbc583423ab08ff7a97fdbb4a8e0cf1e8955720e7f496 *src/mtac/core/attempt.py
a6be2f484f4c2d8d2c1f987a0aa9238512345f41f1b3838cca781cd9a3538c9a *src/mtac/core/audit.py
7b55692a472cad366f4c661ccb7ba5ffff5a5d34d5e808c70f0222787051f853 *src/mtac/core/design_views.py
f7e0207743d0ed81927ee984c91928e1f7ebc2c83161028131d58d39d4b5f249 *src/mtac/core/design_workflow.py
90e2152d41f70f1a55d7ed77a132569eea5869842b7346815e0d22285ee3c73b *src/mtac/core/engine_host.py
21c7853ace55311c7609127ac67f5a6ea6ebdee3494aed992a9848dfffc4ca77 *src/mtac/core/errors.py
294b1ac12e2730cd7ee0337558a85ca8964f5ae8560a7dec4ae0872a9bc3c2b2 *src/mtac/core/evidence_export.py
11155cf164999aa661eb7b5c106ab264a59d73402579f6321942a11450c6fdc0 *src/mtac/core/facade.py
d8a3e9bf31e2a120275d4c2b47b059575bfeac863894e600879d49d5904d09b3 *src/mtac/core/fetcher.py
5283dc1a6860ac87c5ccf1363f0df796f3397392e1697faa591414ff62678486 *src/mtac/core/gateway.py
b39f4059008bfd222e94523adcff8de5ec54782d33dd9c4e78e268a901df792c *src/mtac/core/governor.py
9259e37833acd1cd1238d147c86bb2a4110ad7c99a3d80011716df4f10cb6e9d *src/mtac/core/intake_views.py
593416c3c33a662f06d866d0d01d138c220ee839eadc31a2e3a15bec04991dfe *src/mtac/core/intake_workflow.py
0f8f2501f3c559eaf1ca33d9688a387b846bd6f4ec9bd591930cb24d1637b061 *src/mtac/core/integrity.py
5e2ff1ad1df9cc099be2277db4b0b9a2d608971a4421d7fc4955ce04e46a10f6 *src/mtac/core/lesson_service.py
36526aaf1a3b2e9f758789bc7a49111991420344a3812b86c9a226240e969182 *src/mtac/core/memory_service.py
5207414e0ffbab4ea9f12e5cac30759d178d7dcc33c2e8a0d178fa764697a707 *src/mtac/core/pipeline.py
b7576f9754b42e5d882a835b73749ef4508bea80f4f861bcc86ee955d3073e27 *src/mtac/core/planning.py
61ccc57c2add0e85763a5774a816a4709738a2ea331e2fd224b3f808e325950a *src/mtac/core/research_guard.py
920e3206d7e9f33dcfb9d85c668318725c0984890ddcf1d2bdbef6bafce4c23d *src/mtac/core/research_workflow.py
0d9a9e0b990c7b5cb805416b1dfccd59eb8fa871684680c364caa1cb4dfe29dd *src/mtac/core/scheduler.py
bc34fc7ecc21d0efc787667125b7d4ba3c1b9e6d947cdec29cf4c6a48dc1b748 *src/mtac/core/trace.py
6622ded5a67b37e54ac7222f1304a63be6b86e08279b2e74dfd58bfcdbd17d3c *src/mtac/core/verifier.py
74cd0ecb03187464163fb9446c7662f50fb8627000518d5d015691127820430e *src/mtac/domain/__init__.py
abd42b9e3283fe89e1cc82625a4f9d9c6a066ee07b24395607a8a4e3e60f1ebe *src/mtac/domain/acceptance.py
3cef669aa49067480981985d05741fc14bce0a4dbb41ac3619942c9569d94cc7 *src/mtac/domain/architecture.py
f97a8d06c0747db0b56785bef1da9764a87365ebc19aa5442850d430c5602392 *src/mtac/domain/audit.py
a06f79c765796ca5786f7949c0e2c5dd71b48f519476e9dcdb26328230a39568 *src/mtac/domain/baseline.py
eb970cda915bf73f55feba66fcbda8a0d5d000b1776139472c59f927d2c19cc2 *src/mtac/domain/brief.py
052c9f1340c34cb0bc6f7c58957cfd9e56f4568963db85c1f9476f792f01ec76 *src/mtac/domain/business.py
e3e822759294733d914a981033aa24e15400ace87d859a2d838284b608862bbb *src/mtac/domain/chain.py
30340d0961a19c543dc7cd81b7216c4994681d99bf7b0f347587f75a9fa38cbc *src/mtac/domain/common.py
9c22214729e0e3e4239e512402759bc850afb875a59f1b75e808c2df161fd256 *src/mtac/domain/conflict.py
7cc11214d7dd20f6a0f7428ed87b0d9ffdb3cc07e94ed4806adab7f94045109d *src/mtac/domain/contract.py
1437b41ba7df2e75eabdd7ec5f29aa1d872f35c5ffb879e1b9691b04a850d20b *src/mtac/domain/evidence.py
3c4cc8ad7912e810eba4b7eb3fcbc393148ccddf252d629008b3e8c25a928a22 *src/mtac/domain/fetch.py
30efba4682585794c47f503b1a98ad02dd00dd8c077f8354709727f02d5e29cc *src/mtac/domain/intent.py
37594c4a01e2004a471f7cfe8bffcec8f21ce0c5e0adf696fc837e0e7440048a *src/mtac/domain/interview.py
80cfea9afe8b741136caf37264683b1a6b2121525ee3d2a4ac3a37976cff3911 *src/mtac/domain/lease.py
53aa0586f4ea3cdd0e2f1b404e60ed08b8985abbf5426a7c2d06f6d7e194221c *src/mtac/domain/lessons.py
b6d48cca51d2798700300f9dd6b76fd00368861c6dc9dd345fa08199df732ce3 *src/mtac/domain/manifest.py
cb68c03691f59062aadf23a9611973c78b467c33097ab306d81d1f38c5a3cb41 *src/mtac/domain/memory.py
7f18466b657cf0aac45ee34d63399b42bba2d3a674aa69fa1e726d127742a273 *src/mtac/domain/plan.py
0be5195ea61269c58467768e635e274cab42df73f82889dd39bb57f6e5e8f2f2 *src/mtac/domain/product.py
f1b6cb3b20f58c33b9020e2e908b00b0dccd12df132bfe82dffadbdc0bf0bebd *src/mtac/domain/project.py
0cf730cf6fa6719f2e16f9fc2421767b2b362231fb20bae111f78eb161b92c07 *src/mtac/domain/requirement.py
12f96cfb2da8f53706bd723b9e4aad12d52b808bf3205b01820e29a7e1391e2c *src/mtac/domain/research.py
fd8784f25eeaa42285d771047c5eb0b4ea2b2be1f8e420a3339128838f6e49bc *src/mtac/domain/research_workflow.py
6b33170e156f9f21f92693c7954fc5590e1a1714d2281181bc4cf206c4459ef6 *src/mtac/domain/run.py
5550f768f1da92130e2ffd52deb245df922a54ca19731660aa4c6f3ddfa5ab29 *src/mtac/domain/runtime.py
72966a8eefb99a623bce7ae91316eca1943324a88f5c75b1e18ad02ae2dc55c2 *src/mtac/domain/seal.py
2cc8c592f0aadd4c970727ff3030f8d931c6fa678ba73c356cd14b384c407242 *src/mtac/domain/task.py
dedc06b2a5e38fa0c55d7a7f96365bc85a5393e21a5fd1944c22495ec762b624 *src/mtac/domain/trace.py
a840c7d39a499dd76a67c93b65cc1765718655c5bb7e44a3d61f19847852b9e9 *src/mtac/domain/untrusted.py
86aa46009c05e60761bf7581ae69ee1ceae15c2b3f1b9106827c8e90723f8169 *src/mtac/domain/verification.py
12abeae56be41e89576318a18dce721409d4c92dcecb7fcb50c514cc5a1c39a7 *src/mtac/engines/__init__.py
453d0298c3059272f47b61ba6ec7d85a0c1a4a7fd624940c832c72222536968d *src/mtac/engines/engineering/__init__.py
3da96d8459dd00ea643111c0c728d20ece7b7734dc18dfbe46383bfc20be6e5b *src/mtac/engines/engineering/engine.py
168ca6a822b22ad631e2c3f609333e6db90d30ebc410d481077b3a7e79b850fb *src/mtac/engines/registry.py
347e3169e273569a516ed478606fb2a7a31480be13dd2dd59b6d33410b176766 *src/mtac/infrastructure/__init__.py
6d33067f9e4f3afa074bfe4e961592f99a9b1c94cec399d0ab2f1174fe89dbd0 *src/mtac/infrastructure/git_candidates.py
15eedddb5525650559843ad901b3a2171c77957e10455b5fd2a9a0118ae27313 *src/mtac/infrastructure/isolation_preflight.py
c5f3dd608071a57b4047027b03d6a76a3a6ed239bc67739dda196bb5cd986bc1 *src/mtac/infrastructure/job_runner.py
875851d27162e12a7a2f89ad85997e45dcbce7bc3ee649de6ab5840e8af97a0d *src/mtac/infrastructure/lesson_store.py
8957ab68327ef6a35f62978395914f4b82674596078dd88ac7d1469175942afd *src/mtac/infrastructure/memory_store.py
de36c0ff07f6b3a3544f80319864d0367da060d9a8fefc3079ca5a94ddc3df4a *src/mtac/infrastructure/oracle_collector.py
6744675f49259863d901d7663f93163f817f18ba0ad6ee215934a56f700316c3 *src/mtac/infrastructure/oracle_runner.py
f7f93f30c6089c4e25fdfb44567b60b8622b2b57139b1952debfd4f8219bc14c *src/mtac/infrastructure/replay_transport.py
c3d1588383e4cf121cb23b4f0fdcdc6a7d374f54b03a790e91c9fd387ddfc9b4 *src/mtac/infrastructure/research_store.py
a1eb37cda162fbd82d88b79a0210deb67bf7c50483928447eedfe846c681ac52 *src/mtac/infrastructure/runtime_seal.py
d0571c45e23672c4c46cef412beb054154e7d322c02b2281fb83ecb291cef861 *src/mtac/infrastructure/runtime_store.py
b9d01ea59d0253aa1e2b8d1e9aec01d6030a88f9040b8ad509402f50a1f441ac *src/mtac/infrastructure/sandbox_probe.py
2d464472399bf925f61b3362cd90559f87a2583ad42dcac9b6bd297aadd81fc5 *src/mtac/infrastructure/scoped_memory.py
d8b58e660f9343ce934309d7043e84d01aba01370cb8f612a2835a640d07128f *src/mtac/infrastructure/sqlite_store.py
d2a38bf7ef6d23699da2e52cca7b84fdaa6e52f28c5887f879bb05c7d556ff16 *src/mtac/infrastructure/tree_hasher.py
88652975700869446827008d765fc932477869e105825e6b71286b33eeebc1d6 *src/mtac/infrastructure/txn.py
db033a9875de9f4919293414cdadca9f01f9df01bc70ecf046b01b7fe2cc2f57 *src/mtac/infrastructure/workflow_store.py
f0723952a46482953c33405e358d78c7e22494a85fdbebb7e94972cfb0326551 *src/mtac/platform/__init__.py
9b9c951b8053b422fc6dba90996bff0ca01d22335e28dd234fbf6d2e2d0913f4 *src/mtac/platform/config.py
38e46881c38a1b879a5aff281c29464b8b576885647c439bc79576da0b61ce30 *src/mtac/platform/paths.py
2c5ab42a61c12a2b5d87d78e5cbd21def8b1acaf81a15a0640bcf26315909135 *src/mtac/platform/winfolders.py
5947a0067cbe1f167fb6893b4bd7f883b47acd7e83ec8d5b4bcc40239a510657 *src/mtac/ports/__init__.py
3533c70dd6ceb2979eb1eada0589c3e7dfce4e2834cbb01c3dc09f28d1c417ff *src/mtac/ports/application.py
17a9666d94c84539d63ca645586327a6db17f70b7860ea3528891de9b4617716 *src/mtac/ports/engine.py
2458d21386282b9cbd2db3ac56be007a689350a115776354038ac9833d48ca2a *src/mtac/ports/fetch.py
4fc8861904add8e3e933af0a325d3bdc527002237b9eeb3e326025cd88064af0 *src/mtac/ports/integrity.py
702d80132f781d1596e5b4fab25c3cbc52e2d240b0bc0bac07869aafb16582ba *src/mtac/ports/lessons.py
ac3c49b1deede4518838f4e07d90ad2fce3ef1efee60e13149f67540e575bc7c *src/mtac/ports/messages.py
10410dc6a7dddfd2db0d043bae966761c2d68c235a1aeceed26122986215162c *src/mtac/ports/process.py
48dc07b9e4238ad44c646d94ad748bae84cebbbeaf1dffbd4cf974cc05fbbdde *src/mtac/ports/provider.py
aedf743914b3c0c520a48b6577d46a3464bb1bb3a40f2406c5f08bc6ebf8f87b *src/mtac/ports/research.py
0681184caf373e5b909c81e7f89af0be1ea3c969768628e99f0e1d076c654531 *src/mtac/ports/research_workflow.py
1fb39cb925f0ba36105e7b9f6939a5ba0628fa7c005a2fdd428bc05df620ae15 *src/mtac/ports/runtime.py
8358064f2deb94ff85cf9f8235544c281d038d52d2ceaa5721a25b23721ce942 *src/mtac/ports/scoped_memory.py
d93d5ff1fa7a4b418d4ab3b3e6a9f073e3386562d90c8e5e451d1899f1b150ba *src/mtac/ports/store.py
5b278bf410374bd3c9fea15993ca7f828cf7f9172cfd8b247c20e0cee5ce7537 *src/mtac/ports/vcs.py
54b1d3ca5354f5f0de46f601468ac1f65f40c01f3a9d4515f4c80b3c8290e1ab *src/mtac/ports/verification.py
b8a42a80337e30289da766859b9f138f622965689463487e09a46a9b0c6d6948 *src/mtac/providers/__init__.py
6388d4df7c9e47821540bf6b6045007451ff4bcf3ea67c70d298b8d0552fa570 *src/mtac/providers/claude_cli.py
d3ee8d694d3840bd300b10c287f820525a9dd01fdba5ef9314bb8e67c2b76eb5 *src/mtac/providers/codex_cli.py
408fa8dfe51bee78bc1c6a3dee04634971c8d7d510cfa49d95f58d13201a4882 *src/mtac/shells/__init__.py
cd57636a5ba9ae2f25b25401e9c630e91d4ab1b27d1b967b20789104cd6b6b21 *src/mtac/shells/cli.py
7eb70257593da06f682a3ddda54a9d260d4fc514f645237f5ca74b08f8da61a6 *tests/__init__.py
7eb70257593da06f682a3ddda54a9d260d4fc514f645237f5ca74b08f8da61a6 *tests/architecture/__init__.py
439f105797ba4010610fadfdfbf03b0789bad630fc46c0a61365b9422b04ad85 *tests/architecture/test_central_paths_and_config.py
a77d0b79f940e8c8848aad896083a35e6d7281df4de524bf78075d004f3c6202 *tests/architecture/test_composition_root.py
9b5b443d3ae777379c26159c994c092a98f7803588599e1227523cb1301a2bf6 *tests/architecture/test_domain_purity.py
b050a4fe0a6cde184b96c96ebacca31db0e5caa6c32b2359e88adac7c688e0f6 *tests/architecture/test_imports.py
ff7a77c1b9a7c340d20d97b5b8c0401f9e9ca00002c7f00210b8f8a838dee8d0 *tests/architecture/test_no_hidden_characters.py
1e0449dd7c0c77fd604c8cccfb38e1a138d3ae8fefd88968f8d6f596db6f7ab8 *tests/architecture/test_runtime_immutable.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 *tests/g04/__init__.py
0dc0c4ec1571bfed562bf10878b0756486b22c2ec3960c44b605d5f0f7d07fb3 *tests/g04/harness.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 *tests/g05/__init__.py
397d0f23a5e2420dd6c9281f531bb5958b84450d90d917e642060b1a4a4e0bc4 *tests/g05/design_g05.py
1af867b843c7a0d4ab6bff0cb3cf79bc9aaaaf4afbbc78d3352c81bdbe6255a5 *tests/g05/harness.py
4d654d96d0dd5a8318abc8f7f7101a43561717e958c84e3050da8f05208e70f7 *tests/mutation_check_claude_adapter.py
2d9d7738ac5a0725a9c04c10042ab5a31dca8e08fc1cef609b296c1c8b6f2dfa *tests/mutation_check_domain.py
cc8898dd20e278b660a8c76b304fa69dfa8e513ce21b3c6a861fd0039ee6b67e *tests/mutation_check_p06.py
5fbe59b1707cf68c4f84b13b559617f6d4318ec2bb19d49ce315fbe7b68fb554 *tests/mutation_check_p07.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 *tests/security/__init__.py
3f221bc9459a839ed49e2976bc90bb9051145f10f7147a396bd8b24b3f248531 *tests/security/g07_registry.py
85746ad76c19d10cc7f95a3ce359837a672d72eff06bf97eb38d0ca76c6eafc5 *tests/security/model.py
950d4da674504a42119b074963d351aa3d320d95d3c76894a33c3d50b228411b *tests/security/test_g07_registry.py
7eb70257593da06f682a3ddda54a9d260d4fc514f645237f5ca74b08f8da61a6 *tests/unit/__init__.py
a513a793d60f5adaa9fcdd0bb551469bdb4f40448096f2cfb61a003449daa695 *tests/unit/contract_fixtures.py
e9bddec79e5c09e5b86820b644a1553fc94b2b4e33442b341043b76b68c856ab *tests/unit/domain_fixtures.py
0e0f69fe144fc255bd02f5893eb0472bec545e604a6ab302e307eb376837ee75 *tests/unit/fixtures/fake_codex.py
03ce80f6b11a8c1923d405c26b9d623d1167b5cb501babfe3ee4bf1253d56314 *tests/unit/fixtures/fake_codex_tasks.py
d6496c8b80fb7b599bee00ad31d007a0bff08fd0918410ba6b11200768bad2e2 *tests/unit/fixtures/p03_slice/base/booking.py
ac11d03461721be5865afa9f2e97ddd84035e0e6f82b7f1769947a478dc29cc8 *tests/unit/fixtures/p03_slice/oracle/test_no_double_booking.py
f7f76d203a4eee1a70c112226ea05b91d84829ef35f7b4997cc983d19afef6c6 *tests/unit/fixtures/p03_slice/reference/booking.py
11a5488ad0c4a4d366207f66ef384eae36739581a881c169df41031652270e93 *tests/unit/fixtures/p06_proof/oracle/test_acceptance.py
5e770da306bcfeb8334247f3e10f75855c5a76e79bf20c17da13754959fa4081 *tests/unit/p06_proof_rig.py
4ae889416245ba6d90f9b1420deb11c865c7df23015d2d30938b7255da9dc5e0 *tests/unit/provider_fakes.py
85fd4bb4c84dca6a7297dcb2a81a8146edeafa1e7380fce17694261878e0c409 *tests/unit/store_contract.py
51d4056d3b8a529e903eac2743af8f328bcad0d4b0cdb9dfea6f03bdf78e4d96 *tests/unit/test_acceptance.py
479f972824a33f48bf37b061e09121eb2024771fafb6302be6bbc71af5405109 *tests/unit/test_architecture.py
77a038a0f41a1a35c2dbcfe152c83bc8b0750687cb4c0fc3fe38be6026e46fc0 *tests/unit/test_baseline_preflight.py
5f2bb0f460055f3a1f06699fbec8164d605504740fa99ab10a580ed59c1a5f2c *tests/unit/test_business_analysis.py
d7e389f64ba188ee89465fbd3e13fb1e9430d553e5f97688dcae4647e96f15af *tests/unit/test_claude_adapter.py
f8e55efc74da3cf80814121b0697157bc732c63072e72c36234ff0441bc937ee *tests/unit/test_claude_cli_auth.py
31da5c446ad83f21a879384ab11450fea6967625edca00138a301905ef1182f2 *tests/unit/test_claude_cli_detect.py
5d42c5058fe59d565feb0083d5ac54737790b7901432e80e2ced9ef8077f64df *tests/unit/test_claude_cli_launch.py
24d655e6fab55018cafbed07c2a4e5da702b87e68d15874c9b419774be5d5651 *tests/unit/test_claude_probe.py
66614d8513fdd1c81ac1d5ba187908c9a154c973d388808f2f30148d650c1734 *tests/unit/test_cli.py
253997dc72cf61599438656ef14dafafbf113a3ca8d41e4a45e4e99e1827b3a4 *tests/unit/test_com_g07.py
553d421b1763e31f432779fa37a1bd5c4963c71bb1545697ef98ccbf68050aa3 *tests/unit/test_config.py
b55296191d95858fe8dffd040f3d340ca3190ad9fd5da1572fe18fc796b65068 *tests/unit/test_contract_integrity.py
1e975a07fe586871573387105d868e3403949f4137f42a9cf5fb24926f3d98b5 *tests/unit/test_core.py
5bbf83903837e44def3bd1e07099ab79fd1b9cf08c4340cf2cfce95e4c66cb02 *tests/unit/test_design_baseline.py
d8de2d4ba706f84fc1ff4be2416ca46825dcaf53b635468dfd346757cbf1d438 *tests/unit/test_design_workflow.py
e264210843aa7023b195e3a6b91640123b606b217a81e4005f99d58e9cd820b0 *tests/unit/test_dev_tools.py
52e163da78cdd3877e3aa98648b9a4b7a2377c8a927cd60bd0b5db7e7baa512d *tests/unit/test_domain_intake.py
c5a9b59b8d6160139b11be31035c37526c5004bc7742d2f9561a22b21d3256b9 *tests/unit/test_domain_interview_conflict.py
f1290ec96a7d689430989171f76be43126fa97cd813596093bdcbf614ccac5d3 *tests/unit/test_domain_project.py
c5b7dc6565aa6fe7dbbfa09c54185929275ddea64f354319a841e4e1f7567c32 *tests/unit/test_engine_roles.py
84af7e2a5af6118bc409d64b692c71fa1ef231b9340735fa4768a42a3bf618a5 *tests/unit/test_evidence_export.py
65849edef4c65dafc7871e0ef179c380f1b237e6b18f4aaef83a36c735306bd5 *tests/unit/test_execution.py
322176b28926712c5e929e09bf1879f685350542b225be05e3f37af88dd131cb *tests/unit/test_fetcher.py
1e91461b51d1024a379cbcd3e28216a5cd4af43f359fbc39246e6021d3d2e737 *tests/unit/test_g04_corpus.py
194dc7dc660f3bb40a71534459e65bd90f08de199b22ca636d15f53d0338b0ef *tests/unit/test_g05_corpus.py
a61b106fe6d8db3dd65cc08d3d14ec5a6037445bf455c6cf796a42c2657b6495 *tests/unit/test_g05_design.py
1938d45feb7a3cff215e99efc0d9f89575123bae79f0b47ce30a851ce2345c07 *tests/unit/test_gateway.py
f8055317d309ed405def5fd46a90db942da08b89e1a2137ff996a422d3527e38 *tests/unit/test_intake_workflow.py
246a34573f4f6c4055e83f8c03d80bd797b7e90dbc0412ef44a9dfbc4a9116ec *tests/unit/test_journal_chain.py
99a4b4cf1180822b30f6de896d5fc37b36329e287f56ff8b22b8edcdaa07ecb2 *tests/unit/test_lease.py
8839e752efd409cc15cf91589e630e7d0b43efb496ad0fc0666e786d4e793d6b *tests/unit/test_lessons.py
d5f10433cc4978171cfb2eb3f76e0a939427cf595082eb0fe73f221b8b612c71 *tests/unit/test_mandatory_gate.py
0c893563f7e90606c75899889caa4008da5fa7eed15cac7bc2a63953882cbdec *tests/unit/test_mtcp_codec.py
5cd34f66c166351cb5d4d2707a321a1a00b1dcb1c6fecc06c93070fb42735181 *tests/unit/test_paths.py
5e55a0107195b39e65b53aef7e2afd36c58639b79ceeb4345113613a11f718de *tests/unit/test_pipeline.py
055c76a124264b7df5b220216a43b727bbe1d8f5ba7d0825b9a4b828fdd7dc3d *tests/unit/test_plan.py
2d14fd2397e13a0ce90e220dd08cf0216bbe1498ea845bb930b13d864424ebf7 *tests/unit/test_ports.py
bfd0e047239062932a570f84ea7d2a1e1327dc3c449d2ee03e328e5b72093b05 *tests/unit/test_qa03_tamper.py
efe36f593a473df4a1788f1b23ce41e182ed32460cd1b4903053a478e8f3acff *tests/unit/test_research_domain.py
cdcf0c020e68fdece7f6298b89d62931307ae1f108fd03ea220b3c0c9f1433fa *tests/unit/test_research_store.py
bbac147fdef1aa5cbea19c2c260529aa493af0a3f3d7acd2730141ea8620f5b8 *tests/unit/test_research_workflow.py
a5f12779453b1188f96d6759f949ba24aa57637a3ff1fd7b1810c66b414e5fe6 *tests/unit/test_runtime_facade.py
e6f41c8e22d29dfa5ef06ea17bddd1adc6123486e068842e10d610564a03e74d *tests/unit/test_runtime_seal.py
73d44c08f5f06c5e272b8561599dc106fc32d45130058eb82a82fcfa503d1864 *tests/unit/test_runtime_store.py
455e0f78aa630734d29643bf55652325d2c39cf8fb209677e42c86550c9adf2a *tests/unit/test_sandbox_probe.py
54943e6bdcd9d8fcfac925636836970db61edac104d2d5516191d72f1552eac1 *tests/unit/test_scheduler.py
38cc0df04b69fe005d561babb08688316455c7385d807ec4a3f3116a52dc6fd9 *tests/unit/test_scoped_memory.py
01c9af5eac833914fa9c972b9c74a346391e47c88f2ce8c5fba57df94584ee0b *tests/unit/test_seal_wiring.py
d71a60be62935059eeb003e29f8de65f73d15a2bfa4cdfc03cf3ec74d8173151 *tests/unit/test_secret_guard.py
c02a7172df2ee432c6a74dade3cbea6e4135ac7e70fc8a998826cad239357c99 *tests/unit/test_security_audit.py
6cd7336d6c67305fe413bad20c1bae06697dac0eb477d332a56d61613adf99d3 *tests/unit/test_slice.py
790a72b890e610a85a0034bf68e95481a6cfc5314b160c7d0346d3554ba26085 *tests/unit/test_slice_oracle.py
01191007ad84d1eaef7a5dd8cb09f248b8e14721851ac23b8013b2914b56ae9e *tests/unit/test_sqlite_store.py
32fff1f94cd4f73ea0e871aa144f7db31f087ed0342ab995da2d1f94897fb77e *tests/unit/test_subscription.py
8b96ac03c242a3acc585d984e391c3922730ecbd96f4a0254f1beb9838ab50e1 *tests/unit/test_task_runtime.py
42415c109aa4d5ef417426e8bd80a163f86bdb98fd042ed212e48117980b3f91 *tests/unit/test_task_verification.py
aea9c52da341534324b92c730bc433c6be95ddc8ea615b87d57e778d2fd23ed9 *tests/unit/test_trace.py
7875e7b1d1c3000657a265cff445729553091b11974738849e9ac49ccecb7754 *tests/unit/test_untrusted.py
7ae1bb8cc3021f91d3b63ad516cd003a198027c55e07733045f29289fdf0dc10 *tests/unit/test_verification.py
b4963bd44df1ffbf1ec8527d84c575cbada767ab959d44b6cb80d8ff9f2cfbfd *tests/unit/test_wp00_isolation.py
148ef71cd1a03f242b0bf98488aa3cb1e197064bb95698e3806201fe03cdff3b *pyproject.toml
35d45906ab927e23b2abb7d028022ac08cc95f8c7b65dd66bf157a4835f78476 *tools/claude_ai07.py
3bbcc6bac955f7d738cfb01787d59ffcf9b52801d86314c9e85e5dd1018ae26b *tools/claude_probe.py
720367253e74143a64db9db8b31cca9da9bf67c005db170dbd19b0cf9e74f104 *tools/dev.py
ad39779cc978b5967a279fb7ca6511b83a9ab890ed89560419ea08220312d702 *tools/p03_slice.py
b390f2d917257f6b5f35cf65b8808e875ea5210d6718b81bd2296979f5543d6b *clean.bat
ec2b43bd2cfdc1f3eb17a08e8e5e4ce5d7f5fd271427fe09ed3181f6d625cb11 *doctor.bat
e0a925eb98ebc7eff56dd914ec8e138203c291260e6144076804b37a89383c35 *install.bat
edec3fad0403dbfdcccd0204e60cd7b4880464e723190782c41ba67460be3725 *package.bat
b945446d2207d0bb09b2665c6c77f4bfd9cb14587ff04a831b87ffebe0d7df13 *run-cli.bat
430757c56153c82eca04f8fd69be2862979e3b14f67b207f59a308a81e67bd01 *setup.bat
c6ba30612ab5b35fe3c8e35405f2021cffd33ab4c059816a01f728132cc8d58d *test-full.bat
0d09e503ba9f4e63ca2b4046c61c2f760ba5b57641d7d0a05c7a126b2fb04b72 *test.bat
