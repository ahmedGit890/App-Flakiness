"""A fake suite with an order dependence: test_reader fails when test_polluter ran right before
it. Shuffles with --seed, writes JUnit XML in execution order.
Usage: order_demo.py --out FILE --seed N"""
import argparse
import random
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--seed", type=int, required=True)
args = ap.parse_args()

names = ["test_polluter", "test_reader", "test_a", "test_b", "test_c"]
random.Random(args.seed).shuffle(names)
suite = ET.Element("testsuite", name="order")
for i, name in enumerate(names):
    case = ET.SubElement(suite, "testcase", classname="order", name=name, time="0.1")
    if name == "test_reader" and i and names[i - 1] == "test_polluter":
        ET.SubElement(case, "failure", message="stale value left by test_polluter")
ET.ElementTree(suite).write(args.out)
