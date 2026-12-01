import json
import frappe
from frappe import _


def _get_assumptions() -> dict:
	doc = frappe.get_single("Soleos Solar Cost Assumptions")
	return {
		"currency": doc.currency or "INR",
		"panel_cost_per_kw": float(doc.panel_cost_per_kw or 22000),
		"inverter_cost_per_kw": float(doc.inverter_cost_per_kw or 8500),
		"bos_cost_per_kw": float(doc.bos_cost_per_kw or 6500),
		"installation_cost_per_kw": float(doc.installation_cost_per_kw or 4500),
		"transport_cost_per_kw": float(doc.transport_cost_per_kw or 1500),
		"gst_percent": float(doc.gst_percent if doc.gst_percent is not None else 13.8),
		"min_margin_percent": float(doc.min_margin_percent if doc.min_margin_percent is not None else 12),
		"target_margin_percent": float(doc.target_margin_percent if doc.target_margin_percent is not None else 18),
		"annual_generation_kwh_per_kw": float(doc.annual_generation_kwh_per_kw or 1450),
		"grid_tariff_per_kwh": float(doc.grid_tariff_per_kwh or 8.5),
		"financing_interest_percent": float(doc.financing_interest_percent or 10.5),
		"financing_tenure_months": int(doc.financing_tenure_months or 60),
	}


@frappe.whitelist()
def calculate_solar_project_cost(
	system_size_kw: float,
	subsidy_percent: float = 0,
	margin_percent: float | None = None,
	net_metering_enabled: int = 1,
	financing_enabled: int = 0,
) -> dict:
	"""Calculate solar project costs, cost/watt, margin guardrails, payback, and ROI from configurable assumptions."""
	kw = float(system_size_kw or 0)
	if kw <= 0:
		frappe.throw(_("System Size (kW) must be greater than 0."))

	a = _get_assumptions()
	margin_pct = float(margin_percent if margin_percent is not None else a["target_margin_percent"])
	if margin_pct >= 95:
		frappe.throw(_("Margin percent must be less than 95%."))
	sub_pct = max(0.0, min(90.0, float(subsidy_percent or 0)))

	base_per_kw = (
		a["panel_cost_per_kw"]
		+ a["inverter_cost_per_kw"]
		+ a["bos_cost_per_kw"]
		+ a["installation_cost_per_kw"]
		+ a["transport_cost_per_kw"]
	)
	subtotal_cost = base_per_kw * kw
	tax_amount = subtotal_cost * (a["gst_percent"] / 100.0)
	total_cost = round(subtotal_cost + tax_amount, 2)
	cost_per_watt = round(total_cost / (kw * 1000.0), 2)

	selling_price = round(total_cost / (1.0 - (margin_pct / 100.0)), 2)
	subsidy_amount = round(selling_price * (sub_pct / 100.0), 2)
	net_customer_price = round(selling_price - subsidy_amount, 2)

	utilization = 1.0 if int(net_metering_enabled) else 0.7
	annual_savings = round(kw * a["annual_generation_kwh_per_kw"] * a["grid_tariff_per_kwh"] * utilization, 2)
	payback_years = round(net_customer_price / annual_savings, 2) if annual_savings > 0 else 0.0
	roi_percent = round((annual_savings / net_customer_price) * 100.0, 2) if net_customer_price > 0 else 0.0

	monthly_emi = 0.0
	if int(financing_enabled) and net_customer_price > 0:
		r = (a["financing_interest_percent"] / 100.0) / 12.0
		n = max(1, int(a["financing_tenure_months"]))
		if r > 0:
			monthly_emi = round(net_customer_price * r * ((1 + r) ** n) / (((1 + r) ** n) - 1), 2)
		else:
			monthly_emi = round(net_customer_price / n, 2)

	margin_alert = (
		f"Below Min Margin ({a['min_margin_percent']}%)"
		if margin_pct < a["min_margin_percent"]
		else "Within Approved Margin"
	)

	return {
		"currency": a["currency"],
		"system_size_kw": kw,
		"total_cost": total_cost,
		"cost_per_watt": cost_per_watt,
		"selling_price": selling_price,
		"subsidy_amount": subsidy_amount,
		"net_customer_price": net_customer_price,
		"annual_savings": annual_savings,
		"payback_years": payback_years,
		"roi_percent": roi_percent,
		"monthly_emi": monthly_emi,
		"margin_alert": margin_alert,
		"assumptions": a,
	}


def populate_scenario_calculations(doc):
	res = calculate_solar_project_cost(
		system_size_kw=doc.system_size_kw,
		subsidy_percent=doc.subsidy_percent,
		margin_percent=doc.margin_percent,
		net_metering_enabled=doc.net_metering_enabled,
		financing_enabled=doc.financing_enabled,
	)
	doc.total_cost = res["total_cost"]
	doc.cost_per_watt = res["cost_per_watt"]
	doc.selling_price = res["selling_price"]
	doc.net_customer_price = res["net_customer_price"]
	doc.payback_years = res["payback_years"]
	doc.roi_percent = res["roi_percent"]
	doc.monthly_emi = res["monthly_emi"]
	doc.margin_alert = res["margin_alert"]
	doc.assumptions_snapshot = json.dumps(res["assumptions"], indent=2)


@frappe.whitelist()
def save_solar_scenario(scenario_name: str, system_size_kw: float, subsidy_percent: float = 0, margin_percent: float = 18, net_metering_enabled: int = 1, financing_enabled: int = 0):
	emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
	doc = frappe.get_doc({
		"doctype": "Soleos Solar Cost Scenario",
		"scenario_name": scenario_name,
		"employee": emp,
		"system_size_kw": float(system_size_kw),
		"subsidy_percent": float(subsidy_percent or 0),
		"margin_percent": float(margin_percent or 18),
		"net_metering_enabled": int(net_metering_enabled),
		"financing_enabled": int(financing_enabled),
	}).insert(ignore_permissions=True)
	return doc.as_dict()
