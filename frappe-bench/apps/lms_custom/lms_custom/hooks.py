app_name = "lms_custom"
app_title = "LMS Custom"
app_publisher = "Soleos"
app_description = "LMS Customizations App for Soleos"
app_email = "admin@soleosenergy.com"
app_license = "mit"

# Migration / Setup Hooks
after_migrate = ["lms_custom.setup.setup_lms"]
after_install = ["lms_custom.setup.setup_lms"]

# Document Events
doc_events = {
    "CRM Deal": {
        "on_update": "lms_custom.integrations.on_crm_deal_update",
    },
    "Employee": {
        "after_insert": [
            "lms_custom.assignments.on_employee_change",
            "lms_custom.it_training.auto_assign_courses_for_user",
        ],
        "on_update": "lms_custom.assignments.on_employee_change",
    },
    "User": {
        "on_update": "lms_custom.it_training.auto_assign_courses_for_user",
    },
    "LMS Enrollment": {
        "on_update": [
            "lms_custom.assignments.sync_assignment_progress_from_lms",
            "lms_custom.engagement.on_enrollment_complete_award",
        ],
    },
    "LMS Quiz Submission": {
        "after_insert": [
            "lms_custom.spaced_repetition.on_quiz_submission_insert",
            "lms_custom.engagement.on_quiz_pass_award",
        ],
    },
    "LMS Course": {
        "validate": "lms_custom.it_training.enforce_no_certificates_on_course",
        "after_insert": "lms_custom.course_sync.sync_from_lms_course",
        "on_update": "lms_custom.course_sync.sync_from_lms_course",
    },
}

# Scheduled Tasks
scheduler_events = {
    "daily": [
        "lms_custom.spaced_repetition.process_due_learning_reviews",
        "lms_custom.onboarding.mark_overdue_milestones",
        "lms_custom.review_management.process_content_reviews_and_expiry",
        "lms_custom.coaching.purge_expired_call_recordings",
        "lms_custom.analytics.process_certification_expiry",
        "lms_custom.engagement.send_daily_learning_nudges",
    ]
}

# Permissions
permission_query_conditions = {
    "Soleos Learning Path Assignment": "lms_custom.lms_custom.doctype.soleos_learning_path_assignment.soleos_learning_path_assignment.get_permission_query_conditions",
    "Soleos Onboarding Plan": "lms_custom.lms_custom.doctype.soleos_onboarding_plan.soleos_onboarding_plan.get_permission_query_conditions",
    "Soleos Onboarding Milestone": "lms_custom.lms_custom.doctype.soleos_onboarding_milestone.soleos_onboarding_milestone.get_permission_query_conditions",
    "Soleos Learning Review Schedule": "lms_custom.lms_custom.doctype.soleos_learning_review_schedule.soleos_learning_review_schedule.get_permission_query_conditions",
    "Soleos Content Draft": "lms_custom.lms_custom.doctype.soleos_content_draft.soleos_content_draft.get_permission_query_conditions",
    "Soleos AI Content Draft": "lms_custom.lms_custom.doctype.soleos_ai_content_draft.soleos_ai_content_draft.get_permission_query_conditions",
    "Soleos Training Collateral": "lms_custom.lms_custom.doctype.soleos_training_collateral.soleos_training_collateral.get_permission_query_conditions",
    "Soleos Roleplay Session": "lms_custom.lms_custom.doctype.soleos_roleplay_session.soleos_roleplay_session.get_permission_query_conditions",
    "Soleos Roleplay Evaluation": "lms_custom.lms_custom.doctype.soleos_roleplay_evaluation.soleos_roleplay_evaluation.get_permission_query_conditions",
    "Soleos Pitch Submission": "lms_custom.lms_custom.doctype.soleos_pitch_submission.soleos_pitch_submission.get_permission_query_conditions",
    "Soleos Coaching Plan": "lms_custom.lms_custom.doctype.soleos_coaching_plan.soleos_coaching_plan.get_permission_query_conditions",
    "Soleos Call Review": "lms_custom.lms_custom.doctype.soleos_call_review.soleos_call_review.get_permission_query_conditions",
    "Soleos Peer Submission": "lms_custom.lms_custom.doctype.soleos_peer_submission.soleos_peer_submission.get_permission_query_conditions",
    "Soleos Competency Assessment": "lms_custom.lms_custom.doctype.soleos_competency_assessment.soleos_competency_assessment.get_permission_query_conditions",
    "Soleos Learning Readiness": "lms_custom.lms_custom.doctype.soleos_learning_readiness.soleos_learning_readiness.get_permission_query_conditions",
    "Soleos Employee Certification": "lms_custom.lms_custom.doctype.soleos_employee_certification.soleos_employee_certification.get_permission_query_conditions",
}

