import datetime as dt
import html
import json
from pathlib import Path

BASE_URL = "https://modifieddca.com"
DATA_FILE = Path("etf_pages_data.json")


def build_article_sections(etf: dict) -> str:
    """Render custom multi-paragraph article sections from etf_pages_data.json,
    or fall back to a structured 4-section deep-dive generated from ETF metadata."""
    ticker = html.escape(etf["ticker"])
    name = html.escape(etf["name"])
    exchange = html.escape(etf["exchange"])
    currency = html.escape(etf["currency"])
    mer = html.escape(etf["mer"])
    why_mdca = html.escape(etf["why_mdca"])
    bt = etf["backtest"]

    custom_sections = etf.get("sections")
    if custom_sections:
        blocks = []
        for sec in custom_sections:
            heading = html.escape(sec["heading"])
            paras = "\n".join(f"<p>{html.escape(p)}</p>" for p in sec["paragraphs"])
            blocks.append(f'<section class="article-sec">\n<h2>{heading}</h2>\n{paras}\n</section>')
        return "\n\n".join(blocks)

    return f"""<section class="article-sec">
  <h2>1. How {ticker} Behaves Under Pullback-Scaled DCA</h2>
  <p>{why_mdca}</p>
  <p>Listed on the {exchange} in {currency} with a management expense ratio of {mer}, {name} ({ticker}) exposes long-term investors to natural equity drawdowns. Standard fixed Dollar-Cost Averaging buys the exact same dollar parcel whether {ticker} has rallied 8% over the past month or dropped 6% during a market pullback.</p>
  <p>Modified DCA keeps your regular investment schedule intact while adjusting parcel size dynamically based on {ticker}'s trailing 21-trading-day return—allocating extra capital when units are temporarily discounted without trying to predict exact market bottoms.</p>
</section>

<section class="article-sec">
  <h2>2. The 200-Day SMA Regime Filter &amp; Buy-Only Floor</h2>
  <p>Scaling up buys during minor dips works well in healthy bull markets, but aggressive dip-buying during a prolonged multi-month bear market can drain spare cash reserves too early. To manage this, the engine checks whether {ticker} is trading above or below its 200-day simple moving average (200-SMA):</p>
  <div class="formula-box">
    multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0)<br />
    order = min(cap, round(base * multiplier, 2))
  </div>
  <p>When {ticker} is <strong>above its 200-SMA</strong>, sensitivity is set to <code>A = 40</code> to capture short V-shaped pullbacks decisively. When {ticker} falls <strong>below its 200-SMA</strong>, sensitivity steps down to <code>A = 15</code> so cash deploys more conservatively across extended downtrends.</p>
  <p>Crucially, the multiplier has a strict <strong>1.0x floor</strong>. Unlike Value Averaging systems (such as 9Sig) that force you to sell shares during strong rallies, Modified DCA never triggers sell orders—avoiding unnecessary Capital Gains Tax (CGT) events while keeping existing {ticker} units compounding.</p>
</section>

<section class="article-sec">
  <h2>3. Empirical Backtest Results ({html.escape(bt["window"])})</h2>
  <p>Evaluated across rolling historical windows ({html.escape(bt["preset"])}) against equal-capital flat DCA—where both strategies invest the exact same total dollar amount over each window—Modified DCA improved average unit cost basis and outperformed flat DCA in <strong>{html.escape(bt["win_rate"])}</strong> of tested windows.</p>
  <p>Across those rolling periods, the strategy delivered a median excess return of <strong>{html.escape(bt["median_excess"])}</strong> over equal-capital flat DCA, while the worst-performing window recorded a spread of <strong>{html.escape(bt["worst_window"])}</strong>.</p>
</section>

<section class="article-sec">
  <h2>4. Setting Your Base Order, Cap &amp; Cash Reserve for {ticker}</h2>
  <p>To run Modified DCA cleanly on {ticker}, choose a sustainable <strong>base order</strong> you can fund every cycle regardless of market conditions, alongside a hard <strong>maximum cap</strong> (typically 4x to 6x your base parcel) that prevents any single week from over-concentrating your cash.</p>
  <p>Holding a modest dedicated dip reserve in a high-interest cash account ensures you can cover 2x–4x multiplier weeks when {ticker} pulls back, while automated midday email alerts calculate the exact {currency} parcel before market close.</p>
</section>"""


