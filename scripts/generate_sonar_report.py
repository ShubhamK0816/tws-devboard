
import os
import json
import html
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

SONAR_URL = os.environ.get(
    "SONAR_HOST_URL", "http://13.204.50.141:9000"
).rstrip("/")

SONAR_TOKEN = os.environ["SONAR_TOKEN"]
PROJECT_KEY = os.environ.get("SONAR_PROJECT_KEY", "tws-devboard")

DASHBOARD_URL = (
    f"{SONAR_URL}/dashboard?id={PROJECT_KEY}"
)

METRICS = [
    "bugs",
    "vulnerabilities",
    "code_smells",
    "coverage",
    "duplicated_lines_density",
    "ncloc",
    "reliability_rating",
    "security_rating",
    "sqale_rating"
]


def sonar_api(endpoint, params=None):
    query = urlencode(params or {})
    url = f"{SONAR_URL}/api/{endpoint}"

    if query:
        url += f"?{query}"

    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {SONAR_TOKEN}",
            "Accept": "application/json"
        }
    )

    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    except (HTTPError, URLError) as error:
        raise RuntimeError(
            f"SonarQube API request failed: {error}"
        )


def get_metrics():
    response = sonar_api(
        "measures/component",
        {
            "component": PROJECT_KEY,
            "metricKeys": ",".join(METRICS)
        }
    )

    return {
        item["metric"]: item.get("value", "-")
        for item in response["component"].get("measures", [])
    }


def get_quality_gate():
    response = sonar_api(
        "qualitygates/project_status",
        {"projectKey": PROJECT_KEY}
    )

    return response.get(
        "projectStatus", {}
    )


def get_issues():
    response = sonar_api(
        "issues/search",
        {
            "componentKeys": PROJECT_KEY,
            "resolved": "false",
            "ps": 100,
            "p": 1
        }
    )

    return response.get("issues", []), response.get("total", 0)


def create_report():
    os.makedirs("reports", exist_ok=True)

    metrics = get_metrics()
    quality_gate = get_quality_gate()
    issues, total_issues = get_issues()

    metric_names = {
        "bugs": "Bugs",
        "vulnerabilities": "Vulnerabilities",
        "code_smells": "Code Smells",
        "coverage": "Code Coverage",
        "duplicated_lines_density": "Duplicated Lines (%)",
        "ncloc": "Lines of Code",
        "reliability_rating": "Reliability Rating",
        "security_rating": "Security Rating",
        "sqale_rating": "Maintainability Rating"
    }

    metric_rows = ""

    for key, name in metric_names.items():
        value = metrics.get(key, "-")

        metric_rows += f"""
        <tr>
            <td>{html.escape(name)}</td>
            <td>{html.escape(str(value))}</td>
        </tr>
        """

    issue_rows = ""

    for issue in issues:
        component = issue.get("component", "")
        file_name = component.split(":", 1)[-1]

        issue_rows += f"""
        <tr>
            <td>{html.escape(issue.get("severity", "-"))}</td>
            <td>{html.escape(issue.get("type", "-"))}</td>
            <td>{html.escape(file_name)}</td>
            <td>{html.escape(str(issue.get("line", "-")))}</td>
            <td>{html.escape(issue.get("message", "-"))}</td>
        </tr>
        """

    if not issue_rows:
        issue_rows = """
        <tr>
            <td colspan="5">No unresolved issues found.</td>
        </tr>
        """

    gate_status = quality_gate.get("status", "UNKNOWN")

    gate_color = (
        "#198754" if gate_status == "OK" else "#dc3545"
    )

    generated_at = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S UTC")

    html_report = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>SonarQube Analysis Report</title>

        <style>
            body {{
                font-family: Arial, sans-serif;
                margin: 35px;
                background: #f5f6fa;
                color: #333;
            }}

            h1, h2 {{
                color: #263238;
            }}

            .card {{
                background: white;
                padding: 20px;
                margin-bottom: 25px;
                border-radius: 8px;
            }}

            .status {{
                color: white;
                background: {gate_color};
                padding: 10px 18px;
                border-radius: 5px;
                display: inline-block;
                font-weight: bold;
            }}

            table {{
                width: 100%;
                border-collapse: collapse;
                background: white;
            }}

            th, td {{
                padding: 12px;
                border: 1px solid #ddd;
                text-align: left;
            }}

            th {{
                background: #263238;
                color: white;
            }}

            tr:nth-child(even) {{
                background: #f2f2f2;
            }}

            a {{
                color: #0877cc;
            }}
        </style>
    </head>

    <body>

        <h1>SonarQube Analysis Report</h1>

        <div class="card">
            <h2>Project Information</h2>

            <p><b>Project:</b>
                {html.escape(PROJECT_KEY)}</p>

            <p><b>Generated:</b>
                {generated_at}</p>

            <p><b>Dashboard:</b>
                <a href="{html.escape(DASHBOARD_URL, quote=True)}">
                    View SonarQube Dashboard
                </a>
            </p>

            <p><b>Quality Gate:</b>
                <span class="status">
                    {html.escape(gate_status)}
                </span>
            </p>
        </div>

        <div class="card">
            <h2>Code Quality Metrics</h2>

            <table>
                <tr>
                    <th>Metric</th>
                    <th>Value</th>
                </tr>

                {metric_rows}
            </table>
        </div>

        <div class="card">
            <h2>Unresolved Issues</h2>

            <p>
                Total unresolved issues: {total_issues}
                (showing up to 100)
            </p>

            <table>
                <tr>
                    <th>Severity</th>
                    <th>Type</th>
                    <th>File</th>
                    <th>Line</th>
                    <th>Message</th>
                </tr>

                {issue_rows}
            </table>
        </div>

    </body>
    </html>
    """

    report_path = "reports/sonarqube-report.html"

    with open(report_path, "w", encoding="utf-8") as file:
        file.write(html_report)

    print(f"SonarQube HTML report generated: {report_path}")


if __name__ == "__main__":
    create_report()