has_permission = {
    "Soleos Learning Path Assignment": "lms_custom.lms_custom.doctype.soleos_learning_path_assignment.soleos_learning_path_assignment.has_permission",
    "Soleos Onboarding Plan": "lms_custom.lms_custom.doctype.soleos_onboarding_plan.soleos_onboarding_plan.has_permission",
    "Soleos Onboarding Milestone": "lms_custom.lms_custom.doctype.soleos_onboarding_milestone.soleos_onboarding_milestone.has_permission",
    "Soleos Learning Review Schedule": "lms_custom.lms_custom.doctype.soleos_learning_review_schedule.soleos_learning_review_schedule.has_permission",
    "Soleos Content Draft": "lms_custom.lms_custom.doctype.soleos_content_draft.soleos_content_draft.has_permission",
    "Soleos AI Content Draft": "lms_custom.lms_custom.doctype.soleos_ai_content_draft.soleos_ai_content_draft.has_permission",
    "Soleos Training Collateral": "lms_custom.lms_custom.doctype.soleos_training_collateral.soleos_training_collateral.has_permission",
    "Soleos Roleplay Session": "lms_custom.lms_custom.doctype.soleos_roleplay_session.soleos_roleplay_session.has_permission",
    "Soleos Roleplay Evaluation": "lms_custom.lms_custom.doctype.soleos_roleplay_evaluation.soleos_roleplay_evaluation.has_permission",
    "Soleos Pitch Submission": "lms_custom.lms_custom.doctype.soleos_pitch_submission.soleos_pitch_submission.has_permission",
    "Soleos Coaching Plan": "lms_custom.lms_custom.doctype.soleos_coaching_plan.soleos_coaching_plan.has_permission",
    "Soleos Call Review": "lms_custom.lms_custom.doctype.soleos_call_review.soleos_call_review.has_permission",
    "Soleos Peer Submission": "lms_custom.lms_custom.doctype.soleos_peer_submission.soleos_peer_submission.has_permission",
    "Soleos Competency Assessment": "lms_custom.lms_custom.doctype.soleos_competency_assessment.soleos_competency_assessment.has_permission",
    "Soleos Learning Readiness": "lms_custom.lms_custom.doctype.soleos_learning_readiness.soleos_learning_readiness.has_permission",
    "Soleos Employee Certification": "lms_custom.lms_custom.doctype.soleos_employee_certification.soleos_employee_certification.has_permission",
}

# Override Frappe Learning course listing so employees see courses matching their role(s)
override_whitelisted_methods = {
    "lms.lms.utils.get_courses": "lms_custom.it_training.get_role_filtered_courses",
    "lms.lms.utils.get_course_count": "lms_custom.it_training.get_role_filtered_course_count",
}

# Page Renderer Hook to inject LMS Custom extensions into the Frappe Learning SPA
page_renderer = [
    "lms_custom.renderer.LMSCustomPageRenderer",
]

# Redirect /lms/* and legacy portal slugs to /lms_custom/*
website_redirects = [
    {"source": "/lms/it-training", "target": "/lms_custom/it-training"},
    {"source": "/lms/dashboard", "target": "/lms_custom/lms-dashboard"},
    {"source": "/lms/statistics", "target": "/lms_custom/lms-dashboard"},
    {"source": "/lms/lms-dashboard", "target": "/lms_custom/lms-dashboard"},
    {"source": "/lms/my-learning", "target": "/lms_custom/my-learning"},
    {"source": "/lms/coaching-hub", "target": "/lms_custom/coaching-hub"},
    {"source": "/lms/engagement-hub", "target": "/lms_custom/engagement-hub"},
    {"source": "/lms/solar-calculator", "target": "/lms_custom/solar-calculator"},
    {"source": "/lms/content-authoring", "target": "/lms_custom/content-authoring"},
    {"source": "/lms/ai-authoring", "target": "/lms_custom/ai-authoring"},
    {"source": "/lms/collateral-library", "target": "/lms_custom/collateral-library"},
    {"source": "/it-training", "target": "/lms_custom/it-training"},
    {"source": "/lms-dashboard", "target": "/lms_custom/lms-dashboard"},
    {"source": "/my-learning", "target": "/lms_custom/my-learning"},
    {"source": "/coaching-hub", "target": "/lms_custom/coaching-hub"},
    {"source": "/engagement-hub", "target": "/lms_custom/engagement-hub"},
    {"source": "/solar-calculator", "target": "/lms_custom/solar-calculator"},
    {"source": "/content-authoring", "target": "/lms_custom/content-authoring"},
    {"source": "/ai-authoring", "target": "/lms_custom/ai-authoring"},
    {"source": "/collateral-library", "target": "/lms_custom/collateral-library"},
]
