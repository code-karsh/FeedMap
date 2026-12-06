"""Tickets: draft one per PRD, file to GitHub only when status is `approved`."""

import os

import requests

API = "https://api.github.com"


class NotApproved(Exception):
    pass


def draft_ticket(db, prd_id: int) -> None:
    """Create a draft ticket for a PRD unless one exists. Nothing is sent to GitHub."""
    if db.table("tickets").select("id").eq("prd_id", prd_id).execute().data:
        return
    db.table("tickets").insert({"prd_id": prd_id, "status": "draft"}).execute()


def file_ticket(db, ticket_id: int, post=requests.post) -> str:
    """File an approved ticket as a GitHub issue. Raises NotApproved for anything else."""
    ticket = db.table("tickets").select("*").eq("id", ticket_id).execute().data[0]
    if ticket["status"] != "approved":
        raise NotApproved(f"ticket {ticket_id} is {ticket['status']}, not approved")
    prd = db.table("prds").select("markdown,theme_id").eq("id", ticket["prd_id"]).execute().data[0]
    theme = db.table("themes").select("name").eq("id", prd["theme_id"]).execute().data[0]
    resp = post(
        f"{API}/repos/{os.environ['GITHUB_TICKETS_REPO']}/issues",
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
        json={"title": theme["name"], "body": prd["markdown"]},
        timeout=30,
    )
    resp.raise_for_status()
    url = resp.json()["html_url"]
    db.table("tickets").update({"status": "filed", "github_issue_url": url}).eq(
        "id", ticket_id
    ).execute()
    return url
