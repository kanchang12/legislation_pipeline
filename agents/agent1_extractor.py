"""
Agent 1: Extractor
Fetches legislation XML from legislation.gov.uk and extracts all structured fields.
Pure extraction only — no inference, no enrichment.
"""

import requests
import time
from lxml import etree
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlparse
import re

NS = {
    'ukm': 'http://www.legislation.gov.uk/namespaces/metadata',
    'dc':  'http://purl.org/dc/elements/1.1/',
    'dct': 'http://purl.org/dc/terms/',
    'atom':'http://www.w3.org/2005/Atom',
    'leg': 'http://www.legislation.gov.uk/namespaces/legislation',
}

LEG_TYPE_LABELS = {
    'UnitedKingdomPublicGeneralAct': 'UK Public General Act (ukpga)',
    'UnitedKingdomStatutoryInstrument': 'UK Statutory Instrument (uksi)',
    'ScottishAct': 'Scottish Act (asp)',
    'WelshNationalAssemblyMeasure': 'Welsh National Assembly Measure (mwa)',
    'NorthernIrelandAct': 'Northern Ireland Act (nia)',
    'UnitedKingdomPrivateOrPersonalAct': 'UK Private or Personal Act (ukppa)',
    'UnitedKingdomChurchMeasure': 'Church Measure (ukcm)',
}


@dataclass
class LegislationData:
    source_url: str = ''
    xml_url: str = ''

    # Core metadata
    title: Optional[str] = None
    leg_type: Optional[str] = None
    leg_type_display: Optional[str] = None
    year: Optional[str] = None
    number: Optional[str] = None
    status: Optional[str] = None
    isbn: Optional[str] = None
    enactment_date: Optional[str] = None
    last_modified: Optional[str] = None
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    extent: Optional[str] = None
    provisions: Optional[str] = None
    publisher: Optional[str] = None
    description: Optional[str] = None
    subjects: list = field(default_factory=list)

    # Identifiers
    document_uri: Optional[str] = None
    id_uri: Optional[str] = None

    # Formats and links
    formats: dict = field(default_factory=dict)
    structure_links: dict = field(default_factory=dict)

    # Versions
    versions: list = field(default_factory=list)

    # Unapplied effects
    unapplied_effects: list = field(default_factory=list)

    # Pipeline state
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    log: list = field(default_factory=list)
    fetch_duration_ms: Optional[int] = None
    parse_duration_ms: Optional[int] = None