def render_page(etf: dict, all_etfs: list[dict], today_iso: str) -> str:
    ticker = etf["ticker"]
    slug = etf["slug"]
    currency = etf["currency"]
    canonical = f"{BASE_URL}/{slug}"
    bt = etf["backtest"]
    article_html = build_article_sections(etf)

    sibling_links = "\n".join(
        f'<a href="{item["slug"]}" class="etf-link{" active" if item["slug"] == slug else ""}">{html.escape(item["ticker"])}</a>'
        for item in all_etfs
    )

    schema_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "Article",
                    "headline": etf["headline"],
                    "description": etf["subtitle"],
                    "url": canonical,
                    "dateModified": today_iso,
                    "author": {"@type": "Organization", "name": "MDCA Research"},
                    "publisher": {"@type": "Organization", "name": "Modified DCA"},
                    "mainEntityOfPage": canonical,
                },
                {
                    "@type": "FAQPage",
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": f"How does Modified DCA work for {ticker}?",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": f"Modified DCA scales your base {ticker} order using multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0), where A=40 above the 200-day SMA and A=15 below the 200-day SMA, capped at your chosen maximum parcel.",
                            },
                        },
                        {
                            "@type": "Question",
                            "name": f"Does Modified DCA ever sell {ticker} units during rallies?",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": "No. Modified DCA uses a 1.0x buy-only floor, meaning rallies simply revert to your normal base buy without selling shares or triggering Capital Gains Tax events.",
                            },
                        },
                    ],
                },
            ],
        },
        indent=2,
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(etf["headline"])} | MDCA Research</title>
  <meta name="description" content="{html.escape(etf["subtitle"])}" />
  <link rel="canonical" href="{canonical}" />
  <link rel="icon" type="image/svg+xml" href="./favicon.svg" />

  <meta property="og:type" content="article" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:title" content="{html.escape(etf["headline"])}" />
  <meta property="og:description" content="{html.escape(etf["subtitle"])}" />

  <script type="application/ld+json">
{schema_json}
  </script>

  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #09090b;
      --surface: #111113;
      --surface-elevated: #16161a;
      --border: #222226;
      --border-strong: #323238;
      --ink: #f4f4f5;
      --ink-secondary: #a1a1aa;
      --ink-muted: #71717a;
      --accent: #10b981;
      --accent-dim: rgba(16, 185, 129, 0.08);
      --accent-border: rgba(16, 185, 129, 0.28);
      --font-sans: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
      --font-mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, monospace;
    }}
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: var(--bg); color: var(--ink);
      font-family: var(--font-sans); line-height: 1.7;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{ width: 100%; max-width: 1040px; margin: 0 auto; padding: 0 24px; }}
    .article-wrap {{ width: 100%; max-width: 760px; margin: 0 auto; padding: 0 24px; }}

    header {{ border-bottom: 1px solid var(--border); }}
    .header-inner {{
      display: flex; align-items: center; justify-content: space-between;
      min-height: 64px; padding: 12px 0; flex-wrap: wrap; gap: 12px 20px;
    }}
    .brand {{
      display: flex; align-items: center; gap: 10px; font-weight: 600;
      font-size: 14px; color: var(--ink); text-decoration: none;
    }}
    .brand-dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }}
    .nav-links {{ display: flex; gap: 18px; flex-wrap: wrap; font-size: 13px; }}
    .nav-links a {{ color: var(--ink-secondary); text-decoration: none; }}
    .nav-links a:hover {{ color: var(--ink); }}

    main {{ padding: 52px 0 88px; }}
    .kicker {{
      font-family: var(--font-mono); font-size: 11.5px; letter-spacing: 0.08em;
      text-transform: uppercase; color: var(--accent); margin-bottom: 12px;
    }}
    h1 {{
      font-size: 36px; line-height: 1.18; font-weight: 700;
      letter-spacing: -0.03em; margin-bottom: 16px;
    }}
    @media (max-width: 600px) {{ h1 {{ font-size: 27px; }} }}
    .lead {{ font-size: 17px; color: var(--ink-secondary); line-height: 1.65; margin-bottom: 24px; }}

    .meta-bar {{
      display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 32px;
      font-family: var(--font-mono); font-size: 12px;
    }}
    .meta-pill {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 5px; padding: 6px 11px; color: var(--ink-secondary);
    }}
    .meta-pill strong {{ color: var(--ink); }}

    .summary-card {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 8px; padding: 22px 24px; margin-bottom: 42px;
    }}
    .summary-head {{
      display: flex; justify-content: space-between; align-items: center;
      flex-wrap: wrap; gap: 8px; margin-bottom: 14px;
      font-family: var(--font-mono); font-size: 11.5px; color: var(--ink-muted);
    }}
    .stat-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
    @media (max-width: 560px) {{ .stat-grid {{ grid-template-columns: 1fr; }} }}
    .stat-cell {{
      background: var(--bg); border: 1px solid var(--border);
      border-radius: 6px; padding: 12px 14px;
    }}
    .stat-label {{ font-size: 11px; color: var(--ink-muted); font-family: var(--font-mono); }}
    .stat-val {{ font-size: 19px; font-weight: 600; font-family: var(--font-mono); color: var(--accent); margin-top: 4px; }}

    .article-sec {{ margin-bottom: 36px; }}
    .article-sec h2 {{
      font-size: 22px; font-weight: 600; letter-spacing: -0.02em;
      color: var(--ink); margin-bottom: 14px;
    }}
    .article-sec p {{
      font-size: 15.5px; color: var(--ink-secondary);
      margin-bottom: 16px;
    }}
    .article-sec strong {{ color: var(--ink); font-weight: 600; }}
    code {{
      font-family: var(--font-mono); font-size: 13px;
      background: var(--surface-elevated); border: 1px solid var(--border);
      padding: 2px 6px; border-radius: 4px; color: var(--ink);
    }}
    .formula-box {{
      margin: 18px 0; padding: 16px 18px; background: var(--surface);
      border: 1px solid var(--border-strong); border-left: 3px solid var(--accent);
      border-radius: 6px; font-family: var(--font-mono); font-size: 13px; color: var(--ink);
    }}

    .cta-banner {{
      margin: 44px 0; padding: 26px; background: var(--surface);
      border: 1px solid var(--accent-border); border-radius: 8px;
      display: flex; align-items: center; justify-content: space-between;
      flex-wrap: wrap; gap: 18px;
    }}
    .cta-banner h3 {{ font-size: 18px; font-weight: 600; margin-bottom: 4px; }}
    .cta-banner p {{ font-size: 13.5px; color: var(--ink-secondary); }}
    .cta-actions {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .btn-primary {{
      display: inline-flex; align-items: center; justify-content: center;
      height: 40px; padding: 0 18px; background: var(--ink); color: var(--bg);
      border-radius: 5px; font-size: 13.5px; font-weight: 600; text-decoration: none;
    }}
    .btn-secondary {{
      display: inline-flex; align-items: center; justify-content: center;
      height: 40px; padding: 0 16px; background: var(--bg); color: var(--ink);
      border: 1px solid var(--border-strong); border-radius: 5px;
      font-size: 13.5px; font-weight: 500; text-decoration: none;
    }}

    .faq-sec {{
      margin-top: 44px; padding-top: 32px; border-top: 1px solid var(--border);
    }}
    .faq-sec h2 {{ font-size: 20px; margin-bottom: 18px; }}
    .faq-item {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 6px; padding: 18px 20px; margin-bottom: 12px;
    }}
    .faq-item h3 {{ font-size: 15px; font-weight: 600; margin-bottom: 6px; color: var(--ink); }}
    .faq-item p {{ font-size: 14px; color: var(--ink-secondary); }}

    .directory {{
      margin-top: 48px; padding-top: 28px; border-top: 1px solid var(--border);
    }}
    .etf-links {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
    .etf-link {{
      font-family: var(--font-mono); font-size: 12px; padding: 6px 11px;
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 4px; color: var(--ink-secondary); text-decoration: none;
    }}
    .etf-link:hover, .etf-link.active {{
      border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim);
    }}

    footer {{
      border-top: 1px solid var(--border); padding: 26px 0;
      font-size: 12px; color: var(--ink-muted);
    }}
    .footer-inner {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; }}
  </style>
