import frappe


def setup_lms():
	"""Setup Soleos LMS custom fields, roles, spaced-repetition rules, templates, categories, and LMS sidebar links."""
	_setup_it_trainer_role_and_no_certs()
	_setup_lms_custom_fields()
	_setup_default_spaced_repetition_settings()
	_setup_default_content_templates()
	_setup_default_collateral_categories()
	_setup_lms_navigation()
	from lms_custom.course_sync import sync_existing_lms_courses
	sync_existing_lms_courses()


def _setup_it_trainer_role_and_no_certs():
	if not frappe.db.exists("Role", "Soleos IT Trainer"):
		frappe.get_doc({
			"doctype": "Role",
			"role_name": "Soleos IT Trainer",
			"desk_access": 1,
		}).insert(ignore_permissions=True)

	# Disable certificates across Frappe Learning per Soleos policy
	if frappe.db.exists("DocType", "LMS Settings"):
		lms_settings = frappe.get_single("LMS Settings")
		if lms_settings.certifications:
			lms_settings.certifications = 0
			lms_settings.save(ignore_permissions=True)

	# Clean up any Custom DocPerm on standard LMS DocTypes so LMS permlevel rules are never shadowed
	for dt in ("LMS Course", "Course Chapter", "Course Lesson", "LMS Quiz", "LMS Question", "LMS Enrollment"):
		if frappe.db.exists("Custom DocPerm", {"parent": dt, "role": "Soleos IT Trainer"}):
			frappe.db.delete("Custom DocPerm", {"parent": dt, "role": "Soleos IT Trainer"})

	# Allow IT/Admin course creation without mandatory instructors via Property Setter in lms_custom
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	ps_doc = make_property_setter(
		"LMS Course",
		"instructors",
		"reqd",
		0,
		"Check",
		validate_fields_for_doctype=False,
	)
	if ps_doc:
		frappe.db.set_value("Property Setter", getattr(ps_doc, "name", ps_doc), "module", "LMS Custom", update_modified=False)


def _upsert_custom_field(dt: str, fieldname: str, label: str, fieldtype: str, **kwargs):
	existing = frappe.db.exists("Custom Field", {"dt": dt, "fieldname": fieldname})
	props = {
		"label": label,
		"fieldtype": fieldtype,
		"options": kwargs.get("options", ""),
		"default": kwargs.get("default", ""),
		"insert_after": kwargs.get("insert_after", ""),
		"in_list_view": kwargs.get("in_list_view", 0),
		"in_standard_filter": kwargs.get("in_standard_filter", 0),
		"read_only": kwargs.get("read_only", 0),
		"module": "LMS Custom",
	}
	if existing:
		cf = frappe.get_doc("Custom Field", existing)
		for k, v in props.items():
			setattr(cf, k, v)
		cf.save(ignore_permissions=True)
	else:
		cf = frappe.get_doc({"doctype": "Custom Field", "dt": dt, "fieldname": fieldname, **props})
		cf.insert(ignore_permissions=True)


