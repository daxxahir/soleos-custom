import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

REVIEWER_ROLES = {"System Manager", "Moderator", "HR Manager"}
SUPPORTED_DOCTYPES = {"Soleos Training Collateral", "Soleos Content Draft"}


def _get_owner_field(doctype: str) -> str:
	return "owner_user" if doctype == "Soleos Training Collateral" else "author"


def _can_review(doc, user: str) -> bool:
	if user == "Administrator":
		return True
	if set(frappe.get_roles(user)) & REVIEWER_ROLES:
		return True
	return bool(doc.get("reviewer") and doc.reviewer == user)


def _send_notification(recipients: list[str], subject: str, message: str, doc_type: str, doc_name: str):
	unique_users = [u for u in dict.fromkeys(recipients) if u and u != "Guest" and frappe.db.exists("User", u)]
	for user in unique_users:
		frappe.get_doc({
			"doctype": "Notification Log",
			"for_user": user,
			"from_user": frappe.session.user or "Administrator",
			"subject": subject,
			"email_content": message,
			"type": "Alert",
			"document_type": doc_type,
			"document_name": doc_name,
		}).insert(ignore_permissions=True)


@frappe.whitelist()
def submit_content_review(
	target_doctype: str,
	target_name: str,
	decision: str,
	comments: str | None = None,
	next_review_date: str | None = None,
):
	"""Record a periodic content review decision and update target review/expiry state."""
	if target_doctype not in SUPPORTED_DOCTYPES:
		frappe.throw(_("Unsupported target type: {0}").format(target_doctype))
	if decision not in ("Approved", "Needs Update", "Replaced", "Archived"):
		frappe.throw(_("Invalid review decision: {0}").format(decision))

	doc = frappe.get_doc(target_doctype, target_name)
	if not _can_review(doc, frappe.session.user):
		frappe.throw(_("Only assigned reviewers or Moderators/Managers can submit a content review."), frappe.PermissionError)

	if decision == "Approved" and not next_review_date:
		next_review_date = str(add_days(getdate(today()), 180))

	owner_field = _get_owner_field(target_doctype)
	record = frappe.get_doc({
		"doctype": "Soleos Content Review Record",
		"target_doctype": target_doctype,
		"target_name": target_name,
		"owner_user": doc.get(owner_field),
		"reviewer": frappe.session.user,
		"review_date": today(),
		"decision": decision,
		"next_review_date": next_review_date,
		"comments": comments or "",
	})
	record.insert(ignore_permissions=True)

	updates = {"last_reviewed_on": today(), "reviewer": frappe.session.user}
	if decision == "Approved":
		updates["review_status"] = "Up to Date"
		updates["review_date"] = next_review_date
		updates["last_review_reminder_date"] = None
		updates["last_expiry_reminder_date"] = None
	elif decision == "Needs Update":
		updates["review_status"] = "Review Due"
	elif decision in ("Replaced", "Archived"):
		updates["review_status"] = "Archived"
		if target_doctype == "Soleos Training Collateral":
			updates["approval_status"] = "Archived"
			updates["is_current_version"] = 0

	frappe.db.set_value(target_doctype, target_name, updates, update_modified=False)
	return {"review_record": record.name, "decision": decision, "review_status": updates["review_status"]}


@frappe.whitelist()
def get_review_history(target_doctype: str, target_name: str):
	if target_doctype not in SUPPORTED_DOCTYPES:
		frappe.throw(_("Unsupported target type: {0}").format(target_doctype))
	doc = frappe.get_doc(target_doctype, target_name)
	doc.check_permission("read")
	return frappe.get_all(
		"Soleos Content Review Record",
		filters={"target_doctype": target_doctype, "target_name": target_name},
		fields=["name", "reviewer", "review_date", "decision", "next_review_date", "comments"],
		order_by="review_date desc, creation desc",
	)


def _process_doctype_reviews(doctype: str, active_filter: dict, lead_days: int) -> dict:
	today_d = getdate(today())
	lead_limit = getdate(add_days(today_d, lead_days))
	owner_field = _get_owner_field(doctype)

	rows = frappe.get_all(
		doctype,
		filters=active_filter,
		fields=[
			"name", "title", owner_field, "reviewer", "review_date", "expiry_date",
			"review_status", "last_review_reminder_date", "last_expiry_reminder_date",
		],
	)

	stats = {"approaching": 0, "due": 0, "expired": 0, "notified": 0}
	for r in rows:
		recipients = [r.get(owner_field), r.get("reviewer")]
		expiry_d = getdate(r.expiry_date) if r.expiry_date else None
		review_d = getdate(r.review_date) if r.review_date else None

		# 1. Expired takes highest precedence
		if expiry_d and expiry_d < today_d:
			if r.review_status != "Expired":
				frappe.db.set_value(doctype, r.name, "review_status", "Expired", update_modified=False)
				stats["expired"] += 1
			if r.last_expiry_reminder_date != expiry_d:
				_send_notification(
					recipients,
					_("Content Expired: {0}").format(r.title),
					_("{0} '{1}' expired on {2} and requires replacement or archival.").format(doctype, r.title, r.expiry_date),
					doctype,
					r.name,
				)
				frappe.db.set_value(doctype, r.name, "last_expiry_reminder_date", expiry_d, update_modified=False)
				stats["notified"] += 1
			continue

		# 2. Review Due (review_date <= today)
		if review_d and review_d <= today_d:
			if r.review_status != "Review Due":
				frappe.db.set_value(doctype, r.name, "review_status", "Review Due", update_modified=False)
				stats["due"] += 1
			if r.last_review_reminder_date != review_d:
				_send_notification(
					recipients,
					_("Content Review Due: {0}").format(r.title),
					_("{0} '{1}' is due for review (review date: {2}).").format(doctype, r.title, r.review_date),
					doctype,
					r.name,
				)
				frappe.db.set_value(doctype, r.name, "last_review_reminder_date", review_d, update_modified=False)
				stats["notified"] += 1
			continue

		# 3. Review Approaching (today < review_date <= today + lead_days)
		if review_d and today_d < review_d <= lead_limit:
			if r.review_status != "Review Approaching":
				frappe.db.set_value(doctype, r.name, "review_status", "Review Approaching", update_modified=False)
				stats["approaching"] += 1
			if r.last_review_reminder_date != review_d:
				_send_notification(
					recipients,
					_("Content Review Approaching: {0}").format(r.title),
					_("{0} '{1}' is approaching its review date ({2}).").format(doctype, r.title, r.review_date),
					doctype,
					r.name,
				)
				frappe.db.set_value(doctype, r.name, "last_review_reminder_date", review_d, update_modified=False)
				stats["notified"] += 1

	return stats


def process_content_reviews_and_expiry(lead_days: int = 14) -> dict:
	"""Daily scheduler: flag approaching/due/expired content & collateral and notify owners without duplicates."""
	col_stats = _process_doctype_reviews(
		"Soleos Training Collateral",
		{"approval_status": "Approved", "is_current_version": 1},
		lead_days,
	)
	draft_stats = _process_doctype_reviews(
		"Soleos Content Draft",
		{"status": "Published"},
		lead_days,
	)
	return {"collateral": col_stats, "content_draft": draft_stats}
