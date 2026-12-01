import json
import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, today

from lms.lms.utils import get_course_count as _base_get_course_count
from lms.lms.utils import get_courses as _base_get_courses

ADMIN_TRAINER_ROLES = {"System Manager", "Moderator", "Soleos IT Trainer"}


def _require_admin_or_trainer():
	user = frappe.session.user
	if user == "Administrator":
		return
	if not (set(frappe.get_roles(user)) & ADMIN_TRAINER_ROLES):
		frappe.throw(_("Only Admin or IT Trainer can manage training courses and timelines."), frappe.PermissionError)


def _is_admin_or_trainer(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(set(frappe.get_roles(user)) & ADMIN_TRAINER_ROLES)


def enforce_no_certificates_on_course(doc, method=None):
	"""Ensure LMS Course never enables or issues certificates per Soleos policy."""
	doc.enable_certification = 0
	doc.paid_certificate = 0


def _resolve_course_due_date(soleos_course_doc) -> str:
	if soleos_course_doc.get("due_date"):
		return str(soleos_course_doc.due_date)
	days = cint(soleos_course_doc.get("default_due_days") or 14)
	return str(add_days(getdate(today()), days))


def _assign_course_to_employee(soleos_course_doc, emp, user_roles: set[str], target_roles: set[str], assign_all: bool, effective_due: str) -> tuple[int, int]:
	matched = sorted(user_roles & target_roles) if target_roles else []
	if not assign_all and not matched:
		return 0, 0

	role_label = ", ".join(matched) if matched else (emp.designation or "All Employees")
	assigned_inc = 0
	updated_inc = 0

	existing = frappe.db.get_value(
		"Soleos Learning Path Assignment",
		{
			"employee": emp.name,
			"course": soleos_course_doc.lms_course,
			"status": ["in", ["Assigned", "In Progress", "Overdue", "Completed"]],
		},
		["name", "status", "due_date"],
		as_dict=True,
	)
	if existing:
		if existing.status in ("Assigned", "In Progress", "Overdue") and str(existing.due_date or "") != effective_due:
			new_status = existing.status
			if existing.status == "Overdue" and getdate(effective_due) >= getdate(today()):
				new_status = "In Progress"
			frappe.db.set_value(
				"Soleos Learning Path Assignment",
				existing.name,
				{"due_date": effective_due, "status": new_status},
				update_modified=False,
			)
			updated_inc = 1
	else:
		frappe.get_doc({
			"doctype": "Soleos Learning Path Assignment",
			"employee": emp.name,
			"user": emp.user_id,
			"course": soleos_course_doc.lms_course,
			"assigned_by_type": "Rule",
			"role_snapshot": role_label[:140],
			"department": emp.department,
			"assigned_date": today(),
			"due_date": effective_due,
			"status": "Assigned",
			"progress": 0,
		}).insert(ignore_permissions=True)
		assigned_inc = 1

	if not frappe.db.exists("LMS Enrollment", {"member": emp.user_id, "course": soleos_course_doc.lms_course}):
		frappe.get_doc({
			"doctype": "LMS Enrollment",
			"member": emp.user_id,
			"course": soleos_course_doc.lms_course,
			"member_type": "Student",
			"role": "Member",
		}).insert(ignore_permissions=True)

	return assigned_inc, updated_inc


def auto_assign_course_to_matching_employees(soleos_course_doc) -> dict:
	"""Assign and enroll all Active employees matching the course's target_roles (or all employees)."""
	if not soleos_course_doc.published or not soleos_course_doc.lms_course:
		return {"assigned": 0, "updated": 0}

	target_roles = {r.role for r in (soleos_course_doc.get("target_roles") or []) if r.role}
	assign_all = bool(soleos_course_doc.get("assign_to_all_employees"))
	if not assign_all and not target_roles:
		return {"assigned": 0, "updated": 0}

	effective_due = _resolve_course_due_date(soleos_course_doc)
	employees = frappe.get_all(
		"Employee",
		filters={"status": "Active", "user_id": ["is", "set"]},
		fields=["name", "employee_name", "user_id", "department", "designation"],
	)

	assigned_count = 0
	updated_count = 0
	for emp in employees:
		user_roles = set(frappe.get_roles(emp.user_id))
		a_inc, u_inc = _assign_course_to_employee(soleos_course_doc, emp, user_roles, target_roles, assign_all, effective_due)
		assigned_count += a_inc
		updated_count += u_inc

	return {"assigned": assigned_count, "updated": updated_count}


def auto_assign_courses_for_user(doc, method=None):
	"""Hooked on User.on_update so role updates auto-assign matching Soleos Courses."""
	if frappe.flags.in_import or frappe.flags.in_patch:
		return
	user = doc.name
	if not user or user in ("Administrator", "Guest"):
		return
	emp = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
	if not emp:
		return
	auto_assign_matching_courses_for_employee(emp)


def auto_assign_matching_courses_for_employee(employee_name: str):
	if not frappe.db.exists("Soleos Course", {"published": 1, "auto_assign_by_role": 1}):
		return
	emp = frappe.db.get_value("Employee", employee_name, ["name", "user_id", "department", "designation", "status"], as_dict=True)
	if not emp or emp.status != "Active" or not emp.user_id:
		return
	user_roles = set(frappe.get_roles(emp.user_id))
	courses = frappe.get_all("Soleos Course", filters={"published": 1, "auto_assign_by_role": 1}, pluck="name")
	for sc_name in courses:
		sc = frappe.get_doc("Soleos Course", sc_name)
		if not sc.lms_course:
			continue
		target_roles = {r.role for r in (sc.get("target_roles") or []) if r.role}
		assign_all = bool(sc.get("assign_to_all_employees"))
		if not assign_all and not (target_roles & user_roles):
			continue
		_assign_course_to_employee(sc, emp, user_roles, target_roles, assign_all, _resolve_course_due_date(sc))


def _get_allowed_lms_courses_for_user(user: str) -> set[str]:
	"""Return all LMS Course names visible to an employee based on their Roles or active Enrollments/Assignments."""
	user_roles = set(frappe.get_roles(user))
	allowed = set(frappe.get_all("LMS Enrollment", filters={"member": user}, pluck="course"))
	allowed.update(
		c for c in frappe.get_all(
			"Soleos Learning Path Assignment",
			filters={"user": user, "status": ["!=", "Cancelled"]},
			pluck="course",
		)
		if c
	)
	# Courses taught by this user
	allowed.update(
		frappe.get_all(
			"Course Instructor",
			filters={"instructor": user, "parenttype": "LMS Course"},
			pluck="parent",
		)
	)
	# Published Soleos Courses matching user's roles or assign_to_all_employees
	sc_rows = frappe.get_all(
		"Soleos Course",
		filters={"published": 1},
		fields=["name", "lms_course", "assign_to_all_employees"],
	)
	for sc in sc_rows:
		if not sc.lms_course:
			continue
		if sc.assign_to_all_employees:
			allowed.add(sc.lms_course)
			continue
		t_roles = set(
			frappe.get_all(
				"Soleos Course Target Role",
				filters={"parent": sc.name, "parenttype": "Soleos Course"},
				pluck="role",
			)
		)
		if t_roles & user_roles:
			allowed.add(sc.lms_course)
	return allowed


@frappe.whitelist(allow_guest=True)
def get_role_filtered_courses(filters: dict | None = None, start: int = 0, limit_page_length: int | str | None = None) -> list:
	"""Override for lms.lms.utils.get_courses: filters LMS Courses by employee role unless Admin/IT Trainer."""
	if _is_admin_or_trainer(frappe.session.user):
		return _base_get_courses(filters=filters, start=start, limit_page_length=limit_page_length)

	user = frappe.session.user
	if user == "Guest":
		return []

	allowed = _get_allowed_lms_courses_for_user(user)
	if not allowed:
		return []

	all_courses = _base_get_courses(filters=filters, start=0, limit_page_length=500)
	filtered = [c for c in all_courses if c.get("name") in allowed]
	limit = cint(limit_page_length) if limit_page_length else len(filtered)
	s = cint(start)
	return filtered[s : s + limit] if limit else filtered[s:]


@frappe.whitelist(allow_guest=True)
def get_role_filtered_course_count(filters: dict | None = None) -> int:
	"""Override for lms.lms.utils.get_course_count matching get_role_filtered_courses."""
	if _is_admin_or_trainer(frappe.session.user):
		return _base_get_course_count(filters=filters)
	if frappe.session.user == "Guest":
		return 0
	return len(get_role_filtered_courses(filters=filters, start=0, limit_page_length=500))


@frappe.whitelist()
def create_it_training_course(
	title: str,
	training_app: str = "Frappe ERP",
	short_introduction: str = "",
	description: str = "",
	target_roles=None,
	assign_to_all_employees: int = 0,
	due_date: str | None = None,
	default_due_days: int = 14,
	feature_release_tag: str = "",
	lesson_title: str | None = None,
	lesson_body: str | None = None,
):
	"""Allow Admin or IT Trainer to create a Frappe feature training course and auto-assign by role."""
	_require_admin_or_trainer()
	if isinstance(target_roles, str):
		target_roles = json.loads(target_roles) if target_roles.strip().startswith("[") else [r.strip() for r in target_roles.split(",") if r.strip()]
	target_roles = target_roles or []

	sc = frappe.get_doc({
		"doctype": "Soleos Course",
		"title": title,
		"training_app": training_app or "Frappe ERP",
		"feature_release_tag": feature_release_tag or "",
		"published": 1,
		"status": "Approved",
		"auto_assign_by_role": 1,
		"assign_to_all_employees": int(assign_to_all_employees or 0),
		"default_due_days": cint(default_due_days or 14),
		"due_date": due_date or None,
		"short_introduction": short_introduction or title,
		"description": description or f"<p>{short_introduction or title}</p>",
		"target_roles": [{"role": r} for r in target_roles if frappe.db.exists("Role", r)],
	}).insert(ignore_permissions=True)

	if sc.lms_course and (lesson_title or lesson_body):
		chap = frappe.get_doc({
			"doctype": "Course Chapter",
			"title": "Feature Walkthrough",
			"course": sc.lms_course,
		}).insert(ignore_permissions=True)
		frappe.get_doc({
			"doctype": "Course Lesson",
			"title": lesson_title or f"{title} — Walkthrough",
			"course": sc.lms_course,
			"chapter": chap.name,
			"body": lesson_body or short_introduction or title,
			"soleos_is_microlearning": 1,
			"soleos_duration_minutes": 5,
		}).insert(ignore_permissions=True)

	auto_assign_course_to_matching_employees(sc)
	total_assigned = frappe.db.count(
		"Soleos Learning Path Assignment",
		{"course": sc.lms_course, "status": ["!=", "Cancelled"]},
	)
	return {
		"soleos_course": sc.name,
		"lms_course": sc.lms_course,
		"assigned": total_assigned,
	}


@frappe.whitelist()
def update_course_due_timeline(soleos_course: str, new_due_date: str | None = None, new_due_days: int | None = None):
	"""Admin / IT Trainer authority: change a course's due timeline and update all open employee assignments."""
	_require_admin_or_trainer()
	sc = frappe.get_doc("Soleos Course", soleos_course)
	if new_due_date:
		sc.due_date = new_due_date
	if new_due_days is not None and str(new_due_days).strip() != "":
		sc.default_due_days = cint(new_due_days)
	sc.save(ignore_permissions=True)

	effective_due = _resolve_course_due_date(sc)
	open_assigns = frappe.get_all(
		"Soleos Learning Path Assignment",
		filters={"course": sc.lms_course, "status": ["in", ["Assigned", "In Progress", "Overdue"]]},
		fields=["name", "status"],
	)
	for a in open_assigns:
		new_status = "In Progress" if (a.status == "Overdue" and getdate(effective_due) >= getdate(today())) else a.status
		frappe.db.set_value(
			"Soleos Learning Path Assignment",
			a.name,
			{"due_date": effective_due, "status": new_status},
			update_modified=False,
		)
	return {"soleos_course": sc.name, "due_date": effective_due, "updated_assignments": len(open_assigns)}


@frappe.whitelist()
def remove_it_training_course(soleos_course: str):
	"""Admin / IT Trainer authority: remove a training course from Soleos & Frappe Learning and clean up enrollments/assignments."""
	_require_admin_or_trainer()
	sc = frappe.get_doc("Soleos Course", soleos_course)
	lms_course = sc.lms_course

	if lms_course:
		# Cancel open assignments & remove LMS enrollments/lessons/chapters/course
		assigns = frappe.get_all("Soleos Learning Path Assignment", filters={"course": lms_course}, pluck="name")
		for name in assigns:
			frappe.delete_doc("Soleos Learning Path Assignment", name, ignore_permissions=True, force=1)

		for enr in frappe.get_all("LMS Enrollment", filters={"course": lms_course}, pluck="name"):
			frappe.delete_doc("LMS Enrollment", enr, ignore_permissions=True, force=1)
		for prog in frappe.get_all("LMS Course Progress", filters={"course": lms_course}, pluck="name"):
			frappe.delete_doc("LMS Course Progress", prog, ignore_permissions=True, force=1)
		for lsn in frappe.get_all("Course Lesson", filters={"course": lms_course}, pluck="name"):
			frappe.delete_doc("Course Lesson", lsn, ignore_permissions=True, force=1)
		for ch in frappe.get_all("Course Chapter", filters={"course": lms_course}, pluck="name"):
			frappe.delete_doc("Course Chapter", ch, ignore_permissions=True, force=1)

	frappe.delete_doc("Soleos Course", sc.name, ignore_permissions=True, force=1)
	if lms_course and frappe.db.exists("LMS Course", lms_course):
		frappe.delete_doc("LMS Course", lms_course, ignore_permissions=True, force=1)

	return {"removed_soleos_course": sc.name, "removed_lms_course": lms_course}


@frappe.whitelist()
def get_admin_course_progress_matrix(soleos_course: str | None = None, training_app: str | None = None):
	"""Admin / IT Trainer dashboard data: courses + live employee progress per course."""
	if not _is_admin_or_trainer(frappe.session.user) and "HR Manager" not in frappe.get_roles():
		frappe.throw(_("Not authorized to view all employees' training progress."), frappe.PermissionError)

	sc_filters = {}
	if soleos_course:
		sc_filters["name"] = soleos_course
	if training_app:
		sc_filters["training_app"] = training_app

	courses = frappe.get_all(
		"Soleos Course",
		filters=sc_filters,
		fields=["name", "title", "training_app", "feature_release_tag", "lms_course", "published", "due_date", "default_due_days", "assign_to_all_employees"],
		order_by="modified desc",
	)

	course_summaries = []
	employee_rows = []

	for c in courses:
		t_roles = frappe.get_all("Soleos Course Target Role", filters={"parent": c.name, "parenttype": "Soleos Course"}, pluck="role")
		c["target_roles"] = t_roles
		c["effective_due_date"] = str(c.due_date or add_days(getdate(today()), cint(c.default_due_days or 14)))

		assigns = frappe.get_all(
			"Soleos Learning Path Assignment",
			filters={"course": c.lms_course, "status": ["!=", "Cancelled"]},
			fields=["name", "employee", "employee_name", "user", "department", "role_snapshot", "assigned_date", "due_date", "status", "progress"],
			order_by="employee_name asc",
		) if c.lms_course else []

		# Sync live progress from LMS Enrollment if higher/updated
		for a in assigns:
			if a.user and c.lms_course:
				enr_prog = frappe.db.get_value("LMS Enrollment", {"member": a.user, "course": c.lms_course}, "progress")
				if enr_prog is not None:
					a["progress"] = round(float(enr_prog or 0), 1)
					if a["progress"] >= 100 and a["status"] != "Completed":
						a["status"] = "Completed"
					elif a["progress"] > 0 and a["status"] == "Assigned":
						a["status"] = "In Progress"
			a["course_title"] = c.title
			a["soleos_course"] = c.name
			a["lms_course"] = c.lms_course
			a["training_app"] = c.training_app
			employee_rows.append(a)

		total = len(assigns)
		completed = sum(1 for a in assigns if a["status"] == "Completed" or float(a["progress"] or 0) >= 100)
		overdue = sum(1 for a in assigns if a["due_date"] and getdate(a["due_date"]) < getdate(today()) and a["status"] != "Completed")
		avg_prog = round(sum(float(a["progress"] or 0) for a in assigns) / total, 1) if total else 0.0

		c["total_assigned"] = total
		c["completed_count"] = completed
		c["overdue_count"] = overdue
		c["avg_progress"] = avg_prog
		course_summaries.append(c)

	return {"courses": course_summaries, "employee_progress": employee_rows}


@frappe.whitelist()
def get_my_role_courses():
	"""Employee view: return ONLY courses assigned to or matching the logged-in user's roles (no certificates)."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Login required."), frappe.PermissionError)

	allowed = _get_allowed_lms_courses_for_user(user)
	if not allowed:
		return []

	courses = frappe.get_all(
		"Soleos Course",
		filters={"lms_course": ["in", list(allowed)], "published": 1},
		fields=["name", "title", "training_app", "feature_release_tag", "lms_course", "short_introduction", "due_date", "default_due_days"],
		order_by="modified desc",
	)
	for c in courses:
		assign = frappe.db.get_value(
			"Soleos Learning Path Assignment",
			{"user": user, "course": c.lms_course, "status": ["!=", "Cancelled"]},
			["status", "progress", "due_date"],
			as_dict=True,
		)
		enr_prog = frappe.db.get_value("LMS Enrollment", {"member": user, "course": c.lms_course}, "progress")
		prog = float(enr_prog if enr_prog is not None else (assign.progress if assign else 0) or 0)
		c["progress"] = round(prog, 1)
		c["status"] = "Completed" if prog >= 100 else (assign.status if assign else "Assigned")
		c["due_date"] = str((assign.due_date if assign and assign.due_date else c.due_date) or "")
		c["lms_url"] = f"/lms/courses/{c.lms_course}"
	return courses