def _setup_lms_custom_fields():
	# Course Lesson: Microlearning & Multi-language
	_upsert_custom_field(
		"Course Lesson",
		"soleos_is_microlearning",
		"Is Microlearning",
		"Check",
		insert_after="include_in_preview",
		in_standard_filter=1,
	)
	_upsert_custom_field(
		"Course Lesson",
		"soleos_duration_minutes",
		"Duration (Minutes)",
		"Int",
		insert_after="soleos_is_microlearning",
	)
	_upsert_custom_field(
		"Course Lesson",
		"soleos_microlearning_tags",
		"Microlearning Tags",
		"Data",
		insert_after="soleos_duration_minutes",
	)
	_upsert_custom_field(
		"Course Lesson",
		"soleos_template_type",
		"Microlearning Template",
		"Select",
		options="\nConcept Bite\nQuick Video\nChecklist\nScenario\nQuiz Bite",
		insert_after="soleos_microlearning_tags",
	)
	_upsert_custom_field(
		"Course Lesson",
		"soleos_language",
		"Language",
		"Link",
		options="Language",
		insert_after="soleos_template_type",
		in_standard_filter=1,
	)
	_upsert_custom_field(
		"Course Lesson",
		"soleos_parent_lesson",
		"Base Lesson",
		"Link",
		options="Course Lesson",
		insert_after="soleos_language",
	)

	# LMS Course: Multi-language & Estimated Duration
	_upsert_custom_field(
		"LMS Course",
		"soleos_language",
		"Language",
		"Link",
		options="Language",
		insert_after="category",
		in_standard_filter=1,
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_parent_course",
		"Base Course",
		"Link",
		options="LMS Course",
		insert_after="soleos_language",
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_estimated_minutes",
		"Estimated Duration (Minutes)",
		"Int",
		insert_after="soleos_parent_course",
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_training_app",
		"Training App / Module",
		"Data",
		insert_after="soleos_estimated_minutes",
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_due_date",
		"Course Due Date",
		"Date",
		insert_after="soleos_training_app",
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_default_due_days",
		"Default Due Days",
		"Int",
		default="14",
		insert_after="soleos_due_date",
	)
	_upsert_custom_field(
		"LMS Course",
		"soleos_auto_assign",
		"Auto-Assign by Role",
		"Check",
		default="1",
		insert_after="soleos_default_due_days",
	)

	# LMS Course Progress: Duration Tracking
	_upsert_custom_field(
		"LMS Course Progress",
		"soleos_time_spent_seconds",
		"Time Spent (Seconds)",
		"Int",
		insert_after="status",
		read_only=1,
	)
	_upsert_custom_field(
		"LMS Course Progress",
		"soleos_completed_on",
		"Completed On",
		"Datetime",
		insert_after="soleos_time_spent_seconds",
		read_only=1,
	)


def _setup_default_spaced_repetition_settings():
	if not frappe.db.exists("DocType", "Soleos Spaced Repetition Settings"):
		return
	doc = frappe.get_single("Soleos Spaced Repetition Settings")
	if doc.intervals:
		return
	doc.enabled = 1
	doc.default_fail_interval_days = 1
	doc.default_max_interval_days = 30
	defaults = [
		("Fail", 0, 1),
		("Pass", 1, 3),
		("Pass", 2, 7),
		("Pass", 3, 14),
		("Pass", 4, 30),
	]
	for res_type, cnt, days in defaults:
		doc.append("intervals", {
			"result_type": res_type,
			"attempt_number": cnt,
			"interval_days": days,
		})
	doc.save(ignore_permissions=True)


def _setup_default_content_templates():
	if not frappe.db.exists("DocType", "Soleos Content Template"):
		return
	templates = [
		{
			"template_name": "Standard Lesson Template",
			"category": "General",
			"requires_review": 1,
			"description": "Structured lesson with overview text, media/video, activity, and knowledge check.",
			"blocks": [
				{"block_type": "Text", "heading": "Learning Objectives", "is_required": 1, "instructions": "Summarize what the learner will achieve."},
				{"block_type": "Video", "heading": "Walkthrough Video", "is_required": 0},
				{"block_type": "Activity", "heading": "Hands-On Practice", "is_required": 0},
				{"block_type": "Quiz Link", "heading": "Knowledge Check", "is_required": 0},
			],
		},
		{
			"template_name": "Microlearning Concept Bite",
			"category": "Microlearning",
			"requires_review": 1,
			"description": "Short 3-5 minute concept bite with key takeaway and quick checklist.",
			"blocks": [
				{"block_type": "Text", "heading": "Core Concept", "is_required": 1},
				{"block_type": "Image", "heading": "Visual Diagram", "is_required": 0},
				{"block_type": "Checklist", "heading": "Key Takeaways", "is_required": 1},
			],
		},
		{
			"template_name": "Case Study & Simulation Template",
			"category": "Case Study",
			"requires_review": 1,
			"description": "Real-world scenario with supporting document, case study, and quiz.",
			"blocks": [
				{"block_type": "Case Study", "heading": "Scenario Background", "is_required": 1},
				{"block_type": "Document", "heading": "Reference Datasheet / Policy", "is_required": 0},
				{"block_type": "Activity", "heading": "Recommended Action Plan", "is_required": 1},
				{"block_type": "Quiz Link", "heading": "Scenario Assessment", "is_required": 0},
			],
		},
	]
	for t in templates:
		if frappe.db.exists("Soleos Content Template", t["template_name"]):
			continue
		doc = frappe.get_doc({"doctype": "Soleos Content Template", **t})
		doc.insert(ignore_permissions=True)


