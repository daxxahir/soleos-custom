from __future__ import annotations

import calendar
from datetime import date, timedelta

COMPANY = "soleos"
CURRENCY = "INR"
HOLIDAY_LIST = "Soleos India Holidays 2025-2027"
BANK_ACCOUNT = "HDFC Bank - S"
CASH_ACCOUNT = "Cash - S"
RECEIVABLE_ACCOUNT = "Debtors - S"
PAYABLE_ACCOUNT = "Creditors - S"
PAYROLL_PAYABLE_ACCOUNT = "Payroll Payable - S"
INCOME_ACCOUNT = "Sales - S"
EXPENSE_ACCOUNT = "Cost of Goods Sold - S"
WIP_WAREHOUSE = "Work In Progress - S"
FG_WAREHOUSE = "Finished Goods - S"
STORES_WAREHOUSE = "Stores - S"

# Exactly 12 full months ending Dec 2026 (2025-12 through 2026-11 + current Dec 1..3, 2026)
MONTHS_12: list[tuple[int, int]] = [
	(2025, 12),
	(2026, 1),
	(2026, 2),
	(2026, 3),
	(2026, 4),
	(2026, 5),
	(2026, 6),
	(2026, 7),
	(2026, 8),
	(2026, 9),
	(2026, 10),
	(2026, 11),
]


def month_bounds(year: int, month: int) -> tuple[str, str]:
	last_day = calendar.monthrange(year, month)[1]
	return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"


def clamp_day(year: int, month: int, day: int) -> str:
	last_day = calendar.monthrange(year, month)[1]
	d = date(year, month, min(day, last_day))
	today = date(2026, 12, 3)
	if d > today:
		d = today
	return d.isoformat()


SOLAR_CUSTOMERS = [
	{"name": "Globeleq Energy Zambia Limited", "group": "Commercial", "territory": "Rest Of The World", "city": "Lusaka", "contact": "Omphemetse Thebe", "email": "omphemetse.thebe@globeleq.com"},
	{"name": "Shivali Udyog Private Limited", "group": "Commercial", "territory": "India", "city": "Raipur", "contact": "Varun Agrawal", "email": "varun.agrawal@shivaliudyog.example"},
	{"name": "Chandrahsini Ispat Private Limited", "group": "Commercial", "territory": "India", "city": "Chhattisgarh", "contact": "Sanjeev Upadhyay", "email": "sanjeev@chandrahsini.example"},
	{"name": "Sakar Healthcare Ltd", "group": "Commercial", "territory": "India", "city": "Ahmedabad", "contact": "Darshak Dhru", "email": "engineering@sakarhealthcare.example"},
	{"name": "Jay Copper And Alloy", "group": "Commercial", "territory": "India", "city": "Jakasana", "contact": "Girish Patel", "email": "jay@jaycopperalloys.example"},
	{"name": "Beekay Steel Industries", "group": "Commercial", "territory": "India", "city": "Visakhapatnam", "contact": "Rohit Kumar", "email": "rohit.kumar@beekaysteel.example"},
	{"name": "Kailash Casting Pvt Ltd", "group": "Commercial", "territory": "India", "city": "Raipur", "contact": "Anurag Gupta", "email": "anurag.gupta@kailashcasting.example"},
	{"name": "Dev Labtech Venture Limited", "group": "Commercial", "territory": "India", "city": "Panoli", "contact": "Jerambhai Donda", "email": "jerambhai@devlabtech.example"},
	{"name": "Royal Sport & Entertainment Co", "group": "Commercial", "territory": "Rest Of The World", "city": "Bangkok", "contact": "Sridhar Dass", "email": "sridhar.dass@royalsport.example"},
	{"name": "DIGI Fin Energy", "group": "Commercial", "territory": "Rest Of The World", "city": "Tete", "contact": "Hitesh Mehta", "email": "hitesh.mehta@digifin.example"},
	{"name": "Neco Mining Company Private Limited", "group": "Commercial", "territory": "India", "city": "Gidhali", "contact": "Rohit Sharma", "email": "rohit.sharma@necomining.example"},
	{"name": "Chegutu Gold Mine Corp", "group": "Commercial", "territory": "Rest Of The World", "city": "Chegutu", "contact": "Jarnail Singh", "email": "jarnail.singh@chegutumine.example"},
	{"name": "Royal Beverages India", "group": "Commercial", "territory": "India", "city": "Ahmedabad", "contact": "Rumik Patel", "email": "rumik.patel@royalbeverages.example"},
	{"name": "Hirotech Mark Exhaust System Pvt Ltd", "group": "Commercial", "territory": "India", "city": "Mehsana", "contact": "Meet Singh", "email": "maintenance@hirotechmark.example"},
	{"name": "Poggenamp Nagarseth Powertronics", "group": "Commercial", "territory": "India", "city": "Kheda", "contact": "Kanti Patel", "email": "kanti.patel@poggenamp.example"},
	{"name": "Duflon India Private Limited", "group": "Commercial", "territory": "India", "city": "Ahmedabad", "contact": "Anant Patel", "email": "anant.patel@duflon.example"},
	{"name": "Ishwar Ispat Pvt Ltd", "group": "Commercial", "territory": "India", "city": "Raipur", "contact": "Deepak Patel", "email": "deepak.patel@ishwarispat.example"},
	{"name": "Adhunik Power And Natural Resources", "group": "Commercial", "territory": "India", "city": "Jamshedpur", "contact": "Amal Baidya", "email": "amal.baidya@adhunikpower.example"},
	{"name": "Prime Royal Africa", "group": "Commercial", "territory": "Rest Of The World", "city": "Harare", "contact": "Tari Moyo", "email": "tari@primeroyal.example"},
	{"name": "Steel and Tube Industries Uganda", "group": "Commercial", "territory": "Rest Of The World", "city": "Kampala", "contact": "Isaac Kato", "email": "isaac.kato@steelandtube.example"},
	{"name": "Hima Cement Energy", "group": "Commercial", "territory": "Rest Of The World", "city": "Kasese", "contact": "Onyango Samuel", "email": "onyango@himacement.example"},
	{"name": "Sanwaria Foods & Aditya Industries", "group": "Commercial", "territory": "India", "city": "Lucknow", "contact": "Chandan Sanwaria", "email": "chandansanwaria@example.com"},
	{"name": "Jai Baba Steels", "group": "Commercial", "territory": "India", "city": "Raipur", "contact": "Purushottam Agarwal", "email": "purushottam@jaibabasteels.example"},
	{"name": "Solewind Philippines Corp", "group": "Commercial", "territory": "Rest Of The World", "city": "Manila", "contact": "Mark Kadile", "email": "markkadile@example.com"},
]

