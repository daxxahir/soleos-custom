import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from lms_custom.assignments import (
	assign_learning_paths_for_employee,
	override_learning_assignment,
)
from lms_custom.microlearning import (
	get_localized_course_content,
	get_microlearning_catalogue,
	track_lesson_duration,
)
from lms_custom.onboarding import (
	generate_onboarding_plan,
	get_overdue_milestones,
	mark_overdue_milestones,
	sign_off_milestone,
)
from lms_custom.spaced_repetition import (
	process_due_learning_reviews,
	submit_review_attempt,
	upsert_review_schedule,
)


class TestSoleosLMSStep4(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self._ensure_test_records()

	def tearDown(self):
		frappe.set_user("Administrator")

	def _ensure_test_records(self):
		self.company = frappe.db.get_value("Company", {}, "name")
		if not frappe.db.exists("User", "lms_learner@soleos.test"):
			frappe.get_doc({
				"doctype": "User",
				"email": "lms_learner@soleos.test",
				"first_name": "LMS",
				"last_name": "Learner",
				"roles": [{"role": "Employee"}, {"role": "LMS Student"}],
			}).insert(ignore_permissions=True)

		if not frappe.db.exists("User", "lms_manager@soleos.test"):
			frappe.get_doc({
				"doctype": "User",
				"email": "lms_manager@soleos.test",
				"first_name": "LMS",
				"last_name": "Manager",
				"roles": [{"role": "Employee"}],
			}).insert(ignore_permissions=True)

		self.course = frappe.db.get_value("LMS Course", {"title": "Test Soleos Solar 101"}, "name")
		if not self.course:
			self.course = frappe.get_doc({
				"doctype": "LMS Course",
				"title": "Test Soleos Solar 101",
				"short_introduction": "Intro",
				"description": "Intro course",
				"published": 1,
				"soleos_language": "en",
			}).insert(ignore_permissions=True).name

		if not frappe.db.exists("Course Chapter", {"course": self.course, "title": "Ch 1"}):
			self.chapter = frappe.get_doc({
				"doctype": "Course Chapter",
				"title": "Ch 1",
				"course": self.course,
			}).insert(ignore_permissions=True).name
		else:
			self.chapter = frappe.db.get_value("Course Chapter", {"course": self.course, "title": "Ch 1"}, "name")

		if not frappe.db.exists("Course Lesson", {"course": self.course, "title": "Quick Bite 1"}):
			self.lesson = frappe.get_doc({
				"doctype": "Course Lesson",
				"title": "Quick Bite 1",
				"course": self.course,
				"chapter": self.chapter,
				"body": "Short lesson body",
				"soleos_is_microlearning": 1,
				"soleos_duration_minutes": 4,
				"soleos_microlearning_tags": "solar,onboarding",
				"soleos_template_type": "Concept Bite",
				"soleos_language": "en",
			}).insert(ignore_permissions=True).name
		else:
			self.lesson = frappe.db.get_value("Course Lesson", {"course": self.course, "title": "Quick Bite 1"}, "name")

		self.mgr_emp = frappe.db.get_value("Employee", {"user_id": "lms_manager@soleos.test"}, "name")
		if not self.mgr_emp:
			self.mgr_emp = frappe.get_doc({
				"doctype": "Employee",
				"employee_number": "TEST-MGR-001",
				"first_name": "LMS",
				"last_name": "Manager",
				"gender": "Male",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
				"company": self.company,
				"user_id": "lms_manager@soleos.test",
				"status": "Active",
			}).insert(ignore_permissions=True).name

		self.emp = frappe.db.get_value("Employee", {"user_id": "lms_learner@soleos.test"}, "name")
		if not self.emp:
			self.emp = frappe.get_doc({
				"doctype": "Employee",
				"employee_number": "TEST-LRN-001",
				"first_name": "LMS",
				"last_name": "Learner",
				"gender": "Female",
				"date_of_birth": "1995-01-01",
				"date_of_joining": add_days(today(), -5),
				"company": self.company,
				"user_id": "lms_learner@soleos.test",
				"reports_to": self.mgr_emp,
				"status": "Active",
			}).insert(ignore_permissions=True).name
		else:
			frappe.db.set_value(
				"Employee",
				self.emp,
				{"date_of_joining": add_days(today(), -5), "status": "Active", "reports_to": self.mgr_emp},
			)

	def test_01_rule_assignment_idempotent_and_override(self):
		rule_name = "Test Rule 0-30 Days"
		if not frappe.db.exists("Soleos Learning Path Rule", rule_name):
			frappe.get_doc({
				"doctype": "Soleos Learning Path Rule",
				"rule_name": rule_name,
				"enabled": 1,
				"course": self.course,
				"country": "",
				"tenure_band": "0-30 Days",
				"due_days": 15,
				"auto_enroll_lms": 1,
			}).insert(ignore_permissions=True)

		created1 = assign_learning_paths_for_employee(self.emp)
		created2 = assign_learning_paths_for_employee(self.emp)
		self.assertEqual(len(created2), 0, "Rule assignment must be idempotent")

		assign_name = frappe.db.get_value(
			"Soleos Learning Path Assignment",
			{"employee": self.emp, "course": self.course},
			"name",
		)
		self.assertTrue(assign_name)
		self.assertTrue(frappe.db.exists("LMS Enrollment", {"member": "lms_learner@soleos.test", "course": self.course}))

		res = override_learning_assignment(assign_name, "Overridden", "Completed equivalent external training")
		self.assertEqual(res["status"], "Overridden")

	def test_02_onboarding_plan_and_manager_signoff(self):
		for old_plan in frappe.get_all("Soleos Onboarding Plan", filters={"employee": self.emp}, pluck="name"):
			for old_m in frappe.get_all("Soleos Onboarding Milestone", filters={"plan": old_plan}, pluck="name"):
				frappe.delete_doc("Soleos Onboarding Milestone", old_m, ignore_permissions=True, force=1)
			frappe.delete_doc("Soleos Onboarding Plan", old_plan, ignore_permissions=True, force=1)
		plan_name = generate_onboarding_plan(self.emp, add_days(today(), -40))
		milestones = frappe.get_all(
			"Soleos Onboarding Milestone",
			filters={"plan": plan_name},
			fields=["name", "window", "due_date", "status"],
		)
		self.assertEqual(len(milestones), 3)

		mark_overdue_milestones()
		overdue = get_overdue_milestones("lms_manager@soleos.test")
		self.assertTrue(any(m["plan"] == plan_name for m in overdue))

		m30 = next(m for m in milestones if m["window"] == "30 Days")
		frappe.set_user("lms_learner@soleos.test")
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			sign_off_milestone(m30["name"], "Self sign-off should fail")

		frappe.set_user("lms_manager@soleos.test")
		res = sign_off_milestone(m30["name"], "Looks good")
		self.assertEqual(res["status"], "Completed")
		self.assertEqual(res["manager_signed_off"], 1)
		frappe.set_user("Administrator")

	def test_03_spaced_repetition_no_duplicates(self):
		q_name = frappe.db.get_value("LMS Question", {}, "name")
		if not q_name:
			q_name = frappe.get_doc({
				"doctype": "LMS Question",
				"question": "What is solar PV?",
				"type": "Choices",
				"option_1": "Photovoltaic",
				"is_correct_1": 1,
				"option_2": "Thermal",
				"is_correct_2": 0,
			}).insert(ignore_permissions=True).name

		s1 = upsert_review_schedule("lms_learner@soleos.test", q_name, is_correct=False, course=self.course)
		s2 = upsert_review_schedule("lms_learner@soleos.test", q_name, is_correct=True, course=self.course)
		self.assertEqual(s1, s2, "Upsert must not create duplicate review schedules")

		frappe.db.set_value("Soleos Learning Review Schedule", s1, "next_review_date", add_days(today(), -1))
		count1 = process_due_learning_reviews()
		count2 = process_due_learning_reviews()
		self.assertGreaterEqual(count1, 1)
		self.assertEqual(count2, 0, "Scheduler must be idempotent")

		res = submit_review_attempt(s1, True)
		self.assertEqual(res["status"], "Scheduled")
		self.assertEqual(res["review_count"], 2)

	def test_04_microlearning_and_localization(self):
		frappe.set_user("lms_learner@soleos.test")
		items = get_microlearning_catalogue(max_minutes=5, tag="solar")
		self.assertTrue(any(i["name"] == self.lesson for i in items))

		tracked = track_lesson_duration(self.lesson, 90)
		self.assertGreaterEqual(tracked["time_spent_seconds"], 90)

		localized = get_localized_course_content(self.course, language="fr")
		self.assertTrue(localized["fallback_used"])
		self.assertEqual(localized["resolved_course"]["name"], self.course)
		frappe.set_user("Administrator")
