# GrowthOS

**Cybersecurity prospecting, built around one question: who should I talk to first?**

I built GrowthOS with AI assistance for a workflow I use in cybersecurity marketing. Given an account and a suspected pain point, it produces a one-page brief: the role to approach, the evidence behind the recommendation, a discovery question, and a practical first step. It does not assume a company has a problem or guess who owns a purchase.

[Watch the 28-second product trailer](demo/growthos-trailer.mp4)

## Try the demo

Open `index.html` in Safari, Chrome, or another modern browser. No install, account, or key is needed for the built-in examples.

- **Axis Bank:** Start with vulnerability management and ask how findings are tracked to closure.
- **Apollo Hospitals:** Start with group information security and ask how hospital teams document audit evidence.
- **Reliance Digital:** Start with retail store IT. The demo leaves the named operational owner unverified.
- **Deal Mapping:** Use the Microsoft example and mock notes to see the difference between a public title, a role stated in deal notes, and an unknown.

Each sourced demo links to public references. Company names illustrate the workflow, not customer relationships, confirmed pain points, or endorsements. Drafts are editable and nothing is sent automatically.

## Optional local server

Requires Python 3.9 or later. From this folder:

```sh
python3 growthos.py
```

Open `http://127.0.0.1:8765`. Use **Settings** in the app for setup. The server reads optional, authorized credentials from its environment:

| Connector | Environment variable | Status |
| --- | --- | --- |
| Brave Search | `BRAVE_SEARCH_API_KEY` | Optional public-web search; authenticated lookup not verified in this build |
| Apollo People Search | `APOLLO_API_KEY` | Optional candidate search; authenticated lookup not verified in this build |
| ZoomInfo and 6sense | None | Fictional previews only |

Never put credentials into `index.html`, commit them, or share them. The server does not send demo notes to search providers. Brave results are view-only in the app and excluded from built-in exports. For another company without verified sources, the tool gives role-based discovery guidance rather than inventing a contact.

## What's in this repo

- `index.html`: interface and offline workflows
- `growthos.py`: loopback-only local server
- `public_research.py` / `web_research.py`: public lookup and optional Brave adapter
- `providers.py`: optional Apollo adapter
- `snapshot.json`: sourced Microsoft pilot snapshot
- `demo/`: trailer and poster
