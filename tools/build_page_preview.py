"""Build /home/user/page_preview.html: the real page with the API stubbed out."""
import json, random, sys
sys.path.insert(0, "/home/user/wakamaria")
from wakamaria import slips

POOL=[("Bundesliga","1. FC Köln","SV 07 Elversberg",1.15,"Under 4.5"),("Bundesliga","Hamburger SV","FC Bayern München",1.05,"X2"),
("Bundesliga","VfB Stuttgart","Eintracht Frankfurt",1.15,"Under 4.5"),("Championship","Preston North End FC","Norwich City FC",1.17,"X2"),
("Championship","Blackburn Rovers FC","Charlton Athletic FC",1.12,"Under 4.5"),("Championship","Millwall FC","Burnley FC",1.15,"Under 4.5"),
("Serie A","Frosinone Calcio","Parma Calcio 1913",1.13,"1X"),("Serie A","Torino FC","SS Lazio",1.14,"X2"),
("La Liga","Real Betis Balompié","Rayo Vallecano de Madrid",1.13,"1X"),("La Liga","Elche CF","Club Atlético de Madrid",1.10,"Under 4.5"),
("Premier League","Leeds United FC","Coventry City FC",1.11,"Under 4.5"),("Premier League","Manchester United FC","Brentford FC",1.14,"Over 1.5"),
("Primeira Liga","Moreirense FC","CD Santa Clara",1.09,"Under 4.5"),("Eredivisie","PSV","Go Ahead Eagles",1.08,"Over 1.5"),
("Ligue 1","Paris Saint-Germain FC","FC Lorient",1.06,"Under 4.5"),("Ligue 1","Le Havre AC","RC Strasbourg Alsace",1.12,"Under 4.5"),
("Ligue 1","Le Mans FC","Lille OSC",1.11,"Under 4.5"),("Eredivisie","SC Cambuur-Leeuwarden","Sparta Rotterdam",1.16,"Over 1.5"),
("Primeira Liga","FC Arouca","Rio Ave FC",1.17,"Under 4.5"),("Copa Libertadores","SE Palmeiras","Estudiantes de La Plata",1.12,"Under 4.5"),
("Serie A","FC Internazionale Milano","Genoa CFC",1.07,"Under 4.5"),("Championship","Derby County FC","Watford FC",1.14,"Under 4.5")]

LEAGUES=[{"name":n,"league_name":n,"country":c,"league_image":""} for n,c in [
 ("Bundesliga","Germany"),("Championship","England"),("Serie A","Italy"),("La Liga","Spain"),
 ("Premier League","England"),("Ligue 1","France"),("Eredivisie","Netherlands"),
 ("Primeira Liga","Portugal"),("Copa Libertadores","South America")]]

BOOK = [("Under 4.5",1.06),("Over 1.5",1.11),("1X",1.14),("X2",1.22),("Home Over 1.5",1.35),
        ("BTTS No",1.44),("Under 3.5",1.31),("Over 2.5",1.74),("BTTS Yes",1.68),
        ("1",2.10),("12",1.28),("X",3.35),("2",3.60),("Over 3.5",4.10)]

def market_book(rnd):
    picks = rnd.sample(BOOK, k=8)
    return json.dumps([{"tip": t, "odds": o, "confidence": round(min(.96, 1.0/o), 3)} for t, o in sorted(picks, key=lambda x: x[1])])

