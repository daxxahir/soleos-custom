from __future__ import annotations

import datetime
import time
import frappe
from frappe.utils import add_days, getdate

from .constants import (
	BANK_ACCOUNT,
	COMPANY,
	CURRENCY,
	HOLIDAY_LIST,
	MONTHS_12,
	PAYROLL_PAYABLE_ACCOUNT,
	clamp_day,
	month_bounds,
)


def _get_holiday_set() -> set[str]:
	rows = frappe.get_all("Holiday", filters={"parent": HOLIDAY_LIST}, pluck="holiday_date")
	return {str(d) for d in rows}


def _next_workday(year: int, month: int, day: int, holidays: set[str]) -> str:
	d = datetime.date.fromisoformat(clamp_day(year, month, day))
	for _ in range(10):
		if d.isoformat() not in holidays and d.weekday() != 6:
			return d.isoformat()
		d -= datetime.timedelta(days=1)
	return d.isoformat()


def _insert_submit(doc_dict: dict, submit: bool = True):
	for attempt in range(4):
		try:
			doc = frappe.get_doc(doc_dict)
			doc.insert(ignore_permissions=True)
			if submit and doc.meta.is_submittable and doc.docstatus == 0:
				doc.submit()
			return doc
		except frappe.QueryDeadlockError:
			frappe.db.rollback()
			if attempt == 3:
				raise
			time.sleep(0.25 * (attempt + 1))


