import json
import frappe
from frappe.utils import add_days, now_datetime, today

from lms_custom.analytics import calculate_readiness_for_employee, issue_certification, refresh_kpi_metric
from lms_custom.assignments import assign_learning_paths_for_employee
from lms_custom.authoring import (
	create_draft_from_template,
	publish_draft_to_lesson,
	review_content_draft,
	save_content_draft,
	submit_draft_for_review,
)
from lms_custom.coaching import (
	create_coaching_plan,
	moderate_peer_submission,
	review_video_pitch,
	start_roleplay_session,
	submit_roleplay_turn,
	submit_video_pitch,
)
from lms_custom.collateral import approve_collateral, create_collateral, create_new_collateral_version
from lms_custom.engagement import acknowledge_announcement, award_verified_points, send_learning_nudge
from lms_custom.integrations import log_integration_event, mark_session_attendance
from lms_custom.onboarding import generate_onboarding_plan, sign_off_milestone
from lms_custom.review_management import submit_content_review
from lms_custom.solar_calculator import save_solar_scenario
from lms_custom.spaced_repetition import upsert_review_schedule


SKILL_MODULES_33_TO_48 = [
	("33. Professional Conduct & Ethics", "Code of conduct, anti-bribery, gifts policy, confidentiality, dress code, punctuality, and public-listing quiet periods.", "Compliance & Conduct", 5, "conduct,ethics,compliance"),
	("34. Carrying the Company Brand", "Soleos brand story, approved elevator pitch, logo/tagline usage, approved claims, email signatures, and LinkedIn standards.", "Brand & Marketing", 4, "brand,pitch"),
	("35. CRM Usage & Pipeline Discipline", "Lead capture, deal stage hygiene, activity logging, forecasting accuracy, and CRM data-quality score.", "CRM & Sales Ops", 6, "crm,pipeline"),
	("36. Solar Project Cost Calculation", "System sizing, cost per watt, BOS/installation/transport, GST, subsidies, net metering, financing, payback, and margin limits.", "Commercial & Pricing", 7, "pricing,calculator,roi"),
	("37. Written Communication Excellence", "Business emails, follow-ups, proposal & tender writing, client messaging etiquette, and brand-voice copy.", "Communication", 5, "written,email,proposal"),
	("38. Spoken Communication & Pitching", "Discovery questioning, active listening, pitching, objection handling, negotiation, and CXO presentations.", "Communication", 6, "spoken,pitch,objection"),
	("39. Body Language & Executive Presence", "Posture, eye contact, greetings, reading customer cues, on-camera presence, and India/Africa cultural etiquette.", "Communication", 4, "presence,culture"),
	("40. Online & In-Person Meeting Etiquette", "Agenda prep, client research, punctuality, online discipline, site visit safety, client hosting, and 24-hour follow-up.", "Sales Execution", 4, "meetings,etiquette"),
	("41. Travel Policies & Approval Cycles", "Grade travel entitlements, international visas, booking, expense claims, and discount/credit/proposal approval hierarchies.", "Policies & Ops", 5, "travel,approvals"),
	("42. Product & Technical Knowledge", "Solar PV modules, string/central inverters, BESS storage, SCADA monitoring, warranties, and O&M service.", "Technical & Product", 7, "solar,technical,product"),
	("43. Market & Competitor Intelligence", "Quarterly competitor offers, EPC vs developer pricing positions, and win-strategy battlecards.", "Market Intelligence", 5, "competitor,market"),
	("44. Customer & Industry Knowledge", "C&I factory owners, utility/government buyers, capex vs opex/PPA concerns, and regional decision cycles.", "Market Intelligence", 5, "customer,industry"),
	("45. Tender & Government Procurement", "Tender documentation, EMD/BG compliance, technical qualification bids, and public procurement steps.", "Commercial & Pricing", 6, "tender,procurement"),
	("46. Account Management & After-Sales", "Sales-to-execution handover, commissioning customer success, SLA management, and referral generation.", "Account Management", 5, "handover,after-sales"),
	("47. Marketing Skills & Lead Handover", "Campaign planning, digital marketing, solar expos, lead nurturing, and MQL-to-SQL sales handover.", "Brand & Marketing", 5, "marketing,leads"),
	("48. Time & Territory Management", "Territory mapping, account prioritization, field route planning, and daily sales cadence.", "Sales Execution", 4, "territory,time"),
]