class Agent1Extractor:

    def run(self, url: str) -> LegislationData:
        data = LegislationData(source_url=url)
        data.log.append(f"Starting extraction for: {url}")

        try:
            base_url, xml_url = self._normalise_url(url)
        except ValueError as e:
            data.errors.append(str(e))
            return data

        data.document_uri = base_url
        data.xml_url = xml_url
        data.log.append(f"Resolved XML endpoint: {xml_url}")

        xml_bytes = self._fetch(xml_url, data)
        if xml_bytes is None:
            return data

        root = self._parse_xml(xml_bytes, data)
        if root is None:
            return data

        self._extract_all(root, data)
        self._build_derived_links(data)

        data.log.append(
            f"Extraction complete — "
            f"{sum(1 for v in vars(data).values() if v and v not in [[], {}, data.log, data.errors, data.warnings])} "
            f"fields populated, {len(data.errors)} errors, {len(data.warnings)} warnings"
        )
        return data

    # ── URL handling ────────────────────────────────────────────────────────

    def _normalise_url(self, url: str) -> tuple[str, str]:
        url = url.strip().rstrip('/')
        for suffix in ['/data.xml', '/data.html', '/data.json', '/data.rdf', '/data.akn', '/data.csv']:
            if url.endswith(suffix):
                url = url[:-len(suffix)]
                break
        parsed = urlparse(url)
        if 'legislation.gov.uk' not in parsed.netloc:
            raise ValueError(f"Not a legislation.gov.uk URL: {url}")
        return url, url + '/data.xml'

    # ── Fetch ────────────────────────────────────────────────────────────────

    def _fetch(self, xml_url: str, data: LegislationData) -> Optional[bytes]:
        data.log.append("Fetching XML...")
        t0 = time.time()
        try:
            r = requests.get(xml_url, timeout=30, headers={
                'Accept': 'application/xml, text/xml',
                'User-Agent': 'LegislationPipeline/1.0 (take-home test)',
            })
            r.raise_for_status()
            elapsed = int((time.time() - t0) * 1000)
            data.fetch_duration_ms = elapsed
            data.log.append(f"Fetched {len(r.content):,} bytes in {elapsed}ms (HTTP {r.status_code})")
            return r.content
        except requests.HTTPError as e:
            data.errors.append(f"HTTP error: {e}")
        except requests.ConnectionError as e:
            data.errors.append(f"Connection error: {e}")
        except requests.Timeout:
            data.errors.append("Request timed out after 30s")
        return None

    # ── Parse ────────────────────────────────────────────────────────────────

    def _parse_xml(self, xml_bytes: bytes, data: LegislationData) -> Optional[etree._Element]:
        data.log.append("Parsing XML...")
        t0 = time.time()
        try:
            root = etree.fromstring(xml_bytes)
            elapsed = int((time.time() - t0) * 1000)
            data.parse_duration_ms = elapsed
            data.log.append(f"Parsed XML in {elapsed}ms — root tag: {root.tag}")
            return root
        except etree.XMLSyntaxError as e:
            data.errors.append(f"XML syntax error: {e}")
            return None

    # ── Extraction ───────────────────────────────────────────────────────────

    def _extract_all(self, root: etree._Element, data: LegislationData):
        meta = root.find('.//ukm:Metadata', NS)
        if meta is None:
            # Some documents wrap metadata differently
            meta = root
            data.warnings.append("ukm:Metadata not found; searching entire document")

        self._extract_core(meta, data)
        self._extract_dates(meta, data)
        self._extract_identifiers(meta, data)
        self._extract_formats(meta, data)
        self._extract_versions(meta, data)
        self._extract_effects(meta, data)
        self._extract_subjects(meta, data)
        self._extract_extent(meta, data)
        self._extract_provisions(root, meta, data)

    def _t(self, el, path) -> Optional[str]:
        """Find element text, strip whitespace."""
        found = el.find(path, NS)
        return found.text.strip() if found is not None and found.text else None

    def _a(self, el, path, attr) -> Optional[str]:
        """Find element attribute."""
        found = el.find(path, NS)
        return found.get(attr) if found is not None else None

    def _extract_core(self, meta, data: LegislationData):
        data.title = self._t(meta, 'dc:title')
        if data.title:
            data.log.append(f"Title: {data.title}")

        data.publisher = self._t(meta, 'dc:publisher')
        data.description = self._t(meta, 'dc:description')

        doc_class = meta.find('.//ukm:DocumentClassification', NS)
        if doc_class is not None:
            main_type = doc_class.find('.//ukm:DocumentMainType', NS)
            status_el = doc_class.find('.//ukm:DocumentStatus', NS)
            if main_type is not None:
                data.leg_type = main_type.get('Value')
                data.leg_type_display = LEG_TYPE_LABELS.get(data.leg_type, data.leg_type)
            if status_el is not None:
                data.status = status_el.get('Value')

        year_el = meta.find('.//ukm:Year', NS)
        number_el = meta.find('.//ukm:Number', NS)
        isbn_el = meta.find('.//ukm:ISBN', NS)

        if year_el is not None:
            data.year = year_el.get('Value')
        if number_el is not None:
            data.number = number_el.get('Value')
        if isbn_el is not None:
            data.isbn = isbn_el.get('Value')

        data.log.append(f"Type: {data.leg_type_display} | Status: {data.status} | Year: {data.year} | No: {data.number}")

    def _extract_dates(self, meta, data: LegislationData):
        enact = meta.find('.//ukm:EnactmentDate', NS)
        if enact is not None:
            data.enactment_date = enact.get('Date')

        for path in ['dc:modified', 'dct:modified']:
            val = self._t(meta, path)
            if val:
                data.last_modified = val
                break

        valid_el = meta.find('.//dct:valid', NS)
        if valid_el is not None and valid_el.text:
            raw = valid_el.text.strip()
            if '/' in raw:
                parts = raw.split('/')
                data.valid_from = parts[0] or None
                data.valid_to = parts[1] or None
            else:
                data.valid_from = raw

        data.log.append(f"Enacted: {data.enactment_date} | Modified: {data.last_modified} | Valid from: {data.valid_from}")

    def _extract_identifiers(self, meta, data: LegislationData):
        id_el = meta.find('dc:identifier', NS)
        if id_el is not None and id_el.text:
            data.id_uri = id_el.text.strip()
        data.log.append(f"ID URI: {data.id_uri}")

    def _extract_formats(self, meta, data: LegislationData):
        for link in meta.findall('.//atom:link', NS):
            rel = link.get('rel', '')
            href = link.get('href', '')
            title = link.get('title', link.get('type', ''))
            if href:
                data.formats[title or rel] = href

        # Extract PDF from Alternatives
        for alt in meta.findall('.//ukm:Alternative', NS):
            href = alt.get('URI') or alt.get('href', '')
            if href.endswith('.pdf') or 'pdf' in href.lower():
                data.formats['PDF (original)'] = href

        data.log.append(f"Found {len(data.formats)} format/link entries")

    def _extract_versions(self, meta, data: LegislationData):
        import re as _re
        DATE_PAT = _re.compile(r'^\d{4}-\d{2}-\d{2}$')

        for v in meta.findall('.//ukm:Version', NS):
            entry = {'date': v.get('Date'), 'uri': v.get('URI') or v.get('href')}
            link = v.find('atom:link', NS)
            if link is not None:
                entry['uri'] = entry['uri'] or link.get('href')
            if entry['date'] or entry['uri']:
                data.versions.append(entry)

        # Fallback: pull versions from atom:link date-title entries
        if not data.versions:
            enacted_added = False
            for link in meta.findall('.//atom:link', NS):
                title = link.get('title', '')
                rel   = link.get('rel', '')
                href  = link.get('href', '')
                if not href:
                    continue
                if DATE_PAT.match(title):
                    data.versions.append({'date': title, 'uri': href})
                elif (rel == 'enacted' or title == 'enacted') and not enacted_added:
                    data.versions.insert(0, {'date': 'enacted', 'uri': href})
                    enacted_added = True
            dated   = [v for v in data.versions if v['date'] != 'enacted' and v['date']]
            enacted = [v for v in data.versions if v['date'] == 'enacted']
            data.versions = enacted + sorted(dated, key=lambda v: v['date'])

        data.log.append(f"Found {len(data.versions)} versions")

    def _extract_effects(self, meta, data: LegislationData):
        effects_root = meta.find('.//ukm:UnappliedEffects', NS)
        if effects_root is None:
            return

        for effect in effects_root.findall('ukm:UnappliedEffect', NS):
            entry = dict(effect.attrib)
            for child in effect:
                tag = etree.QName(child.tag).localname
                val = child.get('Value') or child.text or ''
                if val:
                    entry[tag] = val.strip()
            data.unapplied_effects.append(entry)

        data.log.append(f"Found {len(data.unapplied_effects)} unapplied effects")

    def _extract_subjects(self, meta, data: LegislationData):
        for subj in meta.findall('dc:subject', NS):
            if subj.text:
                data.subjects.append(subj.text.strip())

    def _extract_extent(self, meta, data: LegislationData):
        # Try multiple known element/attribute combinations
        for path, attr in [
            ('.//ukm:Extent',           'AffectedExtents'),
            ('.//ukm:ExtentInfo/ukm:Extent', 'AffectedExtents'),
            ('.//ukm:Extent',           'Value'),
        ]:
            el = meta.find(path, NS)
            if el is not None:
                data.extent = el.get(attr)
                if data.extent:
                    break

        # Fallback: grab from first unapplied effect (they always carry AffectedExtent)
        if not data.extent:
            first_effect = meta.find('.//ukm:UnappliedEffect', NS)
            if first_effect is not None:
                data.extent = first_effect.get('AffectedExtent')

        data.log.append(f"Extent: {data.extent}")

    def _extract_provisions(self, root, meta, data: LegislationData):
        # Try explicit metadata field first
        prov_el = meta.find('.//ukm:NumberOfProvisions', NS)
        if prov_el is not None:
            data.provisions = prov_el.get('Value') or prov_el.text

        # Fallback: count P1 (numbered sections) in body
        if not data.provisions:
            body = root.find('.//leg:Body', NS)
            if body is not None:
                count = len(body.findall('.//leg:P1', NS))
                if count:
                    data.provisions = str(count)
                    data.warnings.append(f"Provisions count estimated by counting P1 elements ({count})")

    def _build_derived_links(self, data: LegislationData):
        """Build standard format and structure URLs from the base document URI."""
        base = data.document_uri
        if not base:
            return

        # Ensure we're working with the document URI (not id URI)
        doc_base = base.replace('/id/', '/').rstrip('/')

        standard_formats = {
            'XML':  doc_base + '/data.xml',
            'HTML': doc_base + '/data.html',
            'RDF':  doc_base + '/data.rdf',
            'CSV':  doc_base + '/data.csv',
            'AKN':  doc_base + '/data.akn',
        }
        for k, v in standard_formats.items():
            data.formats.setdefault(k, v)

        data.structure_links = {
            'Introduction':     doc_base + '/introduction',
            'Main Body':        doc_base + '/body',
            'Schedules':        doc_base + '/schedules',
            'Table of Contents': doc_base + '/contents',
        }

        # ID URI
        data.id_uri = data.id_uri or doc_base.replace(
            'www.legislation.gov.uk/', 'www.legislation.gov.uk/id/', 1
        )

        data.log.append("Derived standard format and structure links")
