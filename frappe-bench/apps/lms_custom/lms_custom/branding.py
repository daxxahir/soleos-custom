import html
import frappe


@frappe.whitelist()
def get_brand_settings() -> dict:
	"""Return centralized Soleos Brand Settings with safe fallbacks."""
	if not frappe.db.exists("DocType", "Soleos Brand Settings"):
		return {}
	bs = frappe.get_single("Soleos Brand Settings")
	logo = bs.company_logo or frappe.db.get_single_value("Website Settings", "app_logo") or ""
	return {
		"brand_name": bs.brand_name or "Soleos Energy",
		"company_logo": logo,
		"approved_header_banner": bs.approved_header_banner or "",
		"apply_to_templates_by_default": int(bs.apply_to_templates_by_default or 0),
		"primary_color": bs.primary_color or "#0F4C81",
		"secondary_color": bs.secondary_color or "#F59E0B",
		"accent_color": bs.accent_color or "#10B981",
		"font_family": bs.font_family or "Inter, system-ui, sans-serif",
		"approved_footer_text": bs.approved_footer_text or "",
		"approved_footer_html": bs.approved_footer_html or "",
		"custom_template_css": bs.custom_template_css or "",
	}


def apply_brand_to_preview_html(inner_html: str, use_branding: bool = True) -> str:
	"""Wrap template preview HTML with centralized Soleos branding header, styles, and footer."""
	if not use_branding:
		return inner_html

	b = get_brand_settings()
	if not b:
		return inner_html

	primary = html.escape(b["primary_color"])
	secondary = html.escape(b["secondary_color"])
	accent = html.escape(b["accent_color"])
	font = html.escape(b["font_family"])
	brand_name = html.escape(b["brand_name"])
	logo_html = (
		f'<img src="{html.escape(b["company_logo"])}" alt="{brand_name}" style="height:28px; width:auto; object-fit:contain;" />'
		if b["company_logo"]
		else ""
	)
	footer_content = b["approved_footer_html"] or html.escape(b["approved_footer_text"])
	extra_css = b["custom_template_css"] or ""

	return (
		f'<div class="soleos-branded-lesson" style="--soleos-primary:{primary}; --soleos-secondary:{secondary}; '
		f'--soleos-accent:{accent}; font-family:{font}; border:1px solid #e2e8f0; border-radius:10px; overflow:hidden;">'
		f'<style>.soleos-branded-lesson h4{{color:{primary};}} {extra_css}</style>'
		f'<div style="background:{primary}; color:#fff; padding:10px 14px; display:flex; align-items:center; gap:10px; border-bottom:3px solid {secondary};">'
		f'{logo_html}<strong style="font-size:14px;">{brand_name}</strong>'
		f'</div>'
		f'<div style="padding:14px;">{inner_html}</div>'
		f'<div style="background:#f8fafc; color:#475569; font-size:12px; padding:8px 14px; border-top:1px solid #e2e8f0;">{footer_content}</div>'
		f'</div>'
	)


def apply_brand_to_markdown(markdown: str, use_branding: bool = True) -> str:
	"""Apply centralized approved brand header/footer elements to published Course Lesson Markdown."""
	if not use_branding:
		return markdown

	b = get_brand_settings()
	if not b:
		return markdown

	parts = []
	if b["company_logo"]:
		parts.append(f"![{b['brand_name']}]({b['company_logo']})")
	parts.append(markdown)
	if b["approved_footer_text"]:
		parts.append(f"---\n\n*{b['approved_footer_text']}*")
	return "\n\n".join(p for p in parts if p)
