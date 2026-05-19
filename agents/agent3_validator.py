"""
Agent 3: Validator
Confirms extracted data against expected fields.
Checks completeness, consistency, and format validity.
Returns a structured report — pass / warn / fail per field group.
"""

import re
from dataclasses import dataclass, field
from typing import Literal, List, Tuple
from agents.agent1_extractor import LegislationData

Status = Literal['pass', 'warn', 'fail']


@dataclass
class Check:
    name: str
    status: Status
    message: str


@dataclass
class ValidationReport:
    checks: List[Check] = field(default_factory=list)
    log: list = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for c in self.checks if c.status == 'pass')

    @property
    def warned(self) -> int:
        return sum(1 for c in self.checks if c.status == 'warn')

    @property
    def failed(self) -> int:
        return sum(1 for c in self.checks if c.status == 'fail')

    @property
    def overall(self) -> Status:
        if self.failed:
            return 'fail'
        if self.warned:
            return 'warn'
        return 'pass'


DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
URI_RE  = re.compile(r'^https?://')


class Agent3Validator:

    def run(self, data: LegislationData) -> Tuple[ValidationReport, list]:
        report = ValidationReport()
        report.log.append("Starting validation...")

        if data.errors and not data.title:
            c = Check('Pipeline', 'fail', f"Agent 1 returned {len(data.errors)} fatal error(s): {'; '.join(data.errors)}")
            report.checks.append(c)
            return report, report.log

        self._check_core(data, report)
        self._check_dates(data, report)
        self._check_uris(data, report)
        self._check_formats(data, report)
        self._check_versions(data, report)
        self._check_consistency(data, report)

        if data.errors:
            report.checks.append(Check(
                'Pipeline warnings',
                'warn',
                f"{len(data.errors)} non-fatal error(s) during extraction: {'; '.join(data.errors)}"
            ))

        report.log.append(
            f"Validation complete — "
            f"{report.passed} passed, {report.warned} warned, {report.failed} failed"
        )
        return report, report.log

    # ── Check groups ─────────────────────────────────────────────────────────

    def _check_core(self, data: LegislationData, report: ValidationReport):
        self._required(report, 'Title',  data.title)
        self._required(report, 'Type',   data.leg_type)
        self._required(report, 'Year',   data.year)
        self._required(report, 'Number', data.number)
        self._required(report, 'Status', data.status)
        self._optional(report, 'ISBN',   data.isbn)
        self._optional(report, 'Extent', data.extent)
        self._optional(report, 'Provisions', data.provisions)
        self._optional(report, 'Publisher', data.publisher)

    def _check_dates(self, data: LegislationData, report: ValidationReport):
        self._required_date(report, 'Enactment date', data.enactment_date)
        self._optional_date(report, 'Last modified',  data.last_modified)
        self._optional_date(report, 'Valid from',     data.valid_from)

    def _check_uris(self, data: LegislationData, report: ValidationReport):
        self._required_uri(report, 'Document URI', data.document_uri)
        self._optional_uri(report, 'ID URI',       data.id_uri)
        self._optional_uri(report, 'XML URL',      data.xml_url)

    def _check_formats(self, data: LegislationData, report: ValidationReport):
        if not data.formats:
            report.checks.append(Check('Formats', 'fail', 'No format links extracted'))
            return
        for fmt in ['XML', 'HTML', 'RDF']:
            if fmt in data.formats:
                report.checks.append(Check(f'Format:{fmt}', 'pass', data.formats[fmt]))
            else:
                report.checks.append(Check(f'Format:{fmt}', 'warn', f'{fmt} format link not found'))
        report.checks.append(Check(
            'Format count', 'pass',
            f"{len(data.formats)} format/link entries extracted"
        ))

    def _check_versions(self, data: LegislationData, report: ValidationReport):
        if not data.versions:
            report.checks.append(Check('Versions', 'warn', 'No version history extracted'))
        else:
            report.checks.append(Check(
                'Versions', 'pass',
                f"{len(data.versions)} version(s) extracted"
            ))
            missing_uri = [v for v in data.versions if not v.get('uri')]
            if missing_uri:
                report.checks.append(Check(
                    'Version URIs', 'warn',
                    f"{len(missing_uri)} version(s) missing URI"
                ))

    def _check_consistency(self, data: LegislationData, report: ValidationReport):
        """Cross-check fields against each other and the source URL."""
        url = data.source_url or ''

        # Year in URL should match extracted year
        if data.year and data.year not in url:
            report.checks.append(Check(
                'Year consistency', 'warn',
                f"Extracted year '{data.year}' not found in source URL"
            ))
        elif data.year:
            report.checks.append(Check('Year consistency', 'pass', f"Year {data.year} matches URL"))

        # Number in URL should match extracted number
        if data.number and data.number not in url:
            report.checks.append(Check(
                'Number consistency', 'warn',
                f"Extracted number '{data.number}' not found in source URL"
            ))
        elif data.number:
            report.checks.append(Check('Number consistency', 'pass', f"Number {data.number} matches URL"))

        # Enactment year should match year field
        if data.enactment_date and data.year:
            enact_year = data.enactment_date[:4]
            if enact_year != data.year:
                report.checks.append(Check(
                    'Date/year consistency', 'warn',
                    f"Enactment year ({enact_year}) does not match Year field ({data.year})"
                ))
            else:
                report.checks.append(Check('Date/year consistency', 'pass',
                                           f"Enactment year matches Year field ({data.year})"))

    # ── Primitives ───────────────────────────────────────────────────────────

    def _required(self, report: ValidationReport, name: str, val):
        if val:
            report.checks.append(Check(name, 'pass', str(val)))
        else:
            report.checks.append(Check(name, 'fail', f'{name} is missing'))

    def _optional(self, report: ValidationReport, name: str, val):
        if val:
            report.checks.append(Check(name, 'pass', str(val)))
        else:
            report.checks.append(Check(name, 'warn', f'{name} not extracted (optional)'))

    def _required_date(self, report: ValidationReport, name: str, val):
        if not val:
            report.checks.append(Check(name, 'fail', f'{name} is missing'))
        elif not DATE_RE.match(val):
            report.checks.append(Check(name, 'warn', f'{name} has unexpected format: {val}'))
        else:
            report.checks.append(Check(name, 'pass', val))

    def _optional_date(self, report: ValidationReport, name: str, val):
        if not val:
            report.checks.append(Check(name, 'warn', f'{name} not extracted (optional)'))
        elif not DATE_RE.match(val):
            report.checks.append(Check(name, 'warn', f'{name} has unexpected format: {val}'))
        else:
            report.checks.append(Check(name, 'pass', val))

    def _required_uri(self, report: ValidationReport, name: str, val):
        if not val:
            report.checks.append(Check(name, 'fail', f'{name} is missing'))
        elif not URI_RE.match(val):
            report.checks.append(Check(name, 'warn', f'{name} may be malformed: {val}'))
        else:
            report.checks.append(Check(name, 'pass', val))

    def _optional_uri(self, report: ValidationReport, name: str, val):
        if not val:
            report.checks.append(Check(name, 'warn', f'{name} not extracted (optional)'))
        elif not URI_RE.match(val):
            report.checks.append(Check(name, 'warn', f'{name} may be malformed: {val}'))
        else:
            report.checks.append(Check(name, 'pass', val))