def slip_payload(day, count, seed, wons):
    rnd = random.Random(seed)
    rows = []
    for i in range(count):
        lg, h, a, od, pred = POOL[i % len(POOL)]
        rows.append({"name": f"M{seed}{i}", "league": lg, "home_team": h, "away_team": a,
                     "kickoff": f"{day} {14 + i % 9:02d}:30:00", "prediction": pred,
                     "odds": round(od + rnd.uniform(-.02, .02), 2), "confidence": round(0.82 + rnd.random()*.1, 3),
                     "grace_prediction": rnd.choice(["Under 4.5","1X","X2","Over 1.5","Home Over 1.5"]),
                     "grace_odds": round(1.22 + rnd.random()*.22, 2),
                     "grace_confidence": round(.8 + rnd.random()*.15, 3),
                     "markets": market_book(rnd)})
    groups, k = [], 0
    for g in slips.build_grace_all(rows):
        out = []
        for s in g["slips"]:
            w = wons[k % len(wons)]; k += 1
            out.append({"target": s["target"], "odds": s["odds"], "won": w,
                        "legs": [{x: l.get(x) for x in ("name","league","home_team","away_team","kickoff","prediction","odds")} for l in s["legs"]]})
        groups.append({"target": g["target"], "slips": out})
    form = {}
    for row in rows:
        form[row["home_team"]] = [{"gf": rnd.choice([0, 2, 3]), "ga": rnd.choice([0, 1, 2])} for _ in range(6)]
        form[row["away_team"]] = [{"gf": rnd.choice([0, 2, 3]), "ga": rnd.choice([0, 1, 2])} for _ in range(6)]
    risky, k = [], 0
    for g in slips.build_risky_all(rows, form=form):
        for s in g["slips"]:
            w = wons[k % len(wons)]; k += 1
            risky.append({"target": s["target"], "odds": s["odds"], "won": w,
                          "legs": [{x: l.get(x) for x in ("name","league","home_team","away_team","kickoff","prediction","odds")} for l in s["legs"]]})
    seen, unique = set(), []
    for s in risky:                      # one slip per price, as the api does
        if s["odds"] in seen:
            continue
        seen.add(s["odds"])
        unique.append(s)
    return {"date": day, "matches": count, "groups": groups, "risky": unique}

def matches(count, seed, finished=False):
    rnd = random.Random(seed); out = []
    for i in range(count):
        lg, h, a, od, pred = POOL[i % len(POOL)]
        fin = finished and i % 3 != 0
        out.append({"name": f"X{seed}{i}", "league": lg, "home_team": h, "away_team": a,
            "kickoff": "2026-11-29 %02d:30:00" % (14 + i % 9), "prediction": pred,
            "odds": round(od + rnd.uniform(-.02, .02), 2), "odds_source": "Model",
            "confidence": round(0.82 + rnd.random()*.1, 3),
            "result_confirmed": 1 if fin else 0,
            "home_score": rnd.choice([0,1,1,2]) if fin else None,
            "away_score": rnd.choice([0,0,1]) if fin else None,
            "outcome": ("Win" if i % 5 else "Lose") if fin else "Pending",
            "provider_status": "Finished" if fin else "Timed",
            "grace_prediction": rnd.choice(["Under 4.5","1X","X2","Over 1.5"]),
            # Grace takes the best price among the options it rates at 80%+,
            # so its legs sit longer than Ben's.
            "grace_odds": round(1.22 + rnd.random()*.22, 2),
            "grace_confidence": round(.8 + rnd.random()*.15, 3),
            "grace_outcome": ("Win" if i % 6 else "Lose") if fin else "Pending",
            "markets": market_book(rnd)})
    return out

DEMO = {
 "matches": {"leagues": LEAGUES, "matches": matches(24,5) + matches(9,6,True), "timezone":"Africa/Dar_es_Salaam"},
 "slips": {"2026-11-28": slip_payload("2026-11-28",39,1,[True,True,False,True,True]),
           "2026-11-29": slip_payload("2026-11-29",31,2,[None,None,None,None,None]),
           "2026-11-30": slip_payload("2026-11-30",26,3,[None,None,None])}}

page = open("/home/user/wakamaria/wakamaria/www/wakamaria.html").read()
js = open("/home/user/wakamaria/wakamaria/public/js/website.js").read()

stub = """<script>
window.DEMO=%s;
window.fetch=function(url){
  var u=String(url);
  var body = u.indexOf('list_matches')>-1 ? window.DEMO.matches
           : u.indexOf('slips')>-1 ? (function(){var d=u.split('day=')[1];return window.DEMO.slips[d]||{groups:[],matches:0};})()
           : {home:[],away:[]};
  return Promise.resolve({ok:true,json:function(){return Promise.resolve({message:body});}});
};
</script>""" % json.dumps(DEMO)

page = page.replace('<script src="/assets/wakamaria/js/website.js" defer></script>',
                    stub + "<script>" + js + "</script>")
assert "window.DEMO=" in page and "slipCard" in page
open("/home/user/page_preview.html","w").write(page)
print("preview built:", len(page), "bytes")
