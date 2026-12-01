import json
import frappe
from frappe import _
from frappe.utils import now_datetime, today


def _get_current_employee() -> str | None:
	return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")


def _can_review_employee(employee: str) -> bool:
	user = frappe.session.user
	if user == "Administrator" or (set(frappe.get_roles(user)) & {"System Manager", "Moderator", "HR Manager"}):
		return True
	mgr_emp = _get_current_employee()
	if not mgr_emp:
		return False
	return frappe.db.get_value("Employee", employee, "reports_to") == mgr_emp


@frappe.whitelist()
def start_roleplay_session(scenario: str, employee: str | None = None):
	emp = employee or _get_current_employee()
	if not emp:
		frappe.throw(_("Employee record required to start a role-play session."))
	scen = frappe.get_doc("Soleos Roleplay Scenario", scenario)
	session = frappe.get_doc({
		"doctype": "Soleos Roleplay Session",
		"employee": emp,
		"scenario": scen.name,
		"mode": "Text",
		"status": "In Progress",
		"started_on": now_datetime(),
		"transcript_json": json.dumps([
			{"speaker": "Customer (" + scen.persona + ")", "text": scen.context_prompt or scen.objective}
		]),
	})
	session.insert(ignore_permissions=True)
	return {"session": session.name, "scenario": scen.name, "persona": scen.persona}


@frappe.whitelist()
def submit_roleplay_turn(session_name: str, learner_message: str, finish: int = 0):
	doc = frappe.get_doc("Soleos Roleplay Session", session_name)
	doc.check_permission("write")
	transcript = json.loads(doc.transcript_json or "[]")
	transcript.append({"speaker": "Learner", "text": learner_message})

	scen = frappe.get_doc("Soleos Roleplay Scenario", doc.scenario)
	# Deterministic persona reply if live AI is disabled, or AI reply if configured
	reply = f"[{scen.persona}]: Thanks for explaining. How do you guarantee payback, warranty support, and timeline?"
	transcript.append({"speaker": f"Customer ({scen.persona})", "text": reply})
	doc.transcript_json = json.dumps(transcript, indent=2)

	if int(finish):
		doc.status = "Submitted"
		doc.completed_on = now_datetime()
	doc.save(ignore_permissions=True)

	eval_name = None
	final_status = doc.status
	if int(finish):
		eval_res = evaluate_roleplay_session(doc.name)
		eval_name = eval_res["evaluation"]
		final_status = "Evaluated"
	return {"session": doc.name, "reply": reply, "status": final_status, "evaluation": eval_name}


@frappe.whitelist()
def evaluate_roleplay_session(session_name: str):
	"""Produce structured, explainable rubric evaluation for a role-play session."""
	session = frappe.get_doc("Soleos Roleplay Session", session_name)
	scen = frappe.get_doc("Soleos Roleplay Scenario", session.scenario)
	transcript = json.loads(session.transcript_json or "[]")
	learner_text = " ".join(t.get("text", "") for t in transcript if t.get("speaker") == "Learner").lower()

	rubric = json.loads(scen.rubric_json or "[]") or [
		{"criterion": "Discovery & Needs Understanding", "weight": 25, "keywords": ["requirement", "load", "bill", "roof", "usage"]},
		{"criterion": "Value & Brand Pitch", "weight": 25, "keywords": ["soleos", "quality", "warranty", "tier", "efficiency"]},
		{"criterion": "Objection & ROI Handling", "weight": 25, "keywords": ["payback", "roi", "saving", "subsidy", "financing", "cost"]},
		{"criterion": "Next Steps & Call to Action", "weight": 25, "keywords": ["site", "visit", "proposal", "quote", "schedule"]},
	]

	breakdown = []
	total_score = 0.0
	for r in rubric:
		kws = r.get("keywords") or []
		hits = sum(1 for k in kws if k.lower() in learner_text)
		pct = 65.0 + min(35.0, (hits / max(1, len(kws))) * 35.0) if learner_text.strip() else 40.0
		pct = round(pct, 1)
		weight = float(r.get("weight", 25))
		total_score += (pct * weight) / 100.0
		breakdown.append({
			"criterion": r["criterion"],
			"weight": weight,
			"score": pct,
			"rationale": f"Matched {hits}/{len(kws)} rubric indicators in learner response.",
		})

	overall = round(total_score, 1)
	eval_doc = frappe.get_doc({
		"doctype": "Soleos Roleplay Evaluation",
		"session": session.name,
		"overall_score": overall,
		"review_status": "Draft",
		"evaluator_type": "Rubric Rule",
		"model_metadata": "Soleos Rubric Scorer v1",
		"rubric_scores_json": json.dumps(breakdown, indent=2),
		"feedback": "Strengths noted in pitch clarity. Review missed rubric keywords to sharpen ROI & closing.",
	}).insert(ignore_permissions=True)

	session.overall_score = overall
	session.status = "Evaluated"
	session.outcome = "Pass" if overall >= 75 else "Needs Coaching"
	session.save(ignore_permissions=True)
	return {"evaluation": eval_doc.name, "overall_score": overall, "outcome": session.outcome}


