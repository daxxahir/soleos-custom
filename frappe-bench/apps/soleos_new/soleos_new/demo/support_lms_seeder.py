from __future__ import annotations

import frappe

from .constants import MONTHS_12, SOLAR_CUSTOMERS, clamp_day


def seed_helpdesk_blog_and_lms():
	"""Seed 12 months of Helpdesk Tickets, KB Articles, Blog Posts, and LMS Solar MW Scenarios/Training."""
	created = {
		"hd_tickets": 0,
		"hd_articles": 0,
		"blog_posts": 0,
		"lms_batches": 0,
		"soleos_courses": 0,
		"solar_scenarios": 0,
		"training_sessions": 0,
		"announcements": 0,
	}

	# 1. Helpdesk Tickets (24 across 12 months)
	teams = frappe.get_all("HD Team", pluck="name")
	default_team = teams[0] if teams else None
	ticket_subjects = [
		"Inverter String Telemetry Drop on 10 MW Block B",
		"Client UTR Receipt Confirmation for 25 MW Milestone",
		"CEIG Inspection Schedule & Earthing Verification",
		"WMS Pyranometer Calibration Request — 50 MW Site",
		"BESS Rack Cooling Fan Fault Alert — 15 MW Hybrid",
		"Module Cleaning & Preventive Maintenance Dispatch",
		"GST Invoice HSN Reconciliation for PO Milestone",
		"SCADA VPN Connectivity Issue at Substation",
	]
	ticket_statuses = ["Open", "Replied", "Resolved", "Closed"]
	for m_idx, (yr, mo) in enumerate(MONTHS_12):
		for seq in range(2):
			subj = f"[{yr}-{mo:02d}] {ticket_subjects[(m_idx + seq) % len(ticket_subjects)]}"
			if not frappe.db.exists("HD Ticket", {"subject": subj}):
				cust = SOLAR_CUSTOMERS[(m_idx + seq) % len(SOLAR_CUSTOMERS)]
				st = "Open" if m_idx >= 10 else ticket_statuses[(m_idx + seq) % len(ticket_statuses)]
				t = frappe.get_doc(
					{
						"doctype": "HD Ticket",
						"subject": subj,
						"raised_by": cust["email"],
						"status": st,
						"priority": "High" if seq == 0 else "Medium",
						"agent_group": default_team,
						"description": f"MW Solar Plant support case logged for {cust['name']} ({yr}-{mo:02d}).",
					}
				)
				t.insert(ignore_permissions=True)
				frappe.db.set_value("HD Ticket", t.name, "creation", f"{clamp_day(yr, mo, 9 + seq * 10)} 11:30:00", update_modified=False)
				created["hd_tickets"] += 1

	# Helpdesk Knowledge Base Articles
	if frappe.db.exists("DocType", "HD Article"):
		cats = frappe.get_all("HD Article Category", pluck="name") if frappe.db.exists("DocType", "HD Article Category") else []
		if not cats and frappe.db.exists("DocType", "HD Article Category"):
			c = frappe.get_doc({"doctype": "HD Article Category", "category_name": "Solar EPC & O&M SOPs"}).insert(ignore_permissions=True)
			cats = [c.name]
		cat = cats[0] if cats else None
		for title, body in [
			("Utility MW Solar Inverter Commissioning Checklist", "<p>Step-by-step DC insulation test, polarity verification, and AC grid sync sign-off protocol for MW solar blocks.</p>"),
			("Open Deal Client Vendor Selection & UTR Settlement Guide", "<p>How client vendor proposals are compared, Vendor PO/PI/POA verified, and bank UTRs notified automatically.</p>"),
			("BESS LFP Rack Safety & Thermal Monitoring SOP", "<p>Preventive inspection intervals, BMS alarm thresholds, and HVAC redundancy guidelines.</p>"),
			("CEIG Statutory Clearance & Synchronization Process", "<p>Checklist of single-line diagrams, earth pit resistance logs, and transformer test certificates.</p>"),
		]:
			if not frappe.db.exists("HD Article", {"title": title}):
				frappe.get_doc(
					{
						"doctype": "HD Article",
						"title": title,
						"category": cat,
						"status": "Published",
						"content": body,
						"published_on": "2026-01-15",
					}
				).insert(ignore_permissions=True)
				created["hd_articles"] += 1

	# 2. Blog Posts
	if not frappe.db.exists("Blog Category", "Solar EPC"):
		frappe.get_doc({"doctype": "Blog Category", "category_name": "Solar EPC", "title": "Solar EPC"}).insert(ignore_permissions=True)
	if not frappe.db.exists("Blogger", "Soleos Editorial"):
		frappe.get_doc({"doctype": "Blogger", "short_name": "Soleos Editorial", "full_name": "Soleos Solar EPC Team"}).insert(ignore_permissions=True)

	blog_articles = [
		("Commissioning 22 MW Open Access Solar Plant in Raipur", "2026-05-28", "Milestone grid synchronization for Kailash Casting with bifacial TOPCon architecture."),
		("15 MW Solar + BESS Hybrid Execution in Chegutu", "2026-04-25", "Combining utility solar generation with containerized LFP energy storage for mining stability."),
		("How Open Deal Procurement Guarantees Transparent Vendor Settlements", "2026-07-15", "Bridging client-selected OEMs, PO verification, and real-time UTR tracking across EPC deliveries."),
		("Preparing for 100 MW+ Solar & BESS Tenders Across Africa & India", "2026-10-12", "Engineering scale, substation interconnections, and supply-chain readiness."),
	]
	for title, pdate, intro in blog_articles:
		if not frappe.db.exists("Blog Post", {"title": title}):
			frappe.get_doc(
				{
					"doctype": "Blog Post",
					"title": title,
					"blog_category": "Solar EPC",
					"blogger": "Soleos Editorial",
					"published_on": pdate,
					"published": 1,
					"content_type": "Markdown",
					"blog_intro": intro,
					"content_md": f"## {title}\n\n{intro}\n\nDelivered by Soleos Solar EPC Operations.",
				}
			).insert(ignore_permissions=True)
			created["blog_posts"] += 1

	# 3. LMS & Soleos Custom Enablement (MW Solar Cost Scenarios, Training Sessions, Courses, Announcements)
	if frappe.db.exists("DocType", "LMS Batch"):
		for title, s_d, e_d in [
			("Q1 2026 MW Solar EPC Commissioning Cohort", "2026-01-10", "2026-03-25"),
			("Q3 2026 BESS Hybrid & SCADA Training Cohort", "2026-07-05", "2026-09-30"),
		]:
			if not frappe.db.exists("LMS Batch", {"title": title}):
				frappe.get_doc(
					{
						"doctype": "LMS Batch",
						"title": title,
						"start_date": s_d,
						"end_date": e_d,
						"start_time": "10:00:00",
						"end_time": "12:00:00",
						"description": title,
					}
				).insert(ignore_permissions=True)
				created["lms_batches"] += 1

	if frappe.db.exists("DocType", "Soleos Solar Cost Scenario"):
		for mw_val in [2.5, 5, 10, 15, 22, 25, 40, 50, 100, 225]:
			sname = f"{mw_val:g} MW Solar EPC Commercial Model"
			if not frappe.db.exists("Soleos Solar Cost Scenario", {"scenario_name": sname}):
				kw = float(mw_val) * 1000.0
				cost = kw * 29000.0
				selling = round(cost * 1.12, 2)
				frappe.get_doc(
					{
						"doctype": "Soleos Solar Cost Scenario",
						"scenario_name": sname,
						"system_size_kw": kw,
						"margin_percent": 12.0,
						"total_cost": cost,
						"cost_per_watt": 29.0,
						"selling_price": selling,
						"net_customer_price": selling,
					}
				).insert(ignore_permissions=True)
				created["solar_scenarios"] += 1

	if frappe.db.exists("DocType", "Soleos Training Session"):
		for m_idx, (yr, mo) in enumerate(MONTHS_12):
			title = f"{yr}-{mo:02d} Monthly MW EPC Safety & SCADA Workshop"
			if not frappe.db.exists("Soleos Training Session", {"title": title}):
				d_str = clamp_day(yr, mo, 16)
				frappe.get_doc(
					{
						"doctype": "Soleos Training Session",
						"title": title,
						"session_type": "Workshop",
						"start_datetime": f"{d_str} 15:00:00",
						"end_datetime": f"{d_str} 16:30:00",
						"status": "Completed" if m_idx < 11 else "Scheduled",
					}
				).insert(ignore_permissions=True)
				created["training_sessions"] += 1

	if frappe.db.exists("DocType", "Soleos Announcement"):
		for title, msg in [
			("FY 2026-27 500+ MW Solar EPC Pipeline Target Achieved", "All regional teams have crossed 500 MW cumulative qualified EPC pipeline across India and Africa."),
			("New Open Deal Vendor UTR Settlement Policy Live", "All vendor PO settlements must publish verified bank UTR and proof inside Open Deal for automatic client notice."),
			("Q4 Safety & CEIG Compliance Audit Reminder", "Site engineers must upload earthing & DC string test reports prior to grid synchronization."),
		]:
			if not frappe.db.exists("Soleos Announcement", {"title": title}):
				frappe.get_doc(
					{
						"doctype": "Soleos Announcement",
						"title": title,
						"status": "Published",
						"content": msg,
					}
				).insert(ignore_permissions=True)
				created["announcements"] += 1

	frappe.db.commit()
	return created
