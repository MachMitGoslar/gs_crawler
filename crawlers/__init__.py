"""One folder per crawler, named by its id in crawlers.yaml. The kind follows from the files in it:

- config.yaml  config crawler, run by the generic scraper (worker/workflows/generic)
- workflow.py  own Temporal workflow; the package exports WORKFLOW and ACTIVITIES and is imported as
               crawlers.c_<id> (folder names are no valid module names, see worker/runtime/crawler_import.py)
- script.py    script run unchanged in its own process (worker/workflows/script)
"""
