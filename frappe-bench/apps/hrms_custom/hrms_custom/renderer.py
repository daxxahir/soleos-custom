import os
import frappe
from frappe.website.page_renderers.template_page import TemplatePage
from werkzeug.wrappers import Response


# Register custom portal route slugs hosted under /hrms_custom/<slug> here.
# Any /hrms/<slug> or /<slug> matching an entry redirects to /hrms_custom/<slug>.
HRMS_CUSTOM_ROUTES: set[str] = set()

# Explicit route redirects between Frappe HR (/hrms/*) and custom routes (/hrms_custom/* or /app/*).
REDIRECT_ALIASES: dict[str, str] = {}


def _asset_version(rel_path: str) -> str:
	"""Return the asset file mtime as a cache-busting query string."""
	try:
		full_path = frappe.get_app_path("hrms_custom", "public", *rel_path.split("/"))
		return str(int(os.path.getmtime(full_path)))
	except OSError:
		return "1"


def _build_bridge_script() -> str:
	import json

	routes_json = json.dumps(sorted(HRMS_CUSTOM_ROUTES))
	aliases_json = json.dumps(REDIRECT_ALIASES)
	return f"""
<script id="hrms-custom-router-bridge">
(function () {{
  var ROUTES = {routes_json};
  var ALIASES = {aliases_json};

  function matchCustomRoute(url) {{
    if (!url) return null;
    try {{
      var u = new URL(url, window.location.origin);
      var p = u.pathname.replace(/^\\/+|\\/+$/g, "");
      if (ALIASES[p]) return ALIASES[p];
      for (var i = 0; i < ROUTES.length; i++) {{
        var r = ROUTES[i];
        if (p === r || p === "hrms/" + r || p === "hrms-custom/" + r || p === "hrms_custom/" + r) {{
          return "/hrms_custom/" + r;
        }}
      }}
      if (p === "hrms_custom" || p === "hrms-custom") {{
        return "/hrms";
      }}
      if (p.indexOf("hrms_custom/") === 0 || p.indexOf("hrms-custom/") === 0) {{
        var sub = p.split("/").slice(1).join("/");
        if (ROUTES.indexOf(sub) === -1) {{
          return "/hrms/" + sub;
        }}
      }}
    }} catch (e) {{}}
    return null;
  }}

  function checkAndRedirect(url) {{
    var target = matchCustomRoute(url || window.location.href);
    if (target && window.location.pathname !== target) {{
      window.location.assign(target);
      return true;
    }}
    return false;
  }}

  checkAndRedirect();

  var origPush = history.pushState;
  history.pushState = function (state, title, url) {{
    if (url && checkAndRedirect(url)) return;
    return origPush.apply(history, arguments);
  }};

  var origReplace = history.replaceState;
  history.replaceState = function (state, title, url) {{
    if (url && checkAndRedirect(url)) return;
    return origReplace.apply(history, arguments);
  }};

  window.addEventListener("popstate", function () {{
    checkAndRedirect();
  }});

  document.addEventListener("click", function (ev) {{
    var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a) return;
    var target = matchCustomRoute(a.getAttribute("href"));
    if (target && window.location.pathname !== target) {{
      ev.preventDefault();
      ev.stopPropagation();
      window.location.assign(target);
    }}
  }}, true);
}})();
</script>
"""


class HRMSCustomPageRenderer(TemplatePage):
	"""Injects hrms_custom assets into Frappe HRMS SPA (/hrms, /hr) and handles route redirection."""

	def _resolve_redirect(self, clean: str) -> str | None:
		if clean in REDIRECT_ALIASES:
			return REDIRECT_ALIASES[clean]
		if clean in HRMS_CUSTOM_ROUTES:
			return f"/hrms_custom/{clean}"
		if clean in ("hrms_custom", "hrms-custom"):
			return "/hrms"
		for prefix in ("hrms_custom/", "hrms-custom/"):
			if clean.startswith(prefix):
				sub = clean[len(prefix):]
				if sub and sub not in HRMS_CUSTOM_ROUTES:
					return f"/hrms/{sub}"
		if clean.startswith("hrms/"):
			sub = clean[len("hrms/"):]
			if sub in HRMS_CUSTOM_ROUTES:
				return f"/hrms_custom/{sub}"
		return None

	def can_render(self):
		clean = (self.path or "").strip("/")
		if self._resolve_redirect(clean):
			return True
		if clean in ("hrms", "roster"):
			return super().can_render()
		return False

	def render(self):
		clean = (self.path or "").strip("/")
		target = self._resolve_redirect(clean)
		if target:
			return Response("", status=302, headers={"Location": target})

		if frappe.local.request and frappe.local.request.path:
			req_clean = frappe.local.request.path.strip("/")
			req_target = self._resolve_redirect(req_clean)
			if req_target:
				return Response("", status=302, headers={"Location": req_target})

		html = self.get_html()
		html = self.add_csrf_token(html)

		css_v = _asset_version("css/hrms_custom.css")
		js_v = _asset_version("js/hrms_custom.js")
		bridge = _build_bridge_script()
		injections = f"""
		<!-- HRMS Custom Extensions -->
		<link rel="stylesheet" href="/assets/hrms_custom/css/hrms_custom.css?v={css_v}">
		<script defer src="/assets/hrms_custom/js/hrms_custom.js?v={js_v}"></script>
		{bridge}
		</body>
		"""
		if "</body>" in html:
			html = html.replace("</body>", injections)
		else:
			html += injections

		return self.build_response(html)
