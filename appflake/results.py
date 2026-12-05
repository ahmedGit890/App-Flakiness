"""Read test results from the two common XML formats: JUnit (pytest, JUnit, Maven, ...) and
Robot Framework output.xml. Add another parser here to support another tool."""
from dataclasses import dataclass
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class TestResult:
    name: str
    status: str          # "pass", "fail" or "skip"
    message: str = ""
    duration: float = 0.0


def parse_junit(root):
    out = []
    for case in root.iter("testcase"):
        name = ".".join(p for p in (case.get("classname"), case.get("name")) if p)
        status, message = "pass", ""
        for tag, mapped in (("failure", "fail"), ("error", "fail"), ("skipped", "skip")):
            el = case.find(tag)
            if el is not None:
                status = mapped
                message = (el.get("message") or el.text or "").strip()
                break
        out.append(TestResult(name, status, message, float(case.get("time") or 0)))
    return out


_ROBOT_STATUS = {"PASS": "pass", "FAIL": "fail", "SKIP": "skip", "NOT RUN": "skip"}


def parse_robot(root):
    out = []

    def walk(el, prefix):
        for child in el:
            if child.tag == "suite":
                walk(child, prefix + [child.get("name", "")])
            elif child.tag == "test":
                st = child.find("status")
                raw = (st.get("status") or "").upper() if st is not None else "FAIL"
                status = _ROBOT_STATUS.get(raw, "fail")
                message = (st.text or "").strip() if st is not None and status == "fail" else ""
                duration = float(st.get("elapsed") or 0) if st is not None else 0.0
                out.append(TestResult(".".join(prefix + [child.get("name", "")]), status, message, duration))

    walk(root, [])
    return out


def parse_file(path, fmt="auto"):
    root = ET.parse(path).getroot()
    if fmt == "auto":
        fmt = "robot" if root.tag == "robot" else "junit"
    if fmt == "robot":
        return parse_robot(root)
    if fmt == "junit":
        return parse_junit(root)
    raise ValueError(f"unknown format: {fmt}")