SOLAR_SUPPLIERS = [
	{"name": "Waaree Energies Solar Modules", "group": "Electrical", "country": "India"},
	{"name": "Premier Energies PV Supply", "group": "Electrical", "country": "India"},
	{"name": "Adani Solar PV Systems", "group": "Electrical", "country": "India"},
	{"name": "Sungrow Power Inverters India", "group": "Electrical", "country": "India"},
	{"name": "TMEIC Industrial Inverter Systems", "group": "Electrical", "country": "India"},
	{"name": "Pennar Industries MMS Steel", "group": "Hardware", "country": "India"},
	{"name": "Polycab Solar Cables & BOS", "group": "Electrical", "country": "India"},
	{"name": "L&T Electrical & Switchgear", "group": "Electrical", "country": "India"},
	{"name": "Exide Energy BESS Storage", "group": "Electrical", "country": "India"},
	{"name": "Sterling EPC Civil & Electricals", "group": "Services", "country": "India"},
	{"name": "Hitachi Energy Substation Systems", "group": "Electrical", "country": "India"},
	{"name": "Schneider Electric Solar Switchgear", "group": "Electrical", "country": "India"},
]

# Every EPC Package item is strictly priced & measured in MW (Megawatt), plus component items for BOM/Inventory
SOLAR_ITEMS = [
	{"code": "SOL-EPC-GM-MW", "name": "Ground Mount Solar EPC Turnkey Package (MW)", "group": "Products", "uom": "MW", "hsn": "854140", "is_stock": 0, "rate": 32500000.0},
	{"code": "SOL-EPC-BESS-MW", "name": "Solar + BESS Hybrid EPC Package (MW)", "group": "Products", "uom": "MW", "hsn": "850760", "is_stock": 0, "rate": 41000000.0},
	{"code": "SOL-EPC-OA-MW", "name": "Open Access Solar Park EPC Turnkey (MW)", "group": "Products", "uom": "MW", "hsn": "854140", "is_stock": 0, "rate": 34000000.0},
	{"code": "SOL-SVC-OM-MW", "name": "MW Solar Plant O&M Annual Contract", "group": "Services", "uom": "MW", "hsn": "995461", "is_stock": 0, "rate": 650000.0},
	{"code": "SOL-SVC-ENG-MW", "name": "MW Grid Sync & CEIG Engineering Service", "group": "Services", "uom": "MW", "hsn": "995461", "is_stock": 0, "rate": 850000.0},
	{"code": "SOL-SKID-1MW", "name": "1 MW Solar Inverter & Switchgear Skid Assembly", "group": "Sub Assemblies", "uom": "MW", "hsn": "850440", "is_stock": 1, "rate": 4800000.0},
	{"code": "SOL-MOD-585WP", "name": "Bifacial TOPCon PV Module 585Wp", "group": "Raw Material", "uom": "Nos", "hsn": "854140", "is_stock": 1, "rate": 10500.0},
	{"code": "SOL-INV-350KW", "name": "350 kW String Solar Inverter 1500V", "group": "Raw Material", "uom": "Nos", "hsn": "850440", "is_stock": 1, "rate": 720000.0},
	{"code": "SOL-MMS-SET", "name": "Hot-Dip Galvanized MMS Tracking Table", "group": "Raw Material", "uom": "Set", "hsn": "730890", "is_stock": 1, "rate": 185000.0},
	{"code": "SOL-CBL-DC4", "name": "Solar DC UV Cable 4 sqmm (100m Coil)", "group": "Raw Material", "uom": "Unit", "hsn": "854460", "is_stock": 1, "rate": 6200.0},
	{"code": "SOL-ACDB-HV", "name": "33kV ACDB & RMU Protection Panel", "group": "Raw Material", "uom": "Nos", "hsn": "850440", "is_stock": 1, "rate": 450000.0},
	{"code": "SOL-BESS-BLK", "name": "1 MWh LFP BESS Containerized Rack", "group": "Raw Material", "uom": "Nos", "hsn": "850760", "is_stock": 1, "rate": 8500000.0},
]

