# Test status (AmataShield 1.2.0, 29 November 2026)

Command: `python -m unittest discover -s tests -t .` (or `python -m pytest`). Result on 29 Nov 2026: **104 passed, 0 failed** (after merging the deployed version's 11 hosting tests). `node tests/frontend_unit.mjs`: all passed.

A browser walkthrough was also run with headless Chrome on a 390x844 phone screen: landing page (EN and RW), help chat, login, buyer dashboard, deal page, PDF and PNG export, listing, public profile, follow, settings (night theme, Kinyarwanda), help, verification, staff sign-in with authenticator enrolment, staff console, users, user detail, staff accounts. No script errors were logged.

## What is NOT tested
- Real email delivery through an SMTP server (tests capture emails in memory).
- Gunicorn on Render (not installable in the test environment; the same `run:app` object was tested).
- Gemini and Google Maps with real keys (fallback paths are tested).
- Kinyarwanda wording quality (needs a fluent reviewer).
- Field use with real farmers, buyers and drivers.

## test_accounts.py (9)
- test_admin_only_endpoints
- test_csrf_header_required
- test_login_throttle
- test_password_is_hashed_in_database
- test_payment_methods
- test_phone_formats_normalised
- test_profile_and_password_change
- test_register_login_logout_me
- test_registration_validation

## test_contract.py (4)
- test_deal_actions_have_handlers_for_every_server_action
- test_every_api_path_used_by_the_frontend_exists
- test_every_data_act_has_a_handler
- test_frontend_files_have_no_inline_styles_or_scripts

## test_deal_flow.py (17)
- test_booking_hold_expires_and_litres_return
- test_booking_requires_other_party_confirmation_and_records_both_timestamps
- test_buy_request_answered_by_farmer
- test_cannot_overbook_or_book_own_or_wrong_role
- test_decline_and_cancel_release_litres
- test_listing_roles_and_filters
- test_listing_validation
- test_outsider_cannot_see_deal_or_evidence
- test_buyer_rejection_opens_dispute
- test_complete_happy_path_with_driver
- test_no_agreed_range_still_releases_but_says_so
- test_self_transport_and_out_of_range_needs_buyer_waiver
- test_unclear_photo_requires_redo_and_does_not_release
- test_audit_chain_detects_tampering
- test_evidence_is_immutable_in_database
- test_rejects_fake_and_oversized_files
- test_upload_metadata_hash_and_original_preserved

## test_disputes_payments_ai.py (16)
- test_amount_mismatch_warning_and_rules
- test_rejected_payment_flags_both_and_opens_dispute_then_recovers
- test_third_party_cannot_touch_payment
- test_coop_admin_can_observe_and_comment_only
- test_open_comment_evidence_withdraw
- test_outsider_blocked_and_events_immutable
- test_extraction_is_a_suggestion_until_a_person_confirms
- test_gemini_errors_are_handled
- test_outsider_cannot_analyse
- test_reading_mismatch_between_ai_and_tester_is_flagged
- test_summary_sends_no_names_or_phones
- test_unconfigured_returns_503_not_crash
- test_dashboard_for_each_role
- test_duplicate_file_flagged
- test_path_traversal_blocked
- test_security_headers_and_static_pages

## test_routing.py (14)
- test_bicycle_has_no_traffic_preference
- test_buyer_sets_dropoff_seller_cannot
- test_cache_saves_repeat_calls_for_five_minutes
- test_google_request_shape_and_motorcycle_mode
- test_no_key_uses_clearly_labelled_estimate
- test_places_copied_from_listing_and_buyer_profile
- test_two_wheeler_falls_back_to_drive_then_to_rough_estimate
- test_validation_and_access
- test_arrival_records_actual_time_and_flags_overrun
- test_deadline_passed_while_in_transit
- test_no_personal_adjustment_before_three_trips_and_factor_is_clamped
- test_personal_pace_is_learned_after_three_trips
- test_release_warns_when_expected_trip_is_longer_than_agreed
- test_within_limit_is_reported_as_fine

## test_sample_data.py (2)
- test_sample_sql_loads_and_demo_users_can_log_in
- test_schema_can_be_applied_twice

## test_v12_features.py (31)
- test_email_code_for_staff
- test_enrolment_then_totp_code_then_wrong_code
- test_least_privilege
- test_owner_bootstrap_from_environment
- test_staff_password_rule
- test_users_cannot_use_staff_accounts_on_the_user_login
- test_reset_by_email
- test_reset_by_whatsapp_with_support_staff
- test_unknown_phone_gets_the_same_answer
- test_wrong_codes_lock_the_code
- test_deactivate_then_login_reactivates
- test_delete_needs_no_open_deals
- test_email_verification_and_email_notifications
- test_language_and_theme
- test_profile_photos_hidden_until_enabled
- test_registration_records_account_kind_and_policy_version
- test_personal_and_company_documents
- test_buy_request_partial_offer_leaves_the_rest_open
- test_feedback_between_deal_participants
- test_follow_and_get_notified_of_new_posts
- test_website_feedback_and_staff_reply
- test_moderation_history_cannot_be_edited
- test_report_uphold_with_strike_suspends_and_user_can_appeal
- test_suspension_ends_by_itself
- test_three_strikes_ban
- test_delete_only_one_sided_deals
- test_export_pdf
- test_manual_proof_of_payment
- test_faq_answers_in_both_languages
- test_public_config_and_legal_pages
- test_dry_run_changes_nothing_and_apply_anonymises