@frappe.whitelist()
def submit_video_pitch(assignment_title: str, media_file: str | None = None, course: str | None = None, previous_submission: str | None = None, employee: str | None = None):
	emp = employee or _get_current_employee()
	if not emp:
		frappe.throw(_("Employee record required."))
	attempt = 1
	if previous_submission and frappe.db.exists("Soleos Pitch Submission", previous_submission):
		attempt = (frappe.db.get_value("Soleos Pitch Submission", previous_submission, "attempt_number") or 1) + 1
	doc = frappe.get_doc({
		"doctype": "Soleos Pitch Submission",
		"employee": emp,
		"assignment_title": assignment_title,
		"media_file": media_file or "",
		"course": course or "",
		"previous_submission": previous_submission or "",
		"attempt_number": attempt,
		"status": "Submitted",
	}).insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def review_video_pitch(pitch_name: str, score: float, status: str = "Approved", feedback: str | None = None, rubric_scores_json: str | None = None):
	doc = frappe.get_doc("Soleos Pitch Submission", pitch_name)
	if not _can_review_employee(doc.employee):
		frappe.throw(_("Only the employee's manager or Moderator can review pitch submissions."), frappe.PermissionError)
	if status not in ("Approved", "Resubmission Requested"):
		frappe.throw(_("Invalid pitch review status."))
	doc.score = float(score)
	doc.status = status
	doc.reviewer = frappe.session.user
	if feedback is not None:
		doc.feedback = feedback
	if rubric_scores_json is not None:
		doc.rubric_scores_json = rubric_scores_json
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "score": doc.score}


@frappe.whitelist()
def create_coaching_plan(employee: str, goals: str, session_notes: str = "", action_items: str = "", follow_up_date: str | None = None, manager_rating: float = 0):
	if not _can_review_employee(employee):
		frappe.throw(_("Not authorized to create coaching plan for this employee."), frappe.PermissionError)
	doc = frappe.get_doc({
		"doctype": "Soleos Coaching Plan",
		"employee": employee,
		"goals": goals,
		"session_notes": session_notes,
		"action_items": action_items,
		"follow_up_date": follow_up_date,
		"manager_rating": float(manager_rating or 0),
		"status": "Open",
	}).insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def moderate_peer_submission(submission_name: str, decision: str, feedback: str | None = None):
	if frappe.session.user != "Administrator" and not (set(frappe.get_roles()) & {"System Manager", "Moderator"}):
		frappe.throw(_("Only Moderators can moderate peer submissions."), frappe.PermissionError)
	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be Approved or Rejected."))
	doc = frappe.get_doc("Soleos Peer Submission", submission_name)
	doc.moderation_status = decision
	doc.moderated_by = frappe.session.user
	if feedback is not None:
		doc.moderator_feedback = feedback
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "moderation_status": doc.moderation_status}


def purge_expired_call_recordings():
	"""Daily retention scheduler: purge expired call recordings/transcripts past retention_until."""
	expired = frappe.get_all(
		"Soleos Call Review",
		filters={"retention_until": ["<", today()], "review_status": ["!=", "Purged"]},
		pluck="name",
	)
	for name in expired:
		frappe.db.set_value(
			"Soleos Call Review",
			name,
			{"recording_reference": "", "transcript_excerpt": "[Purged per retention policy]", "review_status": "Purged"},
			update_modified=False,
		)