@frappe.whitelist()
def seed_all_dummy_data() -> dict:
	"""Idempotently populate realistic Soleos dummy data across all 48 LMS features."""
	prev_user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		return _run_seed()
	finally:
		frappe.set_user(prev_user)


def _ensure_user(email: str, first: str, last: str, roles: list[str], lang: str = "en"):
	if not frappe.db.exists("User", email):
		frappe.get_doc({
			"doctype": "User",
			"email": email,
			"first_name": first,
			"last_name": last,
			"language": lang,
			"user_type": "System User",
			"roles": [{"role": r} for r in roles],
		}).insert(ignore_permissions=True)


def _ensure_employee(emp_no: str, first: str, last: str, email: str, dept: str | None, desig: str | None, doj: str, reports_to: str | None = None) -> str:
	existing = frappe.db.get_value("Employee", {"user_id": email}, "name")
	if existing:
		return existing
	company = frappe.db.get_value("Company", {}, "name")
	doc = frappe.get_doc({
		"doctype": "Employee",
		"employee_number": emp_no,
		"first_name": first,
		"last_name": last,
		"gender": "Male",
		"date_of_birth": "1992-05-15",
		"date_of_joining": doj,
		"company": company,
		"department": dept,
		"designation": desig,
		"user_id": email,
		"reports_to": reports_to,
		"status": "Active",
	}).insert(ignore_permissions=True)
	return doc.name


