import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, now_datetime, today


def get_employee_tenure_band(date_of_joining) -> str:
	if not date_of_joining:
		return ""
	days = date_diff(getdate(today()), getdate(date_of_joining))
	if days <= 30:
		return "0-30 Days"
	if days <= 60:
		return "31-60 Days"
	if days <= 90:
		return "61-90 Days"
	if days < 365:
		return "90+ Days"
	return "1+ Year"


def get_employee_country(emp_doc) -> str:
	if emp_doc.get("country"):
		return emp_doc.get("country")
	if emp_doc.get("company"):
		return frappe.db.get_value("Company", emp_doc.company, "country") or ""
	return ""


def _rule_matches_employee(rule, emp_doc, user_roles: set[str], country: str, tenure_band: str) -> bool:
	if rule.designation and emp_doc.designation != rule.designation:
		return False
	if rule.department and emp_doc.department != rule.department:
		return False
	if rule.country and country != rule.country:
		return False
	if rule.tenure_band and tenure_band != rule.tenure_band:
		return False
	if rule.role and rule.role not in user_roles:
		return False
	return True


def _enroll_user_in_lms(user: str, program: str | None, course: str | None):
	if not user:
		return
	if course and not frappe.db.exists("LMS Enrollment", {"member": user, "course": course}):
		frappe.get_doc({
			"doctype": "LMS Enrollment",
			"member": user,
			"course": course,
			"member_type": "Student",
			"role": "Member",
		}).insert(ignore_permissions=True)

	if program:
		prog_doc = frappe.get_doc("LMS Program", program)
		existing_members = {m.member for m in prog_doc.program_members}
		if user not in existing_members:
			prog_doc.append("program_members", {"member": user})
			prog_doc.save(ignore_permissions=True)
		for pc in prog_doc.program_courses:
			if pc.course and not frappe.db.exists("LMS Enrollment", {"member": user, "course": pc.course}):
				frappe.get_doc({
					"doctype": "LMS Enrollment",
					"member": user,
					"course": pc.course,
					"member_type": "Student",
					"role": "Member",
				}).insert(ignore_permissions=True)


def assign_learning_paths_for_employee(employee_name: str) -> list[str]:
	"""Evaluate enabled Learning Path Rules for an employee and create idempotent assignments."""
	if not frappe.db.exists("Employee", employee_name):
		return []
	emp_doc = frappe.get_doc("Employee", employee_name)
	if emp_doc.status != "Active":
		return []

	user_roles = set(frappe.get_roles(emp_doc.user_id)) if emp_doc.user_id else set()
	country = get_employee_country(emp_doc)
	tenure_band = get_employee_tenure_band(emp_doc.date_of_joining)

	rules = frappe.get_all(
		"Soleos Learning Path Rule",
		filters={"enabled": 1},
		fields=["*"],
		order_by="priority asc, creation asc",
	)

	created = []
	for rule in rules:
		if not _rule_matches_employee(rule, emp_doc, user_roles, country, tenure_band):
			continue

		dup_filters = {
			"employee": emp_doc.name,
			"status": ["in", ["Assigned", "In Progress", "Completed", "Overridden"]],
		}
		if rule.program:
			dup_filters["program"] = rule.program
		else:
			dup_filters["program"] = ["is", "not set"]
		if rule.course:
			dup_filters["course"] = rule.course
		else:
			dup_filters["course"] = ["is", "not set"]

		if frappe.db.exists("Soleos Learning Path Assignment", dup_filters):
			continue

		due_days = rule.due_days if rule.due_days is not None else 30
		assignment = frappe.get_doc({
			"doctype": "Soleos Learning Path Assignment",
			"employee": emp_doc.name,
			"user": emp_doc.user_id,
			"program": rule.program,
			"course": rule.course,
			"rule": rule.name,
			"assigned_by_type": "Rule",
			"role_snapshot": emp_doc.designation or rule.role or "",
			"department": emp_doc.department,
			"country": country or None,
			"tenure_band": tenure_band,
			"assigned_date": today(),
			"due_date": add_days(getdate(today()), due_days),
			"status": "Assigned",
			"progress": 0,
		})
		assignment.insert(ignore_permissions=True)
		created.append(assignment.name)

		if rule.auto_enroll_lms and emp_doc.user_id:
			_enroll_user_in_lms(emp_doc.user_id, rule.program, rule.course)

		if rule.create_onboarding_plan:
			from lms_custom.onboarding import generate_onboarding_plan
			generate_onboarding_plan(emp_doc.name, str(emp_doc.date_of_joining or today()))

	return created


def on_employee_change(doc, method=None):
	"""Hooked to Employee after_insert / on_update."""
	if frappe.flags.in_import or frappe.flags.in_patch:
		return
	try:
		if doc.status in ("Left", "Inactive"):
			from lms_custom.integrations import handle_employee_exit_cleanup
			handle_employee_exit_cleanup(doc)
			return
		assign_learning_paths_for_employee(doc.name)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Soleos LMS: Employee Path Assignment Failed")


def sync_assignment_progress_from_lms(doc, method=None):
	"""Sync LMS Enrollment progress into matching Soleos Learning Path Assignments."""
	if not doc.member or not doc.course:
		return
	assignments = frappe.get_all(
		"Soleos Learning Path Assignment",
		filters={
			"user": doc.member,
			"course": doc.course,
			"status": ["in", ["Assigned", "In Progress", "Overdue"]],
			"is_overridden": 0,
		},
		pluck="name",
	)
	pct = float(doc.progress or 0)
	for name in assignments:
		new_status = "Completed" if pct >= 100 else ("In Progress" if pct > 0 else "Assigned")
		frappe.db.set_value(
			"Soleos Learning Path Assignment",
			name,
			{"progress": pct, "status": new_status},
			update_modified=False,
		)


@frappe.whitelist()
def run_assignment_for_employee(employee: str):
	"""Whitelisted endpoint for HR/Moderators to trigger rule-based assignment."""
	if not (set(frappe.get_roles()) & {"System Manager", "HR Manager", "Moderator"}):
		frappe.throw(_("Not permitted to run rule-based assignments."), frappe.PermissionError)
	return assign_learning_paths_for_employee(employee)


@frappe.whitelist()
def override_learning_assignment(assignment_name: str, new_status: str, reason: str):
	"""Auditable manual override of a Learning Path Assignment."""
	if not (set(frappe.get_roles()) & {"System Manager", "HR Manager", "Moderator"}):
		frappe.throw(_("Not permitted to override learning assignments."), frappe.PermissionError)
	if not (reason or "").strip():
		frappe.throw(_("Override reason is required."))

	doc = frappe.get_doc("Soleos Learning Path Assignment", assignment_name)
	old_status = doc.status
	doc.status = new_status
	doc.is_overridden = 1
	doc.override_reason = reason.strip()
	doc.overridden_by = frappe.session.user
	doc.overridden_on = now_datetime()
	doc.save(ignore_permissions=True)
	doc.add_comment("Comment", _("Assignment overridden from {0} to {1}. Reason: {2}").format(old_status, new_status, reason.strip()))
	return {"name": doc.name, "status": doc.status, "overridden_by": doc.overridden_by}
