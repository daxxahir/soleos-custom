import html
import json
import frappe
from frappe import _


AUTHOR_ROLES = {"System Manager", "Moderator", "Course Creator"}
REVIEWER_ROLES = {"System Manager", "Moderator"}


def _require_author_role():
	user = frappe.session.user
	if user == "Administrator":
		return
	if not (set(frappe.get_roles(user)) & AUTHOR_ROLES):
		frappe.throw(_("Only authorized content authors can perform this action."), frappe.PermissionError)


def _require_reviewer_role():
	user = frappe.session.user
	if user == "Administrator":
		return
	if not (set(frappe.get_roles(user)) & REVIEWER_ROLES):
		frappe.throw(_("Only Moderators or System Managers can review or approve content."), frappe.PermissionError)


def _block_attr(block, key: str, default=""):
	if isinstance(block, dict):
		return block.get(key) or default
	return getattr(block, key, None) or default


def render_blocks_to_markdown(blocks) -> str:
	"""Render structured template/draft blocks into native LMS Course Lesson Markdown."""
	sections = []
	for block in blocks or []:
		btype = _block_attr(block, "block_type", "Text")
		heading = _block_attr(block, "heading")
		body = _block_attr(block, "body")
		media = _block_attr(block, "media_file") or _block_attr(block, "media_url")
		quiz = _block_attr(block, "quiz")
		caption = _block_attr(block, "caption")

		lines = []
		if heading:
			lines.append(f"### {heading}")

		if btype == "Text":
			if body:
				lines.append(body)
		elif btype == "Image":
			if media:
				lines.append(f"![{caption or heading or 'Image'}]({media})")
			if body:
				lines.append(body)
		elif btype == "Video":
			if media:
				if "youtube.com" in media or "youtu.be" in media:
					lines.append(f'{{{{ YouTubeVideo("{media}") }}}}')
				else:
					lines.append(f'{{{{ Video("{media}") }}}}')
			if body:
				lines.append(body)
		elif btype == "Document":
			if media:
				if media.lower().endswith(".pdf"):
					lines.append(f'{{{{ PDF("{media}") }}}}')
				else:
					lines.append(f"[{caption or heading or 'Download Document'}]({media})")
			if body:
				lines.append(body)
		elif btype == "Quiz Link":
			if quiz:
				lines.append(f'{{{{ Quiz("{quiz}") }}}}')
			if body:
				lines.append(body)
		elif btype == "Activity":
			lines.append(f"> **Activity**\n>\n> {body}" if body else "> **Activity**")
		elif btype == "Case Study":
			lines.append(f"> **Case Study**\n>\n> {body}" if body else "> **Case Study**")
		elif btype == "Checklist":
			items = [line.strip() for line in (body or "").splitlines() if line.strip()]
			for item in items:
				clean_item = item.lstrip("-*[] ")
				lines.append(f"- [ ] {clean_item}")

		if lines:
			sections.append("\n\n".join(lines))

	return "\n\n---\n\n".join(sections)


