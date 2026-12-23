import datetime as dt
import html
import json
from pathlib import Path

BASE_URL = "https://modifieddca.com"
DATA_FILE = Path("etf_pages_data.json")


def build_guide_nav_links(all_etfs: list[dict], current_slug: str) -> tuple[str, bool]:
    """Generate the Guides dropdown links dynamically from etf_pages_data.json."""
    ordered = sorted(
        all_etfs,
        key=lambda item: (0 if item["slug"] == "ghhf-dca-strategy.html" else 1, item["ticker"]),
    )
    links = []
    in_guides = False
    for item in ordered:
        slug = item["slug"]
        ticker = item["ticker"]
        label = f"{ticker} Strategy" if slug == "ghhf-dca-strategy.html" else f"{ticker} Guide"
        is_active = slug == current_slug
        if is_active:
            in_guides = True
        cls = ' class="active"' if is_active else ""
        links.append(f'<a href="{html.escape(slug)}"{cls}>{html.escape(label)}</a>')
    return "\n            ".join(links), in_guides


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

    guide_nav_links, in_guides = build_guide_nav_links(all_etfs, slug)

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
  <link rel="icon" type="image/svg+xml" href="https://modifieddca.com/favicon.svg" />
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(etf["headline"])} | MDCA Research</title>
  <meta name="description" content="{html.escape(etf["subtitle"])}" />
  <link rel="canonical" href="{canonical}" />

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
      --bg: #08080a;
      --surface: #121215;
      --surface-elevated: #18181c;
      --border: #242429;
      --border-strong: #36363e;
      --ink: #f4f4f5;
      --ink-secondary: #b4b4bc;
      --ink-muted: #7c7c86;
      --accent: #10b981;
      --accent-dim: rgba(16, 185, 129, 0.1);
      --accent-border: rgba(16, 185, 129, 0.32);
      --font-sans: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
      --font-mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, monospace;
      --shadow-card: 0 12px 36px rgba(0, 0, 0, 0.38), inset 0 1px 0 rgba(255, 255, 255, 0.04);
    }}
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{ scroll-behavior: smooth; width: 100%; max-width: 100%; overflow-x: clip; }}
    body {{
      width: 100%; max-width: 100%; overflow-x: clip;
      background-color: var(--bg); color: var(--ink);
      font-family: var(--font-sans); line-height: 1.7;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{ width: 100%; max-width: 1120px; margin: 0 auto; padding: 0 28px; }}
    .article-wrap {{ width: 100%; max-width: 760px; margin: 0 auto; padding: 0 24px; }}

    .header-inner {{
      display: flex; align-items: center; justify-content: space-between;
      min-height: 64px; padding: 10px 0; flex-wrap: wrap; gap: 10px 20px;
    }}
    .brand {{
      display: flex; align-items: center; gap: 10px; font-weight: 700;
      font-size: 13.5px; letter-spacing: 0.03em; color: var(--ink);
      text-decoration: none; white-space: nowrap;
    }}
    .brand-dot {{
      width: 8px; height: 8px; border-radius: 50%; background: var(--accent);
      box-shadow: 0 0 12px rgba(16, 185, 129, 0.75); flex-shrink: 0;
    }}
    .nav-links {{ display: flex; align-items: center; gap: 10px 22px; flex-wrap: wrap; font-size: 13px; max-width: 100%; }}
    .nav-links a {{ color: var(--ink-secondary); text-decoration: none; transition: color 0.15s; white-space: nowrap; }}
    .nav-links a:hover, .nav-links a.active {{ color: var(--ink); }}

    main {{ padding: 52px 0 88px; }}
    .kicker {{
      font-family: var(--font-mono); font-size: 11.5px; letter-spacing: 0.08em;
      text-transform: uppercase; color: var(--accent); margin-bottom: 12px;
    }}
    h1 {{
      font-size: 36px; line-height: 1.18; font-weight: 700;
      letter-spacing: -0.03em; margin-bottom: 16px;
    }}
    @media (max-width: 600px) {{
      .container, .article-wrap {{ padding: 0 16px; }}
      h1 {{ font-size: 27px; }}
    }}
    .lead {{ font-size: 17px; color: var(--ink-secondary); line-height: 1.65; margin-bottom: 24px; }}

    .meta-bar {{
      display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 32px;
      font-family: var(--font-mono); font-size: 12px;
    }}
    .meta-pill {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 6px; padding: 6px 11px; color: var(--ink-secondary);
    }}
    .meta-pill strong {{ color: var(--ink); }}

    .summary-card {{
      background: linear-gradient(180deg, rgba(255, 255, 255, 0.022) 0%, rgba(255, 255, 255, 0) 28%), var(--surface);
      border: 1px solid var(--border); border-radius: 12px;
      padding: 22px 24px; margin-bottom: 42px; box-shadow: var(--shadow-card);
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
      border-radius: 8px; padding: 12px 14px;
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
      border-radius: 8px; font-family: var(--font-mono); font-size: 13px; color: var(--ink);
    }}

    .cta-banner {{
      margin: 44px 0; padding: 26px;
      background: linear-gradient(135deg, rgba(16, 185, 129, 0.07) 0%, rgba(18, 18, 21, 0.96) 60%);
      border: 1px solid var(--accent-border); border-radius: 12px;
      display: flex; align-items: center; justify-content: space-between;
      flex-wrap: wrap; gap: 18px; box-shadow: var(--shadow-card);
    }}
    .cta-banner h3 {{ font-size: 18px; font-weight: 600; margin-bottom: 4px; }}
    .cta-banner p {{ font-size: 13.5px; color: var(--ink-secondary); }}
    .cta-actions {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .btn-primary {{
      display: inline-flex; align-items: center; justify-content: center;
      height: 40px; padding: 0 18px; background: var(--ink); color: var(--bg);
      border-radius: 6px; font-size: 13.5px; font-weight: 600; text-decoration: none;
    }}
    .btn-secondary {{
      display: inline-flex; align-items: center; justify-content: center;
      height: 40px; padding: 0 16px; background: var(--bg); color: var(--ink);
      border: 1px solid var(--border-strong); border-radius: 6px;
      font-size: 13.5px; font-weight: 500; text-decoration: none;
    }}

    .faq-sec {{
      margin-top: 44px; padding-top: 32px; border-top: 1px solid var(--border);
    }}
    .faq-sec h2 {{ font-size: 20px; margin-bottom: 18px; }}
    .faq-item {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 8px; padding: 18px 20px; margin-bottom: 12px;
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
      border-radius: 6px; color: var(--ink-secondary); text-decoration: none;
    }}
    .etf-link:hover, .etf-link.active {{
      border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim);
    }}

    footer {{
      border-top: 1px solid var(--border); padding: 28px 0;
      font-size: 12px; color: var(--ink-muted);
    }}
    .footer-inner {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; }}

    /* MDCA-NAV-START */
    /* MDCA Shared Backdrop & Header */
    body {{
      background-color: var(--bg, #08080a);
      background-image:
        radial-gradient(ellipse 80% 420px at 50% -60px, rgba(16, 185, 129, 0.11), transparent 70%),
        radial-gradient(ellipse 50% 300px at 85% 180px, rgba(56, 189, 248, 0.05), transparent 70%);
      background-repeat: no-repeat;
    }}
    header {{
      position: sticky !important;
      top: 0 !important;
      z-index: 40;
      border-bottom: 1px solid rgba(255, 255, 255, 0.06);
      background: rgba(8, 8, 10, 0.78) !important;
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
    }}

    /* MDCA Shared Header Dropdown */
    .nav-dropdown {{ position: relative; display: inline-flex; align-items: center; }}
    .nav-drop-btn {{
      background: none; border: none; color: var(--ink-secondary, #b4b4bc);
      font: inherit; cursor: pointer; padding: 0; white-space: nowrap;
    }}
    .nav-drop-btn:hover, .nav-drop-btn.active {{ color: var(--ink, #f4f4f5); }}
    .nav-menu {{
      display: none; position: absolute; top: calc(100% + 8px); right: 0;
      min-width: 215px; max-height: 75vh; overflow-y: auto;
      background: var(--surface-elevated, #18181c);
      border: 1px solid var(--border-strong, #36363e);
      border-radius: 8px; padding: 6px; z-index: 80;
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.55);
    }}
    .nav-dropdown.open .nav-menu,
    .nav-dropdown:hover .nav-menu,
    .nav-dropdown:focus-within .nav-menu {{ display: flex; flex-direction: column; gap: 2px; }}
    .nav-group-label {{
      font-family: var(--font-mono, monospace); font-size: 10px;
      text-transform: uppercase; letter-spacing: 0.08em;
      color: var(--ink-muted, #7c7c86); padding: 6px 10px 2px;
    }}
    .nav-menu a {{ padding: 6px 10px; border-radius: 6px; font-size: 12.5px; }}
    .nav-menu a:hover, .nav-menu a.active {{
      background: rgba(255, 255, 255, 0.06); color: var(--ink, #f4f4f5);
    }}

    /* MDCA Mobile Header Fixes */
    @media (max-width: 768px) {{
      header {{ max-height: none; overflow: visible; }}
      .header-inner {{
        flex-direction: column; align-items: stretch;
        gap: 8px; min-height: 0; padding: 8px 0;
      }}
      .brand {{ font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; }}
      .nav-links {{
        display: flex; flex-wrap: nowrap; overflow-x: auto;
        -webkit-overflow-scrolling: touch; scrollbar-width: none;
        gap: 14px; padding-bottom: 2px; font-size: 12px;
      }}
      .nav-links::-webkit-scrollbar {{ display: none; }}
      .nav-links a, .nav-drop-btn {{
        flex: 0 0 auto; min-height: 34px;
        display: inline-flex; align-items: center; white-space: nowrap;
      }}
      .nav-dropdown:hover .nav-menu,
      .nav-dropdown:focus-within .nav-menu {{ display: none; }}
      .nav-dropdown.open .nav-menu {{
        display: flex; flex-direction: column; gap: 2px;
        position: fixed; left: 12px; right: 12px;
        top: var(--mdca-header-bottom, 92px); min-width: 0;
        max-height: calc(100dvh - var(--mdca-header-bottom, 92px) - 16px);
        overflow-y: auto;
      }}
    }}
    /* MDCA-NAV-END */
  </style>
</head>
<body>
  <header>
    <div class="container header-inner">
      <a href="./" class="brand">
        <span class="brand-dot"></span>
        <span>Modified Dollar Cost Averaging</span>
      </a>
      <nav class="nav-links" aria-label="Primary">
        <a href="./">Calculator</a>
        <a href="backtest.html">Backtester</a>
        <a href="strategies.html">Strategy Guide</a>
        <a href="what-is-modified-dca.html">What Is Modified DCA?</a>
        <div class="nav-dropdown">
          <button type="button" class="nav-drop-btn{" active" if in_guides else ""}">Guides &#9662;</button>
          <div class="nav-menu">
            <div class="nav-group-label">Guides</div>
            {guide_nav_links}
          </div>
        </div>
        <a href="./#tiers">Plans</a>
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

  <script data-mdca-nav>
    (() => {{
      if (window.__mdcaNavBound) return;
      window.__mdcaNavBound = true;

      const closeAll = () =>
        document.querySelectorAll(".nav-dropdown.open").forEach((d) => d.classList.remove("open"));

      const syncHeaderOffset = () => {{
        const hdr = document.querySelector("header");
        if (!hdr) return;
        const bottom = Math.round(hdr.getBoundingClientRect().bottom);
        document.documentElement.style.setProperty("--mdca-header-bottom", `${{bottom + 6}}px`);
      }};

      document.addEventListener("click", (e) => {{
        const btn = e.target.closest(".nav-drop-btn");
        if (btn) {{
          const drop = btn.closest(".nav-dropdown");
          const willOpen = !drop.classList.contains("open");
          closeAll();
          if (willOpen) {{
            syncHeaderOffset();
            drop.classList.add("open");
          }}
          return;
        }}
        if (!e.target.closest(".nav-dropdown")) closeAll();
      }});

      document.addEventListener("keydown", (e) => {{
        if (e.key === "Escape") closeAll();
      }});

      window.addEventListener("scroll", closeAll, {{ passive: true }});
      window.addEventListener("resize", syncHeaderOffset, {{ passive: true }});
    }})();
  </script>
</body>
</html>
"""


def build_sitemap_and_robots(all_etfs: list[dict], today_iso: str) -> None:
    static_urls = [
        (f"{BASE_URL}/", "1.0", "daily"),
        (f"{BASE_URL}/backtest.html", "0.9", "weekly"),
        (f"{BASE_URL}/strategies.html", "0.9", "weekly"),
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
