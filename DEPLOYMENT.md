# Hosting Comet continuously

Comet is configured to run as a production web service. Its search index is
stored in SQLite, so the database must be placed on persistent storage.

## Render deployment

1. Create a new GitHub repository and upload this folder, including
   `comet.db`, `Dockerfile`, and `render.yaml`.
2. In Render, select **New +** → **Blueprint**, then select that repository.
3. Accept the generated `comet-search` web service. Add a **persistent disk**
   mounted at `/var/data` if it was not created by the blueprint.
4. Deploy it. On its first start, Comet automatically expands the bundled
   index into `/var/data/comet.db`; it then uses that persistent copy on every
   restart.
5. Choose an always-on paid instance, deploy, and use the generated HTTPS URL.

## Updating the index

Run `crawl.py` against a copy of the database, test it locally, then replace
the database on the persistent disk during a short maintenance window. Do not
run multiple crawlers against the live SQLite file.

## Local run

`py -m pip install -r requirements.txt`

`py app.py`
