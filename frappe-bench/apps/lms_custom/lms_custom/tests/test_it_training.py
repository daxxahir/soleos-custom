import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today
from frappe.website.serve import get_response

from lms_custom.dummy_data import seed_it_training_flow_data
from lms_custom.it_training import (
	create_it_training_course,
	get_admin_course_progress_matrix,
	get_my_role_courses,
	get_role_filtered_courses,
	remove_it_training_course,
	update_course_due_timeline,
)


class TestSoleosITTrainingFlow(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		seed_it_training_flow_data()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_it_trainer_creates_course_no_cert_and_auto_assigns_by_role(self):
		frappe.set_user("it_trainer@soleosenergy.com")
		res = create_it_training_course(
			title="Frappe HR: New Attendance Regularization Feature",
			training_app="Frappe HR",
			target_roles=["Accounts User"],
			due_date=add_days(today(), 12),
			short_introduction="New attendance flow",
			lesson_body="Step 1: Open Attendance Request.",
		)
		self.assertTrue(res["soleos_course"])
		self.assertTrue(res["lms_course"])
		self.assertGreaterEqual(res["assigned"], 1)

		# Verify NO certificates enabled
		enable_cert, paid_cert = frappe.db.get_value(
			"LMS Course", res["lms_course"], ["enable_certification", "paid_certificate"]
		)
		self.assertEqual(enable_cert, 0)
		self.assertEqual(paid_cert, 0)
		self.assertEqual(frappe.db.get_single_value("LMS Settings", "certifications"), 0)

		# Accounts User receives assignment & enrollment; Sales User does NOT
		self.assertTrue(
			frappe.db.exists("Soleos Learning Path Assignment", {"user": "erp_accounts@soleosenergy.com", "course": res["lms_course"]})
		)
		self.assertTrue(
			frappe.db.exists("LMS Enrollment", {"member": "erp_accounts@soleosenergy.com", "course": res["lms_course"]})
		)
		self.assertFalse(
			frappe.db.exists("Soleos Learning Path Assignment", {"user": "erp_sales@soleosenergy.com", "course": res["lms_course"]})
		)

	def test_02_employee_sees_only_role_courses_in_lms(self):
		# Sales User sees Sales/CRM courses, NOT Accounts-only GST E-Invoicing course
		frappe.set_user("erp_sales@soleosenergy.com")
		sales_my = {c["title"] for c in get_my_role_courses()}
		self.assertIn("Frappe ERP v16: Sales Order & Quotation Enhancements", sales_my)
		self.assertNotIn("Frappe ERP: GST E-Invoicing & Payment Reconciliation", sales_my)

		lms_list_sales = {c["title"] for c in get_role_filtered_courses(limit_page_length=200)}
		self.assertIn("Frappe ERP v16: Sales Order & Quotation Enhancements", lms_list_sales)
		self.assertNotIn("Frappe ERP: GST E-Invoicing & Payment Reconciliation", lms_list_sales)

		# Accounts User sees GST E-Invoicing, NOT Sales Order Enhancements
		frappe.set_user("erp_accounts@soleosenergy.com")
		acc_my = {c["title"] for c in get_my_role_courses()}
		self.assertIn("Frappe ERP: GST E-Invoicing & Payment Reconciliation", acc_my)
		self.assertNotIn("Frappe ERP v16: Sales Order & Quotation Enhancements", acc_my)

		# Employee cannot access Admin progress matrix or remove courses
		with self.assertRaises(frappe.PermissionError):
			get_admin_course_progress_matrix()

	def test_03_admin_progress_timeline_change_and_course_removal(self):
		frappe.set_user("Administrator")
		matrix = get_admin_course_progress_matrix()
		self.assertGreaterEqual(len(matrix["courses"]), 3)
		self.assertGreaterEqual(len(matrix["employee_progress"]), 4)

		sc_name = frappe.db.get_value(
			"Soleos Course", {"title": "Frappe ERP v16: Sales Order & Quotation Enhancements"}, "name"
		)
		new_due = add_days(today(), 25)
		upd = update_course_due_timeline(sc_name, new_due_date=new_due)
		self.assertEqual(str(upd["due_date"]), str(new_due))

		# Verify existing open/completed assignments & portal route
		redir = get_response("it-training")
		self.assertIn(redir.status_code, (301, 302))
		resp = get_response("lms_custom/it-training")
		self.assertEqual(resp.status_code, 200)

		# Admin removes a test course cleanly
		tmp = create_it_training_course(
			title="Temporary Feature Course To Remove",
			training_app="Soleos Custom",
			target_roles=["Stock User"],
			due_date=add_days(today(), 5),
		)
		rem = remove_it_training_course(tmp["soleos_course"])
		self.assertFalse(frappe.db.exists("Soleos Course", rem["removed_soleos_course"]))
		self.assertFalse(frappe.db.exists("LMS Course", rem["removed_lms_course"]))
		self.assertFalse(
			frappe.db.exists("Soleos Learning Path Assignment", {"course": rem["removed_lms_course"]})
		)
