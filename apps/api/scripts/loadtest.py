"""Controlled load test against a running ORBIT API and its workers.

Creates a throwaway organization and workflow, starts N executions with bounded
concurrency, waits for all to finish, then checks integrity: every run terminal, none lost,
none duplicated (one execution per Idempotency-Key, each step run once).

    uv run python scripts/loadtest.py --base http://127.0.0.1:8001 --runs 300 --concurrency 20

Profiles (docs/OPERATIONS.md): smoke 50/5, standard 300/20, wide 200/10 with --nodes 30.
It never deletes anything; the organization slug is printed so it can be removed later.
"""

import argparse
import asyncio
import statistics
import time
import uuid
from typing import Any

import httpx


def _definition(nodes: int) -> dict[str, Any]:
    chain = [{"id": "start", "type": "trigger.manual", "name": "Start", "config": {}}]
    edges = []
    for i in range(nodes):
        nid = f"n{i}"
        chain.append(
            {
                "id": nid,
                "type": "data.set_variable",
                "name": nid,
                "config": {"name": nid, "value": "{{ nodes.start.output.seq }}"},
            }
        )
        edges.append({"id": f"e{i}", "source": chain[-2]["id"], "target": nid})
    return {"nodes": chain, "edges": edges}


async def main(args: argparse.Namespace) -> None:
    headers = {"Authorization": f"Bearer {args.key}"} if args.key else {}
    async with httpx.AsyncClient(base_url=args.base, headers=headers, timeout=30) as c:
        slug = f"load-{uuid.uuid4().hex[:8]}"
        org = (await c.post("/api/v1/organizations", json={"name": slug, "slug": slug})).json()
        base = f"/api/v1/organizations/{org['id']}"
        wf = (
            await c.post(
                f"{base}/workflows", json={"name": "load", "definition": _definition(args.nodes)}
            )
        ).json()
        (await c.post(f"{base}/workflows/{wf['id']}/publish")).raise_for_status()

        gate = asyncio.Semaphore(args.concurrency)
        latencies: list[float] = []
        ids: dict[str, str] = {}

        async def start(seq: int) -> None:
            key = f"{slug}-{seq}"
            async with gate:
                t = time.perf_counter()
                r = await c.post(
                    f"{base}/workflows/{wf['id']}/executions",
                    json={"input": {"seq": seq}},
                    headers={"Idempotency-Key": key},
                )
                latencies.append(time.perf_counter() - t)
                r.raise_for_status()
                ids[key] = r.json()["id"]
                if args.replay:  # a client retry must return the same execution
                    again = await c.post(
                        f"{base}/workflows/{wf['id']}/executions",
                        json={"input": {"seq": seq}},
                        headers={"Idempotency-Key": key},
                    )
                    if again.json()["id"] != ids[key]:
                        raise RuntimeError(f"duplicate execution for key {key}")

        t0 = time.perf_counter()
        await asyncio.gather(*(start(i) for i in range(args.runs)))
        submitted = time.perf_counter() - t0

        while True:
            ops = (await c.get(f"{base}/operations", params={"hours": 1})).json()
            states = {r["status"]: r["n"] for r in ops["organization"]["executions"]}
            done = sum(n for s, n in states.items() if s != "RUNNING")
            if done >= args.runs or time.perf_counter() - t0 > args.timeout:
                break
            await asyncio.sleep(0.5)
        total = time.perf_counter() - t0

        details = [
            (await c.get(f"{base}/executions/{eid}")).json() for eid in list(ids.values())[:50]
        ]
        bad_steps = [
            d["id"]
            for d in details
            if len(d["steps"]) != args.nodes + 1
            or any(s["attempt"] > 1 or s["status"] != "COMPLETED" for s in d["steps"])
        ]
        lat = sorted(latencies)
        print(f"organization slug     {slug}")
        print(f"runs x nodes          {args.runs} x {args.nodes}")
        print(f"distinct executions   {len(set(ids.values()))} (keys {len(ids)})")
        print(f"final states          {states}")
        print(f"submit time           {submitted:.2f}s ({args.runs / submitted:.1f} runs/s)")
        print(
            f"trigger latency       p50 {statistics.median(lat) * 1000:.0f} ms, "
            f"p95 {lat[int(len(lat) * 0.95) - 1] * 1000:.0f} ms"
        )
        print(
            f"end to end            {total:.2f}s ({args.runs / total:.1f} runs/s, "
            f"{args.runs * (args.nodes + 1) / total:.0f} steps/s)"
        )
        print(f"sampled step anomalies {len(bad_steps)} of {len(details)}")
        ok = (
            states.get("COMPLETED") == args.runs
            and not bad_steps
            and len(set(ids.values())) == args.runs
        )
        print("RESULT                ", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", default="http://127.0.0.1:8001")
    p.add_argument("--key", default=None, help="API key when ORBIT_AUTH_REQUIRED is on")
    p.add_argument("--runs", type=int, default=300)
    p.add_argument("--concurrency", type=int, default=20)
    p.add_argument("--nodes", type=int, default=3)
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--replay", action="store_true", help="resend every trigger once")
    asyncio.run(main(p.parse_args()))
