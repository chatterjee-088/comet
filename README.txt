COMET

FILES
app.py             Comet homepage and local search
crawl.py           Website crawler
requirements.txt   Python packages
comet.db           Created automatically when you crawl a site

SET UP (Windows)
1. Open Command Prompt in this folder.
2. Run: py -m pip install -r requirements.txt

ADD A WEBSITE
py crawl.py https://www.example.org --max-pages 25 --max-depth 1

Comet stays on the starting website's hostname, checks robots.txt, and waits
between requests. Only crawl sites whose rules permit it.

START COMET
py app.py

Then open http://127.0.0.1:5000 in your browser.

Comet searches its own local index. It does not query another search engine.

HOST ONLINE 24/7
The project includes a Docker configuration and Render Blueprint for an
always-on deployment with persistent storage. See DEPLOYMENT.md. A paid Render
web service is required because the local search index must persist across
restarts; free services can sleep and do not support persistent disks.
