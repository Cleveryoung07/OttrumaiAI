import re
from pathlib import PurePosixPath


RULES = [
    {
        "id": "SEC001",
        "severity": "critical",
        "title": "Possible hardcoded credential",
        "pattern": re.compile(
            r"""(?i)\b(?:password|passwd|api[_-]?key|secret|token)\b\s*[:=]\s*["'][^"']{4,}["']"""
        ),
        "explanation": "A credential-like value appears to be embedded directly in source or configuration. Move secrets to a protected secret store or environment variable.",
        "recommendation": "Replace the literal with a secret supplied securely at runtime."
    },
    {
        "id": "SEC002",
        "severity": "high",
        "title": "TLS certificate verification disabled",
        "pattern": re.compile(r"""(?i)\bverify\s*=\s*False\b"""),
        "explanation": "TLS certificate verification appears to be disabled, which can expose connections to interception.",
        "recommendation": "Enable certificate verification and configure the appropriate CA bundle."
    },
    {
        "id": "SEC003",
        "severity": "high",
        "title": "Wildcard CORS origin",
        "pattern": re.compile(r"""(?i)(?:allow_origins\s*=\s*\[\s*["']\*["']|Access-Control-Allow-Origin\s*[:=]\s*["']\*["'])"""),
        "explanation": "The configuration appears to allow requests from every origin.",
        "recommendation": "Restrict allowed origins to the frontend domains that require access."
    },
    {
        "id": "SEC004",
        "severity": "high",
        "title": "Dynamic code execution",
        "pattern": re.compile(r"""\b(?:eval|exec)\s*\("""),
        "explanation": "Dynamic code execution can execute untrusted input if values reach this call.",
        "recommendation": "Avoid dynamic execution or strictly constrain and validate its input."
    },
    {
        "id": "MQTT001",
        "severity": "medium",
        "title": "Unencrypted MQTT transport configured",
        "pattern": re.compile(r"""(?i)(?:port\s*[:=]\s*1883\b|mqtt://)"""),
        "explanation": "The standard non-TLS MQTT port or mqtt:// scheme appears in this file. Traffic may be unencrypted.",
        "recommendation": "For deployments crossing untrusted networks, use MQTT over TLS and authenticate clients."
    },
    {
        "id": "FW001",
        "severity": "medium",
        "title": "Long blocking firmware delay",
        "pattern": re.compile(r"""\bdelay\s*\(\s*(\d{4,})\s*\)"""),
        "explanation": "A long blocking delay may prevent timely sensor sampling, communication handling, or watchdog servicing.",
        "recommendation": "Consider a non-blocking timer/state-machine approach and verify watchdog requirements."
    },
    {
        "id": "PY001",
        "severity": "high",
        "title": "Unsafe YAML loading",
        "pattern": re.compile(r"""\byaml\.load\s*\("""),
        "explanation": "yaml.load may construct arbitrary Python objects depending on the loader and input trust.",
        "recommendation": "Use yaml.safe_load for untrusted or externally supplied YAML."
    }
]


def _is_comment_or_blank(line: str, suffix: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if suffix in {".py", ".yaml", ".yml", ".toml", ".sh"}:
        return stripped.startswith("#")
    if suffix in {".c", ".h", ".cpp", ".hpp", ".js", ".ts", ".json"}:
        return stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*")
    return False


def analyze_source_files(source_files: list[dict]) -> dict:
    """Run deterministic heuristic checks over caller-supplied source text."""
    findings = []
    seen = set()

    for source in source_files:
        raw_path = source.get("path", "")
        path = PurePosixPath(raw_path)
        if path.is_absolute() or ".." in path.parts or not raw_path.strip():
            findings.append({
                "rule_id": "INPUT001",
                "severity": "medium",
                "title": "Unsafe or invalid source path",
                "file_path": raw_path,
                "line": 1,
                "evidence": raw_path[:160],
                "explanation": "The supplied path is absolute, empty, or traverses parent directories.",
                "recommendation": "Supply a repository-relative path without '..' segments.",
                "classification": "static_analysis_finding"
            })
            continue

        content = source.get("content", "")
        suffix = path.suffix.lower()
        for line_number, line in enumerate(content.splitlines(), start=1):
            if _is_comment_or_blank(line, suffix):
                continue
            for rule in RULES:
                match = rule["pattern"].search(line)
                if not match:
                    continue
                key = (rule["id"], raw_path, line_number)
                if key in seen:
                    continue
                seen.add(key)
                safe_evidence = line.strip()[:240]
                if rule["id"] == "SEC001":
                    safe_evidence = re.sub(
                        r"""(?i)(\\b(?:password|passwd|api[_-]?key|secret|token)\\b\\s*[:=]\\s*["\'])[^"\']+(["\'])""",
                        r"\\1[REDACTED]\\2",
                        safe_evidence
                    )
                findings.append({
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "title": rule["title"],
                    "file_path": raw_path,
                    "line": line_number,
                    "evidence": safe_evidence,
                    "explanation": rule["explanation"],
                    "recommendation": rule["recommendation"],
                    "classification": "static_analysis_finding"
                })

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda item: (
        order.get(item["severity"], 9),
        item["file_path"],
        item["line"],
        item["rule_id"]
    ))
    return {
        "status": "findings_detected" if findings else "no_findings_detected",
        "files_analyzed": len(source_files),
        "finding_count": len(findings),
        "findings": findings,
        "limitations": [
            "These are pattern-based static-analysis indicators, not proof of an exploitable vulnerability or runtime defect.",
            "The analyzer does not build an abstract syntax tree, resolve dependencies, or trace data flow.",
            "A clean report does not establish that the project is secure or correct.",
            "Only the source text supplied in this request is analyzed."
        ]
    }
