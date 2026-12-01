import frappe
from frappe import _
from frappe.utils import add_days, getdate, today


DEFAULT_PASS_INTERVALS = {1: 3, 2: 7, 3: 14, 4: 30}


def get_interval_days(last_result: str, consecutive_passes: int) -> int:
	"""Resolve interval days from Soleos Spaced Repetition Settings with safe defaults."""
	settings = frappe.get_single("Soleos Spaced Repetition Settings")
	fail_days = settings.default_fail_interval_days or 1
	max_days = settings.default_max_interval_days or 30

	if last_result == "Fail":
		for row in settings.intervals or []:
			if row.result_type == "Fail":
				return max(1, int(row.interval_days or fail_days))
		return max(1, int(fail_days))

	# Pass
	matching = [
		row for row in (settings.intervals or [])
		if row.result_type == "Pass" and int(row.attempt_number or 0) <= consecutive_passes
	]
	if matching:
		best = max(matching, key=lambda r: int(r.attempt_number or 0))
		return min(max_days, max(1, int(best.interval_days or 3)))

	# Fallback table
	for k in sorted(DEFAULT_PASS_INTERVALS.keys(), reverse=True):
		if consecutive_passes >= k:
			return min(max_days, DEFAULT_PASS_INTERVALS[k])
	return 3


def upsert_review_schedule(
	user: str,
	question: str,
	is_correct: bool,
	course: str | None = None,
	quiz: str | None = None,
	submission: str | None = None,
):
	"""Idempotently create or update a Soleos Learning Review Schedule for (user, question)."""
	if not user or not question:
		return None

	unique_key = f"{user}::{question}"
	existing = frappe.db.get_value("Soleos Learning Review Schedule", {"unique_key": unique_key}, "name")

	if existing:
		doc = frappe.get_doc("Soleos Learning Review Schedule", existing)
		if is_correct:
			doc.review_count = (doc.review_count or 0) + 1
			doc.last_result = "Pass"
		else:
			doc.review_count = 0
			doc.last_result = "Fail"
	else:
		emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
		doc = frappe.get_doc({
			"doctype": "Soleos Learning Review Schedule",
			"user": user,
			"employee": emp,
			"course": course,
			"quiz": quiz,
			"question": question,
			"unique_key": unique_key,
			"review_count": 1 if is_correct else 0,
			"last_result": "Pass" if is_correct else "Fail",
		})

	interval = get_interval_days(doc.last_result, doc.review_count)
	doc.course = course or doc.course
	doc.quiz = quiz or doc.quiz
	doc.last_submission = submission or doc.last_submission
	doc.interval_days = interval
	doc.next_review_date = add_days(getdate(today()), interval)
	doc.status = "Scheduled"
	doc.save(ignore_permissions=True)
	return doc.name


def on_quiz_submission_insert(doc, method=None):
	"""Hooked to LMS Quiz Submission after_insert."""
	if frappe.flags.in_import or frappe.flags.in_patch:
		return
	settings = frappe.get_single("Soleos Spaced Repetition Settings")
	if not settings.enabled:
		return
	for row in doc.get("result") or []:
		if not row.get("question_name"):
			continue
		upsert_review_schedule(
			user=doc.member,
			question=row.question_name,
			is_correct=bool(row.is_correct),
			course=doc.course,
			quiz=doc.quiz,
			submission=doc.name,
		)


def process_due_learning_reviews() -> int:
	"""Daily scheduler: mark Scheduled reviews with next_review_date <= today as Due (idempotent)."""
	due_names = frappe.get_all(
		"Soleos Learning Review Schedule",
		filters={"status": "Scheduled", "next_review_date": ["<=", today()]},
		pluck="name",
	)
	for name in due_names:
		frappe.db.set_value("Soleos Learning Review Schedule", name, "status", "Due", update_modified=False)
	return len(due_names)


@frappe.whitelist()
def get_due_reviews():
	"""Return due spaced-repetition reviews for the current user."""
	user = frappe.session.user
	return frappe.get_all(
		"Soleos Learning Review Schedule",
		filters={"user": user, "status": "Due"},
		fields=["name", "course", "quiz", "question", "last_result", "interval_days", "next_review_date", "review_count"],
		order_by="next_review_date asc",
	)


@frappe.whitelist()
def submit_review_attempt(schedule_name: str, is_correct: int | bool):
	"""Record a learner's spaced-repetition review attempt and reschedule next review."""
	doc = frappe.get_doc("Soleos Learning Review Schedule", schedule_name)
	if frappe.session.user != "Administrator" and doc.user != frappe.session.user and not (set(frappe.get_roles()) & {"System Manager", "Moderator"}):
		frappe.throw(_("Not permitted to update this review schedule."), frappe.PermissionError)

	updated_name = upsert_review_schedule(
		user=doc.user,
		question=doc.question,
		is_correct=bool(int(is_correct)),
		course=doc.course,
		quiz=doc.quiz,
	)
	updated = frappe.get_doc("Soleos Learning Review Schedule", updated_name)
	return {
		"name": updated.name,
		"status": updated.status,
		"interval_days": updated.interval_days,
		"next_review_date": str(updated.next_review_date),
		"review_count": updated.review_count,
	}
