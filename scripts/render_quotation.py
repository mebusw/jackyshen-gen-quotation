#!/usr/bin/env python3
"""Render quotation JSON to HTML, then optionally to PDF via Playwright."""
import json
import sys
import os
import base64
from pathlib import Path
from jinja2 import Environment

def load_env_file(path):
    """Load a simple KEY=VALUE env file. Missing file -> empty dict."""
    env = {}
    path = Path(path)
    if not path.exists():
        return env
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        env[key.strip()] = value
    return env


def apply_env(data, env):
    """Company identity and bank details come from .env, not from the JSON."""
    if not env:
        return data
    company = data.setdefault("company", {})
    signature = data.setdefault("signature", {})
    mapping = [
        (company, "company_name", "QUOTATION_COMPANY_NAME"),
        (company, "address", "QUOTATION_COMPANY_ADDRESS"),
        (company, "tel", "QUOTATION_COMPANY_TEL"),
        (company, "email", "QUOTATION_COMPANY_EMAIL"),
        (company, "slogan", "QUOTATION_COMPANY_SLOGAN"),
        (signature, "account_name", "QUOTATION_ACCOUNT_NAME"),
        (signature, "bank_name", "QUOTATION_BANK_NAME"),
        (signature, "account_number", "QUOTATION_ACCOUNT_NUMBER"),
    ]
    for target, field, env_key in mapping:
        if env.get(env_key):
            target[field] = env[env_key]
    return data


def get_base64_image(path):
    """Convert local image to base64 for embedding in HTML."""
    if not path:
        return None
    full_path = Path(path)
    if not full_path.exists():
        # Try skill directory if path is relative
        if not full_path.is_absolute():
            skill_dir = Path(__file__).parent.parent
            full_path = skill_dir / path
        if not full_path.exists():
            print(f"[WARNING] Logo not found: {full_path}", file=sys.stderr)
            return None
    with open(full_path, "rb") as f:
        data = f.read()
    ext = full_path.suffix.lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "svg": "image/svg+xml"}.get(ext, "image/png")
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"

def render_html(data, template_path):
    """Render JSON data to HTML using Jinja2 template."""
    env = Environment()
    with open(template_path) as f:
        template = env.from_string(f.read())

    # Process logo - convert to base64 if local file
    if data.get("branding", {}).get("logo_path"):
        logo_b64 = get_base64_image(data["branding"]["logo_path"])
        if logo_b64:
            data["branding"]["logo_path"] = logo_b64

    return template.render(**data)

def render_to_pdf(html_path, pdf_path):
    """Convert HTML to PDF using Playwright."""
    from playwright.sync_api import sync_playwright

    abs_html = str(Path(html_path).resolve())
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{abs_html}", wait_until="networkidle")
        page.pdf(
            path=pdf_path,
            format="A4",
            margin={"top": "12mm", "right": "40mm", "bottom": "12mm", "left": "40mm"},
            print_background=True
        )
        browser.close()

def main():
    if len(sys.argv) < 3:
        print("Usage: python render_quotation.py <json_file> <template_file> [pdf_output]")
        sys.exit(1)

    json_file = sys.argv[1]
    template_file = sys.argv[2]
    pdf_output = sys.argv[3] if len(sys.argv) > 3 else None

    with open(json_file) as f:
        data = json.load(f)

    skill_dir = Path(__file__).parent.parent
    env = load_env_file(skill_dir / ".env")
    if env:
        apply_env(data, env)
        print(f"Loaded company/bank identity from {skill_dir / '.env'}")
    else:
        print(f"[WARNING] No .env found at {skill_dir / '.env'}; "
              "company and bank details come from the JSON only.", file=sys.stderr)

    html = render_html(data, template_file)

    template_dir = Path(template_file).parent
    # Use pdf_output directory for HTML if pdf_output is specified, otherwise use template dir
    if pdf_output:
        html_output = Path(pdf_output).with_suffix(".html")
    else:
        html_output = template_dir.parent / "output/quotation_output.html"
    with open(html_output, "w") as f:
        f.write(html)
    print(f"HTML written to: {html_output}")

    if pdf_output:
        render_to_pdf(str(html_output), pdf_output)
        print(f"PDF written to: {pdf_output}")

if __name__ == "__main__":
    main()