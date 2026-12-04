from __future__ import annotations

import frappe
from frappe.utils import add_days

from .constants import COMPANY, MONTHS_12, MW_DEALS_PLAN, SOLAR_CUSTOMERS, clamp_day


def seed_projects_tasks_timesheets():
	"""Seed MW-scale Solar EPC Projects, EPC milestone Tasks, and 12 months of engineer Timesheets."""
	created = {"projects": 0, "tasks": 0, "timesheets": 0}
	if not frappe.db.exists("Activity Type", "Solar EPC Engineering"):
		frappe.get_doc({"doctype": "Activity Type", "activity_type": "Solar EPC Engineering"}).insert(ignore_permissions=True)
	employees = frappe.get_all("Employee", filters={"status": "Active"}, pluck="name", limit=15)
	milestones = [
		"Topography & Irradiance Site Survey",
		"Civil Foundation & MMS Structure Erection",
		"PV Module Mounting & DC String Cabling",
		"Inverter, ACDB & BESS Integration",
		"CEIG Inspection & Grid Synchronization",
	]

	for idx, plan in enumerate(MW_DEALS_PLAN[:18]):
		yr, mo = MONTHS_12[plan["m"]]
		start_date = clamp_day(yr, mo, plan["day"])
		end_date = str(min(add_days(start_date, 35), "2026-12-03"))
		cust = SOLAR_CUSTOMERS[plan["cust_idx"]]["name"]
		proj_name = plan["title"]
		so_name = frappe.db.get_value("Open Deal", {"deal_title": plan["title"]}, "sales_order")

		if not frappe.db.exists("Project", {"project_name": proj_name}):
			proj = frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": proj_name,
					"company": COMPANY,
					"customer": cust,
					"sales_order": so_name,
					"status": "Completed" if plan["mode"] == "completed" else "Open",
					"priority": "High" if plan["mw"] >= 20 else "Medium",
					"expected_start_date": start_date,
					"expected_end_date": end_date,
					"percent_complete": 100.0 if plan["mode"] == "completed" else (65.0 if plan["mode"] == "partial_settlement" else 30.0),
					"notes": f"MW EPC Execution: {plan['mw']:g} MW {plan['config']} at {plan['loc']}",
				}
			)
			proj.insert(ignore_permissions=True)
			created["projects"] += 1
		else:
			proj = frappe.get_doc("Project", {"project_name": proj_name})

		# 5 EPC Tasks per Project
		for t_idx, subj in enumerate(milestones):
			task_subject = f"[{plan['mw']:g} MW] {subj} — {proj.name}"
			if not frappe.db.exists("Task", {"subject": task_subject}):
				t_status = "Completed" if (plan["mode"] == "completed" or t_idx < 2) else ("Working" if t_idx == 2 else "Open")
				frappe.get_doc(
					{
						"doctype": "Task",
						"subject": task_subject,
						"project": proj.name,
						"company": COMPANY,
						"status": t_status,
						"priority": "High" if t_idx in (0, 4) else "Medium",
						"exp_start_date": str(min(add_days(start_date, t_idx * 5), "2026-12-03")),
						"exp_end_date": str(min(add_days(start_date, t_idx * 5 + 4), "2026-12-03")),
					}
				).insert(ignore_permissions=True)
				created["tasks"] += 1

		# Engineer Timesheet logs across the 12 months
		if employees and not frappe.db.exists("Timesheet", {"note": f"TS-{proj.name}"}):
			emp = employees[idx % len(employees)]
			ts_start = f"{start_date} 09:00:00"
			ts = frappe.get_doc(
				{
					"doctype": "Timesheet",
					"company": COMPANY,
					"employee": emp,
					"note": f"TS-{proj.name}",
					"time_logs": [
						{
							"activity_type": "Solar EPC Engineering",
							"from_time": ts_start,
							"hours": 8.0,
							"project": proj.name,
							"completed": 1,
						}
					],
				}
			)
			ts.insert(ignore_permissions=True)
			ts.submit()
			created["timesheets"] += 1

	frappe.db.commit()
	return created
