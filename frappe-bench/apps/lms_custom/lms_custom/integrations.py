import frappe
from frappe import _
from frappe.utils import add_days, getdate, today


def log_integration_event(integration_name: str, event_type: str, external_id: str, status: str = "Success", payload_summary: str = "", error_message: str = "", idempotency_key: str | None = None):
	if idempotency_key and frappe.db.exists("Soleos Integration Log", {"idempotency_key": idempotency_key}):
		return None
	return frappe.get_doc({
		"doctype": "Soleos Integration Log",
		"integration_name": integration_name,
		"event_type": event_type,
		"external_id": external_id or "",
		"status": status,
		"payload_summary": (payload_summary or "")[:250],
		"error_message": (error_message or "")[:250],
		"idempotency_key": idempotency_key or "",
	}).insert(ignore_permissions=True).name


def on_crm_deal_update(doc, method=None):
	"""Trigger microlearning assignment when a CRM Deal enters a mapped stage."""
	if frappe.flags.in_import or frappe.flags.in_patch:
		return
	stage = doc.get("status")
	if not stage or not frappe.db.exists("DocType", "Soleos CRM Stage Rule"):
		return
	rules = frappe.get_all("Soleos CRM Stage Rule", filters={"crm_stage": stage, "enabled": 1}, fields=["name", "course", "lesson"])
	if not rules:
		return

	owner_user = doc.get("deal_owner") or doc.get("owner")
	emp = frappe.db.get_value("Employee", {"user_id": owner_user}, "name") if owner_user else None
	if not emp:
		return

	for r in rules:
		idem_key = f"CRM::{doc.name}::{stage}::{r.course}::{emp}"
		if frappe.db.exists("Soleos Integration Log", {"idempotency_key": idem_key}):
			continue
		if not frappe.db.exists("Soleos Learning Path Assignment", {"employee": emp, "course": r.course, "status": ["in", ["Assigned", "In Progress", "Completed"]]}):
			frappe.get_doc({
				"doctype": "Soleos Learning Path Assignment",
				"employee": emp,
				"user": owner_user,
				"course": r.course,
				"assigned_by_type": "Rule",
				"assigned_date": today(),
				"due_date": add_days(getdate(today()), 7),
				"status": "Assigned",
			}).insert(ignore_permissions=True)
		log_integration_event(
			"CRM",
			f"Deal Stage -> {stage}",
			doc.name,
			"Success",
			f"Triggered course {r.course} for {emp}",
			idempotency_key=idem_key,
		)


def handle_employee_exit_cleanup(emp_doc):
	"""Cancel open assignments/milestones when Employee status becomes Left/Inactive."""
	if emp_doc.status not in ("Left", "Inactive"):
		return 0
	open_assigns = frappe.get_all(
		"Soleos Learning Path Assignment",
		filters={"employee": emp_doc.name, "status": ["in", ["Assigned", "In Progress", "Overdue"]]},
		pluck="name",
	)
	for name in open_assigns:
		frappe.db.set_value("Soleos Learning Path Assignment", name, "status", "Cancelled", update_modified=False)
	log_integration_event("HRMS", f"Employee {emp_doc.status}", emp_doc.name, "Success", f"Cancelled {len(open_assigns)} open assignments")
	return len(open_assigns)


@frappe.whitelist()
def mark_session_attendance(session_name: str, employee: str, attendance_status: str = "Present", rating: int | None = None, comments: str | None = None):
	doc = frappe.get_doc("Soleos Training Session", session_name)
	updated = False
	for row in doc.attendees or []:
		if row.employee == employee:
			row.attendance_status = attendance_status
			if rating is not None:
				row.feedback_rating = int(rating)
			if comments is not None:
				row.feedback_comments = comments
			updated = True
			break
	if not updated:
		doc.append("attendees", {
			"employee": employee,
			"attendance_status": attendance_status,
			"feedback_rating": int(rating) if rating is not None else 0,
			"feedback_comments": comments or "",
		})
	doc.save(ignore_permissions=True)
	log_integration_event("Calendar/Video", "Attendance Captured", doc.name, "Success", f"{employee}: {attendance_status}")
	return {"session": doc.name, "employee": employee, "attendance_status": attendance_status}


@frappe.whitelist()
def get_integration_status():
	"""Summarize configured integrations (SSO, CRM, HRMS, Calendar/Video, Expense/Travel) and recent logs."""
	sso_count = frappe.db.count("Social Login Key", {"enable_social_login": 1}) if frappe.db.exists("DocType", "Social Login Key") else 0
	return {
		"sso_providers_enabled": sso_count,
		"crm_stage_rules": frappe.db.count("Soleos CRM Stage Rule", {"enabled": 1}),
		"hrms_active_employees": frappe.db.count("Employee", {"status": "Active"}),
		"blended_sessions": frappe.db.count("Soleos Training Session"),
		"consent_records": frappe.db.count("Soleos Consent Record", {"consented": 1}),
		"recent_logs": frappe.get_all(
			"Soleos Integration Log",
			fields=["name", "integration_name", "event_type", "external_id", "status", "payload_summary", "modified"],
			order_by="modified desc",
			limit=20,
		),
	}
