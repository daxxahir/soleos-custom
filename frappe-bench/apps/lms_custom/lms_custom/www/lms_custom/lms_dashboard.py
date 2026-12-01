import frappe
from frappe import _
from lms_custom.analytics import get_analytics_dashboard


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to access Soleos LMS Dashboard."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Soleos LMS Dashboard & Analytics")
	context.dashboard = get_analytics_dashboard()
	context.departments = frappe.get_all("Department", pluck="name", order_by="name asc")
	context.countries = frappe.get_all("Country", pluck="name", order_by="name asc", limit=50)
	context.designations = frappe.get_all("Designation", pluck="name", order_by="name asc")
