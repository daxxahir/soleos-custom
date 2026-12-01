import frappe
from frappe import _
from lms_custom.solar_calculator import _get_assumptions


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to use the Solar Project Cost Calculator."), frappe.PermissionError)

	context.no_cache = 1
	context.title = _("Solar Project Cost Calculator (Module 36)")
	context.assumptions = _get_assumptions()
	context.scenarios = frappe.get_all(
		"Soleos Solar Cost Scenario",
		fields=["name", "scenario_name", "system_size_kw", "total_cost", "cost_per_watt", "selling_price", "payback_years", "roi_percent", "margin_alert"],
		order_by="modified desc",
		limit=20,
	)
