import frappe
from frappe import _


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to access Practice & Coaching."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Practice & Coaching Hub")
	context.scenarios = frappe.get_all("Soleos Roleplay Scenario", filters={"enabled": 1}, fields=["name", "persona", "difficulty", "objective"])
	context.sessions = frappe.get_all("Soleos Roleplay Session", fields=["name", "employee", "scenario", "status", "overall_score", "outcome"], order_by="modified desc", limit=20)
	context.pitches = frappe.get_all("Soleos Pitch Submission", fields=["name", "employee", "assignment_title", "status", "score", "attempt_number"], order_by="modified desc", limit=20)
	context.coaching_plans = frappe.get_all("Soleos Coaching Plan", fields=["name", "employee", "manager", "session_date", "status", "manager_rating", "goals"], order_by="modified desc", limit=20)
	context.peer_posts = frappe.get_all("Soleos Peer Submission", filters={"moderation_status": "Approved"}, fields=["name", "title", "category", "author", "content"], order_by="modified desc", limit=20)