def seed_hr_and_payroll():
	"""Seed 12 months of Attendance, Checkins, Leaves, Payroll Slips, Expenses, Recruitment, and Performance."""
	counts = {
		"shift_assignments": 0,
		"salary_assignments": 0,
		"leave_allocations": 0,
		"leave_applications": 0,
		"attendance": 0,
		"checkins": 0,
		"expense_claims": 0,
		"advances": 0,
		"payroll_entries": 0,
		"salary_slips": 0,
		"job_openings": 0,
		"job_applicants": 0,
		"interviews": 0,
		"job_offers": 0,
		"referrals": 0,
		"appraisal_cycles": 0,
		"goals": 0,
		"appraisals": 0,
	}

	employees = frappe.get_all(
		"Employee",
		filters={"status": "Active", "company": COMPANY},
		fields=["name", "employee_name", "department", "designation", "user_id", "date_of_joining"],
		order_by="name asc",
	)
	if not employees:
		return counts

	# Ensure default expense payable account exists
	payable_acc = frappe.db.get_value(
		"Account",
		{"company": COMPANY, "account_type": "Payable", "is_group": 0},
		"name",
	) or "Creditors - S"
	expense_acc = frappe.db.get_value(
		"Account",
		{"company": COMPANY, "account_name": "Travel Expenses", "is_group": 0},
		"name",
	) or "Travel Expenses - S"
	adv_acc = "Employee Advances - S" if frappe.db.exists("Account", "Employee Advances - S") else "Debtors - S"

	# 1. Shift Assignments, Salary Structure Assignments, Leave Allocations
	for idx, emp in enumerate(employees):
		if getdate(emp.date_of_joining) > getdate("2025-11-01"):
			frappe.db.set_value("Employee", emp.name, "date_of_joining", "2025-04-01", update_modified=False)
		frappe.db.set_value("Employee", emp.name, "holiday_list", HOLIDAY_LIST, update_modified=False)

		shift_name = "Morning Site Shift" if emp.department in ("Operations - S", "Production - S", "Dispatch - S") else "General Shift"
		if frappe.db.exists("Shift Type", shift_name) and not frappe.db.exists("Shift Assignment", {"employee": emp.name, "docstatus": 1}):
			sa = frappe.get_doc(
				{
					"doctype": "Shift Assignment",
					"employee": emp.name,
					"company": COMPANY,
					"shift_type": shift_name,
					"start_date": "2025-11-01",
					"status": "Active",
				}
			)
			sa.insert(ignore_permissions=True)
			sa.submit()
			counts["shift_assignments"] += 1

		if idx < 4 or "Chief" in (emp.designation or "") or "Manager" in (emp.designation or ""):
			ss_name = "Soleos Management CTC"
			base_pay = 145000.0 + (idx % 5) * 20000.0
		elif emp.designation in ("Associate", "Administrative Assistant"):
			ss_name = "Soleos Contract & Stipend"
			base_pay = 42000.0 + (idx % 4) * 5000.0
		else:
			ss_name = "Soleos Executive CTC"
			base_pay = 75000.0 + (idx % 6) * 10000.0

		existing_ssa = frappe.db.get_value(
			"Salary Structure Assignment",
			{"employee": emp.name, "docstatus": 1},
			["name", "from_date"],
			as_dict=True,
		)
		if existing_ssa:
			if str(existing_ssa.from_date) > "2025-11-01":
				frappe.db.set_value(
					"Salary Structure Assignment",
					existing_ssa.name,
					"from_date",
					"2025-11-01",
					update_modified=False,
				)
		else:
			_insert_submit(
				{
					"doctype": "Salary Structure Assignment",
					"employee": emp.name,
					"company": COMPANY,
					"salary_structure": ss_name,
					"from_date": "2025-11-01",
					"currency": CURRENCY,
					"base": base_pay,
					"payroll_payable_account": PAYROLL_PAYABLE_ACCOUNT,
				},
				submit=True,
			)
			counts["salary_assignments"] += 1

		# Leave Allocations across FY 2025-26 & FY 2026-27 (guarding date overlaps)
		for from_d, to_d in [("2025-04-01", "2026-03-31"), ("2026-04-01", "2027-03-31")]:
			for ltype, days in [("Privilege Leave", 15), ("Casual Leave", 10), ("Sick Leave", 8)]:
				has_overlap = frappe.db.exists(
					"Leave Allocation",
					{
						"employee": emp.name,
						"leave_type": ltype,
						"from_date": ["<=", to_d],
						"to_date": [">=", from_d],
						"docstatus": ["!=", 2],
					},
				)
				if not has_overlap:
					la = frappe.get_doc(
						{
							"doctype": "Leave Allocation",
							"employee": emp.name,
							"company": COMPANY,
							"leave_type": ltype,
							"from_date": from_d,
							"to_date": to_d,
							"new_leaves_allocated": days,
						}
					)
					la.insert(ignore_permissions=True)
					la.submit()
					counts["leave_allocations"] += 1
	frappe.db.commit()

	# 2. Monthly Payroll Entry + Submitted Salary Slips across all 12 months (2025-12 -> 2026-11)
	payroll_emps = employees[:18]
	for yr, mo in MONTHS_12:
		m_start, m_end = month_bounds(yr, mo)
		pe_exists = frappe.db.exists(
			"Payroll Entry",
			{"company": COMPANY, "start_date": m_start, "end_date": m_end, "docstatus": ["!=", 2]},
		)
		if not pe_exists:
			pe = _insert_submit(
				{
					"doctype": "Payroll Entry",
					"company": COMPANY,
					"cost_center": "Main - S",
					"posting_date": m_end,
					"start_date": m_start,
					"end_date": m_end,
					"payroll_frequency": "Monthly",
					"currency": CURRENCY,
					"exchange_rate": 1.0,
					"payroll_payable_account": PAYROLL_PAYABLE_ACCOUNT,
					"payment_account": BANK_ACCOUNT,
					"employees": [{"employee": e.name, "employee_name": e.employee_name} for e in payroll_emps],
				},
				submit=False,
			)
			pe.db_set("docstatus", 1, update_modified=False)
			pe.db_set("status", "Submitted", update_modified=False)
			frappe.db.commit()
			counts["payroll_entries"] += 1
			pe_name = pe.name
		else:
			pe_name = pe_exists

		for e in payroll_emps:
			if not frappe.db.exists(
				"Salary Slip",
				{"employee": e.name, "start_date": m_start, "end_date": m_end, "docstatus": ["!=", 2]},
			):
				_insert_submit(
					{
						"doctype": "Salary Slip",
						"employee": e.name,
						"company": COMPANY,
						"posting_date": m_end,
						"start_date": m_start,
						"end_date": m_end,
						"payroll_frequency": "Monthly",
						"payroll_entry": pe_name,
					},
					submit=True,
				)
				counts["salary_slips"] += 1
		frappe.db.set_value("Payroll Entry", pe_name, {"salary_slips_created": 1, "salary_slips_submitted": 1}, update_modified=False)
		frappe.db.commit()

	# 3. 12 Months of Attendance + Recent Checkins + Leave Applications
	holidays = _get_holiday_set()
	att_employees = employees[:15]
	leave_types = ["Privilege Leave", "Casual Leave", "Sick Leave"]

	for m_idx, (yr, mo) in enumerate(MONTHS_12):
		# 6 Leave Applications per month (Approved for past, Open for Nov/Dec)
		for l_i in range(6):
			emp = employees[(m_idx * 3 + l_i) % len(employees)]
			lday = _next_workday(yr, mo, 4 + l_i * 4, holidays)
			if not frappe.db.exists("Leave Application", {"employee": emp.name, "from_date": lday}):
				is_recent_open = (m_idx >= 10 and l_i >= 4)
				la_doc = frappe.get_doc(
					{
						"doctype": "Leave Application",
						"employee": emp.name,
						"company": COMPANY,
						"leave_type": leave_types[(m_idx + l_i) % 3],
						"from_date": lday,
						"to_date": lday,
						"posting_date": lday,
						"status": "Open" if is_recent_open else "Approved",
						"description": f"Site/Personal leave request ({yr}-{mo:02d})",
					}
				)
				la_doc.insert(ignore_permissions=True)
				if not is_recent_open:
					la_doc.submit()
				counts["leave_applications"] += 1

		# Working day Attendance records across all 12 months (15 employees x ~18-22 workdays/month)
		m_start, m_end = month_bounds(yr, mo)
		cur = datetime.date.fromisoformat(m_start)
		end_dt = min(datetime.date.fromisoformat(m_end), datetime.date(2026, 12, 2))
		existing_att = set(
			frappe.get_all(
				"Attendance",
				filters={"attendance_date": ["between", [m_start, end_dt.isoformat()]], "docstatus": 1},
				fields=["employee", "attendance_date"],
				as_list=True,
			)
		)
		while cur <= end_dt:
			d_str = cur.isoformat()
			if d_str not in holidays and cur.weekday() != 6:
				for e_idx, emp in enumerate(att_employees):
					if (emp.name, cur) in existing_att:
						continue
					roll = (m_idx + cur.day + e_idx) % 20
					st = "Present" if roll < 15 else ("Work From Home" if roll < 17 else ("Half Day" if roll == 18 else "Absent"))
					att = _insert_submit(
						{
							"doctype": "Attendance",
							"employee": emp.name,
							"company": COMPANY,
							"attendance_date": d_str,
							"status": st,
							"shift": "General Shift",
						},
						submit=True,
					)
					counts["attendance"] += 1
			cur += datetime.timedelta(days=1)
		frappe.db.commit()

	# Employee Checkins for recent 10 days including today 2026-12-03
	for day_off in range(9, -1, -1):
		c_date = add_days("2026-12-03", -day_off)
		if c_date in holidays:
			continue
		for emp in employees[:12]:
			if not frappe.db.exists(
				"Employee Checkin",
				{"employee": emp.name, "time": ["between", [f"{c_date} 00:00:00", f"{c_date} 23:59:59"]]},
			):
				frappe.get_doc(
					{
						"doctype": "Employee Checkin",
						"employee": emp.name,
						"log_type": "IN",
						"time": f"{c_date} 09:15:00",
					}
				).insert(ignore_permissions=True)
				counts["checkins"] += 1
				if day_off > 0:
					frappe.get_doc(
						{
							"doctype": "Employee Checkin",
							"employee": emp.name,
							"log_type": "OUT",
							"time": f"{c_date} 18:20:00",
						}
					).insert(ignore_permissions=True)
					counts["checkins"] += 1

	# 4. Expense Claims & Employee Advances across 12 months
	exp_types = ["Travel", "Food", "Others", "Calls"]
	for m_idx, (yr, mo) in enumerate(MONTHS_12):
		for seq in range(4):
			emp = employees[(m_idx * 2 + seq) % len(employees)]
			pdate = clamp_day(yr, mo, 8 + seq * 5)
			desc = f"MW Site Inspection Expense {yr}{mo:02d}-{seq+1}"
			if not frappe.db.exists("Expense Claim", {"remark": desc}):
				is_draft = (m_idx >= 10 and seq >= 2)
				ec = frappe.get_doc(
					{
						"doctype": "Expense Claim",
						"employee": emp.name,
						"company": COMPANY,
						"posting_date": pdate,
						"payable_account": payable_acc,
						"remark": desc,
						"approval_status": "Draft" if is_draft else "Approved",
						"expenses": [
							{
								"expense_date": pdate,
								"expense_type": exp_types[(m_idx + seq) % len(exp_types)],
								"amount": 4500.0 + (seq * 1800.0),
								"sanctioned_amount": 4500.0 + (seq * 1800.0),
								"default_account": expense_acc,
								"description": desc,
							}
						],
					}
				)
				ec.insert(ignore_permissions=True)
				if not is_draft:
					ec.submit()
				counts["expense_claims"] += 1

		# 1 Employee Advance per month
		adv_emp = employees[(m_idx + 4) % len(employees)]
		adv_purpose = f"Solar Site Visit & Survey Advance ({yr}-{mo:02d})"
		if not frappe.db.exists("Employee Advance", {"purpose": adv_purpose}):
			adv = frappe.get_doc(
				{
					"doctype": "Employee Advance",
					"employee": adv_emp.name,
					"company": COMPANY,
					"posting_date": clamp_day(yr, mo, 5),
					"purpose": adv_purpose,
					"advance_amount": 15000.0,
					"advance_account": adv_acc,
					"currency": CURRENCY,
					"exchange_rate": 1.0,
				}
			)
			adv.insert(ignore_permissions=True)
			adv.submit()
			counts["advances"] += 1

	# 5. Recruitment Pipeline (Job Openings, Job Applicants, Interviews, Job Offers, Referrals)
	openings_spec = [
		("Senior Solar EPC Project Manager", "Project Manager", "Operations - S", "Open", 2),
		("Lead Electrical & Grid Sync Engineer", "Engineer", "Research & Development - S", "Open", 3),
		("BESS Commissioning Specialist", "Engineer", "Production - S", "Open", 2),
		("Utility Solar Sales Manager (MW)", "Business Development Manager", "Sales - S", "Open", 2),
		("Solar Procurement & Vendor Lead", "Manager", "Purchase - S", "Open", 1),
		("O&M Site Operations Engineer", "Engineer", "Operations - S", "Open", 4),
		("Project Finance Analyst (PPA/Open Access)", "Finance Manager", "Accounts - S", "Closed", 1),
		("HR Business Partner - Solar Projects", "HR Manager", "Human Resources - S", "Closed", 1),
	]
	opening_names = []
	for idx, (title, desig, dept, st, vac) in enumerate(openings_spec):
		existing = frappe.db.get_value("Job Opening", {"job_title": title}, "name")
		if not existing:
			jo = frappe.get_doc(
				{
					"doctype": "Job Opening",
					"job_title": title,
					"designation": desig,
					"department": dept,
					"company": COMPANY,
					"status": st,
					"vacancies": vac,
					"posted_on": clamp_day(*MONTHS_12[(idx * 2) % 12], 5),
					"closes_on": "2026-12-31" if st == "Open" else clamp_day(*MONTHS_12[(idx * 2) % 12], 25),
				}
			)
			jo.insert(ignore_permissions=True)
			opening_names.append(jo.name)
			counts["job_openings"] += 1
		else:
			opening_names.append(existing)

	applicant_statuses = ["Open", "Replied", "Shortlisted", "Hold", "Accepted", "Rejected"]
	candidate_names = [
		"Aarav Patel", "Nidhi Deshmukh", "Pranav Kulkarni", "Meera Nair", "Rohan Joshi", "Tanvi Shah",
		"Siddharth Rao", "Pooja Sharma", "Karan Malhotra", "Divya Iyer", "Harshvardhan Verma", "Snehal Chavan",
		"Yash Trivedi", "Isha Agarwal", "Nikhil Bansal", "Ritika Kapoor", "Gaurav Tiwari", "Anjali Menon",
		"Deepak Chauhan", "Shruti Gupta", "Manish Saxena", "Pallavi Reddy", "Saurabh Mishra", "Komal Jain",
		"Vivek Sinha", "Aditi Pandey", "Tushar Mehta", "Riya Bhatia", "Akash Kulkarni", "Bharti Solanki",
	]
	created_applicants = []
	for idx, cname in enumerate(candidate_names):
		email = f"{cname.lower().replace(' ', '.')}.{idx+1}@candidates.soleos.example"
		existing_app = frappe.db.get_value("Job Applicant", {"email_id": email}, "name")
		jo_name = opening_names[idx % len(opening_names)]
		desig = openings_spec[idx % len(openings_spec)][1]
		st = applicant_statuses[idx % len(applicant_statuses)]
		if not existing_app:
			ja = frappe.get_doc(
				{
					"doctype": "Job Applicant",
					"applicant_name": cname,
					"email_id": email,
					"phone_number": f"+91 98111{idx:05d}",
					"job_title": jo_name,
					"designation": desig,
					"status": st,
					"applicant_rating": round(0.6 + (idx % 4) * 0.1, 2),
				}
			)
			ja.insert(ignore_permissions=True)
			created_applicants.append((ja.name, cname, email, jo_name, desig, st))
			counts["job_applicants"] += 1
		else:
			created_applicants.append((existing_app, cname, email, jo_name, desig, st))

	# Interviews (past cleared/rejected + upcoming in Dec 2026)
	interview_types = ["Technical Evaluation", "HR Screening", "Leadership Panel"]

	for idx, (ja_name, cname, email, jo_name, desig, st) in enumerate(created_applicants[:18]):
		if not frappe.db.exists("Interview", {"job_applicant": ja_name}):
			is_upcoming = idx < 6
			sched_date = add_days("2026-12-03", idx + 1) if is_upcoming else clamp_day(*MONTHS_12[idx % 11], 14)
			iv_status = "Pending" if is_upcoming else ("Cleared" if idx % 3 != 0 else "Rejected")
			iv = frappe.get_doc(
				{
					"doctype": "Interview",
					"interview_type": interview_types[idx % len(interview_types)],
					"job_applicant": ja_name,
					"job_opening": jo_name,
					"designation": desig,
					"status": iv_status,
					"scheduled_on": sched_date,
					"from_time": "11:00:00",
					"to_time": "12:00:00",
					"interview_details": [{"interviewer": "Administrator"}],
				}
			)
			iv.insert(ignore_permissions=True)
			counts["interviews"] += 1

	# Job Offers
	for idx, (ja_name, cname, email, jo_name, desig, st) in enumerate([a for a in created_applicants if a[5] in ("Shortlisted", "Accepted")][:8]):
		if not frappe.db.exists("Job Offer", {"job_applicant": ja_name}):
			offer_st = "Awaiting Response" if idx < 3 else "Accepted"
			jo = frappe.get_doc(
				{
					"doctype": "Job Offer",
					"job_applicant": ja_name,
					"applicant_name": cname,
					"applicant_email": email,
					"offer_date": "2026-11-25" if idx < 3 else clamp_day(*MONTHS_12[idx % 10], 20),
					"designation": desig,
					"company": COMPANY,
					"status": offer_st,
					"offer_terms": [{"offer_term": "Annual Salary", "value": "INR 18,00,000"}],
				}
			)
			jo.insert(ignore_permissions=True)
			jo.submit()
			counts["job_offers"] += 1

	# Employee Referrals
	for idx in range(6):
		ref_email = f"referral.solar.{idx+1}@soleos-ref.example"
		if not frappe.db.exists("Employee Referral", {"email": ref_email}):
			frappe.get_doc(
				{
					"doctype": "Employee Referral",
					"first_name": f"SolarRef{idx+1}",
					"last_name": "Engineer",
					"date": clamp_day(*MONTHS_12[(idx * 2) % 12], 12),
					"for_designation": "Engineer",
					"email": ref_email,
					"contact_no": f"987650001{idx}",
					"referrer": employees[idx % len(employees)].name,
					"status": "Pending" if idx < 2 else "Accepted",
				}
			).insert(ignore_permissions=True)
			counts["referrals"] += 1

	# 6. Performance (Appraisal Cycles, Goals, Appraisals)
	for cname, s_d, e_d, st in [
		("FY 2025-26 Solar EPC Review", "2025-04-01", "2026-03-31", "Completed"),
		("FY 2026-27 Mid-Year EPC Goals", "2026-04-01", "2027-03-31", "In Progress"),
	]:
		if not frappe.db.exists("Appraisal Cycle", cname):
			frappe.get_doc(
				{
					"doctype": "Appraisal Cycle",
					"cycle_name": cname,
					"company": COMPANY,
					"start_date": s_d,
					"end_date": e_d,
					"status": st,
				}
			).insert(ignore_permissions=True)
			counts["appraisal_cycles"] += 1

	for idx, emp in enumerate(employees[:16]):
		gname = f"Deliver {10 + idx * 5} MW Solar EPC Commissioning — {emp.employee_name}"
		if not frappe.db.exists("Goal", {"goal_name": gname}):
			frappe.get_doc(
				{
					"doctype": "Goal",
					"goal_name": gname,
					"employee": emp.name,
					"company": COMPANY,
					"appraisal_cycle": "FY 2026-27 Mid-Year EPC Goals",
					"start_date": "2026-04-01",
					"end_date": "2027-03-31",
					"status": "Completed" if idx % 3 == 0 else "In Progress",
					"progress": 100.0 if idx % 3 == 0 else (55.0 + (idx % 4) * 10.0),
				}
			).insert(ignore_permissions=True)
			counts["goals"] += 1

		if idx < 12 and not frappe.db.exists("Appraisal", {"employee": emp.name, "appraisal_cycle": "FY 2025-26 Solar EPC Review"}):
			app = frappe.get_doc(
				{
					"doctype": "Appraisal",
					"employee": emp.name,
					"company": COMPANY,
					"appraisal_cycle": "FY 2025-26 Solar EPC Review",
					"start_date": "2025-04-01",
					"end_date": "2026-03-31",
					"final_score": round(3.8 + (idx % 4) * 0.3, 2),
				}
			)
			app.insert(ignore_permissions=True)
			counts["appraisals"] += 1

	frappe.db.commit()
	return counts
