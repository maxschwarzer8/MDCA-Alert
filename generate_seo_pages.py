import datetime as dt
import html
import json
from pathlib import Path

BASE_URL = "https://modifieddca.com"
DATA_FILE = Path("etf_pages_data.json")


def render_page(etf: dict, all_etfs: list[dict], today_iso: str) -> str:
    ticker = etf["ticker"]
    slug = etf["slug"]
    currency = etf["currency"]
    canonical = f"{BASE_URL}/{slug}"
    bt = etf["backtest"]

    # Cross-link pills for all other ETFs so Google crawls every page cleanly
    sibling_links = "\n".join(
        f'<a href="{item["slug"]}" class="etf-link{" active" if item["slug"] == slug else ""}">{html.escape(item["ticker"])}</a>'
        for item in all_etfs
    )

    schema_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebApplication",
                    "name": f"{ticker} Modified DCA Calculator",
                    "url": canonical,
                    "applicationCategory": "FinanceApplication",
                    "operatingSystem": "Web",
                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": currency},
                    "description": etf["subtitle"],
                },
                {
                    "@type": "FAQPage",
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": f"How does Modified DCA work for {ticker}?",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": f"Modified DCA calculates multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0) using {ticker}'s trailing 21-day return and 200-day SMA regime (A=40 above 200-SMA, A=15 below 200-SMA), then multiplies your base order up to your personal cap.",
                            },
                        },
                        {
                            "@type": "Question",
                            "name": f"Does Modified DCA ever tell you to sell {ticker}?",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": "No. The multiplier has a 1.0x buy-only floor, so rallies simply result in your normal base buy without triggering Capital Gains Tax events.",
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
  <title>{html.escape(etf["headline"])} | MDCA</title>
  <meta name="description" content="{html.escape(etf["subtitle"])}" />
  <link rel="canonical" href="{canonical}" />
  <link rel="icon" type="image/svg+xml" href="./favicon.svg" />

  <meta property="og:type" content="website" />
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
      font-family: var(--font-sans); line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{ width: 100%; max-width: 1040px; margin: 0 auto; padding: 0 24px; }}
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

    main {{ padding: 48px 0 84px; }}
    .kicker {{
      font-family: var(--font-mono); font-size: 11.5px; letter-spacing: 0.08em;
      text-transform: uppercase; color: var(--accent); margin-bottom: 10px;
    }}
    h1 {{
      font-size: 34px; line-height: 1.18; font-weight: 600;
      letter-spacing: -0.03em; margin-bottom: 14px;
    }}
    @media (max-width: 600px) {{ h1 {{ font-size: 26px; }} }}
    .lead {{ font-size: 16px; color: var(--ink-secondary); max-width: 68ch; margin-bottom: 24px; }}

    .meta-bar {{
      display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 34px;
      font-family: var(--font-mono); font-size: 12px;
    }}
    .meta-pill {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 5px; padding: 6px 11px; color: var(--ink-secondary);
    }}
    .meta-pill strong {{ color: var(--ink); }}

    .grid {{
      display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 28px; align-items: start;
    }}
    @media (max-width: 840px) {{ .grid {{ grid-template-columns: 1fr; }} }}

    .panel {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 8px; padding: 26px;
    }}
    .card-heading {{ font-size: 19px; font-weight: 600; margin-bottom: 6px; }}
    .card-sub {{ font-size: 13.5px; color: var(--ink-muted); margin-bottom: 20px; }}
    .mono {{ font-family: var(--font-mono); font-variant-numeric: tabular-nums; }}

    .sim-row {{ margin-bottom: 18px; }}
    .sim-label {{
      display: flex; justify-content: space-between; font-size: 13px;
      color: var(--ink-secondary); margin-bottom: 8px;
    }}
    input[type="range"] {{
      width: 100%; accent-color: var(--accent); cursor: pointer;
    }}
    .split {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 16px; }}
    label {{ display: block; font-size: 12.5px; color: var(--ink-secondary); margin-bottom: 5px; }}
    input[type="number"] {{
      width: 100%; height: 38px; padding: 0 11px; font-family: var(--font-mono);
      font-size: 13.5px; color: var(--ink); background: var(--bg);
      border: 1px solid var(--border); border-radius: 5px;
    }}
    .segmented {{
      display: grid; grid-template-columns: 1fr 1fr; gap: 4px;
      background: var(--bg); border: 1px solid var(--border); border-radius: 6px; padding: 4px;
    }}
    .seg-btn {{
      background: transparent; border: 1px solid transparent; border-radius: 4px;
      padding: 8px; font-size: 12px; color: var(--ink-muted); cursor: pointer;
    }}
    .seg-btn.active {{
      background: var(--surface-elevated); border-color: var(--border-strong); color: var(--ink);
    }}
    .result-box {{
      margin-top: 20px; padding: 16px 18px; background: var(--bg);
      border: 1px solid var(--border-strong); border-radius: 6px;
    }}
    .result-top {{ display: flex; justify-content: space-between; align-items: baseline; }}
    .result-amt {{ font-family: var(--font-mono); font-size: 26px; font-weight: 600; color: var(--accent); }}
    .result-sub {{
      margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--border);
      font-family: var(--font-mono); font-size: 11.5px; color: var(--ink-muted);
      display: flex; justify-content: space-between;
    }}

    .cta-btn {{
      display: flex; align-items: center; justify-content: center;
      width: 100%; height: 42px; margin-top: 18px;
      background: var(--ink); color: var(--bg); border-radius: 5px;
      font-size: 13.5px; font-weight: 600; text-decoration: none;
    }}
    .cta-btn:hover {{ opacity: 0.92; }}

    .stat-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 16px 0; }}
    .stat-cell {{
      background: var(--bg); border: 1px solid var(--border);
      border-radius: 6px; padding: 12px;
    }}
    .stat-label {{ font-size: 11px; color: var(--ink-muted); font-family: var(--font-mono); }}
    .stat-val {{ font-size: 18px; font-weight: 600; font-family: var(--font-mono); color: var(--accent); margin-top: 4px; }}

    .prose {{ font-size: 14px; color: var(--ink-secondary); line-height: 1.65; margin-top: 14px; }}
    .formula-box {{
      margin-top: 16px; padding: 14px; background: var(--bg); border: 1px solid var(--border);
      border-radius: 6px; font-family: var(--font-mono); font-size: 12.5px; color: var(--ink);
    }}

    .directory {{
      margin-top: 56px; padding-top: 32px; border-top: 1px solid var(--border);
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
        <a href="./">Main Calculator</a>
        <a href="what-is-modified-dca.html">Research &amp; Guide</a>
        <a href="dashboard.html">Manage Subscription</a>
      </nav>
    </div>
  </header>

  <main>
    <div class="container">
      <div class="kicker">{html.escape(etf["exchange"])} &bull; {html.escape(ticker)} &bull; {html.escape(currency)}</div>
      <h1>{html.escape(etf["headline"])}</h1>
      <p class="lead">{html.escape(etf["subtitle"])}</p>

      <div class="meta-bar">
        <div class="meta-pill">Fund: <strong>{html.escape(etf["name"])}</strong></div>
        <div class="meta-pill">MER: <strong>{html.escape(etf["mer"])}</strong></div>
        <div class="meta-pill">Currency: <strong>{html.escape(currency)}</strong></div>
        <div class="meta-pill" id="live-badge">Live Signal: <strong>Loading...</strong></div>
      </div>

      <div class="grid">
        <!-- Interactive ETF Calculator -->
        <section class="panel">
          <h2 class="card-heading">{html.escape(ticker)} Parcel Simulator</h2>
          <p class="card-sub">Adjust trailing 21-day return or regime to preview your calculated buy parcel.</p>

          <div class="split">
            <div>
              <label for="base-input">Base Order ({html.escape(currency)})</label>
              <input type="number" id="base-input" value="100" min="1" step="1" />
            </div>
            <div>
              <label for="cap-input">Max Cap ({html.escape(currency)})</label>
              <input type="number" id="cap-input" value="500" min="1" step="1" />
            </div>
          </div>

          <div class="sim-row">
            <div class="sim-label">
              <span>{html.escape(ticker)} 21-Day Return</span>
              <span class="mono" id="ret-label" style="color: var(--ink); font-weight: 600;">-3.0%</span>
            </div>
            <input type="range" id="ret-slider" min="-15" max="10" step="0.5" value="-3" />
          </div>

          <div class="sim-row">
            <div class="sim-label"><span>200-Day Moving Average Regime</span></div>
            <div class="segmented">
              <button type="button" class="seg-btn active" id="btn-above">Above 200-SMA (A = 40)</button>
              <button type="button" class="seg-btn" id="btn-below">Below 200-SMA (A = 15)</button>
            </div>
          </div>

          <div class="result-box">
            <div class="result-top">
              <span style="font-size: 13px; color: var(--ink-secondary);">Calculated Order</span>
              <span class="result-amt" id="order-out">$220.00 {html.escape(currency)}</span>
            </div>
            <div class="result-sub">
              <span id="formula-out">$100 base &times; 2.20x</span>
              <span id="cap-out">Cap: $500</span>
            </div>
          </div>

          <a href="./?ticker={html.escape(ticker)}#signup-form" class="cta-btn">
            Automate Free {html.escape(ticker)} Email Alerts &rarr;
          </a>
        </section>

        <!-- Empirical Backtest & Strategy Rationale -->
        <aside class="panel">
          <h2 class="card-heading">Why Modified DCA for {html.escape(ticker)}?</h2>
          <p class="card-sub">{html.escape(bt["window"])} &bull; {html.escape(bt["preset"])}</p>

          <div class="stat-grid">
            <div class="stat-cell">
              <div class="stat-label">Win Rate vs DCA</div>
              <div class="stat-val">{html.escape(bt["win_rate"])}</div>
            </div>
            <div class="stat-cell">
              <div class="stat-label">Median Excess</div>
              <div class="stat-val">{html.escape(bt["median_excess"])}</div>
            </div>
            <div class="stat-cell">
              <div class="stat-label">Worst Window</div>
              <div class="stat-val" style="color: var(--ink);">{html.escape(bt["worst_window"])}</div>
            </div>
          </div>

          <p class="prose">{html.escape(etf["why_mdca"])}</p>

          <div class="formula-box">
            multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0)<br />
            order = min(cap, round(base * multiplier, 2))
          </div>

          <p class="prose" style="font-size: 12px; color: var(--ink-muted);">
            Updated {today_iso}. User-configured mathematical sizing tool only&mdash;not financial advice.
          </p>
        </aside>
      </div>

      <section class="directory">
        <div class="kicker">Supported ETF Calculators</div>
        <div class="etf-links">
          {sibling_links}
        </div>
      </section>
    </div>
  </main>

  <footer>
    <div class="container footer-inner">
      <span class="mono">MDCA ALERT ENGINE &bull; {html.escape(ticker)}</span>
      <span><a href="what-is-modified-dca.html" style="color: var(--ink-secondary); text-decoration: none;">Methodology</a> &bull; Not Financial Advice</span>
    </div>
  </footer>

  <script>
    const TICKER = "{html.escape(ticker)}";
    const CURRENCY = "{html.escape(currency)}";
    const slider = document.getElementById("ret-slider");
    const retLabel = document.getElementById("ret-label");
    const baseIn = document.getElementById("base-input");
    const capIn = document.getElementById("cap-input");
    const orderOut = document.getElementById("order-out");
    const formulaOut = document.getElementById("formula-out");
    const capOut = document.getElementById("cap-out");
    const btnAbove = document.getElementById("btn-above");
    const btnBelow = document.getElementById("btn-below");
    let sensA = 40;

    function recalc() {{
      const pct = parseFloat(slider.value);
      const base = Math.max(1, parseFloat(baseIn.value) || 100);
      const cap = Math.max(base, parseFloat(capIn.value) || 500);
      const mult = Math.min(6.0, Math.max(1.0, 1.0 - sensA * (pct / 100)));
      const raw = Math.round(base * mult * 100) / 100;
      const finalAmt = Math.min(cap, raw);
      retLabel.textContent = `${{pct > 0 ? "+" : ""}}${{pct.toFixed(1)}}%`;
      orderOut.textContent = `$${{finalAmt.toFixed(2)}} ${{CURRENCY}}`;
      formulaOut.textContent = `$${{base}} base × ${{mult.toFixed(2)}}x${{raw > cap ? " (capped)" : ""}}`;
      capOut.textContent = `Cap: $${{cap}}`;
    }}

    slider.addEventListener("input", recalc);
    baseIn.addEventListener("input", recalc);
    capIn.addEventListener("input", recalc);
    btnAbove.addEventListener("click", () => {{
      sensA = 40;
      btnAbove.classList.add("active");
      btnBelow.classList.remove("active");
      recalc();
    }});
    btnBelow.addEventListener("click", () => {{
      sensA = 15;
      btnBelow.classList.add("active");
      btnAbove.classList.remove("active");
      recalc();
    }});
    recalc();

    // Auto-load live market_status.json reading if this ticker is tracked
    fetch(`./market_status.json?t=${{Date.now()}}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {{
        const badge = document.getElementById("live-badge");
        const match = (data?.tickers || []).find((t) => t.ticker === TICKER);
        if (!match) {{
          badge.innerHTML = `Schedule: <strong>Midday AEST</strong>`;
          return;
        }}
        const sign = match.return_21d_pct > 0 ? "+" : "";
        badge.innerHTML = `Live 21d: <strong>${{sign}}${{match.return_21d_pct.toFixed(2)}}% (${{match.multiplier.toFixed(2)}}x)</strong>`;
        slider.value = Math.max(-15, Math.min(10, match.return_21d_pct)).toFixed(1);
        if (match.above_sma) btnAbove.click();
        else btnBelow.click();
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