</head>
<body>
  <header>
    <div class="container header-inner">
      <a href="./" class="brand">
        <span class="brand-dot"></span>
        <span>MDCA // DIP &amp; FILL</span>
      </a>
      <nav class="nav-links" aria-label="Primary">
        <a href="./">Calculator</a>
        <a href="what-is-modified-dca.html">What is MDCA?</a>
        <a href="dashboard.html">Manage Subscription</a>
      </nav>
    </div>
  </header>

  <main>
    <article class="article-wrap">
      <div class="kicker">{html.escape(etf["exchange"])} &bull; {html.escape(ticker)} &bull; RESEARCH GUIDE</div>
      <h1>{html.escape(etf["headline"])}</h1>
      <p class="lead">{html.escape(etf["subtitle"])}</p>

      <div class="meta-bar">
        <div class="meta-pill">Fund: <strong>{html.escape(etf["name"])}</strong></div>
        <div class="meta-pill">MER: <strong>{html.escape(etf["mer"])}</strong></div>
        <div class="meta-pill">Currency: <strong>{html.escape(currency)}</strong></div>
        <div class="meta-pill" id="live-badge">Live Signal: <strong>Loading...</strong></div>
      </div>

      <div class="summary-card">
        <div class="summary-head">
          <span>EMPIRICAL BACKTEST SUMMARY &bull; {html.escape(bt["window"].upper())}</span>
          <span>{html.escape(bt["preset"])}</span>
        </div>
        <div class="stat-grid">
          <div class="stat-cell">
            <div class="stat-label">Win Rate vs Flat DCA</div>
            <div class="stat-val">{html.escape(bt["win_rate"])}</div>
          </div>
          <div class="stat-cell">
            <div class="stat-label">Median Excess Return</div>
            <div class="stat-val">{html.escape(bt["median_excess"])}</div>
          </div>
          <div class="stat-cell">
            <div class="stat-label">Worst Window Spread</div>
            <div class="stat-val" style="color: var(--ink);">{html.escape(bt["worst_window"])}</div>
          </div>
        </div>
      </div>

      {article_html}

      <div class="cta-banner">
        <div>
          <h3>Run Your Own {html.escape(ticker)} Numbers</h3>
          <p>Test custom base parcels, max caps, or subscribe to free midday {html.escape(ticker)} dip alerts.</p>
        </div>
        <div class="cta-actions">
          <a href="./?ticker={html.escape(ticker)}" class="btn-primary">Open {html.escape(ticker)} Calculator &rarr;</a>
          <a href="what-is-modified-dca.html" class="btn-secondary">Full Methodology</a>
        </div>
      </div>

      <section class="faq-sec">
        <h2>Frequently Asked Questions</h2>
        <div class="faq-item">
          <h3>How does Modified DCA size orders for {html.escape(ticker)}?</h3>
          <p>The formula multiplies your base parcel by <code>clamp(1.0 - A * r_21d, 1.0, 6.0)</code> using {html.escape(ticker)}'s trailing 21-trading-day return, with <code>A = 40</code> above the 200-day SMA and <code>A = 15</code> below it, capped at your personal maximum.</p>
        </div>
        <div class="faq-item">
          <h3>Does Modified DCA ever sell {html.escape(ticker)} during rallies?</h3>
          <p>No. Because the multiplier cannot drop below <code>1.0x</code>, rallies simply result in your regular base purchase—never triggering sell orders or Capital Gains Tax events.</p>
        </div>
      </section>

      <section class="directory">
        <div class="kicker">ETF Research Guides</div>
        <div class="etf-links">
          {sibling_links}
        </div>
      </section>
    </article>
  </main>

  <footer>
    <div class="container footer-inner">
      <span class="mono">MDCA RESEARCH &bull; {html.escape(ticker)} &bull; UPDATED {today_iso}</span>
      <span><a href="what-is-modified-dca.html" style="color: var(--ink-secondary); text-decoration: none;">Methodology</a> &bull; Mathematical sizing tool only, not financial advice</span>
    </div>
  </footer>

  <script>
    const TICKER = "{html.escape(ticker)}";
    fetch(`./market_status.json?t=${{Date.now()}}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {{
        const badge = document.getElementById("live-badge");
        const match = (data?.tickers || []).find((t) => t.ticker === TICKER);
        if (!match) {{
          badge.innerHTML = `Alert Run: <strong>Midday AEST</strong>`;
          return;
        }}
        const sign = match.return_21d_pct > 0 ? "+" : "";
        badge.innerHTML = `Live 21d: <strong>${{sign}}${{match.return_21d_pct.toFixed(2)}}% (${{match.multiplier.toFixed(2)}}x)</strong>`;
      }})
      .catch(() => {{}});
  </script>
</body>
</html>
"""


def build_sitemap_and_robots(all_etfs: list[dict], today_iso: str) -> None:
    static_urls = [
        (f"{BASE_URL}/", "1.0", "daily"),
        (f"{BASE_URL}/what-is-modified-dca.html", "0.9", "weekly"),
    ]
    etf_urls = [(f"{BASE_URL}/{item['slug']}", "0.85", "weekly") for item in all_etfs]

    url_entries = "\n".join(
        f"""  <url>
    <loc>{loc}</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>{freq}</changefreq>
    <priority>{prio}</priority>
  </url>"""
        for loc, prio, freq in (static_urls + etf_urls)
    )

    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{url_entries}
</urlset>
"""
    Path("sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    robots_txt = f"""User-agent: *
Allow: /
Disallow: /dashboard.html

Sitemap: {BASE_URL}/sitemap.xml
"""
    Path("robots.txt").write_text(robots_txt, encoding="utf-8")


def main() -> None:
    all_etfs = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    today_iso = dt.date.today().isoformat()

    for etf in all_etfs:
        html_out = render_page(etf, all_etfs, today_iso)
        Path(etf["slug"]).write_text(html_out, encoding="utf-8")
        print(f"Generated {etf['slug']} ({etf['ticker']})")

    build_sitemap_and_robots(all_etfs, today_iso)
    print("Generated sitemap.xml and robots.txt")


if __name__ == "__main__":
    main()
