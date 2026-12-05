"""A fake test suite with known flake rates, writing JUnit XML. Used to check that appflake
recovers the rates it was built with. Usage: flaky_demo.py --out FILE"""
import argparse
import os
import random
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
args = ap.parse_args()

run = int(os.environ.get("APPFLAKE_RUN", "0"))
rng = random.Random(1000 + run)       # different but repeatable randomness per run

# name, probability of failing, failure message template
TESTS = [
    ("test_login", 0.0, ""),
    ("test_checkout_total", 1.0, "AssertionError: expected 19.99 got 20.00"),
    ("test_search_results", 0.30, "TimeoutException: element not clickable after 10s"),
    ("test_profile_page", 0.08, "StaleElementReferenceException: element 0x{0:x} is detached"),
]
suite = ET.Element("testsuite", name="demo")
for name, p, msg in TESTS:
    case = ET.SubElement(suite, "testcase", classname="demo", name=name, time=f"{rng.uniform(0.5, 1.5):.3f}")
    if rng.random() < p:
        ET.SubElement(case, "failure", message=msg.format(rng.randrange(1 << 20)))
ET.ElementTree(suite).write(args.out)
