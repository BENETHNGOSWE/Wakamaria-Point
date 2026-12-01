"""Small, intentionally limited public interface; no admin fields or secrets."""
from datetime import timezone
from zoneinfo import ZoneInfo
import frappe
from frappe.utils import get_datetime, get_system_timezone

@frappe.whitelist(allow_guest=True)
def list_matches():
    leagues = frappe.get_all("Wakamaria League", filters={"enabled": 1}, fields=["name", "league_name", "country", "league_image"], order_by="league_name asc")
    enabled = {x.name for x in leagues}
    rows = frappe.get_all("Wakamaria Match", filters={"published": 1, "league": ["in", list(enabled) or [""]]}, fields=["name", "league", "home_team", "away_team", "kickoff", "prediction", "odds", "odds_source", "confidence", "result_confirmed", "home_score", "away_score", "outcome", "provider_status", "grace_prediction", "grace_odds", "grace_confidence", "grace_outcome"], order_by="kickoff desc", limit_page_length=500)
    return {"leagues": leagues, "matches": rows, "timezone":get_system_timezone()}

@frappe.whitelist(allow_guest=True)
def match_details(name):
    # Do not disclose existence, scores or notes of non-public entries.
    row = frappe.db.get_value("Wakamaria Match", {"name": name, "published": 1}, ["league", "kickoff", "provider_home_team_id", "provider_away_team_id"], as_dict=True)
    if not row or not frappe.db.get_value("Wakamaria League", {"name": row.league, "enabled": 1}, "name"):
        frappe.throw("Match not found", frappe.DoesNotExistError)
    cutoff = get_datetime(row.kickoff).replace(tzinfo=ZoneInfo(get_system_timezone())).astimezone(timezone.utc)
    def recent(team):
        if not team or not str(team).isdigit(): return []
        cached = frappe.cache().get_value("wakamaria:history:"+str(team)) or []
        output=[]
        for event in cached:
            try:
                date = get_datetime(event["date"])
                if date.tzinfo is None: date = date.replace(tzinfo=timezone.utc)
                if date.astimezone(timezone.utc) >= cutoff: continue
                output.append(event)
            except (ValueError, KeyError, TypeError):
                continue
        return sorted(output, key=lambda x: x["date"], reverse=True)[:3]
    return {"home":recent(row.provider_home_team_id), "away":recent(row.provider_away_team_id)}


@frappe.whitelist(allow_guest=True)
def _recent_form(rows, before, matches=6):
    """Each team's last few finished matches, newest first.

    Read straight from the site's own results, so a high-risk leg can be judged
    against what the teams actually do.
    """
    teams = sorted({row.home_team for row in rows} | {row.away_team for row in rows})
    if not teams:
        return {}
    history = frappe.get_all(
        "Wakamaria Match",
        filters={"result_confirmed": 1, "kickoff": ["<", str(before)], "provider_status": "Finished"},
        fields=["home_team", "away_team", "home_score", "away_score"],
        order_by="kickoff desc", limit_page_length=3000)
    form = {}
    for match in history:
        home, away = match.home_team, match.away_team
        hs, as_ = match.get("home_score"), match.get("away_score")
        if hs is None or as_ is None:
            continue
        for team, gf, ga in ((home, hs, as_), (away, as_, hs)):
            if team not in teams:
                continue
            bucket = form.setdefault(team, [])
            if len(bucket) < matches:
                bucket.append({"gf": int(gf), "ga": int(ga)})
    return form


def slips(day=None):
    """Slips for a date.

    `day` is an ISO date; omit it for today in the site's timezone.

    Two blocks come back:
      groups - Grace-only slips for 1.5, 2, 3 and 4 odds, from the published
               Grace pick on each fixture
      risky  - the high-risk block: two or three matches, over four odds
    """
    from frappe.utils import getdate
    from wakamaria import slips as builder

    wanted = getdate(day) if day else getdate()
    enabled = {x.name for x in frappe.get_all("Wakamaria League", filters={"enabled": 1}, fields=["name"])}
    rows = frappe.get_all(
        "Wakamaria Match",
        filters={"published": 1, "league": ["in", list(enabled) or [""]]},
        fields=["name", "league", "home_team", "away_team", "kickoff", "prediction",
                "odds", "confidence", "markets", "result_confirmed", "home_score",
                "away_score", "outcome", "provider_status",
                "grace_prediction", "grace_odds", "grace_confidence"],
        order_by="kickoff asc", limit_page_length=500)

    same_day = [r for r in rows if str(r.kickoff or "")[:10] == str(wanted)]

    def legs_of(slip):
        return [{
            "name": leg["name"], "league": leg["league"],
            "home_team": leg["home_team"], "away_team": leg["away_team"],
            "kickoff": leg["kickoff"], "prediction": leg["prediction"],
            "odds": leg["odds"], "outcome": builder.outcome_of(leg),
            "result_confirmed": leg.get("result_confirmed"),
            "home_score": leg.get("home_score"),
            "away_score": leg.get("away_score"),
        } for leg in slip["legs"]]

    groups = []
    for group in builder.build_grace_all(same_day):
        groups.append({"target": group["target"], "slips": [{
            "target": slip["target"], "odds": slip["odds"],
            "won": builder.settled(slip), "legs": legs_of(slip),
        } for slip in group["slips"]]})

    risky = []
    for group in builder.build_risky_all(same_day, form=_recent_form(same_day, wanted)):
        for slip in group["slips"]:
            risky.append({"target": slip["target"], "odds": slip["odds"],
                          "won": builder.settled(slip), "legs": legs_of(slip)})
    risky.sort(key=lambda slip: slip["odds"])
    # One slip per price: two identical totals are the same bet twice.
    seen, unique = set(), []
    for slip in risky:
        key = slip["odds"]
        if key in seen:
            continue
        seen.add(key)
        unique.append(slip)
    risky = unique

    return {"date": str(wanted), "matches": len(same_day),
            "groups": groups, "risky": risky}