# 24 MW-Scale Solar EPC Open Deals spanning all 12 months (2 per month: Dec 2025 -> Nov/Dec 2026)
MW_DEALS_PLAN = [
	# Month 1: Dec 2025 (Completed)
	{"m": 0, "day": 4, "title": "2.5 MW Jakasana Captive Solar EPC", "mw": 2.5, "loc": "Jakasana, Gujarat", "cust_idx": 4, "item": "SOL-EPC-GM-MW", "vendor_cost": 72500000.0, "margin_pct": 12.0, "dsc": 250000.0, "other": 350000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 0, "day": 14, "title": "5.0 MW Panoli Industrial Solar Park", "mw": 5.0, "loc": "Panoli, Gujarat", "cust_idx": 7, "item": "SOL-EPC-OA-MW", "vendor_cost": 148000000.0, "margin_pct": 11.5, "dsc": 400000.0, "other": 500000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 2: Jan 2026 (Completed)
	{"m": 1, "day": 6, "title": "7.0 MW Bangkok Commercial Solar EPC", "mw": 7.0, "loc": "Bangkok, Thailand", "cust_idx": 8, "item": "SOL-EPC-GM-MW", "vendor_cost": 203000000.0, "margin_pct": 12.5, "dsc": 550000.0, "other": 600000.0, "mode": "completed", "pipeline": "International Business", "config": "Solar Ground"},
	{"m": 1, "day": 18, "title": "3.0 MW Sakar Healthcare Open Access", "mw": 3.0, "loc": "Ahmedabad, Gujarat", "cust_idx": 3, "item": "SOL-EPC-OA-MW", "vendor_cost": 89000000.0, "margin_pct": 11.0, "dsc": 220000.0, "other": 280000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 3: Feb 2026 (Completed)
	{"m": 2, "day": 5, "title": "10.0 MW Raipur Captive Solar Plant", "mw": 10.0, "loc": "Raipur, Chhattisgarh", "cust_idx": 22, "item": "SOL-EPC-GM-MW", "vendor_cost": 288000000.0, "margin_pct": 12.0, "dsc": 750000.0, "other": 900000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 2, "day": 19, "title": "4.0 MW Mehsana Automotive Captive EPC", "mw": 4.0, "loc": "Mehsana, Gujarat", "cust_idx": 13, "item": "SOL-EPC-GM-MW", "vendor_cost": 116000000.0, "margin_pct": 11.5, "dsc": 300000.0, "other": 400000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 4: Mar 2026 (Completed)
	{"m": 3, "day": 7, "title": "12.0 MW Beekay Odisha Open Access", "mw": 12.0, "loc": "Visakhapatnam & Odisha", "cust_idx": 5, "item": "SOL-EPC-OA-MW", "vendor_cost": 352000000.0, "margin_pct": 12.0, "dsc": 850000.0, "other": 1100000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 3, "day": 21, "title": "6.0 MW Gidhali Mining Captive Solar", "mw": 6.0, "loc": "Gidhali, Chhattisgarh", "cust_idx": 10, "item": "SOL-EPC-GM-MW", "vendor_cost": 174000000.0, "margin_pct": 11.0, "dsc": 450000.0, "other": 550000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 5: Apr 2026 (Completed)
	{"m": 4, "day": 8, "title": "15.0 MW Chegutu Solar + BESS Hybrid", "mw": 15.0, "loc": "Chegutu, Zimbabwe", "cust_idx": 11, "item": "SOL-EPC-BESS-MW", "vendor_cost": 540000000.0, "margin_pct": 13.0, "dsc": 1200000.0, "other": 1500000.0, "mode": "completed", "pipeline": "International Business", "config": "Solar + BESS"},
	{"m": 4, "day": 20, "title": "5.5 MW Duflon Gujarat Open Access", "mw": 5.5, "loc": "Ahmedabad, Gujarat", "cust_idx": 15, "item": "SOL-EPC-OA-MW", "vendor_cost": 162000000.0, "margin_pct": 11.5, "dsc": 380000.0, "other": 420000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 6: May 2026 (Completed)
	{"m": 5, "day": 6, "title": "22.0 MW Kailash Casting Solar EPC", "mw": 22.0, "loc": "Raipur, Chhattisgarh", "cust_idx": 6, "item": "SOL-EPC-OA-MW", "vendor_cost": 638000000.0, "margin_pct": 12.0, "dsc": 1400000.0, "other": 1800000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 5, "day": 22, "title": "8.0 MW Jamshedpur Industrial Solar", "mw": 8.0, "loc": "Jamshedpur, Jharkhand", "cust_idx": 17, "item": "SOL-EPC-GM-MW", "vendor_cost": 232000000.0, "margin_pct": 11.5, "dsc": 550000.0, "other": 650000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 7: Jun 2026 (Completed)
	{"m": 6, "day": 5, "title": "20.0 MW Ishwar Ispat Captive Solar", "mw": 20.0, "loc": "Raipur, Chhattisgarh", "cust_idx": 16, "item": "SOL-EPC-GM-MW", "vendor_cost": 580000000.0, "margin_pct": 12.0, "dsc": 1350000.0, "other": 1650000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 6, "day": 19, "title": "3.5 MW Kheda Powertronics Captive", "mw": 3.5, "loc": "Kheda, Gujarat", "cust_idx": 14, "item": "SOL-EPC-GM-MW", "vendor_cost": 101500000.0, "margin_pct": 12.0, "dsc": 240000.0, "other": 310000.0, "mode": "completed", "pipeline": "India Business", "config": "Solar Ground"},
	# Month 8: Jul 2026 (Invoiced & Partial Settlement - client received > vendor paid, realistic outstandings)
	{"m": 7, "day": 8, "title": "40.0 MW Shivali Udyog Captive EPC", "mw": 40.0, "loc": "Chhattisgarh", "cust_idx": 1, "item": "SOL-EPC-GM-MW", "vendor_cost": 1160000000.0, "margin_pct": 12.0, "dsc": 2400000.0, "other": 3000000.0, "mode": "partial_settlement", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 7, "day": 23, "title": "10.0 MW Kampala Steel & Tube Solar", "mw": 10.0, "loc": "Namanve, Kampala", "cust_idx": 19, "item": "SOL-EPC-GM-MW", "vendor_cost": 295000000.0, "margin_pct": 13.0, "dsc": 750000.0, "other": 950000.0, "mode": "partial_settlement", "pipeline": "International Business", "config": "Solar Ground"},
	# Month 9: Aug 2026 (Invoiced & Partial Settlement)
	{"m": 8, "day": 7, "title": "25.0 MW Sanwaria Uttar Pradesh Park", "mw": 25.0, "loc": "Lucknow, Uttar Pradesh", "cust_idx": 21, "item": "SOL-EPC-OA-MW", "vendor_cost": 740000000.0, "margin_pct": 11.5, "dsc": 1600000.0, "other": 2000000.0, "mode": "partial_settlement", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 8, "day": 21, "title": "12.0 MW Harare Prime Royal Solar", "mw": 12.0, "loc": "Harare, Zimbabwe", "cust_idx": 18, "item": "SOL-EPC-OA-MW", "vendor_cost": 356000000.0, "margin_pct": 12.5, "dsc": 900000.0, "other": 1100000.0, "mode": "partial_settlement", "pipeline": "International Business", "config": "Solar Ground"},
	# Month 10: Sep 2026 (Invoiced & Partial Settlement)
	{"m": 9, "day": 9, "title": "50.0 MW Chandrahsini Ispat Mega Solar", "mw": 50.0, "loc": "Chhattisgarh", "cust_idx": 2, "item": "SOL-EPC-GM-MW", "vendor_cost": 1440000000.0, "margin_pct": 12.0, "dsc": 3000000.0, "other": 3500000.0, "mode": "partial_settlement", "pipeline": "India Business", "config": "Solar Ground"},
	{"m": 9, "day": 24, "title": "8.0 MW Kasese Hima Cement Hybrid", "mw": 8.0, "loc": "Nakawa & Kasese, Uganda", "cust_idx": 20, "item": "SOL-EPC-BESS-MW", "vendor_cost": 292000000.0, "margin_pct": 13.0, "dsc": 750000.0, "other": 850000.0, "mode": "partial_settlement", "pipeline": "International Business", "config": "Solar + BESS"},
	# Month 11: Oct 2026 (Procurement & Verification + Customer PO & Sales Order)
	{"m": 10, "day": 8, "title": "100.0 MW Mozambique Solar + 200 MWh BESS", "mw": 100.0, "loc": "Tete, Mozambique", "cust_idx": 9, "item": "SOL-EPC-BESS-MW", "vendor_cost": 3600000000.0, "margin_pct": 12.0, "dsc": 6500000.0, "other": 8500000.0, "mode": "procurement", "pipeline": "International Business", "config": "Solar + BESS"},
	{"m": 10, "day": 22, "title": "15.0 MW Kakira Sugar Captive Solar", "mw": 15.0, "loc": "Kakira Estate, Uganda", "cust_idx": 23, "item": "SOL-EPC-GM-MW", "vendor_cost": 438000000.0, "margin_pct": 12.0, "dsc": 1000000.0, "other": 1200000.0, "mode": "sales_order", "pipeline": "International Business", "config": "Solar Ground"},
	# Month 12: Nov/Dec 2026 (Client PI & Active Vendor Proposals)
	{"m": 11, "day": 10, "title": "225.0 MW Leapord Hill Solar + BESS EPC", "mw": 225.0, "loc": "Lusaka Province, Zambia", "cust_idx": 0, "item": "SOL-EPC-BESS-MW", "vendor_cost": 8100000000.0, "margin_pct": 12.0, "dsc": 12000000.0, "other": 15000000.0, "mode": "client_pi", "pipeline": "International Business", "config": "Solar + BESS"},
	{"m": 11, "day": 25, "title": "5.0 MW Royal Beverages Solar Expansion", "mw": 5.0, "loc": "Ahmedabad, Gujarat", "cust_idx": 12, "item": "SOL-EPC-OA-MW", "vendor_cost": 147500000.0, "margin_pct": 12.0, "dsc": 350000.0, "other": 450000.0, "mode": "proposals", "pipeline": "India Business", "config": "Solar Ground"},
]