def render_blocks_to_preview_html(blocks) -> str:
	"""Render structured blocks into clean HTML for live authoring preview."""
	parts = []
	for block in blocks or []:
		btype = _block_attr(block, "block_type", "Text")
		heading = html.escape(_block_attr(block, "heading"))
		body = html.escape(_block_attr(block, "body"))
		media = html.escape(_block_attr(block, "media_file") or _block_attr(block, "media_url"))
		quiz = html.escape(_block_attr(block, "quiz"))
		caption = html.escape(_block_attr(block, "caption"))

		inner = [f'<span class="badge badge-light" style="font-size:11px;">{html.escape(btype)}</span>']
		if heading:
			inner.append(f'<h4 style="margin:6px 0;">{heading}</h4>')

		if btype == "Image" and media:
			inner.append(f'<img src="{media}" alt="{caption or heading}" style="max-width:100%; border-radius:6px; margin:6px 0;" />')
		elif btype == "Video" and media:
			inner.append(f'<div class="text-muted">Video: <a href="{media}" target="_blank">{media}</a></div>')
		elif btype == "Document" and media:
			inner.append(f'<div class="text-muted">Document: <a href="{media}" target="_blank">{caption or media}</a></div>')
		elif btype == "Quiz Link" and quiz:
			inner.append(f'<div class="alert alert-info" style="padding:8px 12px; margin:6px 0;">Linked Quiz: <strong>{quiz}</strong></div>')

		if btype == "Checklist" and body:
			items = [line.strip().lstrip("-*[] ") for line in body.splitlines() if line.strip()]
			lis = "".join(f'<li><input type="checkbox" disabled /> {i}</li>' for i in items)
			inner.append(f'<ul style="list-style:none; padding-left:0;">{lis}</ul>')
		elif body:
			box_style = "background:#f8fafc; border-left:3px solid #3b82f6; padding:8px 12px;" if btype in ("Activity", "Case Study") else ""
			inner.append(f'<div style="{box_style} white-space:pre-wrap;">{body}</div>')

		parts.append(f'<div style="padding:12px; border:1px solid #e2e8f0; border-radius:8px; margin-bottom:10px;">{"".join(inner)}</div>')

	return "".join(parts) or "<p class='text-muted'>No blocks added yet.</p>"


@frappe.whitelist()
def list_content_templates():
	_require_author_role()
	templates = frappe.get_all(
		"Soleos Content Template",
		filters={"enabled": 1},
		fields=["name", "template_name", "category", "description", "requires_review"],
		order_by="template_name asc",
	)
	for t in templates:
		t["blocks"] = frappe.get_all(
			"Soleos Content Template Block",
			filters={"parent": t["name"], "parenttype": "Soleos Content Template"},
			fields=["block_type", "heading", "is_required", "instructions", "default_content"],
			order_by="idx asc",
		)
	return templates


@frappe.whitelist()
def create_draft_from_template(template_name: str, title: str, course: str | None = None, chapter: str | None = None):
	_require_author_role()
	tmpl = frappe.get_doc("Soleos Content Template", template_name)
	if not tmpl.enabled:
		frappe.throw(_("Template {0} is disabled.").format(template_name))

	draft = frappe.get_doc({
		"doctype": "Soleos Content Draft",
		"title": title,
		"template": tmpl.name,
		"course": course,
		"chapter": chapter,
		"author": frappe.session.user,
		"status": "Draft",
	})
	for b in tmpl.blocks:
		draft.append("blocks", {
			"block_type": b.block_type,
			"heading": b.heading,
			"body": b.default_content,
		})
	draft.insert(ignore_permissions=True)
	return draft.name


@frappe.whitelist()
def save_content_draft(draft_name: str, title: str | None = None, course: str | None = None, chapter: str | None = None, blocks=None):
	_require_author_role()
	doc = frappe.get_doc("Soleos Content Draft", draft_name)
	doc.check_permission("write")

	if title is not None:
		doc.title = title
	if course is not None:
		doc.course = course
	if chapter is not None:
		doc.chapter = chapter

	if blocks is not None:
		if isinstance(blocks, str):
			blocks = json.loads(blocks)
		doc.set("blocks", [])
		for b in blocks:
			doc.append("blocks", {
				"block_type": b.get("block_type", "Text"),
				"heading": b.get("heading", ""),
				"body": b.get("body", ""),
				"media_file": b.get("media_file", ""),
				"media_url": b.get("media_url", ""),
				"quiz": b.get("quiz", ""),
				"caption": b.get("caption", ""),
			})

	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "rendered_markdown": doc.rendered_markdown}


def _draft_uses_central_branding(doc) -> bool:
	if doc.template:
		val = frappe.db.get_value("Soleos Content Template", doc.template, "use_central_branding")
		return bool(1 if val is None else val)
	return bool(frappe.db.get_single_value("Soleos Brand Settings", "apply_to_templates_by_default"))