def _run_seed() -> dict:
	# 1. Users & Employees (Manager + Field Sales India + Inside Sales + Kenya/Africa rep)
	_ensure_user("demo_mgr@soleosenergy.com", "Aarav", "Mehta", ["Employee", "Moderator", "HR Manager", "Course Creator"])
	_ensure_user("demo_field@soleosenergy.com", "Priya", "Patel", ["Employee", "LMS Student"], lang="gu")
	_ensure_user("demo_inside@soleosenergy.com", "Rohan", "Sharma", ["Employee", "LMS Student"], lang="hi")
	_ensure_user("demo_africa@soleosenergy.com", "Amina", "Mwangi", ["Employee", "LMS Student"], lang="sw")

	dept = frappe.db.get_value("Department", {}, "name")
	desig = frappe.db.get_value("Designation", {}, "name")

	mgr_emp = _ensure_employee("SOL-DEMO-MGR", "Aarav", "Mehta", "demo_mgr@soleosenergy.com", dept, desig, add_days(today(), -500))
	field_emp = _ensure_employee("SOL-DEMO-FLD", "Priya", "Patel", "demo_field@soleosenergy.com", dept, desig, add_days(today(), -20), mgr_emp)
	inside_emp = _ensure_employee("SOL-DEMO-INS", "Rohan", "Sharma", "demo_inside@soleosenergy.com", dept, desig, add_days(today(), -75), mgr_emp)
	africa_emp = _ensure_employee("SOL-DEMO-AFR", "Amina", "Mwangi", "demo_africa@soleosenergy.com", dept, desig, add_days(today(), -200), mgr_emp)

	# 2. Categories & Brand Settings (Feature 11)
	bs = frappe.get_single("Soleos Brand Settings")
	bs.brand_name = "Soleos Energy Academy"
	bs.primary_color = "#0F4C81"
	bs.secondary_color = "#F59E0B"
	bs.accent_color = "#10B981"
	bs.approved_footer_text = "© Soleos Energy — Approved Internal Training & Sales Enablement"
	bs.save(ignore_permissions=True)

	# 3. Seed all 16 Skill & Knowledge Modules (Features 33-48) via Soleos Course -> LMS Course
	created_courses = []
	first_lesson = None
	first_question = None
	for title, intro, cat_name, mins, tags in SKILL_MODULES_33_TO_48:
		if not frappe.db.exists("LMS Category", cat_name):
			frappe.get_doc({"doctype": "LMS Category", "category": cat_name}).insert(ignore_permissions=True)

		sc_name = frappe.db.get_value("Soleos Course", {"title": title}, "name")
		if not sc_name:
			sc = frappe.get_doc({
				"doctype": "Soleos Course",
				"title": title,
				"category": cat_name,
				"published": 1,
				"status": "Approved",
				"soleos_language": "en",
				"soleos_estimated_minutes": mins,
				"tags": tags,
				"short_introduction": intro,
				"description": f"<p>{intro}</p>",
			}).insert(ignore_permissions=True)
			lms_course = sc.lms_course
		else:
			lms_course = frappe.db.get_value("Soleos Course", sc_name, "lms_course")

		created_courses.append(lms_course)

		# Ensure Chapter, Microlearning Lesson & Quiz exist for each module
		chap = frappe.db.get_value("Course Chapter", {"course": lms_course}, "name")
		if not chap:
			chap = frappe.get_doc({"doctype": "Course Chapter", "title": "Core Module", "course": lms_course}).insert(ignore_permissions=True).name

		lesson_title = f"{title} — Micro-Lesson"
		lesson_name = frappe.db.get_value("Course Lesson", {"course": lms_course, "title": lesson_title}, "name")
		if not lesson_name:
			lesson_name = frappe.get_doc({
				"doctype": "Course Lesson",
				"title": lesson_title,
				"course": lms_course,
				"chapter": chap,
				"body": f"### {title}\n\n{intro}\n\n- Key takeaway 1: Apply Soleos standard process.\n- Key takeaway 2: Verify with manager checklist.",
				"soleos_is_microlearning": 1,
				"soleos_duration_minutes": mins,
				"soleos_microlearning_tags": tags,
				"soleos_template_type": "Concept Bite",
				"soleos_language": "en",
			}).insert(ignore_permissions=True).name
		if not first_lesson:
			first_lesson = lesson_name

		q_text = f"Key check for {title}: What is Soleos's primary standard?"
		q_name = frappe.db.get_value("LMS Question", {"question": q_text}, "name")
		if not q_name:
			q_name = frappe.get_doc({
				"doctype": "LMS Question",
				"question": q_text,
				"type": "Choices",
				"option_1": "Follow approved Soleos methodology and compliance guardrails",
				"is_correct_1": 1,
				"option_2": "Skip documentation and ad-hoc pricing",
				"is_correct_2": 0,
			}).insert(ignore_permissions=True).name
		if not first_question:
			first_question = q_name

		if not frappe.db.exists("LMS Quiz", {"course": lms_course}):
			frappe.get_doc({
				"doctype": "LMS Quiz",
				"title": f"{title} Quiz",
				"course": lms_course,
				"lesson": lesson_name,
				"passing_percentage": 50,
				"questions": [{"question": q_name, "marks": 1}],
			}).insert(ignore_permissions=True)

	# 4. LMS Program + Learning Path Rule + Assignments + 30/60/90 Onboarding + Spaced Repetition (Step 4)
	prog_name = frappe.db.get_value("LMS Program", {"title": "Soleos Sales Mastery Path"}, "name")
	if not prog_name:
		prog_doc = frappe.get_doc({
			"doctype": "LMS Program",
			"title": "Soleos Sales Mastery Path",
			"published": 1,
			"program_courses": [{"course": c} for c in created_courses[:4]],
		}).insert(ignore_permissions=True)
		prog_name = prog_doc.name

	if not frappe.db.exists("Soleos Learning Path Rule", "Demo New Joiner Onboarding Path"):
		frappe.get_doc({
			"doctype": "Soleos Learning Path Rule",
			"rule_name": "Demo New Joiner Onboarding Path",
			"enabled": 1,
			"program": prog_name,
			"course": created_courses[0],
			"country": "",
			"tenure_band": "0-30 Days",
			"due_days": 30,
			"auto_enroll_lms": 1,
			"create_onboarding_plan": 1,
		}).insert(ignore_permissions=True)

	for emp in (field_emp, inside_emp, africa_emp):
		assign_learning_paths_for_employee(emp)

	obp_field = generate_onboarding_plan(field_emp, add_days(today(), -20))
	obp_inside = generate_onboarding_plan(inside_emp, add_days(today(), -75))
	m30 = frappe.db.get_value("Soleos Onboarding Milestone", {"plan": obp_inside, "window": "30 Days"}, "name")
	if m30 and not frappe.db.get_value("Soleos Onboarding Milestone", m30, "manager_signed_off"):
		frappe.set_user("demo_mgr@soleosenergy.com")
		sign_off_milestone(m30, "Completed 30-day review successfully.")
		frappe.set_user("Administrator")

	upsert_review_schedule("demo_field@soleosenergy.com", first_question, is_correct=False, course=created_courses[0])
	sr_name = upsert_review_schedule("demo_inside@soleosenergy.com", first_question, is_correct=True, course=created_courses[0])
	frappe.db.set_value("Soleos Learning Review Schedule", sr_name, "status", "Due", update_modified=False)

	# 5. Content Draft, Collateral Library v1/v2 & Review Record (Step 5)
	if not frappe.db.exists("Soleos Content Draft", {"title": "Solar Rooftop Pitch Guide (Demo)"}):
		d_name = create_draft_from_template("Standard Lesson Template", "Solar Rooftop Pitch Guide (Demo)", created_courses[1])
		save_content_draft(d_name, blocks=[
			{"block_type": "Text", "heading": "Learning Objectives", "body": "Deliver the approved 60-second Soleos C&I pitch."},
			{"block_type": "Checklist", "heading": "Checklist", "body": "Confirm roof area\nVerify monthly kWh bill\nHighlight O&M warranty"},
		])
		submit_draft_for_review(d_name)
		review_content_draft(d_name, "Approved", "Branded and ready")

	if not frappe.db.exists("Soleos Training Collateral", {"title": "Soleos C&I Solar Brochure 2026"}):
		f1 = frappe.get_doc({"doctype": "File", "file_name": "soleos_brochure_v1_demo.txt", "content": b"Soleos C&I Brochure v1.0", "is_private": 0}).insert(ignore_permissions=True)
		c1 = create_collateral("Soleos C&I Solar Brochure 2026", "Brochures", file_url=f1.file_url, version="1.0", review_date=add_days(today(), 90))
		approve_collateral(c1, "Approved", effective_date=add_days(today(), -60), review_date=add_days(today(), 10))
		f2 = frappe.get_doc({"doctype": "File", "file_name": "soleos_brochure_v2_demo.txt", "content": b"Soleos C&I Brochure v2.0 (Updated TOPCon specs)", "is_private": 0}).insert(ignore_permissions=True)
		c2 = create_new_collateral_version(c1, "2.0", file_url=f2.file_url, review_date=add_days(today(), 180))
		approve_collateral(c2, "Approved", effective_date=today(), review_date=add_days(today(), 180))
		submit_content_review("Soleos Training Collateral", c2, "Approved", "Updated for TOPCon N-Type modules", add_days(today(), 180))

	# 6. Practice & Coaching (Step 6)
	if not frappe.db.exists("Soleos Roleplay Scenario", "C&I Factory Owner Price Objection"):
		frappe.get_doc({
			"doctype": "Soleos Roleplay Scenario",
			"scenario_name": "C&I Factory Owner Price Objection",
			"persona": "Textile Mill Managing Director",
			"difficulty": "Intermediate",
			"skill_tags": "pricing,roi,objection",
			"module_reference": created_courses[5],
			"objective": "Defend Soleos quality and explain 3.5-year payback & net-metering ROI against a cheaper local quote.",
			"context_prompt": "Your competitor quoted 10% lower for a 500 kW rooftop plant. Why should we pay more for Soleos?",
		}).insert(ignore_permissions=True)

	if not frappe.db.exists("Soleos Roleplay Session", {"employee": field_emp}):
		rp = start_roleplay_session("C&I Factory Owner Price Objection", field_emp)
		submit_roleplay_turn(rp["session"], "Soleos uses Tier-1 modules with guaranteed generation, O&M SLA, and a 3.4-year ROI payback.", finish=1)

	if not frappe.db.exists("Soleos Pitch Submission", {"employee": field_emp}):
		p = submit_video_pitch("60-Second C&I Elevator Pitch", course=created_courses[1], employee=field_emp)
		frappe.set_user("demo_mgr@soleosenergy.com")
		review_video_pitch(p, 88.0, "Approved", "Strong confidence and clear value proposition.")
		frappe.set_user("Administrator")

	if not frappe.db.exists("Soleos Coaching Plan", {"employee": field_emp}):
		frappe.set_user("demo_mgr@soleosenergy.com")
		create_coaching_plan(field_emp, "Master C&I ROI objection handling", "Reviewed first 3 factory calls.", "Complete Module 36 calculator exercises", add_days(today(), 7), manager_rating=84)
		frappe.set_user("Administrator")

	if not frappe.db.exists("Soleos Call Review", {"employee": field_emp}):
		frappe.get_doc({
			"doctype": "Soleos Call Review",
			"employee": field_emp,
			"customer_reference": "Gujarat Spinning Mills — 500kW",
			"consent_obtained": 1,
			"review_status": "Reviewed",
			"is_best_practice": 1,
			"recording_reference": "/files/demo_call_recording.mp3",
			"transcript_excerpt": "Customer: What warranty covers inverter uptime? Rep: 99.2% availability SLA.",
			"coaching_moments": "Great discovery question at 02:15 regarding peak tariff hours.",
		}).insert(ignore_permissions=True)

	if not frappe.db.exists("Soleos Peer Submission", {"title": "How We Won a 1MW Textile Rooftop Deal"}):
		ps = frappe.get_doc({
			"doctype": "Soleos Peer Submission",
			"title": "How We Won a 1MW Textile Rooftop Deal",
			"author": "demo_africa@soleosenergy.com",
			"category": "Winning Pitch",
			"content": "Used 15-minute load profile analysis + solar calculator scenario comparison to justify 18% margin.",
		}).insert(ignore_permissions=True)
		moderate_peer_submission(ps.name, "Approved", "Great real-world deal story!")

	# 7. Competencies, Readiness, KPI & Certifications (Step 7)
	comp_name = "Solar Financial & ROI Modeling"
	if not frappe.db.exists("Soleos Competency", comp_name):
		frappe.get_doc({
			"doctype": "Soleos Competency",
			"competency_name": comp_name,
			"category": "Technical & Product",
			"target_level": 80,
			"related_course": created_courses[3],
			"description": "Ability to size systems, calculate cost/watt, payback, and protect margin.",
		}).insert(ignore_permissions=True)

	if not frappe.db.exists("Soleos Competency Assessment", {"employee": field_emp, "competency": comp_name}):
		frappe.get_doc({
			"doctype": "Soleos Competency Assessment",
			"employee": field_emp,
			"competency": comp_name,
			"score": 62,
			"source": "Manager Assessment",
			"evidence": "Needs practice on net-metering tariff assumptions.",
		}).insert(ignore_permissions=True)

	for emp in (field_emp, inside_emp, africa_emp):
		calculate_readiness_for_employee(emp)

	if not frappe.db.exists("Soleos Employee Certification", {"employee": africa_emp}):
		issue_certification(africa_emp, "Certified Soleos Commercial Solar Advisor", created_courses[9], validity_days=365)

	if not frappe.db.exists("Soleos KPI Metric", "Q4 Sales Conversion vs Readiness"):
		frappe.get_doc({
			"doctype": "Soleos KPI Metric",
			"metric_name": "Q4 Sales Conversion vs Readiness",
			"kpi_type": "Deal Conversion Rate (%)",
			"definition": "Closed-Won CRM deals percentage compared against sales team readiness score.",
			"related_competency": comp_name,
			"related_course": created_courses[2],
		}).insert(ignore_permissions=True)
	refresh_kpi_metric("Q4 Sales Conversion vs Readiness")

	# 8. Engagement: Badges, Points, Challenges, Announcements, Nudges (Step 8)
	for bname, pts in [("Solar Starter", 25), ("Pitch Champion", 75), ("Soleos Master", 150)]:
		if not frappe.db.exists("Soleos Badge", bname):
			frappe.get_doc({"doctype": "Soleos Badge", "badge_name": bname, "min_points": pts}).insert(ignore_permissions=True)

	award_verified_points(field_emp, "Pitch Approved", 40, "Soleos Pitch Submission", "demo-pitch-1")
	award_verified_points(africa_emp, "Course Completion", 90, "Soleos Course", created_courses[9])
	award_verified_points(inside_emp, "Quiz Pass", 50, "LMS Course", created_courses[2])

	if not frappe.db.exists("Soleos Learning Challenge", "Q4 Solar Readiness Sprint"):
		frappe.get_doc({
			"doctype": "Soleos Learning Challenge",
			"challenge_name": "Q4 Solar Readiness Sprint",
			"start_date": add_days(today(), -10),
			"end_date": add_days(today(), 20),
			"goal_points": 150,
			"status": "Active",
			"rules_summary": "Earn 150 verified points across microlearning, quizzes, and approved pitches.",
		}).insert(ignore_permissions=True)

	if not frappe.db.exists("Soleos Announcement", {"title": "2026 TOPCon Price List & Margin Guardrail Update"}):
		ann = frappe.get_doc({
			"doctype": "Soleos Announcement",
			"title": "2026 TOPCon Price List & Margin Guardrail Update",
			"content": "<p>Minimum approved commercial margin is now 12%. Use the Solar Cost Calculator for all proposals.</p>",
			"due_date": add_days(today(), 5),
			"requires_acknowledgement": 1,
			"quiz_question": "What is the minimum approved commercial margin (%)?",
			"correct_answer": "12",
			"status": "Published",
		}).insert(ignore_permissions=True)
		frappe.set_user("demo_africa@soleosenergy.com")
		acknowledge_announcement(ann.name, "12%")
		frappe.set_user("Administrator")

	send_learning_nudge(field_emp, "Assignment Due", "Complete Solar Cost Calculation Module", "Your 30-day milestone is coming up.", channel="In-App", dedup_key=f"demo-nudge-{field_emp}")

	# 9. Integrations, Blended Learning, Consent & Solar Calculator (Steps 9 & 10)
	first_stage = frappe.db.get_value("CRM Deal Status", {}, "name")
	if first_stage and not frappe.db.exists("Soleos CRM Stage Rule", "Demo Stage Microlearning Trigger"):
		frappe.get_doc({
			"doctype": "Soleos CRM Stage Rule",
			"rule_name": "Demo Stage Microlearning Trigger",
			"crm_stage": first_stage,
			"course": created_courses[3],
			"lesson": first_lesson,
			"enabled": 1,
		}).insert(ignore_permissions=True)

	if not frappe.db.exists("Soleos Training Session", {"title": "Field Ride-Along & C&I Pitch Workshop"}):
		ts = frappe.get_doc({
			"doctype": "Soleos Training Session",
			"title": "Field Ride-Along & C&I Pitch Workshop",
			"session_type": "Field Ride-Along",
			"course": created_courses[5],
			"trainer": "demo_mgr@soleosenergy.com",
			"start_datetime": now_datetime(),
			"video_provider": "Google Meet",
			"meeting_link": "https://meet.google.com/demo-soleos-lms",
			"location": "Ahmedabad Industrial Park / Virtual",
			"status": "Scheduled",
		}).insert(ignore_permissions=True)
		mark_session_attendance(ts.name, field_emp, "Present", rating=5, comments="Very practical site walk-through")

	if not frappe.db.exists("Soleos Consent Record", {"employee": field_emp, "consent_type": "Call Recording"}):
		frappe.get_doc({
			"doctype": "Soleos Consent Record",
			"employee": field_emp,
			"consent_type": "Call Recording",
			"jurisdiction": "India DPDP",
			"consented": 1,
		}).insert(ignore_permissions=True)

	log_integration_event("HRMS", "Demo Seed Sync", field_emp, "Success", "Seeded India & Africa learner profiles", idempotency_key="demo-seed-hrms-1")

	if not frappe.db.exists("Soleos Solar Cost Scenario", {"scenario_name": "Demo 100kW Factory Rooftop"}):
		save_solar_scenario("Demo 100kW Factory Rooftop", system_size_kw=100, subsidy_percent=0, margin_percent=18, net_metering_enabled=1, financing_enabled=1)

	it_summary = seed_it_training_flow_data()

	return {
		"courses_seeded": len(created_courses),
		"it_courses_seeded": it_summary.get("it_courses", 0),
		"program": prog_name,
		"employees": [mgr_emp, field_emp, inside_emp, africa_emp],
		"status": "ok",
	}


