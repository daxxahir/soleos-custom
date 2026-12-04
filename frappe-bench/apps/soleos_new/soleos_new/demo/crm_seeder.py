from __future__ import annotations

import csv
import os

import frappe
from frappe.utils import add_days

from .constants import MONTHS_12, MW_DEALS_PLAN, SOLAR_CUSTOMERS, clamp_day

CRM_LEAD_SOURCES = ["Cold Calling", "Reference", "Website", "Exhibition", "Email", "Existing Customer"]
CRM_STAGES = [
	"Target Group - ICP",
	"Approached",
	"Contacted",
	"MQL - Meeting Arranged",
	"SQL - Sales OK",
	"Solutioning",
	"Termsheet Signed / Proposal Submitted",
	"Won - SHA/PPA Signed / Contract Signed",
	"Closed Lost",
]


def seed_crm_and_leads():
	"""Seed 12 months of MW-scale Solar EPC Organizations, Leads, Deals (incl. CSV imports), and Tasks."""
	created = {"orgs": 0, "leads": 0, "deals": 0, "tasks": 0, "erp_leads": 0}

	for terr in ("India", "Rest Of The World"):
		if not frappe.db.exists("CRM Territory", terr):
			frappe.get_doc({"doctype": "CRM Territory", "territory_name": terr}).insert(ignore_permissions=True)
	if not frappe.db.exists("CRM Industry", "Renewables & Energy"):
		frappe.get_doc({"doctype": "CRM Industry", "industry": "Renewables & Energy"}).insert(ignore_permissions=True)
	if not frappe.db.exists("CRM Lost Reason", "Tariff / Price Mismatch"):
		frappe.get_doc({"doctype": "CRM Lost Reason", "lost_reason": "Tariff / Price Mismatch"}).insert(ignore_permissions=True)

	# 1. Seed Organizations from Solar Customers + Companies CSV
	for c in SOLAR_CUSTOMERS:
		if not frappe.db.exists("CRM Organization", {"organization_name": c["name"]}):
			frappe.get_doc(
				{
					"doctype": "CRM Organization",
					"organization_name": c["name"],
					"territory": c["territory"],
					"industry": "Renewables & Energy",
					"india_hq": c["city"],
				}
			).insert(ignore_permissions=True)
			created["orgs"] += 1

	# Load extra organizations from crm_custom CSV if present
	csv_path = frappe.get_app_path("crm_custom", "data", "Companies_2026_11_20.csv")
	if os.path.exists(csv_path):
		with open(csv_path, encoding="utf-8", errors="ignore") as f:
			for idx, row in enumerate(csv.DictReader(f)):
				if idx >= 25:
					break
				org_name = (row.get("Company Name") or "").strip()
				if org_name and not frappe.db.exists("CRM Organization", {"organization_name": org_name}):
					frappe.get_doc(
						{
							"doctype": "CRM Organization",
							"organization_name": org_name,
							"website": (row.get("Website") or "").strip()[:140],
							"india_hq": (row.get("India HQ") or "").strip()[:140],
						}
					).insert(ignore_permissions=True)
					created["orgs"] += 1

	# 2. Seed 36 CRM Leads + ERPNext Leads across 12 months (3/month)
	lead_statuses = ["New", "Contacted", "Nurture", "Qualified", "Converted"]
	for m_idx, (yr, mo) in enumerate(MONTHS_12):
		for seq in range(3):
			cust = SOLAR_CUSTOMERS[(m_idx * 2 + seq) % len(SOLAR_CUSTOMERS)]
			mw_val = [2.5, 5.0, 10.0, 15.0, 25.0, 40.0, 50.0, 100.0][(m_idx + seq) % 8]
			dt_str = clamp_day(yr, mo, 3 + seq * 8)
			email = f"solar.lead.{yr}{mo:02d}.{seq}@soleos-clients.example"
			first_name = cust["contact"].split()[0]
			last_name = " ".join(cust["contact"].split()[1:]) or "Lead"
			if not frappe.db.exists("CRM Lead", {"email": email}):
				doc = frappe.get_doc(
					{
						"doctype": "CRM Lead",
						"first_name": first_name,
						"last_name": last_name,
						"organization": cust["name"],
						"email": email,
						"mobile_no": f"+91 98250{m_idx:02d}{seq:03d}",
						"job_title": f"{mw_val:g} MW Solar EPC Requirement",
						"source": CRM_LEAD_SOURCES[(m_idx + seq) % len(CRM_LEAD_SOURCES)],
						"status": lead_statuses[(m_idx + seq) % len(lead_statuses)],
						"territory": cust["territory"],
						"lead_owner": "Administrator",
					}
				)
				doc.insert(ignore_permissions=True)
				frappe.db.set_value("CRM Lead", doc.name, "creation", f"{dt_str} 10:15:00", update_modified=False)
				created["leads"] += 1

			# Standard ERPNext Lead (for Selling Lead->Customer traceability)
			if not frappe.db.exists("Lead", {"email_id": email}):
				erp_lead = frappe.get_doc(
					{
						"doctype": "Lead",
						"first_name": first_name,
						"last_name": last_name,
						"company_name": cust["name"],
						"email_id": email,
						"status": "Converted" if m_idx < 8 else "Opportunity",
						"job_title": f"{mw_val:g} MW Solar EPC",
					}
				)
				erp_lead.insert(ignore_permissions=True)
				frappe.db.set_value("Lead", erp_lead.name, "creation", f"{dt_str} 10:15:00", update_modified=False)
				created["erp_leads"] += 1

	# 3. Seed CRM Deals for all 24 MW Open Deals + extra pipeline deals across 12 months
	for idx, plan in enumerate(MW_DEALS_PLAN):
		yr, mo = MONTHS_12[plan["m"]]
		cust = SOLAR_CUSTOMERS[plan["cust_idx"]]
		contact_name = frappe.db.get_value("Contact", {"email_id": cust["email"]}, "name")
		dt_str = clamp_day(yr, mo, plan["day"])
		stage_map = {
			"completed": "Won - SHA/PPA Signed / Contract Signed",
			"partial_settlement": "Won - SHA/PPA Signed / Contract Signed",
			"procurement": "Won - SHA/PPA Signed / Contract Signed",
			"sales_order": "Termsheet Signed / Proposal Submitted",
			"client_pi": "Solutioning",
			"proposals": "SQL - Sales OK",
		}
		if not frappe.db.exists("CRM Deal", {"deal_name": plan["title"]}):
			deal = frappe.get_doc(
				{
					"doctype": "CRM Deal",
					"deal_name": plan["title"],
					"pipeline": plan["pipeline"],
					"project_size_mw": float(plan["mw"]),
					"project_location": plan["loc"],
					"project_configuration": plan["config"],
					"category": "EPC",
					"deal_type": "Captive" if idx % 2 == 0 else "Open Access",
					"status": stage_map.get(plan["mode"], "Solutioning"),
					"source": CRM_LEAD_SOURCES[idx % len(CRM_LEAD_SOURCES)],
					"expected_closure_date": str(add_days(dt_str, 20)),
					"organization": cust["name"],
					"contact": contact_name,
					"deal_owner": "Administrator",
					"deal_description": f"{plan['mw']:g} MW Solar EPC project at {plan['loc']}",
				}
			)
			deal.insert(ignore_permissions=True)
			frappe.db.set_value("CRM Deal", deal.name, "creation", f"{dt_str} 11:00:00", update_modified=False)
			created["deals"] += 1

	# Additional CRM pipeline deals (active + lost) across 12 months, all strictly in MW
	extra_mw_deals = [
		(0, "Dholera Solar Park 30 MW", 30.0, "Dholera, Gujarat", "Solutioning", "India Business", "Solar Ground"),
		(1, "Kutch Hybrid Wind-Solar 45 MW", 45.0, "Kutch, Gujarat", "MQL - Meeting Arranged", "India Business", "Solar + Wind"),
		(2, "Nakawa Cement 3.5 MW", 3.5, "Nakawa, Uganda", "Contacted", "International Business", "Solar Ground"),
		(3, "Fatehpur Captive 16 MW", 16.0, "Fatehpur, Uttar Pradesh", "Closed Lost", "India Business", "Solar Ground"),
		(4, "Bharuch Chemical Cluster 18 MW", 18.0, "Bharuch, Gujarat", "Termsheet Signed / Proposal Submitted", "India Business", "Solar Ground"),
		(5, "Zambia Copperbelt 60 MW", 60.0, "Kitwe, Zambia", "SQL - Sales OK", "International Business", "Solar + BESS"),
		(6, "Jodhpur Textile Open Access 14 MW", 14.0, "Jodhpur, Rajasthan", "Approached", "India Business", "Solar Ground"),
		(7, "Sanand Auto Ancillary 4.5 MW", 4.5, "Sanand, Gujarat", "Target Group - ICP", "India Business", "Solar Ground"),
		(8, "Bulawayo Solar Industrial 8 MW", 8.0, "Bulawayo, Zimbabwe", "Solutioning", "International Business", "Solar Ground"),
		(9, "Raigarh Sponge Iron 28 MW", 28.0, "Raigarh, Chhattisgarh", "SQL - Sales OK", "India Business", "Solar Ground"),
		(10, "Morbi Ceramic Cluster 20 MW", 20.0, "Morbi, Gujarat", "MQL - Meeting Arranged", "India Business", "Solar Ground"),
		(11, "Manila Microgrid BESS 12 MW", 12.0, "Luzon, Philippines", "Solutioning", "International Business", "Solar + BESS"),
	]
	for m_idx, dname, mw, loc, st, pipe, cfg in extra_mw_deals:
		yr, mo = MONTHS_12[m_idx]
		dt_str = clamp_day(yr, mo, 16)
		cust = SOLAR_CUSTOMERS[(m_idx + 5) % len(SOLAR_CUSTOMERS)]
		contact_name = frappe.db.get_value("Contact", {"email_id": cust["email"]}, "name")
		if not frappe.db.exists("CRM Deal", {"deal_name": dname}):
			d_payload = {
				"doctype": "CRM Deal",
				"deal_name": dname,
				"pipeline": pipe,
				"project_size_mw": float(mw),
				"project_location": loc,
				"project_configuration": cfg,
				"category": "EPC",
				"deal_type": "Open Access",
				"status": st,
				"source": CRM_LEAD_SOURCES[m_idx % len(CRM_LEAD_SOURCES)],
				"expected_closure_date": str(add_days(dt_str, 30)),
				"organization": cust["name"],
				"contact": contact_name,
				"deal_owner": "Administrator",
			}
			if st == "Closed Lost":
				d_payload["lost_reason"] = "Tariff / Price Mismatch"
				d_payload["lost_notes"] = "Client deferred captive capex due to PPA tariff."
			d = frappe.get_doc(d_payload)
			d.insert(ignore_permissions=True)
			frappe.db.set_value("CRM Deal", d.name, "creation", f"{dt_str} 14:30:00", update_modified=False)
			created["deals"] += 1

	# 4. Seed CRM Tasks across the 12 months using valid Zoho Bigin statuses
	task_statuses = ["Completed", "Completed", "In Progress", "Not Started"]
	priorities = ["High", "Normal", "Low"]
	all_deals = frappe.get_all("CRM Deal", fields=["name", "deal_name", "project_size_mw"], limit=50)
	for idx, deal in enumerate(all_deals[:36]):
		title = f"Site & Technical Review — {deal.deal_name}"
		if not frappe.db.exists("CRM Task", {"title": title}):
			yr, mo = MONTHS_12[idx % 12]
			dt_str = clamp_day(yr, mo, 12)
			frappe.get_doc(
				{
					"doctype": "CRM Task",
					"title": title,
					"status": task_statuses[idx % len(task_statuses)] if (idx % 12) < 10 else "Not Started",
					"priority": priorities[idx % len(priorities)],
					"start_date": f"{dt_str} 09:30:00",
					"due_date": f"{add_days(dt_str, 5)} 18:00:00",
					"reference_doctype": "CRM Deal",
					"reference_docname": deal.name,
					"assigned_to": "Administrator",
					"description": f"Technical irradiance survey and EPC cost proposal review for {deal.project_size_mw:g} MW.",
				}
			).insert(ignore_permissions=True)
			created["tasks"] += 1

	frappe.db.commit()
	return created