def _setup_default_collateral_categories():
	if not frappe.db.exists("DocType", "Soleos Collateral Category"):
		return
	categories = [
		"Product Documents",
		"Brochures",
		"Sales Presentations",
		"Case Studies",
		"Technical Documents",
		"Policies",
		"Proposal Templates",
		"Marketing Documents",
		"Training Documents",
	]
	for cat in categories:
		if not frappe.db.exists("Soleos Collateral Category", cat):
			frappe.get_doc({
				"doctype": "Soleos Collateral Category",
				"category_name": cat,
				"enabled": 1,
			}).insert(ignore_permissions=True)


def _setup_lms_navigation():
	"""Register Soleos LMS portal pages in LMS Settings sidebar_items so they appear in main /lms."""
	if not frappe.db.exists("DocType", "LMS Settings"):
		return

	pages = [
		("soleos-it-training", "IT Training & Progress", "it-training", "ShieldCheck"),
		("soleos-lms-dashboard", "Soleos Dashboard", "lms-dashboard", "BarChart2"),
		("soleos-my-learning", "My Learning Hub", "my-learning", "BookOpen"),
		("soleos-coaching-hub", "Practice & Coaching", "coaching-hub", "MessageSquare"),
		("soleos-engagement-hub", "Engagement & Events", "engagement-hub", "Award"),
		("soleos-solar-calculator", "Solar Cost Calculator", "solar-calculator", "Calculator"),
		("soleos-collateral-library", "Collateral Library", "collateral-library", "FolderOpen"),
		("soleos-content-authoring", "Content Authoring", "content-authoring", "FileEdit"),
		("soleos-ai-authoring", "AI Content Generator", "ai-authoring", "Sparkles"),
	]

	lms_settings = frappe.get_single("LMS Settings")
	seen_wps = set()
	deduped = []
	for row in lms_settings.sidebar_items or []:
		if row.web_page not in seen_wps:
			seen_wps.add(row.web_page)
			deduped.append(row)
	changed = len(deduped) != len(lms_settings.sidebar_items or [])
	if changed:
		lms_settings.set("sidebar_items", [
			{"web_page": r.web_page, "title": r.title, "route": r.route, "icon": r.icon}
			for r in deduped
		])

	for wp_name, title, route, icon in pages:
		nav_route = f"lms-nav-{route}"
		# Ensure no Web Page shadows lms_custom/www/lms_custom/<route>.html
		for shadowed in (route, f"lms_custom/{route}", f"lms-custom/{route}"):
			shadow_wp = frappe.db.get_value("Web Page", {"route": shadowed}, "name")
			if shadow_wp:
				frappe.db.set_value("Web Page", shadow_wp, "route", nav_route, update_modified=False)

		existing_wp = frappe.db.get_value("Web Page", {"route": nav_route}, "name")
		desired_html = f"<script>window.location.replace('/lms_custom/{route}');</script>"
		if existing_wp:
			curr_html = frappe.db.get_value("Web Page", existing_wp, "main_section_html") or ""
			if curr_html != desired_html:
				frappe.db.set_value("Web Page", existing_wp, "main_section_html", desired_html, update_modified=False)
		else:
			wp_doc = frappe.get_doc({
				"doctype": "Web Page",
				"title": title,
				"route": nav_route,
				"published": 1,
				"content_type": "HTML",
				"main_section_html": desired_html,
			}).insert(ignore_permissions=True)
			existing_wp = wp_doc.name

		if existing_wp not in seen_wps:
			lms_settings.append("sidebar_items", {
				"web_page": existing_wp,
				"title": title,
				"route": nav_route,
				"icon": icon,
			})
			seen_wps.add(existing_wp)
			changed = True

	if changed:
		lms_settings.save(ignore_permissions=True)