@frappe.whitelist()
def seed_it_training_flow_data() -> dict:
	"""Seed IT Team Trainer login, role-specific Employees, and Frappe ERP/CRM feature courses (no certificates)."""
	from frappe.utils.password import update_password
	from lms_custom.it_training import create_it_training_course

	for role_name in ("Soleos IT Trainer", "Sales User", "Accounts User", "Stock User"):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(ignore_permissions=True)

	demo_users = [
		("it_trainer@soleosenergy.com", "Vikram", "IT-Trainer", ["Employee", "Soleos IT Trainer", "Course Creator"]),
		("erp_sales@soleosenergy.com", "Neha", "SalesRep", ["Employee", "LMS Student", "Sales User"]),
		("erp_accounts@soleosenergy.com", "Karan", "Accountant", ["Employee", "LMS Student", "Accounts User"]),
		("erp_stock@soleosenergy.com", "Suresh", "StoreKeeper", ["Employee", "LMS Student", "Stock User"]),
	]
	dept = frappe.db.get_value("Department", {}, "name")
	desig = frappe.db.get_value("Designation", {}, "name")

	for idx, (email, first, last, roles) in enumerate(demo_users, start=1):
		_ensure_user(email, first, last, roles)
		update_password(email, "soleos123")
		_ensure_employee(f"SOL-IT-0{idx}", first, last, email, dept, desig, add_days(today(), -30 * idx))

	it_courses = [
		{
			"title": "Frappe ERP v16: Sales Order & Quotation Enhancements",
			"training_app": "Frappe ERP",
			"target_roles": ["Sales User"],
			"due_date": add_days(today(), 10),
			"short_introduction": "Walkthrough of new Sales Order margin checks, quotation templates, and approval flow in Frappe ERP.",
			"lesson_body": "### New Sales Order Flow\n1. Open Quotation → Check Margin Guardrail.\n2. Convert to Sales Order.\n3. Verify Delivery Schedule.",
			"feature_release_tag": "v16.52 ERP",
		},
		{
			"title": "Frappe ERP: GST E-Invoicing & Payment Reconciliation",
			"training_app": "Frappe ERP",
			"target_roles": ["Accounts User"],
			"due_date": add_days(today(), 7),
			"short_introduction": "New automated IRN generation and multi-invoice payment reconciliation features for Accounts.",
			"lesson_body": "### GST E-Invoice Update\n1. Validate GSTIN & HSN.\n2. Generate IRN directly from Sales Invoice.\n3. Reconcile bank payments.",
			"feature_release_tag": "India Compliance",
		},
		{
			"title": "Frappe CRM & Stock: Inventory Reservation on Deals",
			"training_app": "Frappe CRM",
			"target_roles": ["Sales User", "Stock User"],
			"due_date": add_days(today(), 14),
			"short_introduction": "How Sales and Warehouse teams reserve solar panels/inverters when a CRM Deal moves to Won.",
			"lesson_body": "### Stock Reservation\n1. Move CRM Deal to Proposal/Won.\n2. Reserve warehouse stock.\n3. Confirm dispatch readiness.",
			"feature_release_tag": "CRM-Stock Sync",
		},
	]

	seeded_names = []
	for spec in it_courses:
		sc_name = frappe.db.get_value("Soleos Course", {"title": spec["title"]}, "name")
		if not sc_name:
			res = create_it_training_course(**spec)
			lms_c = res["lms_course"]
		else:
			lms_c = frappe.db.get_value("Soleos Course", sc_name, "lms_course")
		seeded_names.append(lms_c)

	# Seed realistic progress on enrollments & assignments for Admin dashboard view
	progress_samples = [
		("erp_sales@soleosenergy.com", seeded_names[0], 100.0, "Completed"),
		("erp_sales@soleosenergy.com", seeded_names[2], 50.0, "In Progress"),
		("erp_stock@soleosenergy.com", seeded_names[2], 50.0, "In Progress"),
	]
	for user_email, lms_c, pct, st in progress_samples:
		enr = frappe.db.get_value("LMS Enrollment", {"member": user_email, "course": lms_c}, "name")
		if enr:
			frappe.db.set_value("LMS Enrollment", enr, "progress", pct, update_modified=False)
		assign = frappe.db.get_value("Soleos Learning Path Assignment", {"user": user_email, "course": lms_c}, "name")
		if assign:
			frappe.db.set_value("Soleos Learning Path Assignment", assign, {"progress": pct, "status": st}, update_modified=False)

	return {"it_courses": len(seeded_names), "courses": seeded_names}
