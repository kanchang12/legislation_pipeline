"""
Legislation Pipeline — Flask App
Three-agent pipeline: Extract → Render → Validate
"""

import json
import time
from dataclasses import asdict
from flask import Flask, render_template, request, redirect, url_for, Response

from agents.agent1_extractor import Agent1Extractor
from agents.agent2_renderer import Agent2Renderer
from agents.agent3_validator import Agent3Validator

app = Flask(__name__)

EXAMPLE_URL = 'https://www.legislation.gov.uk/ukpga/2024/15'


@app.route('/')
def index():
    return render_template('index.html', example_url=EXAMPLE_URL)


@app.route('/run', methods=['POST'])
def run():
    url = request.form.get('url', '').strip()
    if not url:
        return redirect(url_for('index'))

    t_start = time.time()

    # Agent 1 — Extract
    a1 = Agent1Extractor()
    data = a1.run(url)

    # Agent 2 — Render HTML
    a2 = Agent2Renderer()
    html_output, a2_log = a2.run(data)

    # Agent 3 — Validate
    a3 = Agent3Validator()
    report, a3_log = a3.run(data)

    total_ms = int((time.time() - t_start) * 1000)

    return render_template(
        'result.html',
        url=url,
        data=data,
        html_output=html_output,
        report=report,
        a1_log=data.log,
        a1_errors=data.errors,
        a1_warnings=data.warnings,
        a2_log=a2_log,
        a3_log=a3_log,
        total_ms=total_ms,
    )


@app.route('/output')
def raw_output():
    """Return raw HTML output for a URL (query param: url)."""
    url = request.args.get('url', '').strip()
    if not url:
        return 'Missing url parameter', 400
    data = Agent1Extractor().run(url)
    html_output, _ = Agent2Renderer().run(data)
    return Response(html_output, mimetype='text/html')


@app.route('/json')
def json_output():
    """Return extracted data as JSON (query param: url)."""
    url = request.args.get('url', '').strip()
    if not url:
        return 'Missing url parameter', 400
    data = Agent1Extractor().run(url)
    try:
        payload = asdict(data)
    except Exception:
        payload = {'error': 'Serialisation failed'}
    return app.response_class(
        json.dumps(payload, indent=2, default=str),
        mimetype='application/json'
    )


if __name__ == '__main__':
    app.run(debug=True, port=5000)
