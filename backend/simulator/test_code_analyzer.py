from diagnostics.code_analyzer import analyze_source_files


def test_detects_hardcoded_secret_and_reports_line():
    result = analyze_source_files([{
        "path": "firmware/config.h",
        "content": '// password = "not-real-comment"\nconst char* api_key = "abc12345";\n'
    }])
    assert result["finding_count"] == 1
    finding = result["findings"][0]
    assert finding["rule_id"] == "SEC001"
    assert finding["line"] == 2
    assert finding["file_path"] == "firmware/config.h"
    assert "abc12345" not in finding["evidence"]
    assert "[REDACTED]" in finding["evidence"]


def test_detects_multiple_categories():
    result = analyze_source_files([{
        "path": "backend/app.py",
        "content": "requests.get(url, verify=False)\neval(user_input)\nyaml.load(data)\n"
    }, {
        "path": "firmware/main.cpp",
        "content": "delay(5000);\n"
    }, {
        "path": "config/mqtt.yaml",
        "content": "port: 1883\n"
    }])
    ids = {item["rule_id"] for item in result["findings"]}
    assert {"SEC002", "SEC004", "PY001", "FW001", "MQTT001"} <= ids


def test_ignores_comment_only_matches_and_handles_clean_files():
    result = analyze_source_files([{
        "path": "backend/app.py",
        "content": "# eval(user_input)\nvalue = 42\n"
    }])
    assert result["status"] == "no_findings_detected"
    assert result["finding_count"] == 0


def test_rejects_parent_directory_paths():
    result = analyze_source_files([{
        "path": "../secrets.env",
        "content": "TOKEN='example-secret'"
    }])
    assert result["findings"][0]["rule_id"] == "INPUT001"


if __name__ == "__main__":
    test_detects_hardcoded_secret_and_reports_line()
    test_detects_multiple_categories()
    test_ignores_comment_only_matches_and_handles_clean_files()
    test_rejects_parent_directory_paths()
    print("All code analyzer tests passed.")
