"""The tool catalogue shown on /tools/. `seed_tools` loads it into the database.

Slugs are fixed on purpose: they are the unique key that makes seeding idempotent, and they
form the public URL /tools/<slug>/. Only tools with status 'live' have a page.
"""

LIVE = 'live'
SOON = 'coming_soon'

TOOLS = [
    ('automation-idea-generator', 'Automation Idea Generator', LIVE,
     'A web app where a solo founder enters their business type and weekly tasks, and gets a ranked list of what to automate first, with estimated hours saved.'),
    ('competitor-snapshot', 'Competitor Snapshot', SOON,
     "A web app where a visitor pastes a competitor's website link and gets a short summary of their pricing, offer, positioning and weak spots."),
    ('idea-finder-from-reddit-pain-points', 'Idea Finder from Reddit pain points', SOON,
     "A web app where a visitor enters a niche or an 'alternative to X' search and gets the most common complaints from Reddit, ranked as product ideas."),
    ('pricing-page-roaster', 'Pricing Page Roaster', SOON,
     'A web app where a visitor pastes their pricing page link and gets a clarity score, what confuses buyers, and a better before-and-after pricing table.'),
    ('website-clarity-audit', 'Website Clarity Audit', SOON,
     'A web app where a visitor pastes their website link and gets a plain-language check of what the site does, how clear the call to action is, and basic SEO fixes.'),
    ('niche-community-finder', 'Niche Community Finder', SOON,
     'A web app where a visitor enters a topic and gets the best Reddit communities for it, with size, activity, posting rules and safe ways to take part.'),
    ('30-day-launch-plan-generator', '30-Day Launch Plan Generator', SOON,
     'A web app where a visitor enters their product and launch goal and gets a day-by-day 30-day plan with posts, outreach and weekly checkpoints.'),
    ('niche-scorecard', 'Niche Scorecard', SOON,
     'A web app where a visitor enters a niche and gets scores for demand, pain and competition, plus a Go, Maybe or No-go verdict.'),
    ('review-voice-miner', 'Review Voice Miner', SOON,
     "A web app where a visitor enters a competitor's name and gets their top customer complaints, loved features and a list of what to build instead."),
    ('offer-idea-from-job-posts', 'Offer Idea from Job Posts', SOON,
     'A web app where a visitor enters a skill and gets the most requested jobs, typical budgets and three ready service packages to sell.'),
    ('seo-brief-generator', 'SEO Brief Generator', SOON,
     'A web app where a visitor enters a keyword and gets a blog outline with headings, common topics, content gaps and FAQs based on the top Google results.'),
    ('tool-comparison-page-maker', 'Tool Comparison Page Maker', SOON,
     'A web app where a visitor enters two or three tool names and gets a fair comparison post with a table, a verdict and spots for affiliate links.'),
    ('tool-stack-recommender', 'Tool Stack Recommender', SOON,
     'A web app where a visitor answers five questions about their business and gets a simple tool stack with monthly costs and a total.'),
    ('first-10-customers-finder', 'First 10 Customers Finder', SOON,
     'A web app where a visitor describes their product and gets Reddit threads where people ask for it, with a helpful draft reply for each.'),
    ('prompt-to-make-scenario', 'Prompt to Make Scenario', SOON,
     'A web app where a visitor describes a workflow in plain words and gets a draft Make automation scenario they can open and connect.'),
    ('call-to-follow-up', 'Call to Follow-up', SOON,
     'A web app where a visitor uploads a call recording and gets a transcript, action items and a ready-to-send follow-up email.'),
    ('proposal-and-invoice-maker', 'Proposal and Invoice Maker', SOON,
     'A web app where a visitor enters a client brief and price and gets a clean proposal and invoice as PDF files to download.'),
    ('price-drop-and-deal-tracker', 'Price Drop and Deal Tracker', SOON,
     'A web app where a visitor saves competitor pricing pages and gets an email or Telegram alert when a price or plan changes.'),
    ('qa-bot-from-website', 'Q&A Bot from Website', SOON,
     'A web app where a visitor enters their website link and gets a chat bot that answers customer questions from their own pages, ready to embed.'),
    ('weekly-niche-newsletter', 'Weekly Niche Newsletter', SOON,
     'A web app where a visitor picks a niche and email, and gets a weekly digest of the most relevant new AI tools and posts.'),
]
