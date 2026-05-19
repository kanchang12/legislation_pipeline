"""
Agent 2: Renderer
Takes structured LegislationData from Agent 1 and renders a clean HTML report.
No data is added or inferred — only what Agent 1 extracted is rendered.
"""

from agents.agent1_extractor import LegislationData
from typing import Tuple
import html


class Agent2Renderer:

    def run(self, data: LegislationData) -> Tuple[str, list]:
        log = []
        log.append("Starting HTML render...")

        if data.errors and not data.title:
            log.append("Agent 1 returned fatal errors — rendering error page")
            output = self._render_error(data)
            return output, log

        output = self._render_full(data)
        log.append(f"Rendered {output.count('<div class=\"card\">')} cards")
        log.append("HTML render complete")
        return output, log

    # ── Full render ──────────────────────────────────────────────────────────

    def _render_full(self, data: LegislationData) -> str:
        title = html.escape(data.title or 'Unknown Legislation')

        sections = []
        sections.append(self._card_core_metadata(data))
        sections.append(self._card_identifiers(data))
        sections.append(self._card_formats(data))
        sections.append(self._card_structure(data))
        if data.versions:
            sections.append(self._card_versions(data))
        if data.subjects:
            sections.append(self._card_subjects(data))
        if data.unapplied_effects:
            sections.append(self._card_effects(data))

        meta_line_parts = []
        if data.leg_type_display:
            meta_line_parts.append(html.escape(data.leg_type_display))
        if data.enactment_date:
            meta_line_parts.append(f"Enacted {html.escape(data.enactment_date)}")
        meta_line = ' &bull; '.join(meta_line_parts)

        cards_html = '\n'.join(sections)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Legislation Summary — {title}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
      margin: 0;
      padding: 40px 48px;
      background: #f7f9fc;
      color: #1a1a1a;
      max-width: 960px;
    }}
    h1 {{ font-size: 30px; margin: 0 0 6px; }}
    h2 {{
      font-size: 15px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #666;
      margin: 0 0 16px;
      border-bottom: 1px solid #e8eaed;
      padding-bottom: 8px;
    }}
    .meta-line {{ color: #555; font-size: 14px; margin-bottom: 32px; }}
    .card {{
      background: #fff;
      padding: 24px 28px;
      margin-bottom: 20px;
      border-radius: 10px;
      border: 1px solid #e8eaed;
    }}
    .grid {{
      display: grid;
      grid-template-columns: 220px 1fr;
      gap: 10px 24px;
      font-size: 14px;
    }}
    .label {{ font-weight: 600; color: #444; }}
    .value {{ color: #1a1a1a; }}
    .value a {{ color: #1a73e8; text-decoration: none; }}
    .value a:hover {{ text-decoration: underline; }}
    .badge {{
      display: inline-block;
      padding: 3px 10px;
      border-radius: 5px;
      background: #e8f0fe;
      color: #1557b0;
      font-size: 12px;
      font-weight: 600;
      text-transform: capitalize;
    }}
    .badge.revised {{ background: #e6f4ea; color: #1e7e34; }}
    .badge.enacted {{ background: #fff8e1; color: #b45309; }}
    .none {{ color: #aaa; font-style: italic; }}
    .effect-block {{
      background: #f9fafb;
      border: 1px solid #e8eaed;
      border-radius: 6px;
      padding: 12px 16px;
      margin-bottom: 10px;
      font-size: 13px;
    }}
    .effect-block:last-child {{ margin-bottom: 0; }}
    .effect-key {{ font-weight: 600; color: #555; min-width: 160px; display: inline-block; }}
  </style>
</head>
<body>

<h1>{title}</h1>
<div class="meta-line">{meta_line}</div>

{cards_html}

</body>
</html>"""

    # ── Cards ────────────────────────────────────────────────────────────────

    def _card_core_metadata(self, data: LegislationData) -> str:
        rows = [
            ('Title',          self._v(data.title)),
            ('Type',           self._v(data.leg_type_display)),
            ('Year',           self._v(data.year)),
            ('Number',         self._v(data.number)),
            ('Status',         self._badge(data.status)),
            ('ISBN',           self._v(data.isbn)),
            ('Enactment Date', self._v(data.enactment_date)),
            ('Last Modified',  self._v(data.last_modified)),
            ('Valid From',     self._v(data.valid_from)),
            ('Valid To',       self._v(data.valid_to)),
            ('Extent',         self._v(data.extent)),
            ('Provisions',     self._v(data.provisions)),
            ('Publisher',      self._v(data.publisher)),
        ]
        if data.description:
            rows.append(('Description', self._v(data.description)))
        return self._card('Core Metadata', rows)

    def _card_identifiers(self, data: LegislationData) -> str:
        rows = []
        if data.id_uri:
            rows.append(('ID URI', self._link(data.id_uri, 'Identifier')))
        if data.document_uri:
            rows.append(('Document URI', self._link(data.document_uri, 'View Act')))
        if data.xml_url:
            rows.append(('XML Data', self._link(data.xml_url, 'data.xml')))

        # Extract PDF from formats
        for k, v in data.formats.items():
            if 'pdf' in k.lower() or (isinstance(v, str) and v.endswith('.pdf')):
                rows.append(('Original PDF', self._link(v, 'Download PDF')))
                break

        return self._card('Identifiers & URIs', rows)

    def _card_formats(self, data: LegislationData) -> str:
        PRIORITY = ['XML', 'HTML', 'RDF', 'CSV', 'AKN']
        rows = []
        seen = set()
        for fmt in PRIORITY:
            if fmt in data.formats:
                href = data.formats[fmt]
                rows.append((fmt, self._link(href, f'data.{fmt.lower()}')))
                seen.add(fmt)
        # Any remaining formats not in priority list
        for k, v in data.formats.items():
            if k not in seen and 'pdf' not in k.lower():
                rows.append((html.escape(str(k)), self._link(v, html.escape(str(v)[:60]))))
        return self._card('Available Formats', rows)

    def _card_structure(self, data: LegislationData) -> str:
        rows = []
        for label, href in data.structure_links.items():
            rows.append((label, self._link(href, 'View')))
        if not rows:
            rows = [('', '<span class="none">No structure links available</span>')]
        return self._card('Structure', rows)

    def _card_versions(self, data: LegislationData) -> str:
        rows = [('Total Versions', f'<span class="value">{len(data.versions)}</span>')]
        for v in data.versions:
            date = v.get('date') or '—'
            uri = v.get('uri') or ''
            label = 'Enacted' if 'enacted' in uri else html.escape(date)
            rows.append((label, self._link(uri, 'View') if uri else self._v(None)))
        return self._card('Versions', rows)

    def _card_subjects(self, data: LegislationData) -> str:
        rows = [(f'Subject {i+1}', self._v(s)) for i, s in enumerate(data.subjects)]
        return self._card('Subjects', rows)

    def _card_effects(self, data: LegislationData) -> str:
        blocks = []
        for effect in data.unapplied_effects[:5]:  # cap at 5 for readability
            lines = []
            for k, v in effect.items():
                if v:
                    lines.append(
                        f'<span class="effect-key">{html.escape(str(k))}</span>'
                        f'{html.escape(str(v))}'
                    )
            blocks.append(f'<div class="effect-block">' + '<br>'.join(lines) + '</div>')

        if len(data.unapplied_effects) > 5:
            blocks.append(f'<p style="font-size:13px;color:#666;">'
                          f'... and {len(data.unapplied_effects) - 5} more</p>')

        content = '\n'.join(blocks)
        return f'''<div class="card">
  <h2>Unapplied Effects ({len(data.unapplied_effects)} total)</h2>
  {content}
</div>'''

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _card(self, heading: str, rows: list) -> str:
        grid_rows = ''
        for label, value in rows:
            grid_rows += f'''    <div class="label">{html.escape(label)}</div>
    <div class="value">{value}</div>\n'''
        return f'''<div class="card">
  <h2>{html.escape(heading)}</h2>
  <div class="grid">
{grid_rows}  </div>
</div>'''

    def _v(self, val) -> str:
        if val is None or val == '':
            return '<span class="none">—</span>'
        return html.escape(str(val))

    def _link(self, href: str, label: str) -> str:
        if not href:
            return '<span class="none">—</span>'
        return f'<a href="{html.escape(href)}" target="_blank">{html.escape(label)}</a>'

    def _badge(self, val: str) -> str:
        if not val:
            return '<span class="none">—</span>'
        css_class = val.lower() if val.lower() in ['revised', 'enacted'] else ''
        return f'<span class="badge {css_class}">{html.escape(val)}</span>'

    def _render_error(self, data: LegislationData) -> str:
        errors = '<br>'.join(html.escape(e) for e in data.errors)
        return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Extraction Error</title></head>
<body style="font-family:sans-serif;padding:40px;">
<h1>Extraction Failed</h1>
<p style="color:#c0392b;">{errors}</p>
<p><a href="/">Try again</a></p>
</body>
</html>"""
