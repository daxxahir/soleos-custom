import frappe
from frappe.tests.utils import FrappeTestCase

from lms_custom.authoring import (
	create_draft_from_template,
	list_content_templates,
	preview_content_draft,
	publish_draft_to_lesson,
	review_content_draft,
	save_content_draft,
	submit_draft_for_review,
)


class TestSoleosLMSStep5A(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", "lms_author@soleos.test"):
			frappe.get_doc({
				"doctype": "User",
				"email": "lms_author@soleos.test",
				"first_name": "LMS",
				"last_name": "Author",
				"user_type": "System User",
				"roles": [{"role": "Course Creator"}],
			}).insert(ignore_permissions=True)

		if not frappe.db.exists("User", "lms_moderator@soleos.test"):
			frappe.get_doc({
				"doctype": "User",
				"email": "lms_moderator@soleos.test",
				"first_name": "LMS",
				"last_name": "Moderator",
				"user_type": "System User",
				"roles": [{"role": "Moderator"}],
			}).insert(ignore_permissions=True)

		if not frappe.db.exists("User", "lms_student_only@soleos.test"):
			frappe.get_doc({
				"doctype": "User",
				"email": "lms_student_only@soleos.test",
				"first_name": "LMS",
				"last_name": "Student",
				"roles": [{"role": "LMS Student"}],
			}).insert(ignore_permissions=True)

		self.course = frappe.db.get_value("LMS Course", {"title": "Test Step5A Course"}, "name")
		if not self.course:
			self.course = frappe.get_doc({
				"doctype": "LMS Course",
				"title": "Test Step5A Course",
				"short_introduction": "Intro",
				"description": "Course for Step 5A",
				"published": 1,
			}).insert(ignore_permissions=True).name

		self.chapter = frappe.db.get_value("Course Chapter", {"course": self.course, "title": "Ch 5A"}, "name")
		if not self.chapter:
			self.chapter = frappe.get_doc({
				"doctype": "Course Chapter",
				"title": "Ch 5A",
				"course": self.course,
			}).insert(ignore_permissions=True).name

		self.quiz = frappe.db.get_value("LMS Quiz", {"title": "Test Step5A Quiz"}, "name")
		if not self.quiz:
			q_name = frappe.db.get_value("LMS Question", {}, "name")
			if not q_name:
				q_name = frappe.get_doc({
					"doctype": "LMS Question",
					"question": "Solar inverter converts?",
					"type": "Choices",
					"option_1": "DC to AC",
					"is_correct_1": 1,
					"option_2": "AC to DC",
					"is_correct_2": 0,
				}).insert(ignore_permissions=True).name
			self.quiz = frappe.get_doc({
				"doctype": "LMS Quiz",
				"title": "Test Step5A Quiz",
				"passing_percentage": 50,
				"questions": [{"question": q_name, "marks": 1}],
			}).insert(ignore_permissions=True).name

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_template_selection_edit_save_preview_review_publish(self):
		frappe.set_user("lms_author@soleos.test")
		templates = list_content_templates()
		self.assertGreaterEqual(len(templates), 3)

		tmpl_name = "Test 8-Block Template"
		if not frappe.db.exists("Soleos Content Template", tmpl_name):
			frappe.get_doc({
				"doctype": "Soleos Content Template",
				"template_name": tmpl_name,
				"category": "Product & Technical",
				"enabled": 1,
				"requires_review": 1,
				"blocks": [
					{"block_type": "Text", "heading": "Overview", "is_required": 1},
					{"block_type": "Image", "heading": "Diagram"},
					{"block_type": "Video", "heading": "Demo Video"},
					{"block_type": "Document", "heading": "Spec Sheet"},
					{"block_type": "Quiz Link", "heading": "Quiz"},
					{"block_type": "Activity", "heading": "Exercise"},
					{"block_type": "Case Study", "heading": "Site Case"},
					{"block_type": "Checklist", "heading": "Safety Checklist"},
				],
			}).insert()

		draft_name = create_draft_from_template(tmpl_name, "Inverter Sizing Lesson", self.course, self.chapter)
		self.assertTrue(draft_name)

		blocks = [
			{"block_type": "Text", "heading": "Overview", "body": "Sizing fundamentals."},
			{"block_type": "Image", "heading": "Diagram", "media_url": "/files/sizing.png", "caption": "Diagram"},
			{"block_type": "Video", "heading": "Demo Video", "media_url": "https://youtu.be/dQw4w9WgXcQ"},
			{"block_type": "Document", "heading": "Spec Sheet", "media_url": "/files/spec.pdf"},
			{"block_type": "Quiz Link", "heading": "Quiz", "quiz": self.quiz},
			{"block_type": "Activity", "heading": "Exercise", "body": "Calculate DC/AC ratio."},
			{"block_type": "Case Study", "heading": "Site Case", "body": "100kW rooftop plant."},
			{"block_type": "Checklist", "heading": "Safety Checklist", "body": "Check earthing\nVerify isolation"},
		]
		saved = save_content_draft(draft_name, blocks=blocks)
		self.assertIn("Sizing fundamentals.", saved["rendered_markdown"])
		self.assertIn("- [ ] Check earthing", saved["rendered_markdown"])

		preview = preview_content_draft(draft_name)
		self.assertIn("100kW rooftop plant.", preview["html"])
		self.assertIn(self.quiz, preview["markdown"])

		sub = submit_draft_for_review(draft_name)
		self.assertEqual(sub["status"], "Under Review")

		# Author cannot publish while Under Review
		with self.assertRaises(frappe.ValidationError):
			publish_draft_to_lesson(draft_name)

		# Moderator approves and publishes to standard Course Lesson
		frappe.set_user("lms_moderator@soleos.test")
		rev = review_content_draft(draft_name, "Approved", "Ready to publish")
		self.assertEqual(rev["status"], "Approved")

		pub = publish_draft_to_lesson(draft_name)
		self.assertEqual(pub["status"], "Published")
		self.assertTrue(frappe.db.exists("Course Lesson", pub["lesson"]))
		lesson_body = frappe.db.get_value("Course Lesson", pub["lesson"], "body")
		self.assertIn("Sizing fundamentals.", lesson_body)

	def test_02_permissions_unauthorized_blocked(self):
		frappe.set_user("lms_student_only@soleos.test")
		with self.assertRaises(frappe.PermissionError):
			list_content_templates()
		with self.assertRaises(frappe.PermissionError):
			create_draft_from_template("Standard Lesson Template", "Unauthorized Draft")

		frappe.set_user("lms_author@soleos.test")
		draft_name = create_draft_from_template("Standard Lesson Template", "Author Draft", self.course, self.chapter)
		with self.assertRaises(frappe.PermissionError):
			review_content_draft(draft_name, "Approved", "Self-approve should fail")
