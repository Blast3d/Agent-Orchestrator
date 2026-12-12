"""Compact stored review evidence for comparing pairs without timing receipts."""
import re


def review_evidence(content):
    # Metrics, boilerplate and storage receipts often outweigh the actual finding.
    content = re.split(r'(?im)^(?:Compact review evidence;|Performance timing duration usage\b)'
                       r'|Lead accepted final scoped evidence;', content, maxsplit=1)[0]
    content = content.removeprefix("Dated implementation snapshot for this run. ")
    return content.partition('\nReview evidence: ')[2] or content
