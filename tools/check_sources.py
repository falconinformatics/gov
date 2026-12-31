"""Ask every source for real data and report which ones work today.

    python tools/check_sources.py              # all sources
    python tools/check_sources.py uk france    # only these
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as OutOfTime

from gov import catalog
from gov.errors import GovError
from gov.places import get_country
from gov.sources import KeyNeeded, Scope, all_sources

DEADLINE = 55
INDICATORS = {"worldbank": "SP.POP.TOTL", "who": "WHOSIS_000001", "imf": "NGDP_RPCH", "unsdg": "SI_POV_DAY1", "unesco": "CR.1",
              "ilo": "UNE_DEAP_SEX_AGE_RT_A", "eurostat": "une_rt_a", "owid": "life-expectancy"}


def check(source):
    started, stage = time.time(), "search"
    try:
        country = get_country(source.country) if source.country else None
        found = source.search(Scope(query="" if source.key != "owid" else "population", country=country), 8, 0)
        health = source.search(Scope(category="health", country=country), 8, 0)
        stage = "open"
        if source.key in INDICATORS:
            ids = [source.make_id(INDICATORS[source.key])]
        else:
            ids = [d.id for d in (*found.items, *health.items) if d.opens][:5]
        problem = "nothing to open"
        for dataset_id in ids:
            try:
                data = catalog.load(dataset_id, "Germany" if source.key in INDICATORS else None)
                return "ok", f"{found.total:>7} found, {health.total:>6} health; opened {len(data)} x {len(data.columns)}", time.time() - started
            except KeyNeeded:
                return "key", f"{found.total:>7} found; needs a free key to open files", time.time() - started
            except GovError as error:
                problem = str(error)
        return "OPEN?", f"{found.total:>7} found; {problem}", time.time() - started
    except Exception as error:  # noqa: BLE001 - this tool reports every kind of failure
        return "FAIL", f"{stage}: {type(error).__name__}: {error}", time.time() - started


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    wanted = sys.argv[1:]
    sources = [s for s in all_sources() if not wanted or s.key in wanted]
    pool = ThreadPoolExecutor(24)
    jobs = {pool.submit(check, s): s for s in sources}
    counts = {}
    try:
        for job in as_completed(jobs, timeout=DEADLINE):
            state, text, seconds = job.result()
            counts[state] = counts.get(state, 0) + 1
            print(f"{state:<6}{jobs[job].key:<20}{seconds:5.1f}s  {text[:170]}", flush=True)
    except OutOfTime:
        for job, source in jobs.items():
            if not job.done():
                print(f"SLOW  {source.key}", flush=True)
    print(counts, flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
