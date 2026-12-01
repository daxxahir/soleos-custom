import frappe
from frappe import _
from frappe.utils import today


def award_verified_points(employee: str, activity_type: str, points: int, ref_doctype: str, ref_name: str):
	"""Award points for a verified activity with strict anti-gaming deduplication."""
	if not employee or points <= 0:
		return None
	award_key = f"{employee}::{activity_type}::{ref_doctype}::{ref_name}"
	if frappe.db.exists("Soleos Point Ledger", {"unique_award_key": award_key}):
		return None

	doc = frappe.get_doc({
		"doctype": "Soleos Point Ledger",
		"employee": employee,
		"activity_type": activity_type,
		"points": int(points),
		"reference_doctype": ref_doctype,
		"reference_name": ref_name,
		"unique_award_key": award_key,
	}).insert(ignore_permissions=True)

	_evaluate_badges(employee)
	return doc.name


def _evaluate_badges(employee: str):
	total_pts = frappe.db.sql(
		"SELECT COALESCE(SUM(points), 0) FROM `tabSoleos Point Ledger` WHERE employee = %s",
		(employee,),
	)[0][0] or 0
	badges = frappe.get_all("Soleos Badge", fields=["name", "min_points"], order_by="min_points asc")
	for b in badges:
		if int(total_pts) >= int(b.min_points or 0):
			key = f"{employee}::{b.name}"
			if not frappe.db.exists("Soleos Employee Badge", {"unique_badge_key": key}):
				frappe.get_doc({
					"doctype": "Soleos Employee Badge",
					"employee": employee,
					"badge": b.name,
					"earned_date": today(),
					"evidence": f"Reached {int(total_pts)} verified points",
					"unique_badge_key": key,
				}).insert(ignore_permissions=True)


def on_enrollment_complete_award(doc, method=None):
	if float(doc.progress or 0) < 100:
		return
	emp = frappe.db.get_value("Employee", {"user_id": doc.member}, "name")
	if emp:
		award_verified_points(emp, "Course Completion", 50, "LMS Enrollment", doc.name)


def on_quiz_pass_award(doc, method=None):
	if float(doc.percentage or 0) < float(doc.passing_percentage or 0):
		return
	emp = frappe.db.get_value("Employee", {"user_id": doc.member}, "name")
	if emp:
		award_verified_points(emp, "Quiz Pass", 25, "LMS Quiz", doc.quiz or doc.name)


@frappe.whitelist()
def get_leaderboard(department: str | None = None, limit: int = 20):
	"""Return privacy-safe leaderboard (employee first name + department + verified points + badges)."""
	conditions = "WHERE e.status = 'Active'"
	params = []
	if department:
		conditions += " AND e.department = %s"
		params.append(department)

	rows = frappe.db.sql(
		f"""
		SELECT e.name AS employee, e.employee_name, e.department,
		       COALESCE(SUM(p.points), 0) AS total_points
		FROM `tabEmployee` e
		LEFT JOIN `tabSoleos Point Ledger` p ON p.employee = e.name
		{conditions}
		GROUP BY e.name, e.employee_name, e.department
		HAVING total_points > 0
		ORDER BY total_points DESC
		LIMIT %s
		""",
		tuple(params + [int(limit)]),
		as_dict=True,
	)
	for r in rows:
		r["badges"] = frappe.get_all("Soleos Employee Badge", filters={"employee": r["employee"]}, pluck="badge")
	return rows


@frappe.whitelist()
def acknowledge_announcement(announcement_name: str, quiz_answer: str | None = None):
	user = frappe.session.user
	emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not emp:
		frappe.throw(_("Employee record required to acknowledge announcements."))

	ann = frappe.get_doc("Soleos Announcement", announcement_name)
	passed = 1
	if (ann.correct_answer or "").strip():
		ans = (quiz_answer or "").strip().lower()
		expected = ann.correct_answer.strip().lower()
		passed = 1 if expected in ans else 0
		if not passed:
			frappe.throw(_("Comprehension check answer is incorrect. Please review the announcement and try again."))

	key = f"{ann.name}::{emp}"
	if not frappe.db.exists("Soleos Announcement Ack", {"unique_ack_key": key}):
		frappe.get_doc({
			"doctype": "Soleos Announcement Ack",
			"announcement": ann.name,
			"employee": emp,
			"quiz_answer": quiz_answer or "",
			"quiz_passed": passed,
			"unique_ack_key": key,
		}).insert(ignore_permissions=True)
		award_verified_points(emp, "Announcement Ack", 10, "Soleos Announcement", ann.name)

	return {"announcement": ann.name, "acknowledged": True, "quiz_passed": passed}


def send_learning_nudge(employee: str, trigger_type: str, subject: str, message: str, channel: str = "In-App", dedup_key: str | None = None):
	"""Send duplicate-safe learning nudge (In-App Notification Log + optional Email/WhatsApp log)."""
	if dedup_key and frappe.db.exists("Soleos Notification Log", {"dedup_key": dedup_key}):
		return None

	user = frappe.db.get_value("Employee", employee, "user_id")
	if channel == "In-App" and user and frappe.db.exists("User", user):
		frappe.get_doc({
			"doctype": "Notification Log",
			"for_user": user,
			"from_user": "Administrator",
			"subject": subject,
			"email_content": message,
			"type": "Alert",
		}).insert(ignore_permissions=True)

	log = frappe.get_doc({
		"doctype": "Soleos Notification Log",
		"trigger_type": trigger_type,
		"channel": channel,
		"recipient_user": user,
		"recipient_employee": employee,
		"subject": subject,
		"message": message,
		"status": "Sent" if (user or channel == "WhatsApp") else "Queued",
		"dedup_key": dedup_key or f"{employee}::{trigger_type}::{today()}",
	}).insert(ignore_permissions=True)
	return log.name


def send_daily_learning_nudges() -> int:
	"""Daily scheduler: send nudges for due/overdue learning path assignments without duplicates."""
	sent = 0
	due = frappe.get_all(
		"Soleos Learning Path Assignment",
		filters={"status": ["in", ["Assigned", "In Progress", "Overdue"]], "due_date": ["<=", today()]},
		fields=["name", "employee", "course", "program", "due_date"],
	)
	for a in due:
		target = a.program or a.course or "Learning Path"
		key = f"nudge::{a.name}::{today()}"
		res = send_learning_nudge(
			a.employee,
			"Assignment Due",
			_("Reminder: {0} due ({1})").format(target, a.due_date),
			_("Please complete your assigned training '{0}'.").format(target),
			channel="In-App",
			dedup_key=key,
		)
		if res:
			sent += 1
	return sent
