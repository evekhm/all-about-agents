#!/usr/bin/env python3
"""Estimate reading time for All About Agents pages.

Method (documented in STYLE_GUIDE.md "Reading time"):
  * Count words of visible prose: drop <head>, <style>, <script>, <svg>, <nav>/topbar,
    print-only blocks, the References section and the footer.
  * Medium's published formula: 265 words/minute, plus 12 seconds for the first
    image, 11 for the second, and so on down to 3 seconds for the tenth image onward.
    Figures (.diagram-frame, <svg role="img">) and tables count as images.
  * Round UP to a "nice" number: nearest 5 minutes up to 60, nearest 10 above 60.
Usage: python3 docs/reading_time.py [file.html ...]   (default: all article pages)
"""
import math, re, sys, html, glob, os

WPM = 265

def strip(s, pat):
    return re.sub(pat, " ", s, flags=re.S | re.I)

def measure(path):
    s = open(path, encoding="utf-8").read()
    body = s[s.lower().find("<body"):]
    figures = len(re.findall(r'class="[^"]*diagram-frame', body)) + len(re.findall(r'<svg[^>]*role="img"', body))
    tables = len(re.findall(r"<table", body, re.I))
    for pat in [r"<style.*?</style>", r"<script.*?</script>", r"<svg.*?</svg>", r"<header.*?</header>",
                r"<nav.*?</nav>", r"<footer.*?</footer>",
                r'<section[^>]*id="references".*?</section>',
                r'<p class="print-only".*?</p>', r"<!--.*?-->"]:
        body = strip(body, pat)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    words = len(re.findall(r"[A-Za-z0-9][\w'’.-]*", text))
    images = figures + tables
    image_seconds = sum(max(12 - i, 3) for i in range(images))
    minutes = words / WPM + image_seconds / 60
    return words, figures, tables, minutes

def nice(minutes):
    step = 5 if minutes <= 60 else 10
    return max(5, int(math.ceil(minutes / step)) * step)

if __name__ == "__main__":
    files = sys.argv[1:] or sorted(glob.glob("ep0*.html")) + sorted(glob.glob("ref/*.html"))
    for f in files:
        w, fg, tb, m = measure(f)
        print(f"{f:55s} words={w:6d} figs={fg:3d} tables={tb:3d} raw={m:6.1f} min  -> about {nice(m)} minutes")