@frappe.whitelist()
def preview_content_draft(draft_name: str):
	_require_author_role()
	doc = frappe.get_doc("Soleos Content Draft", draft_name)
	doc.check_permission("read")
	from lms_custom.branding import apply_brand_to_markdown, apply_brand_to_preview_html

	use_brand = _draft_uses_central_branding(doc)
	raw_md = render_blocks_to_markdown(doc.blocks)
	raw_html = render_blocks_to_preview_html(doc.blocks)
	return {
		"name": doc.name,
		"title": doc.title,
		"status": doc.status,
		"markdown": apply_brand_to_markdown(raw_md, use_branding=use_brand),
		"html": apply_brand_to_preview_html(raw_html, use_branding=use_brand),
	}


@frappe.whitelist()
def submit_draft_for_review(draft_name: str):
	_require_author_role()
	doc = frappe.get_doc("Soleos Content Draft", draft_name)
	doc.check_permission("write")

	if doc.template:
		tmpl = frappe.get_doc("Soleos Content Template", doc.template)
		for idx, tb in enumerate(tmpl.blocks):
			if tb.is_required:
				if idx >= len(doc.blocks):
					frappe.throw(_("Required block '{0}' ({1}) is missing.").format(tb.heading or tb.block_type, tb.block_type))
				db = doc.blocks[idx]
				if not (db.body or db.media_file or db.media_url or db.quiz):
					frappe.throw(_("Required block '{0}' cannot be empty.").format(tb.heading or tb.block_type))

	doc.status = "Under Review"
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def review_content_draft(draft_name: str, decision: str, notes: str | None = None):
	_require_reviewer_role()
	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be 'Approved' or 'Rejected'."))

	doc = frappe.get_doc("Soleos Content Draft", draft_name)
	doc.status = decision
	doc.reviewer = frappe.session.user
	if notes is not None:
		doc.review_notes = notes
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "reviewer": doc.reviewer}


@frappe.whitelist()
def publish_draft_to_lesson(draft_name: str):
	"""Publish a Soleos Content Draft into a standard LMS Course Lesson without duplicating LMS functionality."""
	_require_author_role()
	doc = frappe.get_doc("Soleos Content Draft", draft_name)
	doc.check_permission("write")

	requires_review = True
	if doc.template:
		requires_review = bool(frappe.db.get_value("Soleos Content Template", doc.template, "requires_review"))

	is_reviewer = frappe.session.user == "Administrator" or bool(set(frappe.get_roles()) & REVIEWER_ROLES)
	if requires_review and doc.status not in ("Approved", "Published") and not is_reviewer:
		frappe.throw(_("This template requires Moderator approval before publishing."))

	if not doc.course or not doc.chapter:
		frappe.throw(_("Target LMS Course and Course Chapter are required before publishing."))

	from lms_custom.branding import apply_brand_to_markdown

	markdown = apply_brand_to_markdown(
		render_blocks_to_markdown(doc.blocks),
		use_branding=_draft_uses_central_branding(doc),
	)
	quiz_id = next((b.quiz for b in doc.blocks if b.block_type == "Quiz Link" and b.quiz), None)

	if doc.target_lesson and frappe.db.exists("Course Lesson", doc.target_lesson):
		lesson = frappe.get_doc("Course Lesson", doc.target_lesson)
		lesson.title = doc.title
		lesson.body = markdown
		if quiz_id:
			lesson.quiz_id = quiz_id
		lesson.save(ignore_permissions=True)
	else:
		lesson = frappe.get_doc({
			"doctype": "Course Lesson",
			"title": doc.title,
			"course": doc.course,
			"chapter": doc.chapter,
			"body": markdown,
			"quiz_id": quiz_id or "",
		})
		lesson.insert(ignore_permissions=True)
		doc.target_lesson = lesson.name

	doc.status = "Published"
	doc.save(ignore_permissions=True)
	return {"draft": doc.name, "lesson": lesson.name, "status": doc.status}
