"""Offline smoke tests for generated Cloudflare Static Assets after build.

These checks validate output contracts, NOT real browser/GA4 event receipt.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
from collections import Counter
import json
import os
import re
import runpy
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
DOMAIN = "https://maker-career-lab.com/"
sys.path.insert(0, str(ROOT))
from mcl_growth_batch import APPROVED_BATCH3_ADS, BATCH3_ARTICLES, BATCH3_COMPARISONS, BATCH3_PUBLISHED, GROWTH_ARTICLES

PHASE1_SLUGS = (
    "production-management-career",
    "manufacturer-inhouse-se-career",
    "fa-robotics-maker-comparison",
    "semiconductor-materials-comparison",
)


class PublicBuildSmoke(unittest.TestCase):
    def test_comparison_saved_assets_are_scoped_to_the_tool(self):
        for path in DIST.rglob("*.html"):
            html = path.read_text(encoding="utf-8")
            self.assertEqual(html.count('src="company-compare-saved.js"'), int(path.name == "company-check.html"))
        tool = (DIST / "company-check.html").read_text(encoding="utf-8")
        self.assertIn('id="compare-saved" class="mcl-saved-comparison" hidden', tool)
        self.assertIn('id="compare-save-prompt" class="mcl-save-prompt" hidden', tool)
        self.assertTrue((DIST / "company-compare-saved.js").is_file())

    def test_required_files_exist(self):
        for path in ("index.html", "company-check.html", "analytics-events.js", "company-data.js"):
            with self.subTest(path=path):
                self.assertTrue((DIST / path).is_file())

    def test_canonical_urls(self):
        for path, expected in (("index.html", DOMAIN), ("company-check.html", DOMAIN + "company-check")):
            with self.subTest(path=path):
                html = (DIST / path).read_text(encoding="utf-8")
                links = re.findall(r'<link[^>]*\brel=["\']canonical["\'][^>]*\bhref=["\']([^"\']+)', html, flags=re.I)
                self.assertEqual(links, [expected])
                self.assertNotIn("cog-vja.github.io/maker-career-lab/", html)

    def test_sitemap(self):
        tree = ET.parse(DIST / "sitemap.xml")
        urls = [node.text for node in tree.findall(".//{*}loc")]
        self.assertGreaterEqual(len(urls), 20)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertTrue(all(url and url.startswith(DOMAIN) for url in urls))
        for slug in PHASE1_SLUGS:
            self.assertIn(DOMAIN + "articles/" + slug, urls)

    def test_phase1_article_metadata_and_discovery(self):
        home = (DIST / "index.html").read_text(encoding="utf-8")
        catalog = (DIST / "mcl-revenue.js").read_text(encoding="utf-8")
        sitemap = ET.parse(DIST / "sitemap.xml")
        lastmods = {node.findtext("{*}loc"): node.findtext("{*}lastmod")
                    for node in sitemap.findall("{*}url")}
        featured = re.search(r'<div class="article-list" data-mcl-featured>(.*?)</div>', home, re.S)[1]
        featured_slugs = re.findall(r'href="articles/([^"]+)"', featured)
        self.assertEqual(len(featured_slugs), 6)
        self.assertTrue({
            "manufacturer-salary-10m-career", "manufacturer-inhouse-se-career",
            "manufacturer-salary-ranking-2026", "physical-ai-japanese-companies",
            "data-center-manufacturing-careers", "optical-fiber-makers-comparison",
        } <= set(featured_slugs))
        fallback = re.search(r'<div class="mcl-home-directory-fallback">(.*?)</div>', home, re.S)[1]
        fallback_slugs = re.findall(r'href="articles/([a-z0-9-]+)"', fallback)
        catalog_body = re.search(r'const catalog=\[(.*?)\n \];', catalog, re.S)[1]
        catalog_slugs = re.findall(r"""^\s*\[\s*['"]([a-z0-9-]+)['"]""", catalog_body, re.M)
        sitemap_slugs = {url.split("/")[-1] for url in lastmods if url.startswith(DOMAIN + "articles/")}
        self.assertEqual(len(fallback_slugs), len(sitemap_slugs))
        self.assertEqual(len(catalog_slugs), len(sitemap_slugs))
        self.assertEqual(set(fallback_slugs), sitemap_slugs)
        self.assertEqual(set(catalog_slugs), sitemap_slugs)
        titles, descriptions = set(), set()
        for slug in PHASE1_SLUGS:
            with self.subTest(slug=slug):
                html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                url = DOMAIN + "articles/" + slug
                self.assertIn(f'<link rel="canonical" href="{url}"/>', html)
                self.assertIn(f'href="articles/{slug}"', fallback)
                self.assertIn(f"'{slug}'", catalog)
                structured = [json.loads(block) for block in re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
                article = next(item for item in structured if item["@type"] == "Article")
                breadcrumb = next(item for item in structured if item["@type"] == "BreadcrumbList")
                entity = article["mainEntityOfPage"]
                self.assertEqual(entity["@id"] if isinstance(entity, dict) else entity, url)
                self.assertEqual(breadcrumb["itemListElement"][-1]["item"], url)
                self.assertEqual(article["datePublished"], "2026-11-24")
                self.assertEqual(article["dateModified"], lastmods[url])
                displayed = re.search(r'id="mcl-article-dates">(.*?)</p>', html, re.S)[1]
                self.assertEqual(re.findall(r'<time datetime="([^"]+)">', displayed),
                                 [article["datePublished"], article["dateModified"]])
                self.assertIn(f'<meta property="og:url" content="{url}">', html)
                self.assertRegex(html, r'<meta property="og:image" content="https://')
                self.assertEqual(len(re.findall(r"<h1\b", html)), 1)
                title = re.search(r"<title>([^<]+)</title>", html)[1]
                description = re.search(r'<meta name="description" content="([^"]+)"', html)[1]
                self.assertNotIn(title, titles)
                self.assertNotIn(description, descriptions)
                titles.add(title)
                descriptions.add(description)

    def test_phase1_comparison_tables_use_published_dataset(self):
        js = (DIST / "company-data.js").read_text(encoding="utf-8")
        dataset = json.loads(re.search(r"window\.MCL_COMPANIES\s*=\s*(\[[\s\S]*?\])\s*;", js)[1])
        companies = {str(row["id"]): row for row in dataset}
        for slug, codes in (
            (PHASE1_SLUGS[2], ("6861", "6954", "6506", "6645")),
            (PHASE1_SLUGS[3], ("4063", "3436", "4186", "5384")),
        ):
            html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
            self.assertNotIn("MCL_PHASE1_FINANCIAL_TABLE", html)
            self.assertIn('scope="col">平均年間給与（万円）', html)
            self.assertIn('id="mcl-financial-findings"', html)
            self.assertIn('class="mcl-financial-sources"', html)
            self.assertEqual(
                "平均年齢（歳）</th>" in html,
                any(companies[code].get("averageAge") is not None for code in codes),
            )
            for code in codes:
                with self.subTest(slug=slug, code=code):
                    row = companies[code]
                    self.assertIn("（" + code + "）</th>", html)
                    self.assertIn(row["sourceDocId"], html)
                    self.assertIn(row["period"], html)
                    salary = row.get("averageSalary")
                    expected = f"{salary:,.1f}" if salary is not None else "未取得"
                    self.assertIn(f"<td>{expected}</td>", html)

    def test_phase1_affiliate_reuses_intact_creative(self):
        makers = (ROOT / "articles" / "manufacturer-engineer-agent-selection.html").read_text(encoding="utf-8")
        onecareer = (ROOT / "onecareer-ads.js").read_text(encoding="utf-8")
        build = runpy.run_path(str(ROOT / "cloudflare-build.py"))
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        for index, slug in enumerate(PHASE1_SLUGS):
            with self.subTest(slug=slug):
                html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                self.assertNotIn("MCL_PHASE1_AFFILIATE", html)
                self.assertEqual(html.count('class="mcl-inline-ad mcl-phase1-ad"'), 1)
                self.assertIn("PR｜アフィリエイト広告", html)
                self.assertIn('data-mcl-cta="service_guide"', html)
                self.assertNotIn("onecareer-ads.js", html)
                if preview:
                    self.assertIn('class="mcl-phase1-ad-preview"', html)
                    self.assertNotIn(".a8.net", html)
                    continue
                ads = re.findall(r'<a href="https://px\.a8\.net/[^"]+"[^>]*>.*?</a>', html, re.S)
                self.assertEqual(len(ads), 1)
                images = re.findall(r'<img\b[^>]*\.a8\.net[^>]*>', html)
                self.assertEqual(len(images), 1 if index < 2 else 2)
                source = makers if index < 2 else onecareer
                if slug in build["PILOT_CREATIVE_BY_ARTICLE"]:
                    source = build["CREATIVES"]["onecareer", build["PILOT_CREATIVE_BY_ARTICLE"][slug]]
                for tag in (*ads, *images):
                    self.assertIn(tag, source)

    def test_legacy_affiliate_creatives_stay_intact_and_preview_has_no_a8(self):
        legacy = (
            "articles/manufacturer-engineer-agent-selection.html", "articles/agent-guide.html",
            "articles/it-scm-career.html", "articles/factory-job-guide.html",
            "articles/science-career-market.html", "company-check.html",
        )
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        for name in legacy:
            with self.subTest(name=name):
                source = (ROOT / name).read_text(encoding="utf-8")
                html = (DIST / name).read_text(encoding="utf-8")
                tags = re.findall(r'<a href="https://px\.a8\.net/[^"]+"[^>]*>.*?</a>', source, re.S)
                tags += re.findall(r'<img\b[^>]*\.a8\.net[^>]*>', source)
                self.assertGreaterEqual(len(tags), 2)
                for tag in tags:
                    if preview:
                        self.assertNotIn(tag, html)
                    else:
                        self.assertIn(tag, html)
        if preview:
            for path in DIST.rglob("*.html"):
                self.assertNotIn(".a8.net", path.read_text(encoding="utf-8"), path.name)
            self.assertNotIn(".a8.net", (DIST / "onecareer-ads.js").read_text(encoding="utf-8"))

    def test_batch1_metadata_and_routes(self):
        batch = runpy.run_path(str(ROOT / "mcl_growth_batch.py"))
        catalog = batch["BATCH1_ARTICLES"]
        sitemap = ET.parse(DIST / "sitemap.xml")
        lastmods = {node.findtext("{*}loc"): node.findtext("{*}lastmod")
                    for node in sitemap.findall("{*}url")}
        home = (DIST / "index.html").read_text(encoding="utf-8")
        directory = re.search(r'<div class="mcl-home-directory-fallback">(.*?)</div>', home, re.S)[1]
        script = (DIST / "mcl-revenue.js").read_text(encoding="utf-8")
        self.assertNotIn("MCL_BATCH1_CATALOG", script)
        for slug, (category, _, _, content_group) in catalog.items():
            with self.subTest(slug=slug):
                url = DOMAIN + "articles/" + slug
                html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="{url}"/>', html)
                self.assertIn(f'<meta property="og:url" content="{url}">', html)
                self.assertIn(f'href="articles/{slug}"', directory)
                self.assertIn(json.dumps((slug, category), ensure_ascii=False)[:-1] + ",", script)
                self.assertEqual(len(re.findall(r"<h1\b", html)), 1)
                options = json.dumps({"content_group": content_group}, separators=(",", ":"))
                self.assertEqual(f'gtag("config","GT-KT5GGMBR",{options});' in html,
                                 os.environ.get("WORKERS_CI_BRANCH", "main") == "main")
                structured = [json.loads(block) for block in re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
                article = next(item for item in structured if item["@type"] == "Article")
                breadcrumbs = next(item for item in structured if item["@type"] == "BreadcrumbList")
                entity = article["mainEntityOfPage"]
                self.assertEqual(entity["@id"] if isinstance(entity, dict) else entity, url)
                self.assertEqual(breadcrumbs["itemListElement"][-1]["item"], url)
                self.assertEqual(article.get("datePublished"), batch["BATCH1_PUBLISHED"])
                self.assertEqual(article["dateModified"], lastmods[url])
                self.assertIn('data-mcl-cta="service_guide"', html)
                self.assertIn('data-mcl-cta="compare_tool"', html)
                enabled = (slug in batch["APPROVED_BATCH1_ADS"]
                           and os.environ.get("WORKERS_CI_BRANCH", "main") == "main")
                self.assertEqual(html.count('href="https://px.a8.net/'), int(enabled))
                if not enabled:
                    self.assertNotIn(".a8.net", html)
                self.assertNotIn("MCL_BATCH1_AFFILIATE", html)
                self.assertNotIn("MCL_COMPARISON_LEAD", html)
                if slug in batch["BATCH1_COMPARISONS"]:
                    self.assertIn('id="mcl-financial-findings"', html)
                    self.assertLess(html.index('id="mcl-financial-findings"'), html.index('class="mcl-financial-table"'))
                    for code in batch["BATCH1_COMPARISONS"][slug]:
                        self.assertIn(f"（{code}）</th>", html)
                self.assertNotIn("MCL_PHASE1_FINANCIAL_TABLE", html)

    def test_growth_ad_approval_per_route_and_preview(self):
        build = runpy.run_path(str(ROOT / "cloudflare-build.py"))
        programs = build["GROWTH_AD_PROGRAMS"]
        render = build["render_batch1_affiliate"]
        for slug, program in programs.items():
            with self.subTest(slug=slug):
                source = (ROOT / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                enabled = render(source, slug, frozenset({slug}), False)
                source_name = ("articles/manufacturer-engineer-agent-selection.html"
                               if program == "makers_job" else "onecareer-ads.js")
                creative = (ROOT / source_name).read_text(encoding="utf-8")
                if slug in build["PILOT_CREATIVE_BY_ARTICLE"]:
                    creative = build["CREATIVES"][program, build["PILOT_CREATIVE_BY_ARTICLE"][slug]]
                ads = re.findall(r'<a href="https://px\.a8\.net/[^"]+"[^>]*>.*?</a>', enabled, re.S)
                images = re.findall(r'<img\b[^>]*\.a8\.net[^>]*>', enabled)
                self.assertEqual(len(ads), 1)
                self.assertEqual(len(images), 1 if program == "makers_job" and slug not in build["PILOT_CREATIVE_BY_ARTICLE"] else 2)
                self.assertTrue(all(tag in creative for tag in ads + images))
                self.assertIn("PR｜この記事にはアフィリエイト広告が含まれます。", enabled)
                self.assertIn("PR｜アフィリエイト広告", enabled)
                self.assertIn('data-mcl-cta="service_guide"', enabled)
                for approved, preview in ((frozenset(), False), (frozenset({slug}), True)):
                    suppressed = render(source, slug, approved, preview)
                    self.assertNotIn(".a8.net", suppressed)
                    self.assertIn('data-mcl-cta="service_guide"', suppressed)

    def test_batch2_article_routes_metadata_financials_and_ads(self):
        batch = runpy.run_path(str(ROOT / "mcl_growth_batch.py"))
        sitemap = ET.parse(DIST / "sitemap.xml")
        lastmods = {node.findtext("{*}loc"): node.findtext("{*}lastmod")
                    for node in sitemap.findall("{*}url")}
        titles, descriptions = set(), set()
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        for slug, (_, _, _, content_group) in batch["BATCH2_ARTICLES"].items():
            with self.subTest(slug=slug):
                url = DOMAIN + "articles/" + slug
                html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                self.assertIn(f'<link rel="canonical" href="{url}"/>', html)
                self.assertIn(f'<meta property="og:url" content="{url}">', html)
                self.assertEqual(len(re.findall(r"<h1\b", html)), 1)
                title = re.search(r"<title>([^<]+)</title>", html)[1]
                description = re.search(r'<meta name="description" content="([^"]+)"', html)[1]
                self.assertNotIn(title, titles)
                self.assertNotIn(description, descriptions)
                titles.add(title)
                descriptions.add(description)
                structured = [json.loads(block) for block in re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
                article = next(item for item in structured if item["@type"] == "Article")
                breadcrumbs = next(item for item in structured if item["@type"] == "BreadcrumbList")
                entity = article["mainEntityOfPage"]
                self.assertEqual(entity["@id"] if isinstance(entity, dict) else entity, url)
                self.assertEqual(breadcrumbs["itemListElement"][-1]["item"], url)
                self.assertEqual(article.get("datePublished"), batch["BATCH2_PUBLISHED"])
                self.assertEqual(article["dateModified"], lastmods[url])
                self.assertEqual(f'{{"content_group":"{content_group}"}}' in html, not preview)
                self.assertIn('data-mcl-cta="article_related"', html)
                self.assertIn('data-mcl-cta="compare_tool"', html)
                self.assertIn('data-mcl-cta="service_guide"', html)
                active = slug in batch["APPROVED_BATCH2_ADS"] and not preview
                self.assertEqual(html.count('href="https://px.a8.net/'), int(active))
                if not active:
                    self.assertNotIn(".a8.net", html)
                if codes := batch["BATCH2_COMPARISONS"].get(slug):
                    self.assertIn(f"有価証券報告書に基づく{len(codes)}社の通期比較", html)
                    self.assertLess(html.index('id="mcl-financial-findings"'), html.index('class="mcl-financial-table"'))
                    for code in codes:
                        self.assertIn(f"（{code}）</th>", html)
                for marker in ("MCL_COMPARISON_LEAD", "MCL_PHASE1_FINANCIAL_TABLE", "MCL_BATCH1_AFFILIATE"):
                    self.assertNotIn(marker, html)

    def test_batch3_routes_dates_comparisons_and_incoming_links(self):
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        sitemap = ET.parse(DIST / "sitemap.xml")
        lastmods = {node.findtext("{*}loc"): node.findtext("{*}lastmod")
                    for node in sitemap.findall("{*}url")}
        self.assertEqual(Counter(record[3] for record in BATCH3_ARTICLES.values()), {
            "batch3_career": 5, "batch3_comparison": 3, "batch3_growth": 2,
        })
        articles = {page.stem: page.read_text(encoding="utf-8") for page in (DIST / "articles").glob("*.html")}
        existing = {slug: html for slug, html in articles.items() if slug not in BATCH3_ARTICLES}
        for slug in BATCH3_ARTICLES:
            with self.subTest(slug=slug):
                html = articles[slug]
                url = DOMAIN + "articles/" + slug
                self.assertEqual(html.count("<h1>"), 1)
                self.assertIn(f'<link rel="canonical" href="{url}"/>', html)
                self.assertIn(f'<meta property="og:url" content="{url}">', html)
                schemas = {data["@type"]: data for data in map(json.loads, re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', html, re.S))}
                article = schemas["Article"]
                self.assertEqual(article["mainEntityOfPage"]["@id"], url)
                self.assertEqual(schemas["BreadcrumbList"]["itemListElement"][-1]["item"], url)
                self.assertEqual(article.get("datePublished"), BATCH3_PUBLISHED)
                self.assertEqual(article["dateModified"], lastmods[url])
                self.assertTrue(any(f'href="{slug}" data-mcl-cta="article_related"' in page
                                    for page in existing.values()))
                active = slug in APPROVED_BATCH3_ADS and not preview
                self.assertEqual(html.count('href="https://px.a8.net/'), int(active))
                if not active:
                    self.assertNotIn(".a8.net", html)
                codes = BATCH3_COMPARISONS.get(slug, ())
                self.assertEqual(html.count('class="mcl-financial-table"'), bool(codes))
                for code in codes:
                    self.assertIn(f"（{code}）</th>", html)
                for marker in ("MCL_COMPARISON_LEAD", "MCL_PHASE1_FINANCIAL_TABLE", "MCL_BATCH1_AFFILIATE"):
                    self.assertNotIn(marker, html)

    def test_pilot_is_limited_to_approved_articles_and_keeps_original_tags(self):
        build = runpy.run_path(str(ROOT / "cloudflare-build.py"))
        placements = build["PILOT_CREATIVE_BY_ARTICLE"]
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        for path in (DIST / "articles").glob("*.html"):
            with self.subTest(slug=path.stem):
                html = path.read_text(encoding="utf-8")
                self.assertEqual(html.count('class="mcl-inline-ad__banner mcl-pilot-banner"'),
                                 int(not preview and path.stem in placements))
                if not preview and path.stem in placements:
                    program = build["GROWTH_AD_PROGRAMS"].get(path.stem, "onecareer")
                    self.assertIn(build["CREATIVES"][program, placements[path.stem]], html)
                    self.assertEqual(html.count('href="https://px.a8.net/'), 1)
                    self.assertLess(html.index("PR｜この記事には"), html.index("mcl-pilot-banner"))
        self.assertIn('mid=s00000026465002014000', build["CREATIVES"]["onecareer", "a8_014"])
        self.assertIn('wid=003', build["CREATIVES"]["onecareer", "a8_014"])
        optical = (DIST / "articles/optical-fiber-makers-comparison.html").read_text(encoding="utf-8")
        if not preview:
            self.assertLess(optical.index('data-mcl-affiliate-creative="a8_012"'), optical.index('受注・製品・仕事に分ける</h2>'))

    def test_discovery_ad_candidates_require_separate_approval(self):
        build = runpy.run_path(str(ROOT / "cloudflare-build.py"))
        for slug in build["DISCOVERY_AD_CANDIDATES"]:
            with self.subTest(slug=slug):
                html = (DIST / "articles" / (slug + ".html")).read_text(encoding="utf-8")
                self.assertNotIn(build["DISCOVERY_AD_MARKER"], html)
                self.assertNotIn(".a8.net", html)
                source = "<h1>Title</h1>" + build["DISCOVERY_AD_MARKER"]
                render = build["render_discovery_affiliate"]
                self.assertNotIn(".a8.net", render(source, slug, frozenset({slug}), True))
                self.assertEqual(render(source, slug, frozenset({slug}), False).count('href="https://px.a8.net/'), 1)

    def test_salary_analysis_matches_published_dataset(self):
        js = (DIST / "company-data.js").read_text(encoding="utf-8")
        dataset = json.loads(re.search(r"window\.MCL_COMPANIES\s*=\s*(\[[\s\S]*?\])\s*;", js)[1])
        salaries = [row["averageSalary"] for row in dataset
                    if row.get("salaryScope") == "提出会社単体"
                    and isinstance(row.get("averageSalary"), (float, int)) and row["averageSalary"] > 0
                    and re.fullmatch(r"S[A-Z0-9]{7,15}", row.get("sourceDocId") or "")
                    and re.fullmatch(r"[0-9a-f]{64}", row.get("sourceSha256") or "")]
        html = (DIST / "articles/manufacturer-salary-10m-career.html").read_text(encoding="utf-8")
        count = sum(value >= 1000 for value in salaries)
        self.assertIn(f"1,000万円以上は{count:,}社／{len(salaries):,}社（{count / len(salaries):.1%}）", html)
        self.assertNotIn("MCL_BATCH1_SALARY", html)
        chart = re.search(r'<ul class="mcl-salary-distribution"[^>]+>(.*?)</ul>', html, re.S)[1]
        bars = re.findall(r'<strong>([\d,]+)社（([\d.]+%)）</strong>', chart)
        intervals = ((0, 800), (800, 1000), (1000, 1200), (1200, float("inf")))
        expected = [sum(lo <= value < hi for value in salaries) for lo, hi in intervals]
        self.assertEqual(bars, [(f"{n:,}", f"{n / len(salaries):.1%}") for n in expected])

    def test_salary_industry_supplement_checks_issuer_identity(self):
        from mcl_salary_analysis import render_industries

        companies = [
            {"id": "6861", "name": "株式会社キーエンス", "averageSalary": 1300},
            {"id": "6146", "name": "別の提出会社", "averageSalary": 1100},
            {"id": "6920", "name": "レーザーテック株式会社", "industry": "既存の業種", "averageSalary": 1000},
        ]
        html = render_industries(companies)
        self.assertIn("公開データに業種がなかった1社", html)
        self.assertIn("業種未記録は1社です（うち平均年間給与1,000万円以上は1社）", html)
        self.assertIn('scope="row">電気機器</th>', html)
        self.assertIn('scope="row">既存の業種</th>', html)
        self.assertNotIn('scope="row">機械</th>', html)
        self.assertIsNone(companies[0].get("industry"))
        self.assertEqual(companies[2]["industry"], "既存の業種")

    def test_built_analytics_route_compatibility(self):
        js = (DIST / "analytics-events.js").read_text(encoding="utf-8")
        self.assertIn(r"company-check(?:\.html)?$", js)
        self.assertNotIn(r"company-check\.html$", js)
        self.assertNotIn("G-G3EBC7ZZQ9", js)
        self.assertNotIn("G-GKLVPVKKZ4", js)
        for event in ("company_compare_link_click", "mcl_article_to_tool_click", "company_compare_complete", "affiliate_click", "affiliate_view"):
            self.assertIn(event, js)

    def test_built_analytics_event_behavior(self):
        result = subprocess.run(
            ["node", "--test", str(ROOT / "tests" / "analytics-events.test.cjs")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_google_tag_bootstrap(self):
        preview = os.environ.get("WORKERS_CI_BRANCH", "main") != "main"
        for path in DIST.rglob("*.html"):
            if path.name in ("404.html", "google551bf0fb86f23e67.html"):
                continue
            with self.subTest(path=path):
                html = path.read_text(encoding="utf-8")
                if preview:
                    self.assertNotIn("googletagmanager.com", html)
                    self.assertNotIn("window.gtag", html)
                    continue
                self.assertEqual(html.count("gtag/js?id=GT-KT5GGMBR"), 1)
                self.assertNotIn("gtag/js?id=G-", html)
                self.assertNotRegex(html, r'<script\b[^>]*\bsrc="https://www\.googletagmanager\.com/')
                self.assertIn('if(location.origin==="https://maker-career-lab.com"', html)
                metadata = GROWTH_ARTICLES.get(path.stem) if path.parent == DIST / "articles" else None
                config = 'window.gtag("config","GT-KT5GGMBR"'
                if metadata:
                    config += f',{{"content_group":"{metadata[3]}"}}'
                config += ');window.__mclGa4NewDestinationConfigured=true'
                self.assertRegex(
                    html,
                    r'window\["ga-disable-G-GKLVPVKKZ4"\]=true;[^<]*?' + re.escape(config),
                )

    def test_no_internal_release_files(self):
        forbidden = {".git", ".github", ".env", "AGENTS.md", "README-PDCA.md"}
        for path in DIST.rglob("*"):
            if path.is_file():
                relative = path.relative_to(DIST).as_posix()
                self.assertNotIn(relative.split("/")[0], forbidden, relative)
                self.assertFalse(relative.endswith((".py", ".yml", ".yaml")), relative)
        self.assertIn("X-Robots-Tag: noindex", (DIST / "_headers").read_text())

    def test_monthly_update_is_pr_only(self):
        yaml_text = (ROOT / ".github/workflows/edinet-v325-monthly-review.yml").read_text()
        self.assertNotIn("git push origin HEAD:main", yaml_text)
        self.assertIn("peter-evans/create-pull-request", yaml_text)
        self.assertIn("MCL_PDCA_PR_TOKEN", yaml_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
