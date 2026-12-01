import frappe
from frappe import _
from lms_custom.engagement import get_leaderboard


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to access Engagement & Events."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Engagement, Events & Certifications")
	context.leaderboard = get_leaderboard()
	context.challenges = frappe.get_all("Soleos Learning Challenge", fields=["challenge_name", "start_date", "end_date", "goal_points", "status", "rules_summary"])
	context.announcements = frappe.get_all("Soleos Announcement", filters={"status": "Published"}, fields=["name", "title", "content", "due_date", "quiz_question"])
	context.sessions = frappe.get_all("Soleos Training Session", fields=["name", "title", "session_type", "start_datetime", "video_provider", "meeting_link", "location", "status"], order_by="start_datetime desc", limit=15)
	context.certs = frappe.get_all("Soleos Employee Certification", fields=["name", "employee", "certification_name", "verification_code", "expiry_date", "status"], order_by="expiry_date asc", limit=20)
